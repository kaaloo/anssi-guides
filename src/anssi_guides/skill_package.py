"""Build and validate a Gemini-compatible offline skill .zip package."""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import json
import re
import sqlite3
import tempfile
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_SKILL_DIR = Path("skills/anssi-guides")
DEFAULT_OUTPUT_ZIP = Path("build/skill/anssi-guides-skill.zip")
FIXED_ZIP_DATE_TIME = (2026, 1, 1, 0, 0, 0)

ALLOWED_EXTENSIONS = frozenset(
    {
        ".md",
        ".txt",
        ".pdf",
        ".docx",
        ".json",
        ".yaml",
        ".csv",
        ".xlsx",
        ".png",
        ".jpg",
        ".svg",
        ".py",
        ".sh",
        ".js",
    }
)
DISALLOWED_NETWORK_MODULES = frozenset(
    {
        "aiohttp",
        "ftplib",
        "http",
        "httpx",
        "imaplib",
        "poplib",
        "requests",
        "smtplib",
        "socket",
        "ssl",
        "telnetlib",
        "urllib",
        "urllib3",
        "websockets",
    }
)
MAX_PACKAGE_BYTES = 100 * 1024 * 1024
MAX_SKILL_MD_BYTES = 10 * 1024 * 1024
MAX_FILE_COUNT = 100
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

_ONLINE_STUB = """def _offline_disabled(feature: str) -> Any:
    raise CliError(
        f"Offline skill bundle: {feature} is disabled (using bundled {INDEX_JSON_FILENAME})."
    )


def refresh_index(**_kwargs: Any) -> dict[str, Any]:
    return _offline_disabled("refresh")


def _fetch_live_guides(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
    return _offline_disabled("--live")


def _query_search_live(**_kwargs: Any) -> dict[str, Any]:
    return _offline_disabled("--live")


def _cmd_refresh(_args: argparse.Namespace) -> int:
    return _offline_disabled("refresh")"""


class SkillPackageError(RuntimeError):
    """Raised when building or validating a Gemini skill archive fails."""


@dataclass(frozen=True)
class PackageReport:
    """Summary of a built and validated Gemini skill .zip archive."""

    zip_path: Path
    sha256: str
    zip_bytes: int
    uncompressed_bytes: int
    file_count: int
    skill_name: str
    skill_md_bytes: int
    index_guides: int
    index_chunks: int


def _replace_required(text: str, old: str, new: str, *, context: str) -> str:
    if old not in text:
        raise SkillPackageError(f"Expected substring not found in {context}: {old!r}")
    return text.replace(old, new, 1)


def _adapt_skill_md_for_offline(text: str) -> str:
    updated = _replace_required(
        text,
        "(SQLite FTS5 + API MesServicesCyber)",
        "(index SQLite FTS5 embarqué hors ligne)",
        context="SKILL.md description",
    )
    updated = _replace_required(
        updated,
        "Signaler la fraîcheur (`status` ou `--live` si une garantie au jour même est requise).",
        "Signaler la fraîcheur de l'index embarqué (`status`).",
        context="SKILL.md freshness instruction",
    )
    updated = _replace_required(
        updated,
        "# Vérifier l'état du cache local ou forcer une mise à jour depuis GitHub Releases "
        "(index-latest)\n"
        "python3 scripts/anssi_guides.py status\n"
        "python3 scripts/anssi_guides.py refresh",
        "# Vérifier l'état et la date de l'index hors ligne embarqué\n"
        "python3 scripts/anssi_guides.py status",
        context="SKILL.md CLI status/refresh block",
    )
    updated = _replace_required(
        updated,
        "Le script télécharge et vérifie automatiquement (`SHA256SUMS`) l'index "
        "`anssi-index.sqlite.gz` dans le cache XDG (`~/.cache/anssi-guides`, surchargeable par "
        "`ANSSI_GUIDES_CACHE_DIR`). Ajouter `--live` sur `search`, `list` ou `show` pour "
        "interroger l'API MesServicesCyber en temps réel.",
        "Cette archive Gemini embarque l'index complet hors ligne (`scripts/anssi-index.json`) "
        "et fonctionne sans accès réseau ni appel API externe.",
        context="SKILL.md cache/live paragraph",
    )
    return updated


