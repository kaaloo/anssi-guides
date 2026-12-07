"""Offline integration tests for incremental sync, SQLite FTS5, and ★ alerts."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from anssi_guides import sync as sync_mod
from anssi_guides.sync import SyncThresholdError, sync_index


def _api_fixture(
    *,
    tracked_date: str = "2026-05-01T00:00:00.000Z",
    include_bad_pdf: bool = False,
) -> list[dict[str, Any]]:
    docs_tracked = [
        {
            "libelle": "Guide TLS complet",
            "url": "https://messervices.cyber.gouv.fr/documents-guides/tls-guide.pdf",
        },
        {
            "libelle": "Matrice OASIS (XLSX)",
            "url": "https://messervices.cyber.gouv.fr/documents-guides/tls-oasis.xlsx",
        },
    ]
    if include_bad_pdf:
        docs_tracked.append(
            {
                "libelle": "PDF cassé",
                "url": "https://messervices.cyber.gouv.fr/documents-guides/missing.pdf",
            }
        )
    return [
        {
            "id": "recommandations-de-securite-relatives-tls",
            "nom": "Recommandations de sécurité relatives à TLS",
            "description": "<p>Sécurisation des échanges réseau par TLS.</p>",
            "langue": "FR",
            "dateMiseAJour": tracked_date,
            "thematique": "Cryptographie",
            "collections": ["Recommandations"],
            "besoins": ["SECURISER"],
            "documents": docs_tracked,
        },
        {
            "id": "ANSSI-views-on-crypto-agility",
            "nom": "ANSSI views on crypto-agility",
            "description": "<p>Post-quantum cryptographic agility.</p>",
            "langue": "EN",
            "dateMiseAJour": "2026-03-01T00:00:00.000Z",
            "thematique": "Cryptographie",
            "collections": ["Recommandations"],
            "besoins": ["SECURISER"],
            "documents": [
                {
                    "libelle": "Crypto agility PDF",
                    "url": "https://messervices.cyber.gouv.fr/documents-guides/agility.pdf",
                }
            ],
        },
    ]


def test_sync_index_builds_fts5_skips_non_pdf_and_verifies_checksums(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    tls_pdf = make_pdf(
        [
            [
                "ANSSI-PA-082",
                "Version 2.0",
                "4 Recommandations",
                "R1",
                "Exiger TLS 1.3",
                "Configurer la securite des certificats et le chiffrement TLS 1.3.",
            ]
        ]
    )
    agility_pdf = make_pdf(
        [
            [
                "ANSSI-PA-099",
                "1 Overview",
                "Plan migration toward post-quantum cryptography.",
            ]
        ]
    )

    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requested_urls.append(url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture())
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(
                200,
                content=tls_pdf,
                headers={"etag": '"tls-v1"', "last-modified": "Fri, 01 May 2026 00:00:00 GMT"},
            )
        if url.endswith("agility.pdf"):
            return httpx.Response(200, content=agility_pdf, headers={"etag": '"ag-v1"'})
        raise AssertionError(f"Unexpected HTTP request to {url}")

    out_dir = tmp_path / "run1"
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = sync_index(
            out_dir,
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )

    # Non-PDF companion file (.xlsx) must NEVER be downloaded
    assert not any(url.endswith(".xlsx") for url in requested_urls)
    assert result.guide_count == 2
    assert result.document_count == 3
    assert result.indexed_count == 2
    assert result.skipped_non_pdf_count == 1
    assert result.failed_count == 0
    assert result.chunk_count >= 2
    assert result.tracked_changes == ()

    # Verify SHA256SUMS matches generated files
    checksum_lines = result.checksums_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(checksum_lines) == 2
    for line in checksum_lines:
        expected_hash, filename = line.split("  ")
        actual_hash = hashlib.sha256((out_dir / filename).read_bytes()).hexdigest()
        assert actual_hash == expected_hash

    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["counts"]["skipped_non_pdf"] == 1
    assert manifest["counts"]["indexed_pdfs"] == 2
    notes = result.release_notes_path.read_text(encoding="utf-8")
    assert "Rolling ANSSI guides SQLite FTS5 index" in notes
    assert "2 indexed PDFs" in notes
    assert "1 non-PDF templates" in notes

    # Verify SQLite FTS5 accent-insensitive search & skipped_non_pdf row
    conn = sqlite3.connect(str(result.db_path))
    try:
        non_pdf_rows = conn.execute(
            "SELECT filename, extension, status FROM documents WHERE status = 'skipped_non_pdf'"
        ).fetchall()
        assert non_pdf_rows == [("tls-oasis.xlsx", ".xlsx", "skipped_non_pdf")]

        # Accent-insensitive search: "securite" matches "sécurité" in guide title
        guide_hits = conn.execute(
            "SELECT id FROM guides_fts WHERE guides_fts MATCH 'securite'"
        ).fetchall()
        assert ("recommandations-de-securite-relatives-tls",) in guide_hits

        # Recommendation chunk FTS5 search
        chunk_hits = conn.execute(
            "SELECT guide_id, rec_id FROM chunks_fts WHERE chunks_fts MATCH 'certificats'"
        ).fetchall()
        assert ("recommandations-de-securite-relatives-tls", "R1") in chunk_hits
    finally:
        conn.close()


def test_incremental_sync_reuses_304_and_sha256_and_detects_tracked_changes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    tls_pdf_v1 = make_pdf([["ANSSI-PA-082", "R1", "Exiger TLS 1.3 version 1."]])
    tls_pdf_v2 = make_pdf([["ANSSI-PA-082", "R1", "Exiger TLS 1.3 version 2."]])
    agility_pdf = make_pdf([["ANSSI-PA-099", "Crypto agility body."]])

    # Run 1: initial build
    def handler_run1(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture(tracked_date="2026-05-01T00:00:00.000Z"))
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=tls_pdf_v1, headers={"etag": '"tls-v1"'})
        if url.endswith("agility.pdf"):
            return httpx.Response(200, content=agility_pdf, headers={"etag": '"ag-v1"'})
        raise AssertionError(url)

    run1_dir = tmp_path / "run1"
    with httpx.Client(transport=httpx.MockTransport(handler_run1)) as client:
        res1 = sync_index(
            run1_dir,
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )

    # Run 2: agility returns 304, tls returns 200 with identical bytes -> 0 re-extractions!
    extract_calls: list[bytes] = []
    real_extract = sync_mod.extract_pdf_bytes

    def spy_extract(pdf_bytes: bytes, **kwargs: Any) -> Any:
        extract_calls.append(pdf_bytes)
        return real_extract(pdf_bytes, **kwargs)

    monkeypatch.setattr(sync_mod, "extract_pdf_bytes", spy_extract)

    def handler_run2(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture(tracked_date="2026-05-01T00:00:00.000Z"))
        if url.endswith("agility.pdf"):
            assert request.headers.get("if-none-match") == '"ag-v1"'
            return httpx.Response(304)
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=tls_pdf_v1, headers={"etag": '"tls-v1"'})
        raise AssertionError(url)

    run2_dir = tmp_path / "run2"
    with httpx.Client(transport=httpx.MockTransport(handler_run2)) as client:
        res2 = sync_index(
            run2_dir,
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            previous_db=res1.gzip_path,
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )

    assert res2.reused_count == 2
    assert extract_calls == []
    assert res2.tracked_changes == ()

    # Run 3: tracked TLS guide updates dateMiseAJour + PDF bytes -> alert emitted!
    def handler_run3(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture(tracked_date="2026-06-15T00:00:00.000Z"))
        if url.endswith("agility.pdf"):
            return httpx.Response(304)
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=tls_pdf_v2, headers={"etag": '"tls-v2"'})
        raise AssertionError(url)

    run3_dir = tmp_path / "run3"
    with httpx.Client(transport=httpx.MockTransport(handler_run3)) as client:
        res3 = sync_index(
            run3_dir,
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            previous_db=res2.gzip_path,
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )

    assert res3.reused_count == 1
    assert len(extract_calls) == 1
    assert len(res3.tracked_changes) == 1
    change = res3.tracked_changes[0]
    assert change.guide_id == "recommandations-de-securite-relatives-tls"
    assert change.previous_date == "2026-05-01"
    assert change.new_date == "2026-06-15"
    assert any("dateMiseAJour" in r for r in change.reasons)
    assert any("contenu PDF modifié" in r for r in change.reasons)
    md = res3.tracked_changes_md_path.read_text(encoding="utf-8")
    assert "recommandations-de-securite-relatives-tls" in md


def test_sync_index_enforces_failure_threshold(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture(include_bad_pdf=True))
        if url.endswith("missing.pdf"):
            return httpx.Response(404)
        return httpx.Response(200, content=make_pdf([["ANSSI-PA-001", "Body"]]))

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(SyncThresholdError, match="failure threshold exceeded"),
    ):
        sync_index(
            tmp_path / "fail",
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
            max_failure_ratio=0.15,
        )


def test_sync_index_rejects_empty_pdf_extraction(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    good_pdf = make_pdf([["ANSSI-PA-082", "R1", "Exiger TLS 1.3."]])
    blank_pdf = make_pdf([[""]])

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture())
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=good_pdf)
        if url.endswith("agility.pdf"):
            return httpx.Response(200, content=blank_pdf)
        raise AssertionError(url)

    out_dir = tmp_path / "empty-pdf"
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = sync_index(
            out_dir,
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
            max_failure_ratio=0.60,
        )

    assert result.indexed_count == 1
    assert result.failed_count == 1

    conn = sqlite3.connect(str(result.db_path))
    try:
        failed_rows = conn.execute(
            "SELECT filename, status, error FROM documents WHERE status = 'failed'"
        ).fetchall()
        assert len(failed_rows) == 1
        assert failed_rows[0][0] == "agility.pdf"
        assert "EmptyExtractionError" in failed_rows[0][2]
    finally:
        conn.close()


def test_sync_index_rejects_empty_pdf_corpus(tmp_path: Path) -> None:
    empty_docs_payload = [
        {
            "id": "recommandations-de-securite-relatives-tls",
            "nom": "Recommandations de sécurité relatives à TLS",
            "description": "<p>Empty docs</p>",
            "langue": "FR",
            "dateMiseAJour": "2026-05-01T00:00:00.000Z",
            "thematique": "Cryptographie",
            "collections": ["Recommandations"],
            "besoins": ["SECURISER"],
            "documents": [],
        }
    ]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=empty_docs_payload)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(SyncThresholdError, match="zero indexed PDFs"),
    ):
        sync_index(
            tmp_path / "empty-corpus",
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=[],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )


def test_tracked_fingerprint_distinguishes_same_date_pdf_revisions() -> None:
    from anssi_guides.sync import (
        TrackedGuideSnapshot,
        diff_tracked_guides,
        tracked_changes_fingerprint,
    )

    def snap(sha: str) -> dict[str, TrackedGuideSnapshot]:
        return {
            "g1": TrackedGuideSnapshot(
                guide_id="g1",
                nom="Guide TLS",
                url="https://messervices.cyber.gouv.fr/guides/g1",
                date_mise_a_jour="2026-05-01T00:00:00.000Z",
                document_signatures={
                    "https://messervices.cyber.gouv.fr/documents-guides/tls.pdf": {
                        "status": "indexed",
                        "sha256": sha,
                        "anssi_ref": "ANSSI-PA-082",
                        "doc_version": "v2.0",
                    }
                },
            )
        }

    diff_ab = diff_tracked_guides(snap("aaa"), snap("bbb"))
    diff_bc = diff_tracked_guides(snap("bbb"), snap("ccc"))
    assert len(diff_ab) == 1
    assert len(diff_bc) == 1
    assert tracked_changes_fingerprint(diff_ab) != tracked_changes_fingerprint(diff_bc)
    assert tracked_changes_fingerprint(diff_ab) == tracked_changes_fingerprint(diff_ab)


def test_transient_failure_preserves_tracked_signature_until_recovery(
    tmp_path: Path,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    tls_v1 = make_pdf([["R1", "Initial TLS content without ref."]])
    tls_v2 = make_pdf([["R1", "Changed TLS content without ref."]])
    agility_pdf = make_pdf([["ANSSI-PA-099", "Crypto agility."]])

    # Run 1: both indexed cleanly
    def h1(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture(tracked_date="2026-05-01T00:00:00.000Z"))
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=tls_v1)
        return httpx.Response(200, content=agility_pdf)

    with httpx.Client(transport=httpx.MockTransport(h1)) as client:
        r1 = sync_index(
            tmp_path / "r1",
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )

    # Run 2: tracked TLS PDF transiently fails (503), below max_failure_ratio
    def h2(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture(tracked_date="2026-05-01T00:00:00.000Z"))
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(503)
        return httpx.Response(200, content=agility_pdf)

    with httpx.Client(transport=httpx.MockTransport(h2)) as client:
        r2 = sync_index(
            tmp_path / "r2",
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            previous_db=r1.gzip_path,
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
            max_failure_ratio=0.60,
        )
    assert r2.failed_count == 1
    assert r2.tracked_changes == ()

    # Run 3: tracked TLS PDF recovers with new bytes & same API date -> change MUST be detected!
    def h3(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url.endswith("/api/guides"):
            return httpx.Response(200, json=_api_fixture(tracked_date="2026-05-01T00:00:00.000Z"))
        if url.endswith("tls-guide.pdf"):
            return httpx.Response(200, content=tls_v2)
        return httpx.Response(200, content=agility_pdf)

    with httpx.Client(transport=httpx.MockTransport(h3)) as client:
        r3 = sync_index(
            tmp_path / "r3",
            api_url="https://messervices.cyber.gouv.fr/api/guides",
            previous_db=r2.gzip_path,
            client=client,
            included_english_ids=["ANSSI-views-on-crypto-agility"],
            tracked_ids=["recommandations-de-securite-relatives-tls"],
        )
    assert len(r3.tracked_changes) == 1
    assert any("contenu PDF modifié" in reason for reason in r3.tracked_changes[0].reasons)
