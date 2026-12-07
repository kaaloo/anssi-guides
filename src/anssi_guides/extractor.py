"""PDF text extraction and section/recommendation-aware sub-page chunking."""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from dataclasses import dataclass

import pypdf
import pypdfium2

DEFAULT_MAX_CHUNK_CHARS = 2200

_ANSSI_REF_RE = re.compile(
    r"\b((?:ANSSI|DAT|CERTFR)-(?:PA|PG|BP|NT|CS|PR|DG|CT|ALE|AVI)-\d{2,4}(?:-[A-Z0-9]+)?)\b"
)
_DOC_VERSION_RE = re.compile(
    r"\b(?:version|v\.?)\s*(\d+\.\d+(?:\.\d+)?)\b",
    flags=re.IGNORECASE,
)

# Table-of-contents dot-leader lines (e.g. "1.2.3 Titre . . . . . 15")
_TOC_LINE_RE = re.compile(r"(?:\.\s*){4,}\d+\s*$")

# Standalone recommendation identifier on its own line (e.g. "R1", "R12+", "M5", "R1 -")
_STANDALONE_REC_RE = re.compile(r"^([RMEO]\d{1,3}(?:\s*[+-]{1,2})?|REC-\d{1,3})\s*$")

# Prefixed recommendation heading (e.g. "Recommandation R12 : ...", "Règle R1 - ...", "R12 : ...")
_PREFIXED_REC_RE = re.compile(
    r"^(?:(?:Recommandation|Recommendation|R[eè]gle|Mesure|Exigence)\s+)?"
    r"([RMEO]\d{1,3}(?:[+-]{1,2})?|REC-\d{1,3})"
    r"(?:\s*[:\-\u2013\u2014]\s*(.+))?$",
    flags=re.IGNORECASE,
)

# Explicit French keyword recommendation with bare number (e.g. "Recommandation 12 : ...")
_NUMBERED_REC_RE = re.compile(
    r"^(?:Recommandation|Recommendation|R[eè]gle|Mesure)\s+(\d{1,3})\b"
    r"(?:\s*[:\-\u2013\u2014]\s*(.+))?$",
    flags=re.IGNORECASE,
)

# Numbered section heading (e.g. "1.2.3 Disponibilité", "4 Recommandations", "Annexe A Titre")
_SECTION_HEADING_RE = re.compile(
    r"^(?:(\d+(?:\.\d+){0,3})\s+([A-ZÀ-ÖØ-Þ][^\n]{2,110})"
    r"|(Annexe\s+[A-Z0-9]+(?:\s*[:\-\u2013\u2014.]?\s*[^\n]{0,110})))$"
)

# Hard/soft hyphen line wrap ("docu-\nments" or "docu\u00ad\nments" -> "documents")
_HYPHEN_WRAP_RE = re.compile(r"([a-zà-öø-ÿ])[-\u00ad]\n([a-zà-öø-ÿ])")
_SPACES_RE = re.compile(r"[ \t\f\v]+")


@dataclass(frozen=True, slots=True)
class ExtractedChunk:
    """Single searchable sub-page chunk with section and recommendation metadata."""

    chunk_index: int
    page_start: int
    page_end: int
    section_heading: str
    rec_id: str
    content: str


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """Extracted metadata and chunks for one PDF document."""

    page_count: int
    anssi_ref: str
    doc_version: str
    extractor: str
    chunks: tuple[ExtractedChunk, ...]


