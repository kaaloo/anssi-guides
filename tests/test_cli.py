"""Offline unit and integration tests for the stdlib query CLI and Agent Skill bundle."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from anssi_guides._query_loader import load_query_cli
from anssi_guides.sync import SyncResult, sync_index

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "skills" / "anssi-guides"
SKILL_SCRIPT = SKILL_DIR / "scripts" / "anssi_guides.py"


def _build_fixture_index(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> SyncResult:
    tls_pdf = make_pdf(
        [
            [
                "ANSSI-PA-082",
                "Version 2.0",
                "4 Recommandations",
                "R1",
                "Exiger TLS 1.3",
                "Configurer la securite des certificats et le chiffrement TLS 1.3.",
                "R12",
                "Desactiver les suites faibles",
                "Interdire RC4, 3DES et SHA-1 sur les passerelles TLS.",
            ]
        ]
    )
    rag_pdf = make_pdf(
        [
            [
                "ANSSI-PA-119",
                "Version 1.0",
                "4 Recommandations",
                "R1",
                "Effectuer une analyse de risque",
                "Realiser une analyse EBIOS RM avant deploiement du systeme RAG.",
            ]
        ]
    )
    api_payload: list[dict[str, Any]] = [
        {
            "id": "recommandations-de-securite-relatives-tls",
            "nom": "Recommandations de sécurité relatives à TLS",
            "description": "<p>Sécurisation des échanges réseau par TLS.</p>",
            "langue": "FR",
            "dateMiseAJour": "2026-05-01T00:00:00.000Z",
            "thematique": "Cryptographie",
            "collections": ["Recommandations"],
            "besoins": ["SECURISER"],
            "documents": [
                {
                    "libelle": "Guide TLS complet",
                    "url": "https://messervices.cyber.gouv.fr/documents-guides/tls-guide.pdf",
                },
                {
                    "libelle": "Matrice OASIS (XLSX)",
                    "url": "https://messervices.cyber.gouv.fr/documents-guides/tls-oasis.xlsx",
                },
            ],
        },
        {
            "id": "recommandations-securite-systeme-IA-generative-rag",
            "nom": "Recommandations de sécurité pour un système d'IA générative (RAG)",
            "description": "<p>Sécurisation des systèmes RAG et bases vectorielles.</p>",
            "langue": "FR",
            "dateMiseAJour": "2026-11-17T00:00:00.000Z",
            "thematique": "IA générative",
            "collections": ["Intelligence artificielle"],
            "besoins": ["SECURISER"],
            "documents": [
                {
                    "libelle": "Guide RAG",
                    "url": "https://messervices.cyber.gouv.fr/documents-guides/rag.pdf",
                }
            ],
        },
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=api_payload)
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=tls_pdf)
        if url.endswith("rag.pdf"):
            return httpx.Response(200, content=rag_pdf)
        raise AssertionError(url)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return sync_index(
            tmp_path / "index-out",
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=[],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )


def test_cli_search_list_show_read_and_status_isolated_stdlib(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    sync_res = _build_fixture_index(tmp_path, make_pdf)
    db_arg = str(sync_res.db_path)

    def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(SKILL_SCRIPT), *args],
            capture_output=True,
            text=True,
            check=True,
        )

    # 1. search with special characters ("TLS-1.3" / punctuation) + JSON output
    search_proc = run_cli("search", "TLS-1.3", "--db", db_arg, "--json")
    search_data = json.loads(search_proc.stdout)
    assert search_data["source"] == "sqlite_fts5"
    assert any(
        p["guide_id"] == "recommandations-de-securite-relatives-tls"
        for p in search_data["passages"]
    )

    # 2. list with --exclude-tracked filter
    list_proc = run_cli("list", "--exclude-tracked", "--db", db_arg, "--json")
    list_data = json.loads(list_proc.stdout)
    assert [g["id"] for g in list_data["guides"]] == [
        "recommandations-securite-systeme-IA-generative-rag"
    ]

    # 3. show includes non-PDF skipped_non_pdf templates and tracked ★ status
    show_proc = run_cli(
        "show", "recommandations-de-securite-relatives-tls", "--db", db_arg, "--json"
    )
    show_data = json.loads(show_proc.stdout)
    assert show_data["is_tracked"] is True
    assert any(d["status"] == "skipped_non_pdf" for d in show_data["documents"])
    assert "R12" in show_data["recommendation_ids"]

    # 4. read by exact recommendation ID (--rec R12)
    read_proc = run_cli(
        "read",
        "recommandations-de-securite-relatives-tls",
        "--rec",
        "r12",
        "--db",
        db_arg,
        "--json",
    )
    read_data = json.loads(read_proc.stdout)
    assert read_data["count"] == 1
    assert read_data["chunks"][0]["rec_id"] == "R12"
    assert "RC4" in read_data["chunks"][0]["content"]

    # 5. status reports present index
    status_proc = run_cli("status", "--db", db_arg, "--json")
    status_data = json.loads(status_proc.stdout)
    assert status_data["db_exists"] is True
    assert status_data["meta"]["guide_count"] == "2"


def test_refresh_verifies_sha256_and_rejects_tampered_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    sync_res = _build_fixture_index(tmp_path, make_pdf)
    cli_mod: Any = load_query_cli()

    assets = {
        "SHA256SUMS": sync_res.checksums_path.read_bytes(),
        "manifest.json": sync_res.manifest_path.read_bytes(),
        "anssi-index.sqlite.gz": sync_res.gzip_path.read_bytes(),
    }

    def fake_get(url: str, **_kwargs: Any) -> bytes:
        for name, data in assets.items():
            if url.endswith(f"/{name}"):
                return data
        raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr(cli_mod, "_http_get_bytes", fake_get)

    cache_dir = tmp_path / "cache"
    res1 = cli_mod.refresh_index(cache_dir=cache_dir)
    assert res1["status"] == "updated"
    assert (cache_dir / "anssi-index.sqlite").is_file()

    # Second refresh with identical remote checksum is a fast no-op
    res2 = cli_mod.refresh_index(cache_dir=cache_dir)
    assert res2["status"] == "up_to_date"

    # Tampered gzip bytes must be rejected by SHA-256 verification before decompression
    assets["anssi-index.sqlite.gz"] = b"corrupted-bytes"
    with pytest.raises(cli_mod.CliError, match="SHA-256 mismatch"):
        cli_mod.refresh_index(cache_dir=cache_dir, force=True)


def test_live_api_fallback_search_accent_insensitive(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli_mod: Any = load_query_cli()
    sample_api = [
        {
            "id": "recommandations-de-securite-relatives-tls",
            "nom": "Recommandations de sécurité relatives à TLS",
            "description": "<p>Sécurisation des échanges.</p>",
            "langue": "FR",
            "dateMiseAJour": "2026-05-01T00:00:00.000Z",
            "thematique": "Cryptographie",
            "collections": ["Recommandations"],
            "besoins": ["SECURISER"],
            "documents": [],
        }
    ]

    monkeypatch.setattr(
        cli_mod,
        "_http_get_bytes",
        lambda _url, **_kw: json.dumps(sample_api).encode("utf-8"),
    )

    rc = cli_mod.main(["search", "securite", "TLS", "--live", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["source"] == "live_api"
    assert [g["id"] for g in out["guides"]] == ["recommandations-de-securite-relatives-tls"]
    assert out["guides"][0]["is_tracked"] is True


def test_portable_skill_bundle_structure() -> None:
    skill_md = SKILL_DIR / "SKILL.md"
    assert skill_md.is_file()
    text = skill_md.read_text(encoding="utf-8")
    assert text.startswith("---\nname: anssi-guides\n")
    assert "securite-developpement" in text
    assert "scripts/anssi_guides.py" in text

    # All progressive-disclosure references exist; static catalogue.md is retired
    for rel in (
        "references/architecture-et-infra.md",
        "references/revue-configuration.md",
        "references/gouvernance-et-risques.md",
    ):
        assert (SKILL_DIR / rel).is_file()
        assert rel in text
    assert not (SKILL_DIR / "references" / "catalogue.md").exists()
