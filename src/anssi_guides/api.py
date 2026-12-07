"""Client and validator for the canonical ANSSI MesServicesCyber guides API."""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

from anssi_guides._query_loader import resolve_data_file

GUIDE_WEB_BASE_URL = "https://messervices.cyber.gouv.fr/guides"
DEFAULT_API_TIMEOUT_SECONDS = 30.0
DEFAULT_USER_AGENT = "anssi-guides-sync/0.1 (+https://github.com/kaaloo/anssi-guides)"

_WHITESPACE_RE = re.compile(r"[ \t\f\v]+")
_NEWLINES_RE = re.compile(r"\n{3,}")


class ApiValidationError(ValueError):
    """Raised when the MesServicesCyber API payload violates expected invariants."""


@dataclass(frozen=True, slots=True)
class GuideDocumentRef:
    """Reference to a single downloadable document attached to a guide."""

    libelle: str
    url: str
    filename: str
    extension: str

    @property
    def is_pdf(self) -> bool:
        """Return True when the document URL points to a PDF file."""
        return self.extension == ".pdf"


@dataclass(frozen=True, slots=True)
class GuideRecord:
    """Validated metadata for one ANSSI guide from MesServicesCyber."""

    id: str
    nom: str
    description: str
    description_html: str
    langue: str
    date_mise_a_jour: str
    thematique: str
    collections: tuple[str, ...]
    besoins: tuple[str, ...]
    is_tracked: bool
    url: str
    lien_court: str
    documents: tuple[GuideDocumentRef, ...]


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
        joined = "\n".join(lines)
        return _NEWLINES_RE.sub("\n\n", joined).strip()


def html_to_text(value: str) -> str:
    """Convert an HTML fragment into clean plain text."""
    if not value:
        return ""
    parser = _HtmlTextExtractor()
    parser.feed(value)
    parser.close()
    return parser.get_text()


def clean_inline_text(value: str) -> str:
    """Unescape HTML entities and collapse whitespace for titles and labels."""
    return _WHITESPACE_RE.sub(
        " ", html.unescape(value).replace("\r", " ").replace("\n", " ")
    ).strip()


def load_id_list(filename: str) -> list[str]:
    """Load and validate a canonical JSON array of unique non-empty guide IDs."""
    path = resolve_data_file(filename)
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not all(isinstance(item, str) and item.strip() for item in raw):
        raise ApiValidationError(f"{filename} must be a JSON array of non-empty strings")
    if len(raw) != len(set(raw)):
        raise ApiValidationError(f"{filename} contains duplicate guide IDs")
    return raw


