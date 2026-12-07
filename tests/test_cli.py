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

    import unicodedata

    rc_nfd = cli_mod.main(["search", unicodedata.normalize("NFD", "sécurité"), "--live", "--json"])
    assert rc_nfd == 0
    out_nfd = json.loads(capsys.readouterr().out)
    assert [g["id"] for g in out_nfd["guides"]] == ["recommandations-de-securite-relatives-tls"]


def test_portable_skill_bundle_structure() -> None:
    skill_md = SKILL_DIR / "SKILL.md"
    assert skill_md.is_file()
    text = skill_md.read_text(encoding="utf-8")
    assert text.startswith("---\nname: anssi-guides\n")
    assert "scripts/anssi_guides.py" in text

    desc_line = next(line for line in text.splitlines() if line.startswith("description:"))
    desc_val = desc_line.split(":", 1)[1].strip().strip('"')
    assert len(desc_val) <= 1024

    # All progressive-disclosure references and conditional modules exist; catalogue.md is retired
    for rel in (
        "references/checklist.md",
        "references/valeurs-anssi.md",
        "references/sources.md",
        "references/rapport.md",
        "references/findings-schema.json",
        "references/modules/langage-c.md",
        "references/modules/langage-rust.md",
        "references/modules/cms.md",
        "references/modules/ia-generative.md",
        "references/architecture-et-infra.md",
        "references/revue-configuration.md",
        "references/gouvernance-et-risques.md",
    ):
        assert (SKILL_DIR / rel).is_file(), f"Missing skill resource: {rel}"
        assert rel in text or Path(rel).name in text

    schema = json.loads((SKILL_DIR / "references/findings-schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["findings"]["items"]["properties"]["domaine"]["maximum"] == 17
    assert set(schema["properties"]["findings"]["items"]["properties"]["module"]["enum"]) == {
        "langage-c",
        "langage-rust",
        "cms",
        "ia-generative",
    }
    assert not (SKILL_DIR / "references" / "catalogue.md").exists()


def test_offline_and_live_conflict_rejected_without_network(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli_mod: Any = load_query_cli()

    def forbidden(*_args: Any, **_kwargs: Any) -> bytes:
        raise AssertionError("Network must not be called when --offline is set")

    monkeypatch.setattr(cli_mod, "_http_get_bytes", forbidden)
    for argv in (
        ["search", "TLS", "--live", "--offline"],
        ["list", "--live", "--offline"],
        ["show", "some-id", "--live", "--offline"],
    ):
        rc = cli_mod.main(argv)
        assert rc == 1
        assert "Cannot combine --live and --offline" in capsys.readouterr().err


def test_status_honors_db_path_env_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    sync_res = _build_fixture_index(tmp_path, make_pdf)
    cli_mod: Any = load_query_cli()
    empty_cache = tmp_path / "empty-cache"
    monkeypatch.setenv("ANSSI_GUIDES_CACHE_DIR", str(empty_cache))
    monkeypatch.setenv("ANSSI_GUIDES_DB_PATH", str(sync_res.db_path))

    rc = cli_mod.main(["status", "--json"])
    assert rc == 0
    info = json.loads(capsys.readouterr().out)
    assert info["db_path"] == str(sync_res.db_path)
    assert info["db_exists"] is True
    assert info["stale"] is False
    assert info["meta"]["guide_count"] == "2"


def test_http_read_timeout_converts_to_cli_error_for_stale_cache_recovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_mod: Any = load_query_cli()

    class _StallingResp:
        def __enter__(self) -> _StallingResp:
            return self

        def __exit__(self, *_exc: Any) -> None:
            return None

        def geturl(self) -> str:
            return (
                "https://github.com/kaaloo/anssi-guides/releases/download/index-latest/SHA256SUMS"
            )

        def read(self) -> bytes:
            raise TimeoutError("timed out reading response body")

    monkeypatch.setattr(cli_mod.urllib.request, "urlopen", lambda *_a, **_kw: _StallingResp())
    with pytest.raises(cli_mod.CliError, match="Network read error"):
        cli_mod._http_get_bytes(
            "https://github.com/kaaloo/anssi-guides/releases/download/index-latest/SHA256SUMS"
        )


def test_search_applies_filters_before_limiting_past_many_excluded_hits(
    tmp_path: Path,
) -> None:
    from anssi_guides.schema import init_database, rebuild_and_optimize

    db_path = tmp_path / "many.sqlite"
    conn = init_database(db_path)
    try:
        # Insert 60 tracked guides matching "TLS" and 1 untracked guide matching "TLS".
        for i in range(60):
            gid = f"tracked-{i:02d}"
            doc_id = f"{gid}::doc"
            conn.execute(
                "INSERT INTO guides VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    gid,
                    f"Guide TLS suivi {i}",
                    "TLS TLS TLS",
                    "",
                    "FR",
                    "2026-05-01T00:00:00.000Z",
                    "Crypto",
                    '["Recommandations"]',
                    '["SECURISER"]',
                    1,
                    f"https://messervices.cyber.gouv.fr/guides/{gid}",
                    "",
                ),
            )
            conn.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    doc_id,
                    gid,
                    "PDF",
                    f"https://messervices.cyber.gouv.fr/documents-guides/{gid}.pdf",
                    f"{gid}.pdf",
                    ".pdf",
                    "indexed",
                    "ANSSI-PA-001",
                    "v1.0",
                    1,
                    "abc",
                    "",
                    "",
                    100,
                    "pypdfium2",
                    "",
                    "",
                ),
            )
            conn.execute(
                "INSERT INTO chunks (doc_id, guide_id, chunk_index, page_start, page_end, "
                "section_heading, rec_id, content) VALUES (?,?,?,?,?,?,?,?)",
                (doc_id, gid, 0, 1, 1, "R1", "R1", "TLS TLS TLS chiffrement fort"),
            )

        conn.execute(
            "INSERT INTO guides VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "untracked-target",
                "Guide cible TLS",
                "TLS",
                "",
                "FR",
                "2026-05-01T00:00:00.000Z",
                "Infra",
                '["Recommandations"]',
                '["SECURISER"]',
                0,
                "https://messervices.cyber.gouv.fr/guides/untracked-target",
                "",
            ),
        )
        conn.execute(
            "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "untracked-target::doc",
                "untracked-target",
                "PDF",
                "https://messervices.cyber.gouv.fr/documents-guides/target.pdf",
                "target.pdf",
                ".pdf",
                "indexed",
                "ANSSI-PA-999",
                "v1.0",
                1,
                "def",
                "",
                "",
                100,
                "pypdfium2",
                "",
                "",
            ),
        )
        conn.execute(
            "INSERT INTO chunks (doc_id, guide_id, chunk_index, page_start, page_end, "
            "section_heading, rec_id, content) VALUES (?,?,?,?,?,?,?,?)",
            (
                "untracked-target::doc",
                "untracked-target",
                0,
                1,
                1,
                "R9",
                "R9",
                "TLS sur passerelle dediee",
            ),
        )
        rebuild_and_optimize(conn)
    finally:
        conn.close()

    cli_mod: Any = load_query_cli()
    res = cli_mod._query_search_index(
        db_path,
        query="TLS",
        guide_id=None,
        rec_id=None,
        collection=None,
        need=None,
        theme=None,
        tracked_only=False,
        exclude_tracked=True,
        limit=5,
    )
    assert [g["id"] for g in res["guides"]] == ["untracked-target"]
    assert [p["guide_id"] for p in res["passages"]] == ["untracked-target"]


