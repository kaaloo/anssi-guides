#!/usr/bin/env python3
"""Stdlib-only query CLI and shared defaults for ANSSI guides.

This single module is the canonical source for repository defaults and the
runtime query CLI. It must remain 100% Python standard-library only so any AI
agent harness can execute it directly with ``python3`` without a virtualenv.
"""

from __future__ import annotations

import argparse
import contextlib
import gzip  # online-only
import hashlib
import html  # online-only
import io  # online-only
import json
import os
import re
import sqlite3
import sys
import tempfile
import unicodedata
import urllib.error  # online-only
import urllib.request  # online-only
from collections.abc import Sequence
from datetime import UTC, datetime
from html.parser import HTMLParser  # online-only
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse  # online-only

__version__ = "0.2.0"  # x-release-please-version

# Single centralized default for the GitHub repository hosting the rolling index release.
DEFAULT_INDEX_REPO = "kaaloo/anssi-guides"
DEFAULT_RELEASE_TAG = "index-latest"
DEFAULT_API_URL = "https://messervices.cyber.gouv.fr/api/guides"
GUIDE_WEB_BASE_URL = "https://messervices.cyber.gouv.fr/guides"

ENV_INDEX_REPO = "ANSSI_GUIDES_INDEX_REPO"
ENV_RELEASE_TAG = "ANSSI_GUIDES_RELEASE_TAG"
ENV_API_URL = "ANSSI_GUIDES_API_URL"
ENV_CACHE_DIR = "ANSSI_GUIDES_CACHE_DIR"
ENV_DB_PATH = "ANSSI_GUIDES_DB_PATH"

INDEX_SQLITE_FILENAME = "anssi-index.sqlite"
INDEX_GZIP_FILENAME = "anssi-index.sqlite.gz"
INDEX_JSON_FILENAME = "anssi-index.json"
MANIFEST_FILENAME = "manifest.json"
CHECKSUMS_FILENAME = "SHA256SUMS"

OFFLINE_BUNDLE = False

DEFAULT_CACHE_TTL_HOURS = 168  # 7 days (matches weekly index sync)
DEFAULT_HTTP_TIMEOUT_SECONDS = 30.0
MAX_DECOMPRESSED_DB_BYTES = 512 * 1024 * 1024
USER_AGENT = f"anssi-guides-cli/{__version__} (+https://github.com/kaaloo/anssi-guides)"

NEED_LABELS: dict[str, str] = {
    "ETRE_SENSIBILISE": "Être sensibilisé",
    "REAGIR": "Réagir",
    "SECURISER": "Sécuriser",
    "SE_FORMER": "Se former",
}
NEED_REVERSE_MAP: dict[str, str] = {label.lower(): code for code, label in NEED_LABELS.items()} | {
    code.lower(): code for code in NEED_LABELS
}

_WHITESPACE_RE = re.compile(r"[ \t\f\v]+")
_NEWLINES_RE = re.compile(r"\n{3,}")
_FTS_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)