def _validate_https_url(url: str, context: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ApiValidationError(f"Expected https URL for {context}, got {url!r}")
    return url


def _parse_document_ref(raw_doc: Any, guide_id: str) -> GuideDocumentRef:
    if not isinstance(raw_doc, dict):
        raise ApiValidationError(f"Guide {guide_id!r} contains a non-object document entry")
    raw_url = raw_doc.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise ApiValidationError(f"Guide {guide_id!r} contains a document with missing URL")
    url = _validate_https_url(raw_url.strip(), f"document in guide {guide_id!r}")
    raw_label = raw_doc.get("libelle")
    label = clean_inline_text(raw_label) if isinstance(raw_label, str) else ""
    parsed_path = Path(unquote(urlparse(url).path))
    filename = parsed_path.name or "document"
    extension = parsed_path.suffix.lower()
    return GuideDocumentRef(
        libelle=label or filename,
        url=url,
        filename=filename,
        extension=extension,
    )


def _require_non_empty_str(entry: dict[str, Any], key: str, context: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ApiValidationError(f"Missing or invalid {key!r} in {context}")
    return value.strip()


def _require_str_list(entry: dict[str, Any], key: str, context: str) -> tuple[str, ...]:
    value = entry.get(key)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ApiValidationError(f"Missing or invalid list {key!r} in {context}")
    return tuple(clean_inline_text(item) for item in value if item.strip())


def parse_api_guides(
    payload: Any,
    *,
    included_english_ids: list[str] | None = None,
    tracked_ids: list[str] | None = None,
) -> list[GuideRecord]:
    """Validate and filter raw MesServicesCyber API JSON into GuideRecord entries.

    Retains all French guides (``langue == "FR"``) plus explicitly declared
    English-without-French-equivalent exceptions, and checks that all tracked
    ``securite-developpement`` guide IDs remain present.
    """
    if not isinstance(payload, list):
        raise ApiValidationError("MesServicesCyber API payload must be a JSON array")

    english_allowlist = (
        included_english_ids
        if included_english_ids is not None
        else load_id_list("included-english-guide-ids.json")
    )
    tracked_list = (
        tracked_ids if tracked_ids is not None else load_id_list("tracked-guide-ids.json")
    )
    english_set = set(english_allowlist)
    tracked_set = set(tracked_list)

    selected: list[GuideRecord] = []
    seen_ids: set[str] = set()
    seen_english_ids: set[str] = set()
    french_count = 0

    for idx, item in enumerate(payload):
        if not isinstance(item, dict):
            raise ApiValidationError(f"API entry at index {idx} is not a JSON object")
        guide_id = item.get("id")
        langue = item.get("langue")
        if not isinstance(guide_id, str) or not guide_id.strip():
            continue
        guide_id = guide_id.strip()
        if langue != "FR" and guide_id not in english_set:
            continue

        if guide_id in seen_ids:
            raise ApiValidationError(f"Duplicate guide ID in API payload: {guide_id!r}")
        seen_ids.add(guide_id)

        if langue == "FR":
            french_count += 1
        elif langue == "EN":
            seen_english_ids.add(guide_id)

        context = f"guide {guide_id!r}"
        nom = clean_inline_text(_require_non_empty_str(item, "nom", context))
        date_maj = _require_non_empty_str(item, "dateMiseAJour", context)
        collections = _require_str_list(item, "collections", context)
        besoins = _require_str_list(item, "besoins", context)

        raw_docs = item.get("documents")
        if not isinstance(raw_docs, list):
            raise ApiValidationError(f"Missing or invalid 'documents' list in {context}")
        docs = tuple(_parse_document_ref(raw_doc, guide_id) for raw_doc in raw_docs)

        raw_desc = item.get("description")
        desc_html = raw_desc if isinstance(raw_desc, str) else ""
        desc_text = html_to_text(desc_html)

        raw_theme = item.get("thematique")
        thematique = clean_inline_text(raw_theme) if isinstance(raw_theme, str) else ""

        raw_short = item.get("lienCourt")
        lien_court = raw_short.strip() if isinstance(raw_short, str) else ""

        selected.append(
            GuideRecord(
                id=guide_id,
                nom=nom,
                description=desc_text,
                description_html=desc_html,
                langue=str(langue),
                date_mise_a_jour=date_maj,
                thematique=thematique,
                collections=collections,
                besoins=besoins,
                is_tracked=guide_id in tracked_set,
                url=f"{GUIDE_WEB_BASE_URL}/{guide_id}",
                lien_court=lien_court,
                documents=docs,
            )
        )

    if french_count == 0:
        raise ApiValidationError("API payload contained zero French guides")

    missing_english = sorted(english_set - seen_english_ids)
    if missing_english:
        raise ApiValidationError(
            "Declared English-only exception IDs missing from API: " + ", ".join(missing_english)
        )

    missing_tracked = sorted(tracked_set - seen_ids)
    if missing_tracked:
        raise ApiValidationError(
            "Tracked securite-developpement guide IDs missing from API: "
            + ", ".join(missing_tracked)
        )

    selected.sort(key=lambda g: (g.date_mise_a_jour, g.nom), reverse=True)
    return selected


def fetch_api_guides(
    api_url: str,
    *,
    client: httpx.Client | None = None,
    timeout: float = DEFAULT_API_TIMEOUT_SECONDS,
    included_english_ids: list[str] | None = None,
    tracked_ids: list[str] | None = None,
) -> list[GuideRecord]:
    """Fetch, validate, and filter ANSSI guides from the MesServicesCyber API."""
    _validate_https_url(api_url, "MesServicesCyber API")
    if client is not None:
        response = client.get(api_url, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    else:
        with httpx.Client(
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
            timeout=timeout,
        ) as owned_client:
            response = owned_client.get(api_url)
            response.raise_for_status()
            payload = response.json()

    return parse_api_guides(
        payload,
        included_english_ids=included_english_ids,
        tracked_ids=tracked_ids,
    )