def test_concurrent_refresh_uses_unique_temp_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    from concurrent.futures import ThreadPoolExecutor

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
        raise AssertionError(url)

    monkeypatch.setattr(cli_mod, "_http_get_bytes", fake_get)
    cache_dir = tmp_path / "concurrent-cache"

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(cli_mod.refresh_index, cache_dir=cache_dir, force=True) for _ in range(4)
        ]
        results = [f.result() for f in futures]

    assert all(r["status"] == "updated" for r in results)
    assert (cache_dir / "anssi-index.sqlite").is_file()
    assert (cache_dir / "manifest.json").is_file()


def test_unicode_ligatures_accented_filters_and_escaped_db_uri(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from anssi_guides.schema import init_database, rebuild_and_optimize

    # Filename contains '#' which breaks unescaped SQLite file: URIs
    db_path = tmp_path / "index#1.sqlite"
    conn = init_database(db_path)
    try:
        conn.execute(
            "INSERT INTO guides VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "guide-oeuvre",
                "Mise en œuvre des échanges TLS",
                "Guide sur la mise en œuvre.",
                "",
                "FR",
                "2026-05-01T00:00:00.000Z",
                "Échanges sécurisés",
                '["Recommandations"]',
                '["SECURISER"]',
                0,
                "https://messervices.cyber.gouv.fr/guides/guide-oeuvre",
                "",
            ),
        )
        conn.execute(
            "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "guide-oeuvre::doc",
                "guide-oeuvre",
                "Guide PDF",
                "https://messervices.cyber.gouv.fr/documents-guides/oeuvre.pdf",
                "oeuvre.pdf",
                ".pdf",
                "indexed",
                "ANSSI-PA-123",
                "v1.0",
                1,
                "hash1",
                "",
                "",
                123,
                "pypdfium2",
                "",
                "",
            ),
        )
        conn.execute(
            "INSERT INTO chunks (doc_id, guide_id, chunk_index, page_start, page_end, "
            "section_heading, rec_id, content) VALUES (?,?,?,?,?,?,?,?)",
            (
                "guide-oeuvre::doc",
                "guide-oeuvre",
                0,
                1,
                1,
                "Échanges TLS",
                "R1",
                "Mise en œuvre de la protection des échanges.",
            ),
        )
        rebuild_and_optimize(conn)
    finally:
        conn.close()

    cli_mod: Any = load_query_cli()

    # 1. French ligature "œuvre" + NFD-decomposed accents preserved in FTS5 tokenization
    import unicodedata

    nfd_query = unicodedata.normalize("NFD", "mise en œuvre échanges")
    rc = cli_mod.main(["search", nfd_query, "--theme", "Échanges", "--db", str(db_path), "--json"])
    assert rc == 0
    search_out = json.loads(capsys.readouterr().out)
    assert [g["id"] for g in search_out["guides"]] == ["guide-oeuvre"]
    assert [p["guide_id"] for p in search_out["passages"]] == ["guide-oeuvre"]

    # 2. read --section "Échanges" matches uppercase accented heading
    rc = cli_mod.main(
        ["read", "guide-oeuvre", "--section", "Échanges", "--db", str(db_path), "--json"]
    )
    assert rc == 0
    read_out = json.loads(capsys.readouterr().out)
    assert read_out["count"] == 1
    assert read_out["chunks"][0]["section_heading"] == "Échanges TLS"

    # 3. status works on DB filename containing '#'
    rc = cli_mod.main(["status", "--db", str(db_path), "--json"])
    assert rc == 0
    status_out = json.loads(capsys.readouterr().out)
    assert status_out["db_exists"] is True


def test_rec_filter_rejected_on_live_and_fallback_search(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli_mod: Any = load_query_cli()

    # Explicit --live with --rec
    rc = cli_mod.main(["search", "TLS", "--rec", "R12", "--live", "--json"])
    assert rc == 1
    assert "Cannot use --rec with --live" in capsys.readouterr().err

    # Automatic live fallback when index refresh fails
    monkeypatch.setattr(cli_mod, "_resolve_index_db", lambda **_kw: None)
    rc = cli_mod.main(
        ["search", "TLS", "--rec", "R12", "--cache-dir", str(tmp_path / "none"), "--json"]
    )
    assert rc == 1
    assert "--rec cannot be evaluated via live API fallback" in capsys.readouterr().err