_INDEX_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS guides (
    id TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    description TEXT NOT NULL,
    description_html TEXT NOT NULL,
    langue TEXT NOT NULL,
    date_mise_a_jour TEXT NOT NULL,
    thematique TEXT NOT NULL,
    collections_json TEXT NOT NULL,
    besoins_json TEXT NOT NULL,
    is_tracked INTEGER NOT NULL DEFAULT 0,
    url TEXT NOT NULL,
    lien_court TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    guide_id TEXT NOT NULL REFERENCES guides(id) ON DELETE CASCADE,
    libelle TEXT NOT NULL,
    url TEXT NOT NULL,
    filename TEXT NOT NULL,
    extension TEXT NOT NULL,
    status TEXT NOT NULL,
    anssi_ref TEXT NOT NULL DEFAULT '',
    doc_version TEXT NOT NULL DEFAULT '',
    page_count INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT '',
    etag TEXT NOT NULL DEFAULT '',
    last_modified TEXT NOT NULL DEFAULT '',
    byte_size INTEGER NOT NULL DEFAULT 0,
    extractor TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    guide_id TEXT NOT NULL REFERENCES guides(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    section_heading TEXT NOT NULL DEFAULT '',
    rec_id TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_guides_date ON guides(date_mise_a_jour DESC, nom ASC);
CREATE INDEX IF NOT EXISTS idx_guides_tracked ON guides(is_tracked);
CREATE INDEX IF NOT EXISTS idx_documents_guide_id ON documents(guide_id);
CREATE INDEX IF NOT EXISTS idx_documents_url ON documents(url);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id, chunk_index);
CREATE INDEX IF NOT EXISTS idx_chunks_guide_id ON chunks(guide_id);
CREATE INDEX IF NOT EXISTS idx_chunks_rec_id ON chunks(rec_id);

CREATE VIRTUAL TABLE IF NOT EXISTS guides_fts USING fts5(
    id UNINDEXED,
    nom,
    description,
    thematique,
    collections_json,
    besoins_json,
    content='guides',
    content_rowid='rowid',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    guide_id UNINDEXED,
    section_heading,
    rec_id,
    content,
    content='chunks',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);
"""


class CliError(RuntimeError):
    """User-facing CLI error printed cleanly to stderr without a traceback."""


def resolve_index_repo() -> str:
    """Return the configured GitHub repository slug hosting the index release."""
    value = os.environ.get(ENV_INDEX_REPO, "").strip()
    return value or DEFAULT_INDEX_REPO


def resolve_release_tag() -> str:
    """Return the configured GitHub release tag hosting the rolling index."""
    value = os.environ.get(ENV_RELEASE_TAG, "").strip()
    return value or DEFAULT_RELEASE_TAG


def resolve_api_url() -> str:
    """Return the canonical MesServicesCyber guides API URL."""
    value = os.environ.get(ENV_API_URL, "").strip()
    return value or DEFAULT_API_URL


def resolve_cache_dir() -> Path:
    """Return the cache directory for downloaded index artifacts."""
    explicit = os.environ.get(ENV_CACHE_DIR, "").strip()
    if explicit:
        return Path(explicit).expanduser()
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "anssi-guides"
    return Path.home() / ".cache" / "anssi-guides"


def _locate_data_file(filename: str) -> Path | None:
    """Locate bundled canonical guide ID JSON lists in script or wheel mode."""
    here = Path(__file__).resolve().parent
    for candidate in (here / filename, here / "data" / filename):
        if candidate.is_file():
            return candidate
    return None


def _load_canonical_id_set(filename: str) -> set[str]:
    path = _locate_data_file(filename)
    if path is None:
        return set()
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {str(item) for item in raw} if isinstance(raw, list) else set()


def _locate_bundled_json_index() -> Path | None:
    """Locate a bundled offline JSON index next to the script or in data/."""
    return _locate_data_file(INDEX_JSON_FILENAME)


def _parse_sha256sums(raw_text: str) -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(None, 1)
        if len(parts) == 2:
            digest, filename = parts[0].lower(), parts[1].lstrip("*").strip()
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                sums[filename] = digest
    return sums


def _parse_iso_utc(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def _is_cache_stale(manifest_path: Path, ttl_hours: int = DEFAULT_CACHE_TTL_HOURS) -> bool:
    if not manifest_path.is_file():
        return True
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return True
    built_at = _parse_iso_utc(str(manifest.get("built_at", "")))
    if built_at is None:
        return True
    age_seconds = (datetime.now(UTC) - built_at).total_seconds()
    return age_seconds > ttl_hours * 3600


def _sqlite_ro_uri(db_path: Path) -> str:
    """Return a percent-escaped read-only SQLite file URI safe for # and ? in paths."""
    return f"{db_path.resolve().as_uri()}?mode=ro"


def _verify_sqlite_file(db_path: Path) -> dict[str, str]:
    """Verify SQLite readability and return meta table entries."""
    conn = sqlite3.connect(_sqlite_ro_uri(db_path), uri=True)
    try:
        rows = conn.execute("SELECT key, value FROM meta").fetchall()
        meta = {str(k): str(v) for k, v in rows}
        if "schema_version" not in meta:
            raise CliError("Downloaded SQLite index is missing meta.schema_version")
        return meta
    except sqlite3.DatabaseError as exc:
        raise CliError(f"Invalid SQLite index database: {exc}") from exc
    finally:
        conn.close()


def _load_bundled_json_bundle(json_path: Path) -> tuple[dict[str, Any], str]:
    """Read bundled anssi-index.json plus any referenced shard files and compute combined hash."""
    raw_bytes = json_path.read_bytes()
    payload = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(payload, dict):
        raise CliError(f"Invalid bundled JSON index format in {json_path}")

    hasher = hashlib.sha256()
    hasher.update(raw_bytes)
    merged_rows: list[Any] = list(payload.get("chunk_rows") or [])

    for shard_name in payload.get("shards") or []:
        shard_str = str(shard_name)
        if not shard_str or "/" in shard_str or "\\" in shard_str or shard_str in (".", ".."):
            raise CliError(f"Invalid shard filename in {json_path}: {shard_str!r}")
        shard_path = json_path.parent / shard_str
        if not shard_path.is_file():
            raise CliError(f"Missing bundled index shard: {shard_path}")
        shard_bytes = shard_path.read_bytes()
        hasher.update(shard_bytes)
        shard_data = json.loads(shard_bytes.decode("utf-8"))
        if not isinstance(shard_data, list):
            raise CliError(f"Invalid shard structure in {shard_path}")
        merged_rows.extend(shard_data)

    if merged_rows:
        payload["chunk_rows"] = merged_rows
    return payload, hasher.hexdigest()


def _populate_sqlite_from_json(
    conn: sqlite3.Connection,
    payload: dict[str, Any],
    json_sha256: str,
) -> None:
    """Populate a SQLite FTS5 index database from an exported anssi-index.json payload."""
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = MEMORY;")
    conn.execute("PRAGMA synchronous = OFF;")
    conn.executescript(_INDEX_SCHEMA_SQL)
    meta = {str(k): str(v) for k, v in (payload.get("meta") or {}).items()}
    meta["bundled_json_sha256"] = json_sha256
    conn.executemany(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        list(meta.items()),
    )
    guides = payload.get("guides") or []
    if guides:
        guide_rows = [
            {
                "id": g["id"],
                "nom": g["nom"],
                "description": g.get("description", ""),
                "description_html": g.get("description_html", ""),
                "langue": g["langue"],
                "date_mise_a_jour": g["date_mise_a_jour"],
                "thematique": g.get("thematique", ""),
                "collections_json": g.get("collections_json", "[]"),
                "besoins_json": g.get("besoins_json", "[]"),
                "is_tracked": int(g.get("is_tracked", 0)),
                "url": g["url"],
                "lien_court": g.get("lien_court", ""),
            }
            for g in guides
        ]
        conn.executemany(
            "INSERT INTO guides (id, nom, description, description_html, langue, "
            "date_mise_a_jour, thematique, collections_json, besoins_json, is_tracked, "
            "url, lien_court) VALUES (:id, :nom, :description, :description_html, "
            ":langue, :date_mise_a_jour, :thematique, :collections_json, :besoins_json, "
            ":is_tracked, :url, :lien_court)",
            guide_rows,
        )
    documents = payload.get("documents") or []
    if documents:
        doc_rows = [
            {
                "doc_id": d["doc_id"],
                "guide_id": d["guide_id"],
                "libelle": d["libelle"],
                "url": d["url"],
                "filename": d["filename"],
                "extension": d["extension"],
                "status": d["status"],
                "anssi_ref": d.get("anssi_ref", ""),
                "doc_version": d.get("doc_version", ""),
                "page_count": int(d.get("page_count", 0)),
                "sha256": d.get("sha256", ""),
                "etag": d.get("etag", ""),
                "last_modified": d.get("last_modified", ""),
                "byte_size": int(d.get("byte_size", 0)),
                "extractor": d.get("extractor", ""),
                "error": d.get("error", ""),
                "fetched_at": d.get("fetched_at", ""),
            }
            for d in documents
        ]
        conn.executemany(
            "INSERT INTO documents (doc_id, guide_id, libelle, url, filename, extension, "
            "status, anssi_ref, doc_version, page_count, sha256, etag, last_modified, "
            "byte_size, extractor, error, fetched_at) VALUES (:doc_id, :guide_id, :libelle, "
            ":url, :filename, :extension, :status, :anssi_ref, :doc_version, :page_count, "
            ":sha256, :etag, :last_modified, :byte_size, :extractor, :error, :fetched_at)",
            doc_rows,
        )
    chunks = payload.get("chunks") or []
    if chunks:
        conn.executemany(
            "INSERT INTO chunks (id, doc_id, guide_id, chunk_index, page_start, page_end, "
            "section_heading, rec_id, content) VALUES (:id, :doc_id, :guide_id, "
            ":chunk_index, :page_start, :page_end, :section_heading, :rec_id, :content)",
            chunks,
        )
    chunk_rows = payload.get("chunk_rows") or []
    if chunk_rows:
        expanded_rows = []
        for row in chunk_rows:
            doc = documents[int(row[0])]
            expanded_rows.append(
                (
                    doc["doc_id"],
                    doc["guide_id"],
                    int(row[1]),
                    int(row[2]),
                    int(row[3]),
                    str(row[4]),
                    str(row[5]),
                    str(row[6]),
                )
            )
        conn.executemany(
            "INSERT INTO chunks (doc_id, guide_id, chunk_index, page_start, page_end, "
            "section_heading, rec_id, content) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            expanded_rows,
        )
    conn.execute("INSERT INTO guides_fts(guides_fts) VALUES('rebuild');")
    conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild');")
    conn.commit()


def _ensure_bundled_sqlite_db(json_path: Path, *, cache_dir: Path | None) -> Path | None:
    """Build or reuse a local SQLite FTS5 cache from a bundled anssi-index.json."""
    payload, json_sha256 = _load_bundled_json_bundle(json_path)
    try:
        target_dir = cache_dir if cache_dir is not None else Path(tempfile.gettempdir())
        cached_db = target_dir / f"anssi-guides-{json_sha256[:12]}.sqlite"
        if cached_db.is_file():
            try:
                if _verify_sqlite_file(cached_db).get("bundled_json_sha256") == json_sha256:
                    return cached_db
            except CliError:
                pass
        target_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".anssi-bundled-", suffix=".sqlite", dir=target_dir)
        os.close(fd)
    except OSError:
        return None

    tmp_db = Path(tmp_name)
    try:
        conn = sqlite3.connect(str(tmp_db))
        try:
            _populate_sqlite_from_json(conn, payload, json_sha256)
        finally:
            conn.close()
        _verify_sqlite_file(tmp_db)
        tmp_db.replace(cached_db)
        return cached_db
    except (OSError, sqlite3.OperationalError):
        with contextlib.suppress(OSError):
            tmp_db.unlink(missing_ok=True)
        return None
    except Exception:
        with contextlib.suppress(OSError):
            tmp_db.unlink(missing_ok=True)
        raise


def _open_bundled_memory_db(json_path: Path) -> sqlite3.Connection:
    """Build an in-memory SQLite FTS5 connection from bundled anssi-index.json."""
    payload, json_sha256 = _load_bundled_json_bundle(json_path)
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    _populate_sqlite_from_json(conn, payload, json_sha256)
    return conn


