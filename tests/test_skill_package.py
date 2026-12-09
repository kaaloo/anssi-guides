"""Tests for building, validating, and executing the Gemini offline skill .zip."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from anssi_guides._query_loader import load_query_cli
from anssi_guides.schema import SCHEMA_SQL
from anssi_guides.skill_package import (
    SkillPackageError,
    build_gemini_skill_zip,
    validate_gemini_skill_zip,
)
from anssi_guides.sync import SyncResult, sync_index

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "skills" / "anssi-guides"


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
                }
            ],
        },
        {
            "id": "recommandations-securite-systeme-IA-generative-rag",
            "nom": "Recommandations de sécurité pour un système d'IA générative (RAG)",
            "description": "<p>Sécurisation des systèmes RAG.</p>",
            "langue": "FR",
            "dateMiseAJour": "2026-11-17T00:00:00.000Z",
            "thematique": "IA générative",
            "collections": ["Intelligence artificielle"],
            "besoins": ["SECURISER"],
            "documents": [],
        },
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=api_payload)
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=tls_pdf)
        raise AssertionError(url)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return sync_index(
            tmp_path / "index-out",
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=[],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )


def test_bundled_schema_sql_matches_canonical_schema() -> None:
    cli_mod: Any = load_query_cli()
    assert cli_mod._INDEX_SCHEMA_SQL.strip() == SCHEMA_SQL.strip()


def test_build_and_run_gemini_skill_zip_offline(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    sync_res = _build_fixture_index(tmp_path, make_pdf)
    out_zip = tmp_path / "dist" / "anssi-guides-skill.zip"
    sha_file = tmp_path / "dist" / "anssi-guides-skill.zip.sha256"

    report = build_gemini_skill_zip(
        skill_dir=SKILL_DIR,
        db_path=sync_res.gzip_path,
        output_zip=out_zip,
        sha256_output=sha_file,
    )

    assert report.skill_name == "anssi-guides"
    assert report.file_count == 17
    assert report.index_guides == 2
    assert report.index_chunks > 0
    assert (
        sha_file.read_text(encoding="utf-8").strip() == f"{report.sha256}  anssi-guides-skill.zip"
    )

    # Extract into an isolated directory and execute with python3 -I (zero network, no --db)
    extracted = tmp_path / "gemini-extracted"
    with zipfile.ZipFile(out_zip, "r") as zf:
        zf.extractall(extracted)

    script = extracted / "scripts" / "anssi_guides.py"
    assert (extracted / "SKILL.md").is_file()
    assert (extracted / "scripts" / "anssi-index.json").is_file()
    assert "--live" not in (extracted / "SKILL.md").read_text(encoding="utf-8")
    assert "refresh" not in (extracted / "SKILL.md").read_text(encoding="utf-8")
    assert "https://" not in script.read_text(encoding="utf-8")

    env_dir = tmp_path / "isolated-tmp"
    env_dir.mkdir()

    def run_extracted(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(script), *args],
            cwd=extracted,
            env={"PATH": "", "TMPDIR": str(env_dir), "HOME": str(env_dir)},
            capture_output=True,
            text=True,
            check=True,
        )

    status_out = json.loads(run_extracted("status", "--json").stdout)
    assert status_out["offline_bundle"] is True
    assert status_out["stale"] is False
    assert status_out["meta"]["guide_count"] == "2"

    search_out = json.loads(run_extracted("search", "TLS 1.3", "--json").stdout)
    assert search_out["source"] == "sqlite_fts5"
    assert any(
        p["guide_id"] == "recommandations-de-securite-relatives-tls" for p in search_out["passages"]
    )

    list_out = json.loads(run_extracted("list", "--tracked-only", "--json").stdout)
    assert [g["id"] for g in list_out["guides"]] == ["recommandations-de-securite-relatives-tls"]

    show_out = json.loads(
        run_extracted("show", "recommandations-de-securite-relatives-tls", "--json").stdout
    )
    assert "R12" in show_out["recommendation_ids"]

    read_out = json.loads(
        run_extracted(
            "read",
            "recommandations-de-securite-relatives-tls",
            "--rec",
            "R12",
            "--json",
        ).stdout
    )
    assert read_out["count"] == 1
    assert "RC4" in read_out["chunks"][0]["content"]

    # Read-only TMPDIR must still succeed via in-memory SQLite FTS5 fallback
    ro_dir = tmp_path / "readonly-tmp"
    ro_dir.mkdir()
    ro_dir.chmod(0o555)
    try:
        ro_search = subprocess.run(
            [sys.executable, "-I", str(script), "search", "TLS 1.3", "--json"],
            cwd=extracted,
            env={"PATH": "", "TMPDIR": str(ro_dir), "HOME": str(ro_dir)},
            capture_output=True,
            text=True,
            check=True,
        )
        ro_data = json.loads(ro_search.stdout)
        assert ro_data["source"] == "sqlite_fts5"
        assert ro_data["passages"]
    finally:
        ro_dir.chmod(0o755)

    # Ensure --live and refresh are cleanly disabled in the offline bundle
    live_proc = subprocess.run(
        [sys.executable, "-I", str(script), "search", "TLS", "--live"],
        cwd=extracted,
        env={"PATH": "", "TMPDIR": str(env_dir), "HOME": str(env_dir)},
        capture_output=True,
        text=True,
    )
    assert live_proc.returncode == 1
    assert "Offline skill bundle" in live_proc.stderr

    refresh_proc = subprocess.run(
        [sys.executable, "-I", str(script), "refresh"],
        cwd=extracted,
        env={"PATH": "", "TMPDIR": str(env_dir), "HOME": str(env_dir)},
        capture_output=True,
        text=True,
    )
    assert refresh_proc.returncode == 1
    assert "Offline skill bundle" in refresh_proc.stderr


def test_build_gemini_skill_zip_is_deterministic(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    sync_res = _build_fixture_index(tmp_path, make_pdf)
    zip_a = tmp_path / "a.zip"
    zip_b = tmp_path / "b.zip"

    rep_a = build_gemini_skill_zip(skill_dir=SKILL_DIR, db_path=sync_res.db_path, output_zip=zip_a)
    rep_b = build_gemini_skill_zip(skill_dir=SKILL_DIR, db_path=sync_res.db_path, output_zip=zip_b)
    assert rep_a.sha256 == rep_b.sha256
    assert zip_a.read_bytes() == zip_b.read_bytes()


def test_validate_gemini_skill_zip_rejects_invalid_archives(tmp_path: Path) -> None:
    # 1. SKILL.md nested inside subfolder instead of root
    nested_zip = tmp_path / "nested.zip"
    with zipfile.ZipFile(nested_zip, "w") as zf:
        zf.writestr("anssi-guides/SKILL.md", "---\nname: anssi-guides\ndescription: test\n---\n")
    with pytest.raises(SkillPackageError, match="directly at the root"):
        validate_gemini_skill_zip(nested_zip)

    # 2. Hidden file rejected
    hidden_zip = tmp_path / "hidden.zip"
    with zipfile.ZipFile(hidden_zip, "w") as zf:
        zf.writestr("SKILL.md", "---\nname: anssi-guides\ndescription: test\n---\n")
        zf.writestr(".gitignore", "*.pyc\n")
    with pytest.raises(SkillPackageError, match="Hidden or unsafe path"):
        validate_gemini_skill_zip(hidden_zip)

    # 3. Unsupported file extension (.sqlite) rejected
    sqlite_zip = tmp_path / "sqlite.zip"
    with zipfile.ZipFile(sqlite_zip, "w") as zf:
        zf.writestr("SKILL.md", "---\nname: anssi-guides\ndescription: test\n---\n")
        zf.writestr("scripts/index.sqlite", b"sqlite")
    with pytest.raises(SkillPackageError, match="Unsupported file extension"):
        validate_gemini_skill_zip(sqlite_zip)

    # 4. Python script with urllib import rejected
    net_zip = tmp_path / "net.zip"
    with zipfile.ZipFile(net_zip, "w") as zf:
        zf.writestr("SKILL.md", "---\nname: anssi-guides\ndescription: test\n---\n")
        zf.writestr("scripts/bad.py", "import urllib.request\n")
    with pytest.raises(SkillPackageError, match="disallowed network module"):
        validate_gemini_skill_zip(net_zip)

    # 5. Uncompressed payload limit enforced
    big_zip = tmp_path / "big.zip"
    with zipfile.ZipFile(big_zip, "w") as zf:
        zf.writestr("SKILL.md", "---\nname: anssi-guides\ndescription: test\n---\n")
        zf.writestr("references/big.txt", "x" * 2000)
    with pytest.raises(SkillPackageError, match="uncompressed content"):
        validate_gemini_skill_zip(big_zip, max_uncompressed_bytes=500)


def test_sharded_compact_index_loads_and_queries_offline(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    from anssi_guides.skill_package import export_compact_index_files

    sync_res = _build_fixture_index(tmp_path, make_pdf)
    files, guide_count, chunk_count = export_compact_index_files(
        sync_res.db_path,
        max_total_json_bytes=50_000,
        max_shard_bytes=300,
        max_shards=5,
    )
    assert guide_count == 2
    assert chunk_count >= 2
    assert "scripts/anssi-index.json" in files
    assert any(k.startswith("scripts/anssi-index-part-") for k in files)

    bundle_dir = tmp_path / "bundle"
    for rel, content in files.items():
        target = bundle_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    cli_mod: Any = load_query_cli()
    conn = cli_mod._open_bundled_memory_db(bundle_dir / "scripts" / "anssi-index.json")
    try:
        res = cli_mod._query_search_index(
            conn,
            query="RC4",
            guide_id=None,
            rec_id=None,
            collection=None,
            need=None,
            theme=None,
            tracked_only=False,
            exclude_tracked=False,
            limit=5,
        )
        assert [p["rec_id"] for p in res["passages"]] == ["R12"]
    finally:
        conn.close()