def normalize_page_text(raw_text: str) -> str:
    """Normalize line endings, unwrap hyphenated French words, and tidy whitespace."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_WRAP_RE.sub(r"\1\2", text).replace("\u00ad", "")
    lines = [_SPACES_RE.sub(" ", line).strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def extract_document_metadata(pages: Sequence[str]) -> tuple[str, str]:
    """Extract ANSSI reference code and version string from the opening pages."""
    opening = "\n".join(pages[:3])
    ref_match = _ANSSI_REF_RE.search(opening)
    anssi_ref = ref_match.group(1).upper() if ref_match else ""
    ver_match = _DOC_VERSION_RE.search(opening)
    doc_version = f"v{ver_match.group(1)}" if ver_match else ""
    return anssi_ref, doc_version


def _normalize_rec_id(raw_id: str) -> str:
    return re.sub(r"\s+", "", raw_id).upper()


def _detect_marker(line: str) -> tuple[str, str, str] | None:
    """Classify a line as a recommendation or section boundary.

    Returns ``(kind, rec_id, heading_text)`` where ``kind`` is ``"rec"`` or
    ``"section"``, or ``None`` if the line is regular body text.
    """
    if not line or _TOC_LINE_RE.search(line):
        return None

    m_standalone = _STANDALONE_REC_RE.match(line)
    if m_standalone:
        rec_id = _normalize_rec_id(m_standalone.group(1))
        return ("rec", rec_id, "")

    m_prefixed = _PREFIXED_REC_RE.match(line)
    if m_prefixed:
        rec_id = _normalize_rec_id(m_prefixed.group(1))
        rest = (m_prefixed.group(2) or "").strip()
        if rest or line.lower().startswith(
            ("recommandation", "recommendation", "règle", "regle", "mesure", "exigence")
        ):
            return ("rec", rec_id, rest)

    m_num_rec = _NUMBERED_REC_RE.match(line)
    if m_num_rec:
        prefix = "M" if line.lower().startswith("mesure") else "R"
        rec_id = f"{prefix}{m_num_rec.group(1)}"
        rest = (m_num_rec.group(2) or "").strip()
        return ("rec", rec_id, rest)

    m_sec = _SECTION_HEADING_RE.match(line)
    if m_sec and not line.endswith("."):
        return ("section", "", line.strip())

    return None


def _split_long_text(text: str, max_chars: int) -> list[str]:
    """Split oversized prose on paragraph or line boundaries within max_chars."""
    if len(text) <= max_chars:
        return [text]

    parts: list[str] = []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    if len(paragraphs) <= 1:
        paragraphs = [line.strip() for line in text.split("\n") if line.strip()]

    buf: list[str] = []
    buf_len = 0
    for para in paragraphs:
        if len(para) > max_chars:
            if buf:
                parts.append("\n\n".join(buf))
                buf = []
                buf_len = 0
            # Hard-wrap very long unbroken blocks on word boundaries.
            start = 0
            while start < len(para):
                end = min(start + max_chars, len(para))
                if end < len(para):
                    space_idx = para.rfind(" ", start + max_chars // 2, end)
                    if space_idx > start:
                        end = space_idx
                piece = para[start:end].strip()
                if piece:
                    parts.append(piece)
                start = end
            continue

        added_len = len(para) + (2 if buf else 0)
        if buf and buf_len + added_len > max_chars:
            parts.append("\n\n".join(buf))
            buf = [para]
            buf_len = len(para)
        else:
            buf.append(para)
            buf_len += added_len

    if buf:
        parts.append("\n\n".join(buf))
    return parts


def chunk_pages(
    pages: Sequence[str],
    *,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
) -> list[ExtractedChunk]:
    """Segment extracted PDF pages into section- and recommendation-aware chunks."""
    if not pages:
        return []

    raw_segments: list[tuple[int, int, str, str, list[str]]] = []
    current_section = ""
    current_rec = ""
    current_heading = ""
    seg_start = 1
    seg_end = 1
    seg_lines: list[str] = []
    expect_rec_title = False

    def flush() -> None:
        nonlocal seg_lines
        body = "\n".join(seg_lines).strip()
        if body:
            raw_segments.append((seg_start, seg_end, current_heading, current_rec, [body]))
        seg_lines = []

    for page_idx, raw_page in enumerate(pages, start=1):
        normalized = normalize_page_text(raw_page)
        if not normalized:
            continue

        lines = normalized.split("\n")
        for line in lines:
            marker = _detect_marker(line)
            if marker is not None:
                kind, rec_id, title_part = marker
                flush()
                seg_start = page_idx
                seg_end = page_idx
                if kind == "section":
                    current_section = title_part
                    current_rec = ""
                    current_heading = title_part
                    expect_rec_title = False
                    seg_lines = [title_part]
                else:
                    current_rec = rec_id
                    if title_part:
                        current_heading = f"{rec_id} — {title_part}"
                        expect_rec_title = False
                        seg_lines = [current_heading]
                    else:
                        current_heading = rec_id
                        expect_rec_title = True
                        seg_lines = [rec_id]
                continue

            if not seg_lines:
                seg_start = page_idx
                current_heading = current_heading or current_section
            seg_end = page_idx

            if expect_rec_title and line:
                # Attach the immediately following title line (e.g. "Effectuer une analyse...")
                if len(line) <= 120 and not line.endswith("."):
                    current_heading = f"{current_rec} — {line}"
                expect_rec_title = False

            seg_lines.append(line)

    flush()

    chunks: list[ExtractedChunk] = []
    for p_start, p_end, heading, rec_id, bodies in raw_segments:
        text = "\n".join(bodies).strip()
        for piece in _split_long_text(text, max_chunk_chars):
            chunks.append(
                ExtractedChunk(
                    chunk_index=len(chunks),
                    page_start=p_start,
                    page_end=p_end,
                    section_heading=heading,
                    rec_id=rec_id,
                    content=piece,
                )
            )
    return chunks


def _extract_pages_pypdfium2(pdf_bytes: bytes) -> list[str]:
    doc = pypdfium2.PdfDocument(pdf_bytes)
    try:
        pages: list[str] = []
        for idx in range(len(doc)):
            page = doc[idx]
            textpage = page.get_textpage()
            try:
                pages.append(textpage.get_text_bounded())
            finally:
                textpage.close()
                page.close()
        return pages
    finally:
        doc.close()


def _extract_pages_pypdf(pdf_bytes: bytes) -> list[str]:
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    return [page.extract_text() or "" for page in reader.pages]


def extract_pdf_bytes(
    pdf_bytes: bytes,
    *,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
) -> ExtractedDocument:
    """Extract text, ANSSI metadata, and chunks from PDF bytes.

    Uses ``pypdfium2`` as the primary extractor and falls back to ``pypdf`` if
    ``pypdfium2`` fails or returns empty text across all pages.
    """
    extractor_used = "pypdfium2"
    pages: list[str]
    try:
        pages = _extract_pages_pypdfium2(pdf_bytes)
    except Exception:
        pages = _extract_pages_pypdf(pdf_bytes)
        extractor_used = "pypdf"
    else:
        if pages and not any(p.strip() for p in pages):
            try:
                fallback_pages = _extract_pages_pypdf(pdf_bytes)
                if any(p.strip() for p in fallback_pages):
                    pages = fallback_pages
                    extractor_used = "pypdf"
            except Exception:  # noqa: S110
                pass

    normalized_pages = [normalize_page_text(p) for p in pages]
    anssi_ref, doc_version = extract_document_metadata(normalized_pages)
    chunks = chunk_pages(pages, max_chunk_chars=max_chunk_chars)
    return ExtractedDocument(
        page_count=len(pages),
        anssi_ref=anssi_ref,
        doc_version=doc_version,
        extractor=extractor_used,
        chunks=tuple(chunks),
    )