def _resolve_index_db(
    *,
    explicit_db: Path | None,
    cache_dir: Path | None,
    offline: bool,
) -> Path | None:
    """Resolve an existing, freshly cached, or bundled JSON SQLite index path."""
    if explicit_db is not None:
        if not explicit_db.is_file():
            raise CliError(f"SQLite index not found at {explicit_db}")
        return explicit_db

    env_db = os.environ.get(ENV_DB_PATH, "").strip()
    if env_db:
        path = Path(env_db).expanduser()
        if not path.is_file():
            raise CliError(f"{ENV_DB_PATH} points to missing file: {path}")
        return path

    if not OFFLINE_BUNDLE:
        target_dir = cache_dir or resolve_cache_dir()
        db_path = target_dir / INDEX_SQLITE_FILENAME
        manifest_path = target_dir / MANIFEST_FILENAME

        if offline:
            if db_path.is_file():
                return db_path
        else:
            if not db_path.is_file() or _is_cache_stale(manifest_path):
                try:
                    refresh_index(cache_dir=target_dir)
                except CliError as exc:
                    if db_path.is_file():
                        print(
                            f"Warning: index refresh failed ({exc}); using cached index",
                            file=sys.stderr,
                        )
                        return db_path
                    # Fall through to bundled JSON index if available
            if db_path.is_file():
                return db_path

    bundled_json = _locate_bundled_json_index()
    if bundled_json is not None:
        return _ensure_bundled_sqlite_db(bundled_json, cache_dir=cache_dir)

    return None


def build_fts_query(raw_query: str) -> str:
    """Convert arbitrary user text into a safe SQLite FTS5 MATCH expression."""
    tokens = _FTS_TOKEN_RE.findall(unicodedata.normalize("NFC", raw_query))
    if not tokens:
        raise CliError("Search query must contain at least one alphanumeric token.")
    return " ".join(f'"{tok}"' for tok in tokens)


def _normalize_need_filter(need: str | None) -> str | None:
    if not need:
        return None
    key = need.strip().lower()
    return NEED_REVERSE_MAP.get(key, need.strip().upper())