def _adapt_sources_md_for_offline(text: str) -> str:
    updated = _replace_required(
        text,
        "## Vérification et mise à jour via l'index live",
        "## Vérification dans l'index embarqué",
        context="references/sources.md heading",
    )
    return _replace_required(
        updated,
        "python3 scripts/anssi_guides.py show <guide_id> --live",
        "python3 scripts/anssi_guides.py show <guide_id>",
        context="references/sources.md show command",
    )


def _adapt_gouvernance_md_for_offline(text: str) -> str:
    updated = _replace_required(
        text,
        "Pour les sujets récents (IA générative / RAG, ReCyF, cryptographie post-quantique), "
        "confirmer que la fiche n'a pas été mise à jour depuis la dernière construction de "
        "l'index :",
        "Pour les sujets récents (IA générative / RAG, ReCyF, cryptographie post-quantique), "
        "vérifier la date de construction de l'index embarqué et la fiche indexée :",
        context="references/gouvernance-et-risques.md freshness note",
    )
    return _replace_required(
        updated,
        "python3 scripts/anssi_guides.py show <guide_id> --live",
        "python3 scripts/anssi_guides.py show <guide_id>",
        context="references/gouvernance-et-risques.md show command",
    )


def strip_online_code(source: str) -> str:
    """Strip network imports and online functions from canonical anssi_guides.py."""
    lines = [
        line
        for line in source.splitlines(keepends=True)
        if not line.rstrip().endswith("# online-only")
    ]
    text = "".join(lines)
    text = _replace_required(
        text,
        "OFFLINE_BUNDLE = False",
        "OFFLINE_BUNDLE = True",
        context="anssi_guides.py OFFLINE_BUNDLE flag",
    )
    pattern = re.compile(
        r"# --- BEGIN ONLINE-ONLY ---\n.*?# --- END ONLINE-ONLY ---",
        flags=re.DOTALL,
    )
    if not pattern.search(text):
        raise SkillPackageError("Could not locate ONLINE-ONLY markers in anssi_guides.py")
    text = pattern.sub(_ONLINE_STUB, text, count=1)
    # Collapse excess blank lines created by stripped imports.
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text


def export_index_json_bytes(db_or_gz_path: Path) -> tuple[bytes, int, int]:
    """Export anssi-index.sqlite(.gz) into compact UTF-8 JSON bytes."""
    if not db_or_gz_path.is_file():
        raise SkillPackageError(f"Index file not found: {db_or_gz_path}")

    temp_path: Path | None = None
    sqlite_path = db_or_gz_path
    try:
        if db_or_gz_path.suffix == ".gz":
            with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
                temp_path = Path(tmp.name)
                with gzip.open(db_or_gz_path, "rb") as gz_in:
                    while chunk := gz_in.read(65536):
                        tmp.write(chunk)
            sqlite_path = temp_path

        conn = sqlite3.connect(f"{sqlite_path.resolve().as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            meta = {
                str(k): str(v) for k, v in conn.execute("SELECT key, value FROM meta").fetchall()
            }
            if "schema_version" not in meta:
                raise SkillPackageError("SQLite index is missing meta.schema_version")
            guides = [
                dict(row) for row in conn.execute("SELECT * FROM guides ORDER BY id").fetchall()
            ]
            documents = [
                dict(row)
                for row in conn.execute("SELECT * FROM documents ORDER BY doc_id").fetchall()
            ]
            chunks = [
                dict(row) for row in conn.execute("SELECT * FROM chunks ORDER BY id").fetchall()
            ]
        finally:
            conn.close()
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    payload: dict[str, Any] = {
        "meta": meta,
        "guides": guides,
        "documents": documents,
        "chunks": chunks,
    }
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return encoded, len(guides), len(chunks)


