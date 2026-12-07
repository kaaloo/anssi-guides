"""SQLite FTS5 database schema and helpers for the ANSSI guides index."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA_SQL = """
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


def make_doc_id(guide_id: str, url: str) -> str:
    """Return a deterministic document identifier stable across API re-ordering."""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    return f"{guide_id}::{digest}"


def init_database(db_path: Path) -> sqlite3.Connection:
    """Create and initialize a fresh SQLite FTS5 index database."""
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = MEMORY;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.executescript(SCHEMA_SQL)
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        ("schema_version", str(SCHEMA_VERSION)),
    )
    conn.commit()
    return conn


def rebuild_and_optimize(conn: sqlite3.Connection) -> None:
    """Populate and optimize external-content FTS5 tables and compact the database."""
    conn.execute("INSERT INTO guides_fts(guides_fts) VALUES('rebuild');")
    conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild');")
    conn.execute("INSERT INTO guides_fts(guides_fts) VALUES('optimize');")
    conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('optimize');")
    conn.execute("ANALYZE;")
    conn.commit()
    conn.execute("VACUUM;")