def _fold_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _open_readonly_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(_sqlite_ro_uri(db_path), uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_json_list(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _matches_guide_filters(
    *,
    collections: list[str],
    besoins: list[str],
    thematique: str,
    is_tracked: bool,
    collection_filter: str | None,
    need_filter: str | None,
    theme_filter: str | None,
    tracked_only: bool,
    exclude_tracked: bool,
) -> bool:
    if tracked_only and not is_tracked:
        return False
    if exclude_tracked and is_tracked:
        return False
    if collection_filter:
        needle = _fold_accents(collection_filter)
        if not any(needle in _fold_accents(item) for item in collections):
            return False
    if need_filter:
        norm_need = _normalize_need_filter(need_filter)
        if norm_need and norm_need not in besoins:
            return False
    return not (theme_filter and _fold_accents(theme_filter) not in _fold_accents(thematique))


# --- BEGIN ONLINE-ONLY ---
_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class _HtmlTextExtractor(HTMLParser):
    """Minimal stdlib HTML-to-plain-text converter preserving paragraph breaks."""

    _BLOCK_TAGS = frozenset({"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "tr"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "li":
            self._parts.append("\n- ")
        elif tag in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        lines = [_WHITESPACE_RE.sub(" ", line).strip() for line in raw.splitlines()]
        return _NEWLINES_RE.sub("\n\n", "\n".join(lines)).strip()


def _html_to_text(value: str) -> str:
    if not value:
        return ""
    parser = _HtmlTextExtractor()
    parser.feed(value)
    parser.close()
    return parser.get_text()


def _clean_inline(value: str) -> str:
    return _WHITESPACE_RE.sub(
        " ", html.unescape(value).replace("\r", " ").replace("\n", " ")
    ).strip()


def _validate_https_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise CliError(f"Refusing non-HTTPS URL: {url!r}")
    return url


def _http_get_bytes(url: str, *, timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS) -> bytes:
    """Download bytes over HTTPS using stdlib urllib."""
    safe_url = _validate_https_url(url)
    req = urllib.request.Request(safe_url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            final_url = resp.geturl()
            _validate_https_url(final_url)
            return bytes(resp.read())
    except urllib.error.HTTPError as exc:
        raise CliError(f"HTTP {exc.code} fetching {safe_url}") from exc
    except urllib.error.URLError as exc:
        raise CliError(f"Network error fetching {safe_url}: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise CliError(f"Network read error fetching {safe_url}: {exc}") from exc


def _release_asset_url(asset_name: str, *, repo: str | None = None, tag: str | None = None) -> str:
    slug = (repo or resolve_index_repo()).strip()
    if not _REPO_SLUG_RE.match(slug):
        raise CliError(f"Invalid GitHub repository slug: {slug!r}")
    rel_tag = (tag or resolve_release_tag()).strip()
    if not rel_tag or "/" in rel_tag or ".." in rel_tag:
        raise CliError(f"Invalid GitHub release tag: {rel_tag!r}")
    return f"https://github.com/{slug}/releases/download/{rel_tag}/{asset_name}"


def refresh_index(
    *,
    cache_dir: Path | None = None,
    repo: str | None = None,
    tag: str | None = None,
    force: bool = False,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Download, SHA-256 verify, decompress, and atomically cache the rolling index."""
    target_dir = cache_dir or resolve_cache_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    db_path = target_dir / INDEX_SQLITE_FILENAME
    manifest_path = target_dir / MANIFEST_FILENAME

    checksums_bytes = _http_get_bytes(
        _release_asset_url(CHECKSUMS_FILENAME, repo=repo, tag=tag),
        timeout=timeout,
    )
    checksums = _parse_sha256sums(checksums_bytes.decode("utf-8"))
    expected_gz_sha = checksums.get(INDEX_GZIP_FILENAME)
    expected_manifest_sha = checksums.get(MANIFEST_FILENAME)
    if not expected_gz_sha:
        raise CliError(f"{CHECKSUMS_FILENAME} is missing an entry for {INDEX_GZIP_FILENAME}")

    manifest_bytes = _http_get_bytes(
        _release_asset_url(MANIFEST_FILENAME, repo=repo, tag=tag),
        timeout=timeout,
    )
    actual_manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    if expected_manifest_sha and actual_manifest_sha != expected_manifest_sha:
        raise CliError(
            f"SHA-256 mismatch for {MANIFEST_FILENAME}: "
            f"expected {expected_manifest_sha}, got {actual_manifest_sha}"
        )
    remote_manifest = json.loads(manifest_bytes.decode("utf-8"))

    # Skip downloading the full .sqlite.gz when local cache already matches remote digest.
    if not force and db_path.is_file() and manifest_path.is_file():
        try:
            local_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            local_gz_sha = (
                local_manifest.get("artifacts", {}).get(INDEX_GZIP_FILENAME, {}).get("sha256", "")
            )
            if local_gz_sha == expected_gz_sha:
                return {
                    "status": "up_to_date",
                    "db_path": str(db_path),
                    "manifest": local_manifest,
                }
        except (OSError, json.JSONDecodeError):
            pass

    gz_bytes = _http_get_bytes(
        _release_asset_url(INDEX_GZIP_FILENAME, repo=repo, tag=tag),
        timeout=timeout,
    )
    actual_gz_sha = hashlib.sha256(gz_bytes).hexdigest()
    if actual_gz_sha != expected_gz_sha:
        raise CliError(
            f"SHA-256 mismatch for {INDEX_GZIP_FILENAME}: "
            f"expected {expected_gz_sha}, got {actual_gz_sha}"
        )

    expected_sqlite_sha = (
        remote_manifest.get("artifacts", {}).get(INDEX_SQLITE_FILENAME, {}).get("sha256", "")
    )

    fd, tmp_name = tempfile.mkstemp(prefix=".anssi-index-", suffix=".sqlite", dir=target_dir)
    os.close(fd)
    tmp_db = Path(tmp_name)
    try:
        written = 0
        sqlite_hasher = hashlib.sha256()
        with (
            gzip.GzipFile(fileobj=io.BytesIO(gz_bytes), mode="rb") as gz_in,
            tmp_db.open("wb") as fout,
        ):
            while chunk := gz_in.read(65536):
                written += len(chunk)
                if written > MAX_DECOMPRESSED_DB_BYTES:
                    raise CliError(
                        f"Decompressed SQLite index exceeds {MAX_DECOMPRESSED_DB_BYTES} bytes"
                    )
                sqlite_hasher.update(chunk)
                fout.write(chunk)

        if expected_sqlite_sha and sqlite_hasher.hexdigest() != expected_sqlite_sha:
            raise CliError(
                f"SHA-256 mismatch for decompressed {INDEX_SQLITE_FILENAME}: "
                f"expected {expected_sqlite_sha}, got {sqlite_hasher.hexdigest()}"
            )

        _verify_sqlite_file(tmp_db)
        tmp_db.replace(db_path)
    except Exception:
        tmp_db.unlink(missing_ok=True)
        raise

    m_fd, m_tmp_name = tempfile.mkstemp(prefix=".manifest-", suffix=".json", dir=target_dir)
    os.close(m_fd)
    tmp_manifest = Path(m_tmp_name)
    try:
        tmp_manifest.write_bytes(manifest_bytes)
        tmp_manifest.replace(manifest_path)
    except Exception:
        tmp_manifest.unlink(missing_ok=True)
        raise

    return {
        "status": "updated",
        "db_path": str(db_path),
        "manifest": remote_manifest,
    }


def _fetch_live_guides(api_url: str | None = None) -> list[dict[str, Any]]:
    """Fetch and filter guides directly from the live MesServicesCyber API."""
    url = api_url or resolve_api_url()
    raw_bytes = _http_get_bytes(url)
    payload = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(payload, list):
        raise CliError("Unexpected non-list response from MesServicesCyber API")

    english_allow = _load_canonical_id_set("included-english-guide-ids.json")
    tracked_set = _load_canonical_id_set("tracked-guide-ids.json")

    guides: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        gid = str(item.get("id", "")).strip()
        langue = str(item.get("langue", "")).strip()
        if not gid or (langue != "FR" and gid not in english_allow):
            continue
        docs: list[dict[str, Any]] = []
        for raw_doc in item.get("documents") or []:
            if not isinstance(raw_doc, dict) or not raw_doc.get("url"):
                continue
            doc_url = str(raw_doc["url"]).strip()
            path = Path(unquote(urlparse(doc_url).path))
            ext = path.suffix.lower()
            docs.append(
                {
                    "doc_id": "",
                    "libelle": _clean_inline(str(raw_doc.get("libelle") or path.name)),
                    "url": doc_url,
                    "filename": path.name or "document",
                    "extension": ext,
                    "status": "live_pdf" if ext == ".pdf" else "skipped_non_pdf",
                    "anssi_ref": "",
                    "doc_version": "",
                    "page_count": 0,
                }
            )
        guides.append(
            {
                "id": gid,
                "nom": _clean_inline(str(item.get("nom", ""))),
                "description": _html_to_text(str(item.get("description", ""))),
                "langue": langue,
                "date_mise_a_jour": str(item.get("dateMiseAJour", "")),
                "thematique": _clean_inline(str(item.get("thematique") or "")),
                "collections": [
                    _clean_inline(str(c)) for c in (item.get("collections") or []) if str(c).strip()
                ],
                "besoins": [str(b).strip() for b in (item.get("besoins") or []) if str(b).strip()],
                "is_tracked": gid in tracked_set,
                "url": f"{GUIDE_WEB_BASE_URL}/{gid}",
                "lien_court": str(item.get("lienCourt") or "").strip(),
                "documents": docs,
            }
        )
    guides.sort(key=lambda g: (g["date_mise_a_jour"], g["nom"]), reverse=True)
    return guides


def _query_search_live(
    *,
    query: str,
    guide_id: str | None,
    collection: str | None,
    need: str | None,
    theme: str | None,
    tracked_only: bool,
    exclude_tracked: bool,
    limit: int,
) -> dict[str, Any]:
    tokens = _FTS_TOKEN_RE.findall(_fold_accents(query))
    if not tokens:
        raise CliError("Search query must contain at least one alphanumeric token.")
    guides = _fetch_live_guides()
    matches: list[dict[str, Any]] = []
    for guide in guides:
        if guide_id and guide["id"] != guide_id:
            continue
        if not _matches_guide_filters(
            collections=guide["collections"],
            besoins=guide["besoins"],
            thematique=guide["thematique"],
            is_tracked=guide["is_tracked"],
            collection_filter=collection,
            need_filter=need,
            theme_filter=theme,
            tracked_only=tracked_only,
            exclude_tracked=exclude_tracked,
        ):
            continue
        haystack = _fold_accents(
            " ".join(
                [
                    guide["id"],
                    guide["nom"],
                    guide["description"],
                    guide["thematique"],
                    *guide["collections"],
                    *guide["besoins"],
                ]
            )
        )
        if all(tok in haystack for tok in tokens):
            matches.append(
                {
                    "id": guide["id"],
                    "nom": guide["nom"],
                    "langue": guide["langue"],
                    "date_mise_a_jour": guide["date_mise_a_jour"][:10],
                    "thematique": guide["thematique"],
                    "collections": guide["collections"],
                    "besoins": guide["besoins"],
                    "is_tracked": guide["is_tracked"],
                    "url": guide["url"],
                }
            )
            if len(matches) >= limit:
                break
    return {
        "source": "live_api",
        "built_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "query": query,
        "guides": matches,
        "passages": [],
    }


def _cmd_refresh(args: argparse.Namespace) -> int:
    info = refresh_index(
        cache_dir=args.cache_dir,
        repo=args.repo,
        tag=args.tag,
        force=args.force,
    )
    if args.json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0
    manifest = info["manifest"]
    counts = manifest.get("counts", {})
    print(
        f"Index {info['status']}: {info['db_path']} "
        f"(built_at={manifest.get('built_at', 'unknown')}, "
        f"guides={counts.get('guides', '?')}, chunks={counts.get('chunks', '?')})"
    )
    return 0


# --- END ONLINE-ONLY ---


def _query_search_index(
    db_path: Path | sqlite3.Connection,
    *,
    query: str,
    guide_id: str | None,
    rec_id: str | None,
    collection: str | None,
    need: str | None,
    theme: str | None,
    tracked_only: bool,
    exclude_tracked: bool,
    limit: int,
) -> dict[str, Any]:
    fts_expr = build_fts_query(query)
    norm_rec = re.sub(r"\s+", "", rec_id).upper() if rec_id else None

    own_conn = not isinstance(db_path, sqlite3.Connection)
    conn = _open_readonly_db(db_path) if isinstance(db_path, Path) else db_path
    try:
        meta = {str(k): str(v) for k, v in conn.execute("SELECT key, value FROM meta").fetchall()}

        # 1. Passage-level FTS5 search over PDF chunks
        chunk_sql = """
            SELECT
                c.guide_id,
                c.doc_id,
                c.chunk_index,
                c.page_start,
                c.page_end,
                c.section_heading,
                c.rec_id,
                snippet(chunks_fts, 3, '[', ']', '...', 28) AS snippet,
                bm25(chunks_fts, 0.0, 4.0, 8.0, 1.0) AS score,
                g.nom,
                g.date_mise_a_jour,
                g.thematique,
                g.collections_json,
                g.besoins_json,
                g.is_tracked,
                g.url AS guide_url,
                d.libelle AS doc_libelle,
                d.url AS doc_url,
                d.anssi_ref,
                d.doc_version
            FROM chunks_fts
            JOIN chunks c ON c.id = chunks_fts.rowid
            JOIN guides g ON g.id = c.guide_id
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE chunks_fts MATCH ?
        """
        params: list[Any] = [fts_expr]
        if guide_id:
            chunk_sql += " AND c.guide_id = ?"
            params.append(guide_id)
        if norm_rec:
            chunk_sql += " AND UPPER(c.rec_id) = ?"
            params.append(norm_rec)
        if tracked_only:
            chunk_sql += " AND g.is_tracked = 1"
        if exclude_tracked:
            chunk_sql += " AND g.is_tracked = 0"
        chunk_sql += " ORDER BY score"

        passages: list[dict[str, Any]] = []
        cursor = conn.execute(chunk_sql, params)
        try:
            for row in cursor:
                cols = _parse_json_list(str(row["collections_json"]))
                besoins = _parse_json_list(str(row["besoins_json"]))
                tracked = bool(row["is_tracked"])
                if not _matches_guide_filters(
                    collections=cols,
                    besoins=besoins,
                    thematique=str(row["thematique"]),
                    is_tracked=tracked,
                    collection_filter=collection,
                    need_filter=need,
                    theme_filter=theme,
                    tracked_only=tracked_only,
                    exclude_tracked=exclude_tracked,
                ):
                    continue
                passages.append(
                    {
                        "guide_id": str(row["guide_id"]),
                        "nom": str(row["nom"]),
                        "is_tracked": tracked,
                        "date_mise_a_jour": str(row["date_mise_a_jour"])[:10],
                        "guide_url": str(row["guide_url"]),
                        "doc_id": str(row["doc_id"]),
                        "doc_libelle": str(row["doc_libelle"]),
                        "doc_url": str(row["doc_url"]),
                        "anssi_ref": str(row["anssi_ref"]),
                        "doc_version": str(row["doc_version"]),
                        "page_start": int(row["page_start"]),
                        "page_end": int(row["page_end"]),
                        "section_heading": str(row["section_heading"]),
                        "rec_id": str(row["rec_id"]),
                        "snippet": str(row["snippet"]),
                        "score": float(row["score"]),
                    }
                )
                if len(passages) >= limit:
                    break
        finally:
            cursor.close()

        # 2. Guide-level metadata FTS5 matches (skip if --rec filter is set)
        guide_matches: list[dict[str, Any]] = []
        if not norm_rec:
            guide_sql = """
                SELECT
                    g.id,
                    g.nom,
                    g.langue,
                    g.date_mise_a_jour,
                    g.thematique,
                    g.collections_json,
                    g.besoins_json,
                    g.is_tracked,
                    g.url,
                    bm25(guides_fts, 0.0, 5.0, 1.5, 3.0, 2.0, 1.0) AS score
                FROM guides_fts
                JOIN guides g ON g.rowid = guides_fts.rowid
                WHERE guides_fts MATCH ?
            """
            g_params: list[Any] = [fts_expr]
            if guide_id:
                guide_sql += " AND g.id = ?"
                g_params.append(guide_id)
            if tracked_only:
                guide_sql += " AND g.is_tracked = 1"
            if exclude_tracked:
                guide_sql += " AND g.is_tracked = 0"
            guide_sql += " ORDER BY score"

            g_cursor = conn.execute(guide_sql, g_params)
            try:
                for row in g_cursor:
                    cols = _parse_json_list(str(row["collections_json"]))
                    besoins = _parse_json_list(str(row["besoins_json"]))
                    tracked = bool(row["is_tracked"])
                    if not _matches_guide_filters(
                        collections=cols,
                        besoins=besoins,
                        thematique=str(row["thematique"]),
                        is_tracked=tracked,
                        collection_filter=collection,
                        need_filter=need,
                        theme_filter=theme,
                        tracked_only=tracked_only,
                        exclude_tracked=exclude_tracked,
                    ):
                        continue
                    guide_matches.append(
                        {
                            "id": str(row["id"]),
                            "nom": str(row["nom"]),
                            "langue": str(row["langue"]),
                            "date_mise_a_jour": str(row["date_mise_a_jour"])[:10],
                            "thematique": str(row["thematique"]),
                            "collections": cols,
                            "besoins": besoins,
                            "is_tracked": tracked,
                            "url": str(row["url"]),
                            "score": float(row["score"]),
                        }
                    )
                    if len(guide_matches) >= limit:
                        break
            finally:
                g_cursor.close()

        return {
            "source": "sqlite_fts5",
            "built_at": meta.get("built_at", ""),
            "query": query,
            "guides": guide_matches,
            "passages": passages,
        }
    finally:
        if own_conn:
            conn.close()


def _cmd_search(args: argparse.Namespace) -> int:
    if args.live and args.offline:
        raise CliError("Cannot combine --live and --offline.")
    if args.limit <= 0:
        raise CliError("--limit must be >= 1")
    query = " ".join(args.query).strip()
    if not query:
        raise CliError("Please provide a search query.")

    if args.live:
        if OFFLINE_BUNDLE:
            raise CliError(
                f"Offline skill bundle: --live is disabled (using bundled {INDEX_JSON_FILENAME})."
            )
        if args.rec:
            raise CliError(
                "Cannot use --rec with --live (recommendation search requires the SQLite index)."
            )
        result = _query_search_live(
            query=query,
            guide_id=args.guide,
            collection=args.collection,
            need=args.need,
            theme=args.theme,
            tracked_only=args.tracked_only,
            exclude_tracked=args.exclude_tracked,
            limit=args.limit,
        )
    else:
        db_path = _resolve_index_db(
            explicit_db=args.db,
            cache_dir=args.cache_dir,
            offline=args.offline,
        )
        if db_path is not None:
            result = _query_search_index(
                db_path,
                query=query,
                guide_id=args.guide,
                rec_id=args.rec,
                collection=args.collection,
                need=args.need,
                theme=args.theme,
                tracked_only=args.tracked_only,
                exclude_tracked=args.exclude_tracked,
                limit=args.limit,
            )
        elif (bundled_json := _locate_bundled_json_index()) is not None:
            mem_conn = _open_bundled_memory_db(bundled_json)
            try:
                result = _query_search_index(
                    mem_conn,
                    query=query,
                    guide_id=args.guide,
                    rec_id=args.rec,
                    collection=args.collection,
                    need=args.need,
                    theme=args.theme,
                    tracked_only=args.tracked_only,
                    exclude_tracked=args.exclude_tracked,
                    limit=args.limit,
                )
            finally:
                mem_conn.close()
        elif not args.offline and not OFFLINE_BUNDLE:
            if args.rec:
                raise CliError(
                    "SQLite index is unavailable and --rec cannot be evaluated via live API "
                    "fallback. Run `anssi-guides refresh` or pass `--db <path>`."
                )
            print(
                "Note: index release unavailable; falling back to live MesServicesCyber API "
                "(metadata only).",
                file=sys.stderr,
            )
            result = _query_search_live(
                query=query,
                guide_id=args.guide,
                collection=args.collection,
                need=args.need,
                theme=args.theme,
                tracked_only=args.tracked_only,
                exclude_tracked=args.exclude_tracked,
                limit=args.limit,
            )
        else:
            raise CliError("No local SQLite index available in --offline mode.")

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    print(f"# Recherche ANSSI : {result['query']} (source: {result['source']})")
    if result.get("built_at"):
        print(f"Index / horodatage : {result['built_at']}")
    print()

    if result["guides"]:
        print(f"## Guides correspondants ({len(result['guides'])})")
        for g in result["guides"]:
            star = "★ " if g["is_tracked"] else ""
            en_tag = " [EN]" if g.get("langue") == "EN" else ""
            print(f"- {star}**{g['nom']}**{en_tag} (`{g['id']}`, {g['date_mise_a_jour']})")
            meta_parts = []
            if g.get("thematique"):
                meta_parts.append(g["thematique"])
            if g.get("collections"):
                meta_parts.append(", ".join(g["collections"]))
            if g.get("besoins"):
                meta_parts.append(", ".join(NEED_LABELS.get(b, b) for b in g["besoins"]))
            if meta_parts:
                print(f"  {' | '.join(meta_parts)}")
            if g["is_tracked"]:
                print(
                    "  ↳ ★ Guide intégré dans la checklist anssi-guides "
                    "(voir references/checklist.md et references/valeurs-anssi.md)"
                )
            print(f"  {g['url']}")
        print()

    if result["passages"]:
        print(f"## Extraits correspondants ({len(result['passages'])})")
        for idx, p in enumerate(result["passages"], start=1):
            star = "★ " if p["is_tracked"] else ""
            ref_parts = [x for x in (p["anssi_ref"], p["doc_version"]) if x]
            ref_str = f" [{' '.join(ref_parts)}]" if ref_parts else ""
            pages = (
                f"p.{p['page_start']}"
                if p["page_start"] == p["page_end"]
                else f"p.{p['page_start']}-{p['page_end']}"
            )
            rec_str = f" {p['rec_id']}" if p["rec_id"] else ""
            heading = f" — {p['section_heading']}" if p["section_heading"] else ""
            print(
                f"{idx}. {star}**{p['nom']}**{ref_str} (`{p['guide_id']}`, {pages}{rec_str})"
                f"{heading}"
            )
            print(f"   > {p['snippet']}")
            print(f"   Doc: {p['doc_url']}")
        print()

    if not result["guides"] and not result["passages"]:
        print("Aucun résultat trouvé.")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    if args.live and args.offline:
        raise CliError("Cannot combine --live and --offline.")
    if args.limit < 0:
        raise CliError("--limit must be >= 0")
    guides: list[dict[str, Any]] = []
    raw_guides: list[dict[str, Any]] = []
    source = "sqlite_fts5"
    built_at = ""

    if args.live:
        if OFFLINE_BUNDLE:
            raise CliError(
                f"Offline skill bundle: --live is disabled (using bundled {INDEX_JSON_FILENAME})."
            )
        source = "live_api"
        built_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        raw_guides = _fetch_live_guides()
    else:
        db_path = _resolve_index_db(
            explicit_db=args.db,
            cache_dir=args.cache_dir,
            offline=args.offline,
        )
        conn: sqlite3.Connection | None = None
        if db_path is not None:
            conn = _open_readonly_db(db_path)
        elif (bundled_json := _locate_bundled_json_index()) is not None:
            conn = _open_bundled_memory_db(bundled_json)

        if conn is not None:
            try:
                meta = {
                    str(k): str(v)
                    for k, v in conn.execute("SELECT key, value FROM meta").fetchall()
                }
                built_at = meta.get("built_at", "")
                raw_guides = []
                for row in conn.execute(
                    "SELECT id, nom, langue, date_mise_a_jour, thematique, "
                    "collections_json, besoins_json, is_tracked, url "
                    "FROM guides ORDER BY date_mise_a_jour DESC, nom ASC"
                ):
                    raw_guides.append(
                        {
                            "id": str(row["id"]),
                            "nom": str(row["nom"]),
                            "langue": str(row["langue"]),
                            "date_mise_a_jour": str(row["date_mise_a_jour"]),
                            "thematique": str(row["thematique"]),
                            "collections": _parse_json_list(str(row["collections_json"])),
                            "besoins": _parse_json_list(str(row["besoins_json"])),
                            "is_tracked": bool(row["is_tracked"]),
                            "url": str(row["url"]),
                        }
                    )
            finally:
                conn.close()
        elif not args.offline and not OFFLINE_BUNDLE:
            source = "live_api"
            built_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            raw_guides = _fetch_live_guides()
        else:
            raise CliError("No local SQLite index available in --offline mode.")

    for g in raw_guides:
        if not _matches_guide_filters(
            collections=g["collections"],
            besoins=g["besoins"],
            thematique=g["thematique"],
            is_tracked=g["is_tracked"],
            collection_filter=args.collection,
            need_filter=args.need,
            theme_filter=args.theme,
            tracked_only=args.tracked_only,
            exclude_tracked=args.exclude_tracked,
        ):
            continue
        guides.append(
            {
                "id": g["id"],
                "nom": g["nom"],
                "langue": g["langue"],
                "date_mise_a_jour": g["date_mise_a_jour"][:10],
                "thematique": g["thematique"],
                "collections": g["collections"],
                "besoins": g["besoins"],
                "is_tracked": g["is_tracked"],
                "url": g["url"],
            }
        )
        if args.limit and len(guides) >= args.limit:
            break

    payload = {"source": source, "built_at": built_at, "count": len(guides), "guides": guides}
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print(f"# Catalogue ANSSI ({len(guides)} guides, source: {source})")
    if built_at:
        print(f"Date d'index : {built_at}")
    print()
    for g in guides:
        star = "★ " if g["is_tracked"] else ""
        en_tag = " [EN]" if g["langue"] == "EN" else ""
        theme = f" — {g['thematique']}" if g["thematique"] else ""
        print(f"- {g['date_mise_a_jour']} | {star}**{g['nom']}**{en_tag} (`{g['id']}`){theme}")
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    if args.live and args.offline:
        raise CliError("Cannot combine --live and --offline.")
    guide_id = args.guide_id.strip()
    guide_data: dict[str, Any] | None = None
    source = "sqlite_fts5"

    if args.live:
        if OFFLINE_BUNDLE:
            raise CliError(
                f"Offline skill bundle: --live is disabled (using bundled {INDEX_JSON_FILENAME})."
            )
        source = "live_api"
        for g in _fetch_live_guides():
            if g["id"] == guide_id:
                guide_data = g
                break
    else:
        db_path = _resolve_index_db(
            explicit_db=args.db,
            cache_dir=args.cache_dir,
            offline=args.offline,
        )
        conn: sqlite3.Connection | None = None
        if db_path is not None:
            conn = _open_readonly_db(db_path)
        elif (bundled_json := _locate_bundled_json_index()) is not None:
            conn = _open_bundled_memory_db(bundled_json)

        if conn is not None:
            try:
                row = conn.execute("SELECT * FROM guides WHERE id = ?", (guide_id,)).fetchone()
                if row is not None:
                    docs = [
                        {
                            "doc_id": str(d["doc_id"]),
                            "libelle": str(d["libelle"]),
                            "url": str(d["url"]),
                            "filename": str(d["filename"]),
                            "extension": str(d["extension"]),
                            "status": str(d["status"]),
                            "anssi_ref": str(d["anssi_ref"]),
                            "doc_version": str(d["doc_version"]),
                            "page_count": int(d["page_count"]),
                            "error": str(d["error"]),
                        }
                        for d in conn.execute(
                            "SELECT * FROM documents WHERE guide_id = ? ORDER BY doc_id",
                            (guide_id,),
                        )
                    ]
                    rec_ids = [
                        str(r["rec_id"])
                        for r in conn.execute(
                            "SELECT DISTINCT rec_id FROM chunks "
                            "WHERE guide_id = ? AND rec_id != '' ORDER BY id",
                            (guide_id,),
                        )
                    ]
                    guide_data = {
                        "id": str(row["id"]),
                        "nom": str(row["nom"]),
                        "description": str(row["description"]),
                        "langue": str(row["langue"]),
                        "date_mise_a_jour": str(row["date_mise_a_jour"])[:10],
                        "thematique": str(row["thematique"]),
                        "collections": _parse_json_list(str(row["collections_json"])),
                        "besoins": _parse_json_list(str(row["besoins_json"])),
                        "is_tracked": bool(row["is_tracked"]),
                        "url": str(row["url"]),
                        "lien_court": str(row["lien_court"]),
                        "documents": docs,
                        "recommendation_ids": rec_ids,
                    }
            finally:
                conn.close()
        elif not args.offline and not OFFLINE_BUNDLE:
            source = "live_api"
            for g in _fetch_live_guides():
                if g["id"] == guide_id:
                    guide_data = g
                    break
        else:
            raise CliError("No local SQLite index available in --offline mode.")

    if guide_data is None:
        raise CliError(f"Guide not found: {guide_id!r}")

    guide_data["source"] = source
    if args.json:
        print(json.dumps(guide_data, indent=2, ensure_ascii=False))
        return 0

    star = "★ " if guide_data["is_tracked"] else ""
    print(f"# {star}{guide_data['nom']}")
    print()
    print(f"- **ID :** `{guide_data['id']}`")
    print(f"- **Mise à jour API :** `{guide_data['date_mise_a_jour'][:10]}`")
    print(f"- **Langue :** `{guide_data['langue']}`")
    if guide_data.get("thematique"):
        print(f"- **Thématique :** {guide_data['thematique']}")
    if guide_data.get("collections"):
        print(f"- **Collections :** {', '.join(guide_data['collections'])}")
    if guide_data.get("besoins"):
        labels = [NEED_LABELS.get(b, b) for b in guide_data["besoins"]]
        print(f"- **Besoins :** {', '.join(labels)}")
    print(f"- **Fiche officielle :** {guide_data['url']}")
    if guide_data["is_tracked"]:
        print(
            "- **Checklist ★ :** Ce guide est intégré dans la checklist de la skill "
            "`anssi-guides` (voir `references/checklist.md`, `references/valeurs-anssi.md` "
            "et `references/sources.md`)."
        )
    print()
    if guide_data.get("description"):
        print("## Description")
        print()
        print(guide_data["description"])
        print()

    docs = guide_data.get("documents") or []
    print(f"## Documents ({len(docs)})")
    print()
    for d in docs:
        meta = [x for x in (d.get("anssi_ref"), d.get("doc_version")) if x]
        if d.get("page_count"):
            meta.append(f"{d['page_count']} p.")
        meta.append(f"status={d['status']}")
        meta_str = f" ({', '.join(meta)})" if meta else ""
        print(f"- **{d['libelle']}**{meta_str}")
        print(f"  {d['url']}")

    rec_ids = guide_data.get("recommendation_ids") or []
    if rec_ids:
        print()
        preview = ", ".join(rec_ids[:40])
        suffix = f" (+{len(rec_ids) - 40} autres)" if len(rec_ids) > 40 else ""
        print(f"## Recommandations indexées ({len(rec_ids)})")
        print(f"{preview}{suffix}")
    return 0


def _parse_page_range(raw_pages: str) -> tuple[int, int]:
    cleaned = raw_pages.strip()
    try:
        if "-" in cleaned:
            left, right = cleaned.split("-", 1)
            start, end = int(left), int(right)
        else:
            start = end = int(cleaned)
    except ValueError as exc:
        raise CliError(f"Invalid page range: {raw_pages!r}") from exc
    if start <= 0 or end < start:
        raise CliError(f"Invalid page range: {raw_pages!r}")
    return start, end


def _cmd_read(args: argparse.Namespace) -> int:
    if args.limit <= 0:
        raise CliError("--limit must be >= 1")
    if args.offset < 0:
        raise CliError("--offset must be >= 0")
    db_path = _resolve_index_db(
        explicit_db=args.db,
        cache_dir=args.cache_dir,
        offline=args.offline,
    )
    conn: sqlite3.Connection | None = None
    if db_path is not None:
        conn = _open_readonly_db(db_path)
    elif (bundled_json := _locate_bundled_json_index()) is not None:
        conn = _open_bundled_memory_db(bundled_json)

    if conn is None:
        raise CliError(
            "No local SQLite index available. Run `anssi-guides refresh` or pass `--db <path>`."
        )

    guide_id = args.guide_id.strip()
    norm_rec = re.sub(r"\s+", "", args.rec).upper() if args.rec else None
    page_range = _parse_page_range(args.pages) if args.pages else None
    if args.page is not None:
        if args.page <= 0:
            raise CliError("--page must be >= 1")
        page_range = (args.page, args.page)

    try:
        guide = conn.execute(
            "SELECT id, nom, is_tracked, date_mise_a_jour, url FROM guides WHERE id = ?",
            (guide_id,),
        ).fetchone()
        if guide is None:
            raise CliError(f"Guide not found in index: {guide_id!r}")

        sql = """
            SELECT
                c.chunk_index,
                c.page_start,
                c.page_end,
                c.section_heading,
                c.rec_id,
                c.content,
                d.doc_id,
                d.filename AS doc_filename,
                d.libelle AS doc_libelle,
                d.url AS doc_url,
                d.anssi_ref,
                d.doc_version
            FROM chunks c
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE c.guide_id = ?
        """
        params: list[Any] = [guide_id]
        if norm_rec:
            sql += " AND UPPER(c.rec_id) = ?"
            params.append(norm_rec)
        if page_range is not None:
            p_start, p_end = page_range
            sql += " AND c.page_end >= ? AND c.page_start <= ?"
            params.extend([p_start, p_end])
        sql += " ORDER BY d.doc_id, c.chunk_index"

        section_needle = _fold_accents(args.section.strip()) if args.section else None
        doc_needle = _fold_accents(args.doc.strip()) if args.doc else None

        chunks: list[dict[str, Any]] = []
        matched = 0
        cursor = conn.execute(sql, params)
        try:
            for r in cursor:
                if section_needle:
                    heading_str = str(r["section_heading"])
                    in_heading = section_needle in _fold_accents(heading_str)
                    in_summary = (
                        heading_str == "Sommaire indexé"
                        and section_needle in _fold_accents(str(r["content"]))
                    )
                    if not in_heading and not in_summary:
                        continue
                if doc_needle and not any(
                    doc_needle in _fold_accents(str(r[col]))
                    for col in ("doc_id", "doc_filename", "doc_libelle")
                ):
                    continue
                if matched < args.offset:
                    matched += 1
                    continue
                chunks.append(
                    {
                        "doc_id": str(r["doc_id"]),
                        "doc_libelle": str(r["doc_libelle"]),
                        "doc_url": str(r["doc_url"]),
                        "anssi_ref": str(r["anssi_ref"]),
                        "doc_version": str(r["doc_version"]),
                        "chunk_index": int(r["chunk_index"]),
                        "page_start": int(r["page_start"]),
                        "page_end": int(r["page_end"]),
                        "section_heading": str(r["section_heading"]),
                        "rec_id": str(r["rec_id"]),
                        "content": str(r["content"]),
                    }
                )
                matched += 1
                if len(chunks) >= args.limit:
                    break
        finally:
            cursor.close()

        payload = {
            "guide": {
                "id": str(guide["id"]),
                "nom": str(guide["nom"]),
                "is_tracked": bool(guide["is_tracked"]),
                "date_mise_a_jour": str(guide["date_mise_a_jour"])[:10],
                "url": str(guide["url"]),
            },
            "count": len(chunks),
            "chunks": chunks,
        }
    finally:
        conn.close()

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    g = payload["guide"]
    star = "★ " if g["is_tracked"] else ""
    print(f"# {star}{g['nom']} (`{g['id']}`, MAJ API {g['date_mise_a_jour']})")
    print(f"Fiche : {g['url']}")
    if not chunks:
        print("\nAucun passage correspondant.")
        return 0

    for c in chunks:
        pages = (
            f"p.{c['page_start']}"
            if c["page_start"] == c["page_end"]
            else f"p.{c['page_start']}-{c['page_end']}"
        )
        ref_parts = [x for x in (c["anssi_ref"], c["doc_version"]) if x]
        ref_str = f" [{' '.join(ref_parts)}]" if ref_parts else ""
        rec_str = f" | {c['rec_id']}" if c["rec_id"] else ""
        heading = c["section_heading"] or f"Chunk #{c['chunk_index']}"
        print(f"\n## {heading} ({pages}{rec_str}){ref_str}")
        print(f"Document : {c['doc_libelle']} — {c['doc_url']}\n")
        print(c["content"])
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    cache_dir = args.cache_dir or resolve_cache_dir()
    env_db = os.environ.get(ENV_DB_PATH, "").strip()
    override_db = args.db or (Path(env_db).expanduser() if env_db else None)
    db_path = override_db if override_db is not None else (cache_dir / INDEX_SQLITE_FILENAME)
    manifest_path = cache_dir / MANIFEST_FILENAME
    bundled_json = _locate_bundled_json_index()

    exists = db_path.is_file()
    prefer_bundled = override_db is None and OFFLINE_BUNDLE and bundled_json is not None
    meta: dict[str, str] = {}
    if prefer_bundled and bundled_json is not None:
        raw_payload = json.loads(bundled_json.read_text(encoding="utf-8"))
        if isinstance(raw_payload, dict):
            meta = {str(k): str(v) for k, v in (raw_payload.get("meta") or {}).items()}
    elif exists:
        meta = _verify_sqlite_file(db_path)
    elif bundled_json is not None:
        raw_payload = json.loads(bundled_json.read_text(encoding="utf-8"))
        if isinstance(raw_payload, dict):
            meta = {str(k): str(v) for k, v in (raw_payload.get("meta") or {}).items()}

    stale = (
        False
        if (override_db is not None or (OFFLINE_BUNDLE and bundled_json is not None))
        else _is_cache_stale(manifest_path)
    )
    info = {
        "version": __version__,
        "offline_bundle": OFFLINE_BUNDLE,
        "bundled_json": str(bundled_json) if bundled_json is not None else None,
        "index_repo": resolve_index_repo(),
        "release_tag": resolve_release_tag(),
        "api_url": resolve_api_url(),
        "cache_dir": str(cache_dir),
        "db_path": str(db_path),
        "db_exists": exists,
        "stale": stale,
        "meta": meta,
    }
    if args.json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0

    print(f"anssi-guides {__version__}")
    if OFFLINE_BUNDLE:
        print("Mode       : offline skill bundle")
    else:
        print(f"Repository : {info['index_repo']} (tag: {info['release_tag']})")
    if bundled_json is not None:
        print(f"Bundled    : {bundled_json}")
    if not prefer_bundled:
        print(f"Cache DB   : {db_path} ({'present' if exists else 'missing'})")
    if meta:
        print(
            f"Index      : schema v{meta.get('schema_version', '?')}, "
            f"built_at={meta.get('built_at', '?')}, "
            f"guides={meta.get('guide_count', '?')}, "
            f"docs={meta.get('document_count', '?')}, "
            f"chunks={meta.get('chunk_count', '?')}"
        )
        if override_db is None:
            freshness = (
                "bundled offline snapshot"
                if (OFFLINE_BUNDLE or (not exists and bundled_json is not None))
                else ("stale (>7d)" if stale else "fresh")
            )
            print(f"Freshness  : {freshness}")
    return 0


def _add_common_db_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help=f"Explicit path to anssi-index.sqlite (or set {ENV_DB_PATH}).",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=None,
        help=f"Override local index cache directory (or set {ENV_CACHE_DIR}).",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Do not access the network; fail if no local cached index is present.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )


def _add_guide_filter_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--collection", default=None, help="Filter by collection substring.")
    parser.add_argument(
        "--need",
        default=None,
        help="Filter by need code or label (SECURISER, REAGIR, ETRE_SENSIBILISE, SE_FORMER).",
    )
    parser.add_argument("--theme", default=None, help="Filter by thématique substring.")
    parser.add_argument(
        "--tracked-only",
        action="store_true",
        help="Show only ★ guides tracked by the anssi-guides checklist.",
    )
    parser.add_argument(
        "--exclude-tracked",
        action="store_true",
        help="Exclude ★ guides tracked by the anssi-guides checklist.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Query the live MesServicesCyber API directly (metadata only).",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="anssi-guides",
        description="Search and inspect indexed ANSSI cybersecurity guides (stdlib-only CLI).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command")

    p_search = subparsers.add_parser(
        "search",
        help="Full-text FTS5 search across ANSSI guides and recommendation chunks.",
    )
    p_search.add_argument("query", nargs="+", help="Search terms (French or English).")
    p_search.add_argument("--guide", default=None, help="Restrict search to one guide ID.")
    p_search.add_argument("--rec", default=None, help="Restrict search to a recommendation ID.")
    p_search.add_argument("--limit", type=int, default=10, help="Max results per section.")
    _add_guide_filter_flags(p_search)
    _add_common_db_flags(p_search)
    p_search.set_defaults(handler=_cmd_search)

    p_list = subparsers.add_parser(
        "list",
        help="List ANSSI guides sorted from newest to oldest.",
    )
    p_list.add_argument("--limit", type=int, default=0, help="Limit number of guides (0 = all).")
    _add_guide_filter_flags(p_list)
    _add_common_db_flags(p_list)
    p_list.set_defaults(handler=_cmd_list)

    p_show = subparsers.add_parser(
        "show",
        help="Show full metadata, description, and attached documents for one guide.",
    )
    p_show.add_argument("guide_id", help="Exact MesServicesCyber guide ID.")
    p_show.add_argument(
        "--live",
        action="store_true",
        help="Fetch metadata directly from the live MesServicesCyber API.",
    )
    _add_common_db_flags(p_show)
    p_show.set_defaults(handler=_cmd_show)

    p_read = subparsers.add_parser(
        "read",
        help="Read indexed sections or recommendation chunks from a guide.",
    )
    p_read.add_argument("guide_id", help="Exact MesServicesCyber guide ID.")
    p_read.add_argument("--rec", default=None, help="Exact recommendation ID (e.g. R12, M5).")
    p_read.add_argument("--page", type=int, default=None, help="Single 1-based page number.")
    p_read.add_argument("--pages", default=None, help="1-based page range (e.g. 20-23).")
    p_read.add_argument("--section", default=None, help="Filter by section heading substring.")
    p_read.add_argument("--doc", default=None, help="Filter by document ID, filename, or label.")
    p_read.add_argument("--limit", type=int, default=10, help="Max chunks to display.")
    p_read.add_argument("--offset", type=int, default=0, help="Chunk offset for pagination.")
    _add_common_db_flags(p_read)
    p_read.set_defaults(handler=_cmd_read)

    p_refresh = subparsers.add_parser(
        "refresh",
        help="Download and verify the latest rolling SQLite FTS5 index from GitHub Releases.",
    )
    p_refresh.add_argument("--repo", default=None, help="Override GitHub owner/repo slug.")
    p_refresh.add_argument(
        "--tag", default=None, help="Override release tag (default index-latest)."
    )
    p_refresh.add_argument(
        "--force",
        action="store_true",
        help="Re-download even if local manifest matches remote SHA-256.",
    )
    p_refresh.add_argument("--cache-dir", type=Path, default=None, help="Override cache directory.")
    p_refresh.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_refresh.set_defaults(handler=_cmd_refresh)

    p_status = subparsers.add_parser(
        "status",
        help="Display cache location, index metadata, and freshness status.",
    )
    _add_common_db_flags(p_status)
    p_status.set_defaults(handler=_cmd_status)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entrypoint for the standalone stdlib CLI."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 0
    try:
        return int(handler(args))
    except CliError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