def _validate_frontmatter(skill_md_text: str) -> str:
    if not skill_md_text.startswith("---\n"):
        raise SkillPackageError("SKILL.md must begin with YAML frontmatter '---'")
    end_idx = skill_md_text.find("\n---\n", 4)
    if end_idx == -1:
        raise SkillPackageError("SKILL.md YAML frontmatter is missing closing '---'")
    frontmatter = skill_md_text[4:end_idx]

    name_val = ""
    desc_val = ""
    for line in frontmatter.splitlines():
        if line.startswith("name:"):
            name_val = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("description:"):
            desc_val = line.split(":", 1)[1].strip().strip("\"'")

    if not name_val or not SKILL_NAME_RE.fullmatch(name_val):
        raise SkillPackageError(
            f"Invalid SKILL.md frontmatter name {name_val!r}; expected lowercase hyphenated name"
        )
    if not desc_val:
        raise SkillPackageError("SKILL.md YAML frontmatter must include a non-empty description")
    return name_val


def _validate_offline_python_source(source: str, *, rel_path: str) -> None:
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        raise SkillPackageError(f"Invalid Python syntax in {rel_path}: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root in DISALLOWED_NETWORK_MODULES:
                    raise SkillPackageError(
                        f"Offline script {rel_path} imports disallowed network module "
                        f"{alias.name!r}"
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".", 1)[0]
            if root in DISALLOWED_NETWORK_MODULES:
                raise SkillPackageError(
                    f"Offline script {rel_path} imports from disallowed network module "
                    f"{node.module!r}"
                )


def validate_gemini_skill_zip(zip_path: Path) -> PackageReport:
    """Validate that a .zip archive strictly meets all Gemini skill import constraints."""
    if not zip_path.is_file():
        raise SkillPackageError(f"Skill archive not found: {zip_path}")
    if zip_path.suffix.lower() != ".zip":
        raise SkillPackageError(f"Skill archive must have .zip extension: {zip_path}")

    zip_size = zip_path.stat().st_size
    if zip_size >= MAX_PACKAGE_BYTES:
        raise SkillPackageError(
            f"Archive size {zip_size} bytes reaches or exceeds 100 MB limit ({MAX_PACKAGE_BYTES})"
        )

    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = [info for info in zf.infolist() if not info.is_dir()]
        if not infos:
            raise SkillPackageError("Skill archive is empty")
        if len(infos) > MAX_FILE_COUNT:
            raise SkillPackageError(
                f"Skill archive has {len(infos)} files, exceeding limit of {MAX_FILE_COUNT}"
            )

        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise SkillPackageError("Skill archive contains duplicate paths")
        if "SKILL.md" not in names:
            raise SkillPackageError("SKILL.md must be located directly at the root of the .zip")

        total_uncompressed = 0
        skill_name = ""
        skill_md_bytes = 0
        index_guides = 0
        index_chunks = 0

        for info in infos:
            rel = info.filename
            if rel.startswith("/") or "\\" in rel:
                raise SkillPackageError(f"Invalid archive path: {rel!r}")
            parts = rel.split("/")
            if any(part in ("", ".", "..") or part.startswith(".") for part in parts):
                raise SkillPackageError(f"Hidden or unsafe path not allowed in Gemini zip: {rel!r}")
            if "__pycache__" in parts:
                raise SkillPackageError(f"Build artifact not allowed in Gemini zip: {rel!r}")

            ext = Path(rel).suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise SkillPackageError(f"Unsupported file extension {ext!r} for {rel!r}")

            data = zf.read(info)
            total_uncompressed += len(data)

            if rel == "SKILL.md":
                skill_md_bytes = len(data)
                if skill_md_bytes >= MAX_SKILL_MD_BYTES:
                    raise SkillPackageError(
                        f"SKILL.md size {skill_md_bytes} exceeds 10 MB limit ({MAX_SKILL_MD_BYTES})"
                    )
                skill_name = _validate_frontmatter(data.decode("utf-8"))
            elif ext == ".py":
                _validate_offline_python_source(data.decode("utf-8"), rel_path=rel)
            elif rel == "scripts/anssi-index.json":
                parsed_index = json.loads(data.decode("utf-8"))
                if not isinstance(parsed_index, dict) or "guides" not in parsed_index:
                    raise SkillPackageError("scripts/anssi-index.json has invalid structure")
                index_guides = len(parsed_index["guides"])
                index_chunks = len(parsed_index.get("chunks") or [])

        if total_uncompressed >= MAX_PACKAGE_BYTES:
            raise SkillPackageError(
                f"Total uncompressed content {total_uncompressed} bytes exceeds 100 MB limit"
            )

    sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    return PackageReport(
        zip_path=zip_path,
        sha256=sha256,
        zip_bytes=zip_size,
        uncompressed_bytes=total_uncompressed,
        file_count=len(infos),
        skill_name=skill_name,
        skill_md_bytes=skill_md_bytes,
        index_guides=index_guides,
        index_chunks=index_chunks,
    )


def build_gemini_skill_zip(
    *,
    skill_dir: Path = DEFAULT_SKILL_DIR,
    db_path: Path,
    output_zip: Path = DEFAULT_OUTPUT_ZIP,
    sha256_output: Path | None = None,
) -> PackageReport:
    """Package skills/anssi-guides and an offline JSON index into a Gemini-ready .zip."""
    if not skill_dir.is_dir():
        raise SkillPackageError(f"Skill directory not found: {skill_dir}")

    index_json_bytes, _guides_count, _chunks_count = export_index_json_bytes(db_path)

    entries: dict[str, bytes] = {}
    for file_path in sorted(skill_dir.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(skill_dir).as_posix()
        parts = rel.split("/")
        if any(part.startswith(".") or part == "__pycache__" for part in parts):
            continue
        if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue

        raw_text = file_path.read_text(encoding="utf-8")
        if rel == "SKILL.md":
            content = _adapt_skill_md_for_offline(raw_text).encode("utf-8")
        elif rel == "references/sources.md":
            content = _adapt_sources_md_for_offline(raw_text).encode("utf-8")
        elif rel == "references/gouvernance-et-risques.md":
            content = _adapt_gouvernance_md_for_offline(raw_text).encode("utf-8")
        elif rel == "scripts/anssi_guides.py":
            content = strip_online_code(raw_text).encode("utf-8")
        else:
            content = file_path.read_bytes()
        entries[rel] = content

    entries["scripts/anssi-index.json"] = index_json_bytes

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = output_zip.with_suffix(".zip.tmp")
    try:
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for rel in sorted(entries):
                info = zipfile.ZipInfo(filename=rel, date_time=FIXED_ZIP_DATE_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                zf.writestr(info, entries[rel])
        tmp_zip.replace(output_zip)
    except Exception:
        tmp_zip.unlink(missing_ok=True)
        raise

    report = validate_gemini_skill_zip(output_zip)
    if sha256_output is not None:
        sha256_output.parent.mkdir(parents=True, exist_ok=True)
        sha256_output.write_text(
            f"{report.sha256}  {output_zip.name}\n",
            encoding="utf-8",
        )
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m anssi_guides.skill_package",
        description="Build and validate a Gemini web importable skill .zip package.",
    )
    parser.add_argument(
        "--skill-dir",
        type=Path,
        default=DEFAULT_SKILL_DIR,
        help="Path to the portable skill directory (default: skills/anssi-guides).",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Path to anssi-index.sqlite or anssi-index.sqlite.gz.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_ZIP,
        help="Output .zip path (default: build/skill/anssi-guides-skill.zip).",
    )
    parser.add_argument(
        "--sha256-output",
        type=Path,
        default=None,
        help="Optional output path for a SHA-256 checksum file.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate an existing --output archive without rebuilding.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.validate_only:
        report = validate_gemini_skill_zip(args.output)
    else:
        if args.db is None:
            parser.error("--db is required unless --validate-only is specified")
        report = build_gemini_skill_zip(
            skill_dir=args.skill_dir,
            db_path=args.db,
            output_zip=args.output,
            sha256_output=args.sha256_output,
        )
    print(
        json.dumps(
            {
                "zip_path": str(report.zip_path),
                "sha256": report.sha256,
                "zip_bytes": report.zip_bytes,
                "uncompressed_bytes": report.uncompressed_bytes,
                "file_count": report.file_count,
                "skill_name": report.skill_name,
                "skill_md_bytes": report.skill_md_bytes,
                "index_guides": report.index_guides,
                "index_chunks": report.index_chunks,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
