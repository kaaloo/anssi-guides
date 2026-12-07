"""Incremental ANSSI guides sync pipeline, SQLite FTS5 builder, and alert diffing."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

from anssi_guides import resolve_api_url
from anssi_guides.api import (
    DEFAULT_USER_AGENT,
    GuideDocumentRef,
    GuideRecord,
    fetch_api_guides,
)
from anssi_guides.extractor import ExtractedChunk, extract_pdf_bytes
from anssi_guides.schema import SCHEMA_VERSION, init_database, make_doc_id, rebuild_and_optimize

LOGGER = logging.getLogger("anssi_guides.sync")

INDEX_SQLITE_FILENAME = "anssi-index.sqlite"
INDEX_GZIP_FILENAME = "anssi-index.sqlite.gz"
MANIFEST_FILENAME = "manifest.json"
CHECKSUMS_FILENAME = "SHA256SUMS"
RELEASE_NOTES_FILENAME = "release-notes.md"
TRACKED_CHANGES_JSON_FILENAME = "tracked-changes.json"
TRACKED_CHANGES_MD_FILENAME = "tracked-changes.md"

DEFAULT_PDF_TIMEOUT_SECONDS = 60.0
DEFAULT_MAX_FAILURE_RATIO = 0.15


class SyncThresholdError(RuntimeError):
    """Raised when too many PDF downloads/extractions fail to publish safely."""


class EmptyExtractionError(ValueError):
    """Raised when PDF extraction yields zero searchable text chunks."""


@dataclass(frozen=True, slots=True)
class CachedDocument:
    """Previously indexed document row and chunks loaded for incremental reuse."""

    doc_id: str
    url: str
    status: str
    anssi_ref: str
    doc_version: str
    page_count: int
    sha256: str
    etag: str
    last_modified: str
    byte_size: int
    extractor: str
    fetched_at: str
    chunks: tuple[ExtractedChunk, ...]


@dataclass(frozen=True, slots=True)
class TrackedGuideSnapshot:
    """Comparable snapshot of one ★ tracked guide for change detection."""

    guide_id: str
    nom: str
    url: str
    date_mise_a_jour: str
    document_signatures: dict[str, dict[str, str]]


@dataclass(frozen=True, slots=True)
class TrackedGuideChange:
    """Detected change on a ★ guide tracked by the anssi-guides checklist."""

    guide_id: str
    nom: str
    url: str
    previous_date: str
    new_date: str
    reasons: tuple[str, ...]
    document_signatures: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class SyncResult:
    """Summary metrics and output paths from a completed sync run."""

    db_path: Path
    gzip_path: Path
    manifest_path: Path
    checksums_path: Path
    release_notes_path: Path
    tracked_changes_json_path: Path
    tracked_changes_md_path: Path
    guide_count: int
    document_count: int
    indexed_count: int
    reused_count: int
    skipped_non_pdf_count: int
    failed_count: int
    chunk_count: int
    tracked_changes: tuple[TrackedGuideChange, ...]


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _compress_gzip_deterministic(src: Path, dst: Path) -> None:
    """Compress src to dst with mtime=0 for reproducible gzip archives."""
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    with (
        src.open("rb") as fin,
        tmp.open("wb") as raw_out,
        gzip.GzipFile(filename=src.name, mode="wb", fileobj=raw_out, mtime=0) as gz,
    ):
        shutil.copyfileobj(fin, gz)
    tmp.replace(dst)


MAX_PREVIOUS_DB_BYTES = 512 * 1024 * 1024


def _decompress_previous_db(previous_path: Path, work_dir: Path) -> Path | None:
    """Prepare a readable SQLite path from a raw .sqlite or .sqlite.gz file."""
    if not previous_path.is_file():
        return None
    if previous_path.suffix == ".gz":
        out = work_dir / "previous.sqlite"
        written = 0
        with gzip.open(previous_path, "rb") as fin, out.open("wb") as fout:
            while chunk := fin.read(65536):
                written += len(chunk)
                if written > MAX_PREVIOUS_DB_BYTES:
                    raise ValueError(
                        f"Decompressed previous DB exceeds {MAX_PREVIOUS_DB_BYTES} bytes"
                    )
                fout.write(chunk)
        return out
    return previous_path


def _load_previous_cache(
    previous_db: Path | None,
) -> tuple[dict[str, CachedDocument], dict[str, TrackedGuideSnapshot]]:
    """Load reusable document chunks and ★ tracked guide snapshots from previous DB."""
    if previous_db is None or not previous_db.is_file():
        return {}, {}

    conn = sqlite3.connect(f"file:{previous_db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        meta_rows = {
            row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM meta")
        }
        schema_ver = int(meta_rows.get("schema_version", "0"))
        can_reuse_chunks = schema_ver == SCHEMA_VERSION

        cached_docs: dict[str, CachedDocument] = {}
        if can_reuse_chunks:
            chunks_by_doc: dict[str, list[ExtractedChunk]] = {}
            for row in conn.execute(
                "SELECT doc_id, chunk_index, page_start, page_end, "
                "section_heading, rec_id, content "
                "FROM chunks ORDER BY doc_id, chunk_index"
            ):
                chunks_by_doc.setdefault(row["doc_id"], []).append(
                    ExtractedChunk(
                        chunk_index=int(row["chunk_index"]),
                        page_start=int(row["page_start"]),
                        page_end=int(row["page_end"]),
                        section_heading=str(row["section_heading"]),
                        rec_id=str(row["rec_id"]),
                        content=str(row["content"]),
                    )
                )

            for row in conn.execute("SELECT * FROM documents WHERE status = 'indexed'"):
                doc_id = str(row["doc_id"])
                doc_chunks = tuple(chunks_by_doc.get(doc_id, ()))
                if not doc_chunks:
                    continue
                cached = CachedDocument(
                    doc_id=doc_id,
                    url=str(row["url"]),
                    status=str(row["status"]),
                    anssi_ref=str(row["anssi_ref"]),
                    doc_version=str(row["doc_version"]),
                    page_count=int(row["page_count"]),
                    sha256=str(row["sha256"]),
                    etag=str(row["etag"]),
                    last_modified=str(row["last_modified"]),
                    byte_size=int(row["byte_size"]),
                    extractor=str(row["extractor"]),
                    fetched_at=str(row["fetched_at"]),
                    chunks=doc_chunks,
                )
                cached_docs[cached.url] = cached

        tracked_snapshots = _snapshot_tracked_guides(conn)
        return cached_docs, tracked_snapshots
    except sqlite3.DatabaseError as exc:
        LOGGER.warning("Ignoring unreadable previous database %s: %s", previous_db, exc)
        return {}, {}
    finally:
        conn.close()


def _snapshot_tracked_guides(conn: sqlite3.Connection) -> dict[str, TrackedGuideSnapshot]:
    snapshots: dict[str, TrackedGuideSnapshot] = {}
    docs_by_guide: dict[str, dict[str, dict[str, str]]] = {}
    for row in conn.execute(
        "SELECT guide_id, url, status, sha256, anssi_ref, doc_version FROM documents ORDER BY url"
    ):
        docs_by_guide.setdefault(str(row["guide_id"]), {})[str(row["url"])] = {
            "status": str(row["status"]),
            "sha256": str(row["sha256"]),
            "anssi_ref": str(row["anssi_ref"]),
            "doc_version": str(row["doc_version"]),
        }

    for row in conn.execute(
        "SELECT id, nom, url, date_mise_a_jour FROM guides WHERE is_tracked = 1 ORDER BY id"
    ):
        gid = str(row["id"])
        snapshots[gid] = TrackedGuideSnapshot(
            guide_id=gid,
            nom=str(row["nom"]),
            url=str(row["url"]),
            date_mise_a_jour=str(row["date_mise_a_jour"]),
            document_signatures=docs_by_guide.get(gid, {}),
        )
    return snapshots


def diff_tracked_guides(
    previous: dict[str, TrackedGuideSnapshot],
    current: dict[str, TrackedGuideSnapshot],
) -> list[TrackedGuideChange]:
    """Compare previous and current ★ tracked guides and describe concrete changes."""
    if not previous:
        return []

    changes: list[TrackedGuideChange] = []
    for gid, cur in sorted(current.items()):
        cur_doc_sigs = tuple(
            (url, sig.get("sha256", "")) for url, sig in sorted(cur.document_signatures.items())
        )
        prev = previous.get(gid)
        if prev is None:
            changes.append(
                TrackedGuideChange(
                    guide_id=gid,
                    nom=cur.nom,
                    url=cur.url,
                    previous_date="",
                    new_date=cur.date_mise_a_jour[:10],
                    reasons=("nouvelle fiche suivie détectée",),
                    document_signatures=cur_doc_sigs,
                )
            )
            continue

        reasons: list[str] = []
        if prev.date_mise_a_jour != cur.date_mise_a_jour:
            reasons.append(
                f"`dateMiseAJour` modifiée : `{prev.date_mise_a_jour[:10]}` → "
                f"`{cur.date_mise_a_jour[:10]}`"
            )

        prev_urls = set(prev.document_signatures)
        cur_urls = set(cur.document_signatures)
        added = sorted(cur_urls - prev_urls)
        removed = sorted(prev_urls - cur_urls)
        if added:
            reasons.append(f"{len(added)} document(s) ajouté(s)")
        if removed:
            reasons.append(f"{len(removed)} document(s) retiré(s)")

        for url in sorted(prev_urls & cur_urls):
            p_doc = prev.document_signatures[url]
            c_doc = cur.document_signatures[url]
            if p_doc.get("sha256") and c_doc.get("sha256") and p_doc["sha256"] != c_doc["sha256"]:
                filename = Path(unquote(urlparse(url).path)).name or url
                reasons.append(f"contenu PDF modifié (`{filename}`)")
            elif p_doc.get("anssi_ref") != c_doc.get("anssi_ref") and c_doc.get("anssi_ref"):
                reasons.append(
                    f"référence ANSSI modifiée : `{p_doc.get('anssi_ref') or '—'}` → "
                    f"`{c_doc['anssi_ref']}`"
                )

        if reasons:
            changes.append(
                TrackedGuideChange(
                    guide_id=gid,
                    nom=cur.nom,
                    url=cur.url,
                    previous_date=prev.date_mise_a_jour[:10],
                    new_date=cur.date_mise_a_jour[:10],
                    reasons=tuple(reasons),
                    document_signatures=cur_doc_sigs,
                )
            )
    return changes


def tracked_changes_fingerprint(changes: Sequence[TrackedGuideChange]) -> str:
    """Return a stable SHA-256 fingerprint for a set of tracked ★ guide changes."""
    canonical = json.dumps(
        [asdict(c) for c in changes],
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def render_tracked_changes_markdown(
    changes: Sequence[TrackedGuideChange],
    *,
    built_at: str,
) -> str:
    """Format ★ tracked guide changes for the single rolling GitHub Issue."""
    fingerprint = tracked_changes_fingerprint(changes)
    lines = [
        f"<!-- tracked-changes-fingerprint:{fingerprint} -->",
        "## Mises à jour détectées sur les guides ANSSI suivis (★ checklist `anssi-guides`)",
        "",
        f"Dernière détection automatique : `{built_at}`.",
        "",
        "Les guides ci-dessous font partie des publications ANSSI intégrées dans "
        "la checklist `anssi-guides` (`tracked-guide-ids.json`). Vérifier les changements "
        "et mettre à jour `references/checklist.md`, `references/valeurs-anssi.md`, "
        "`references/sources.md` ou `references/modules/` si nécessaire.",
        "",
        "| Guide | Date API précédente | Nouvelle date API | Changements détectés | Fiche |",
        "|---|---|---|---|---|",
    ]
    for change in changes:
        reasons_text = "; ".join(change.reasons)
        lines.append(
            f"| ★ {change.nom} (`{change.guide_id}`) | "
            f"`{change.previous_date or '—'}` | `{change.new_date}` | "
            f"{reasons_text} | [lien]({change.url}) |"
        )
    lines.append("")
    return "\n".join(lines)


def render_release_notes(manifest: dict[str, Any]) -> str:
    """Render Markdown release notes for the rolling index-latest GitHub Release."""
    counts = manifest["counts"]
    return (
        f"Rolling ANSSI guides SQLite FTS5 index (schema v{manifest['schema_version']}).\n\n"
        f"- **Built at:** `{manifest['built_at']}`\n"
        f"- **Guides:** {counts['guides']}\n"
        f"- **Documents:** {counts['documents']} "
        f"({counts['indexed_pdfs']} indexed PDFs, {counts['reused_pdfs']} reused incrementally, "
        f"{counts['skipped_non_pdf']} non-PDF templates, {counts['failed_pdfs']} failed)\n"
        f"- **Chunks:** {counts['chunks']}\n\n"
        "Source: ANSSI / MesServicesCyber (`https://messervices.cyber.gouv.fr/api/guides`), "
        "Licence Ouverte / Open Licence v2.0 (Etalab).\n"
    )


def _insert_guide(conn: sqlite3.Connection, guide: GuideRecord) -> None:
    conn.execute(
        """
        INSERT INTO guides (
            id, nom, description, description_html, langue, date_mise_a_jour,
            thematique, collections_json, besoins_json, is_tracked, url, lien_court
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            guide.id,
            guide.nom,
            guide.description,
            guide.description_html,
            guide.langue,
            guide.date_mise_a_jour,
            guide.thematique,
            json.dumps(list(guide.collections), ensure_ascii=False),
            json.dumps(list(guide.besoins), ensure_ascii=False),
            1 if guide.is_tracked else 0,
            guide.url,
            guide.lien_court,
        ),
    )


def _insert_document_and_chunks(
    conn: sqlite3.Connection,
    *,
    doc_id: str,
    guide_id: str,
    doc: GuideDocumentRef,
    status: str,
    anssi_ref: str = "",
    doc_version: str = "",
    page_count: int = 0,
    sha256: str = "",
    etag: str = "",
    last_modified: str = "",
    byte_size: int = 0,
    extractor: str = "",
    error: str = "",
    fetched_at: str = "",
    chunks: Sequence[ExtractedChunk] = (),
) -> None:
    conn.execute(
        """
        INSERT INTO documents (
            doc_id, guide_id, libelle, url, filename, extension, status,
            anssi_ref, doc_version, page_count, sha256, etag, last_modified,
            byte_size, extractor, error, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            doc_id,
            guide_id,
            doc.libelle,
            doc.url,
            doc.filename,
            doc.extension,
            status,
            anssi_ref,
            doc_version,
            page_count,
            sha256,
            etag,
            last_modified,
            byte_size,
            extractor,
            error,
            fetched_at,
        ),
    )
    if chunks:
        conn.executemany(
            """
            INSERT INTO chunks (
                doc_id, guide_id, chunk_index, page_start, page_end,
                section_heading, rec_id, content
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    doc_id,
                    guide_id,
                    chunk.chunk_index,
                    chunk.page_start,
                    chunk.page_end,
                    chunk.section_heading,
                    chunk.rec_id,
                    chunk.content,
                )
                for chunk in chunks
            ],
        )


def _process_pdf_document(
    client: httpx.Client,
    doc: GuideDocumentRef,
    cached: CachedDocument | None,
    *,
    force_rebuild: bool,
    timeout: float,
    now_iso: str,
) -> tuple[dict[str, Any], Sequence[ExtractedChunk], bool]:
    """Fetch/extract or incrementally reuse a single PDF document.

    Returns ``(metadata_dict, chunks, was_reused)``.
    """
    req_headers: dict[str, str] = {}
    if cached is not None and not force_rebuild:
        if cached.etag:
            req_headers["If-None-Match"] = cached.etag
        if cached.last_modified:
            req_headers["If-Modified-Since"] = cached.last_modified

    response = client.get(doc.url, headers=req_headers, timeout=timeout)
    if response.status_code == 304 and cached is not None:
        return (
            {
                "status": "indexed",
                "anssi_ref": cached.anssi_ref,
                "doc_version": cached.doc_version,
                "page_count": cached.page_count,
                "sha256": cached.sha256,
                "etag": response.headers.get("etag", cached.etag),
                "last_modified": response.headers.get("last-modified", cached.last_modified),
                "byte_size": cached.byte_size,
                "extractor": cached.extractor,
                "fetched_at": cached.fetched_at or now_iso,
            },
            cached.chunks,
            True,
        )

    response.raise_for_status()
    pdf_bytes = response.content
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    etag = response.headers.get("etag", "")
    last_modified = response.headers.get("last-modified", "")

    if cached is not None and not force_rebuild and cached.sha256 == sha256:
        return (
            {
                "status": "indexed",
                "anssi_ref": cached.anssi_ref,
                "doc_version": cached.doc_version,
                "page_count": cached.page_count,
                "sha256": sha256,
                "etag": etag or cached.etag,
                "last_modified": last_modified or cached.last_modified,
                "byte_size": len(pdf_bytes),
                "extractor": cached.extractor,
                "fetched_at": now_iso,
            },
            cached.chunks,
            True,
        )

    extracted = extract_pdf_bytes(pdf_bytes)
    if not extracted.chunks or not any(chunk.content.strip() for chunk in extracted.chunks):
        raise EmptyExtractionError(
            f"PDF extraction yielded zero searchable chunks ({extracted.page_count} page(s))"
        )
    return (
        {
            "status": "indexed",
            "anssi_ref": extracted.anssi_ref,
            "doc_version": extracted.doc_version,
            "page_count": extracted.page_count,
            "sha256": sha256,
            "etag": etag,
            "last_modified": last_modified,
            "byte_size": len(pdf_bytes),
            "extractor": extracted.extractor,
            "fetched_at": now_iso,
        },
        extracted.chunks,
        False,
    )


def sync_index(
    output_dir: Path,
    *,
    api_url: str | None = None,
    previous_db: Path | None = None,
    force_rebuild: bool = False,
    client: httpx.Client | None = None,
    included_english_ids: list[str] | None = None,
    tracked_ids: list[str] | None = None,
    pdf_timeout: float = DEFAULT_PDF_TIMEOUT_SECONDS,
    max_failure_ratio: float = DEFAULT_MAX_FAILURE_RATIO,
) -> SyncResult:
    """Run the incremental ANSSI sync pipeline and write release-ready artifacts."""
    resolved_api_url = api_url or resolve_api_url()
    output_dir.mkdir(parents=True, exist_ok=True)
    built_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    owned_client: httpx.Client | None = None
    if client is None:
        owned_client = httpx.Client(
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
            timeout=pdf_timeout,
        )
        http_client = owned_client
    else:
        http_client = client

    try:
        with tempfile.TemporaryDirectory(prefix="anssi-sync-") as tmp_str:
            tmp_dir = Path(tmp_str)
            prev_sqlite = _decompress_previous_db(previous_db, tmp_dir) if previous_db else None
            cached_docs, previous_tracked = _load_previous_cache(prev_sqlite)

            guides = fetch_api_guides(
                resolved_api_url,
                client=http_client,
                included_english_ids=included_english_ids,
                tracked_ids=tracked_ids,
            )

            staging_db = tmp_dir / INDEX_SQLITE_FILENAME
            conn = init_database(staging_db)

            total_docs = 0
            pdf_docs = 0
            indexed_count = 0
            reused_count = 0
            skipped_non_pdf_count = 0
            failed_count = 0
            chunk_count = 0

            try:
                for guide in guides:
                    _insert_guide(conn, guide)
                    for doc in guide.documents:
                        total_docs += 1
                        doc_id = make_doc_id(guide.id, doc.url)
                        if not doc.is_pdf:
                            skipped_non_pdf_count += 1
                            _insert_document_and_chunks(
                                conn,
                                doc_id=doc_id,
                                guide_id=guide.id,
                                doc=doc,
                                status="skipped_non_pdf",
                            )
                            continue

                        pdf_docs += 1
                        try:
                            meta, chunks, was_reused = _process_pdf_document(
                                http_client,
                                doc,
                                cached_docs.get(doc.url),
                                force_rebuild=force_rebuild,
                                timeout=pdf_timeout,
                                now_iso=built_at,
                            )
                        except Exception as exc:
                            failed_count += 1
                            LOGGER.warning("Failed to process PDF %s: %s", doc.url, exc)
                            prev_tracked_sig = (
                                previous_tracked[guide.id].document_signatures.get(doc.url, {})
                                if guide.id in previous_tracked
                                else {}
                            )
                            prev_cached = cached_docs.get(doc.url)
                            _insert_document_and_chunks(
                                conn,
                                doc_id=doc_id,
                                guide_id=guide.id,
                                doc=doc,
                                status="failed",
                                anssi_ref=prev_tracked_sig.get(
                                    "anssi_ref", prev_cached.anssi_ref if prev_cached else ""
                                ),
                                doc_version=prev_tracked_sig.get(
                                    "doc_version", prev_cached.doc_version if prev_cached else ""
                                ),
                                sha256=prev_tracked_sig.get(
                                    "sha256", prev_cached.sha256 if prev_cached else ""
                                ),
                                error=f"{type(exc).__name__}: {exc}",
                                fetched_at=built_at,
                            )
                            continue

                        indexed_count += 1
                        if was_reused:
                            reused_count += 1
                        chunk_count += len(chunks)
                        _insert_document_and_chunks(
                            conn,
                            doc_id=doc_id,
                            guide_id=guide.id,
                            doc=doc,
                            status=meta["status"],
                            anssi_ref=meta["anssi_ref"],
                            doc_version=meta["doc_version"],
                            page_count=meta["page_count"],
                            sha256=meta["sha256"],
                            etag=meta["etag"],
                            last_modified=meta["last_modified"],
                            byte_size=meta["byte_size"],
                            extractor=meta["extractor"],
                            fetched_at=meta["fetched_at"],
                            chunks=chunks,
                        )

                if pdf_docs == 0 or indexed_count == 0:
                    raise SyncThresholdError(
                        f"Sync produced zero indexed PDFs ({indexed_count}/{pdf_docs}, "
                        f"{failed_count} failed); refusing to publish empty index"
                    )
                failure_ratio = failed_count / pdf_docs
                if failure_ratio > max_failure_ratio:
                    raise SyncThresholdError(
                        f"PDF failure threshold exceeded: {failed_count}/{pdf_docs} failed "
                        f"({failure_ratio:.1%} > {max_failure_ratio:.1%})"
                    )

                current_tracked = _snapshot_tracked_guides(conn)
                tracked_changes = tuple(diff_tracked_guides(previous_tracked, current_tracked))

                meta_entries = {
                    "schema_version": str(SCHEMA_VERSION),
                    "built_at": built_at,
                    "source_api_url": resolved_api_url,
                    "guide_count": str(len(guides)),
                    "document_count": str(total_docs),
                    "indexed_document_count": str(indexed_count),
                    "reused_document_count": str(reused_count),
                    "skipped_non_pdf_count": str(skipped_non_pdf_count),
                    "failed_document_count": str(failed_count),
                    "chunk_count": str(chunk_count),
                }
                conn.executemany(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
                    list(meta_entries.items()),
                )
                rebuild_and_optimize(conn)
            finally:
                conn.close()

            final_db = output_dir / INDEX_SQLITE_FILENAME
            shutil.copyfile(staging_db, final_db)

            final_gz = output_dir / INDEX_GZIP_FILENAME
            _compress_gzip_deterministic(final_db, final_gz)

            sqlite_sha256 = _sha256_file(final_db)
            gzip_sha256 = _sha256_file(final_gz)

            manifest = {
                "schema_version": SCHEMA_VERSION,
                "built_at": built_at,
                "source_api_url": resolved_api_url,
                "counts": {
                    "guides": len(guides),
                    "documents": total_docs,
                    "indexed_pdfs": indexed_count,
                    "reused_pdfs": reused_count,
                    "skipped_non_pdf": skipped_non_pdf_count,
                    "failed_pdfs": failed_count,
                    "chunks": chunk_count,
                },
                "artifacts": {
                    INDEX_GZIP_FILENAME: {
                        "sha256": gzip_sha256,
                        "bytes": final_gz.stat().st_size,
                    },
                    INDEX_SQLITE_FILENAME: {
                        "sha256": sqlite_sha256,
                        "bytes": final_db.stat().st_size,
                    },
                },
                "tracked_changes_count": len(tracked_changes),
            }
            manifest_path = output_dir / MANIFEST_FILENAME
            manifest_path.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            manifest_sha256 = _sha256_file(manifest_path)

            checksums_path = output_dir / CHECKSUMS_FILENAME
            checksums_path.write_text(
                f"{gzip_sha256}  {INDEX_GZIP_FILENAME}\n{manifest_sha256}  {MANIFEST_FILENAME}\n",
                encoding="utf-8",
            )

            release_notes_path = output_dir / RELEASE_NOTES_FILENAME
            release_notes_path.write_text(
                render_release_notes(manifest),
                encoding="utf-8",
            )

            fingerprint = tracked_changes_fingerprint(tracked_changes) if tracked_changes else ""
            tracked_changes_json_path = output_dir / TRACKED_CHANGES_JSON_FILENAME
            tracked_changes_json_path.write_text(
                json.dumps(
                    {
                        "built_at": built_at,
                        "count": len(tracked_changes),
                        "fingerprint": fingerprint,
                        "changes": [asdict(c) for c in tracked_changes],
                    },
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            tracked_changes_md_path = output_dir / TRACKED_CHANGES_MD_FILENAME
            if tracked_changes:
                tracked_changes_md_path.write_text(
                    render_tracked_changes_markdown(tracked_changes, built_at=built_at),
                    encoding="utf-8",
                )
            else:
                tracked_changes_md_path.write_text("", encoding="utf-8")

            return SyncResult(
                db_path=final_db,
                gzip_path=final_gz,
                manifest_path=manifest_path,
                checksums_path=checksums_path,
                release_notes_path=release_notes_path,
                tracked_changes_json_path=tracked_changes_json_path,
                tracked_changes_md_path=tracked_changes_md_path,
                guide_count=len(guides),
                document_count=total_docs,
                indexed_count=indexed_count,
                reused_count=reused_count,
                skipped_non_pdf_count=skipped_non_pdf_count,
                failed_count=failed_count,
                chunk_count=chunk_count,
                tracked_changes=tracked_changes,
            )
    finally:
        if owned_client is not None:
            owned_client.close()


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser for ``python -m anssi_guides.sync``."""
    parser = argparse.ArgumentParser(
        prog="python -m anssi_guides.sync",
        description="Build the incremental ANSSI guides SQLite FTS5 index.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("build/index"),
        help="Directory where index artifacts (sqlite, gz, manifest, SHA256SUMS) are written.",
    )
    parser.add_argument(
        "--previous-db",
        type=Path,
        default=None,
        help="Optional path to previous anssi-index.sqlite or anssi-index.sqlite.gz.",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help="Override the MesServicesCyber API URL (defaults to ANSSI_GUIDES_API_URL).",
    )
    parser.add_argument(
        "--force-rebuild",
        action="store_true",
        help="Re-download and re-extract every PDF even when cached hashes/ETags match.",
    )
    parser.add_argument(
        "--max-failure-ratio",
        type=float,
        default=DEFAULT_MAX_FAILURE_RATIO,
        help="Abort sync if the fraction of failed PDFs exceeds this threshold (default: 0.15).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for the incremental index sync pipeline."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    result = sync_index(
        output_dir=args.output_dir,
        api_url=args.api_url,
        previous_db=args.previous_db,
        force_rebuild=args.force_rebuild,
        max_failure_ratio=args.max_failure_ratio,
    )
    LOGGER.info(
        "Synced %d guides, %d docs (%d indexed, %d reused, %d non-PDF skipped, %d failed), "
        "%d chunks, %d tracked ★ changes",
        result.guide_count,
        result.document_count,
        result.indexed_count,
        result.reused_count,
        result.skipped_non_pdf_count,
        result.failed_count,
        result.chunk_count,
        len(result.tracked_changes),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
