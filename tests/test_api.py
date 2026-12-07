"""Offline unit tests for MesServicesCyber API parsing and validation."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from anssi_guides.api import (
    ApiValidationError,
    clean_inline_text,
    fetch_api_guides,
    html_to_text,
    parse_api_guides,
)


def _sample_guide(
    guide_id: str = "guide-tls",
    *,
    nom: str = "Recommandations de sécurité relatives à TLS",
    langue: str = "FR",
    date: str = "2026-05-01T00:00:00.000Z",
    docs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": guide_id,
        "nom": nom,
        "description": (
            "<p>Guide sur <strong>TLS 1.3</strong> &amp; chiffrement.</p><ul><li>Point A</li></ul>"
        ),
        "langue": langue,
        "dateMiseAJour": date,
        "thematique": "Cryptographie",
        "collections": ["Recommandations"],
        "besoins": ["SECURISER"],
        "lienCourt": f"https://cyber.gouv.fr/{guide_id}",
        "documents": docs
        if docs is not None
        else [
            {
                "libelle": "Guide d&#039;application TLS",
                "url": f"https://messervices.cyber.gouv.fr/documents-guides/{guide_id}.pdf",
            }
        ],
    }


def test_html_and_inline_cleaning() -> None:
    text = html_to_text("<p>Bonjour&nbsp;l&#039;ANSSI</p><ul><li>Item 1</li><li>Item 2</li></ul>")
    assert "Bonjour\xa0l'ANSSI" in text or "Bonjour l'ANSSI" in text
    assert "- Item 1" in text
    assert "- Item 2" in text
    assert clean_inline_text("Systèmes d&#039;information\n  sensibles") == (
        "Systèmes d'information sensibles"
    )


def test_parse_api_guides_filters_languages_and_flags_tracked() -> None:
    payload = [
        _sample_guide("guide-fr-1", date="2026-06-01T00:00:00.000Z"),
        _sample_guide("guide-en-allowed", nom="Crypto Agility", langue="EN"),
        _sample_guide("guide-en-excluded", nom="English Translation", langue="EN"),
    ]

    guides = parse_api_guides(
        payload,
        included_english_ids=["guide-en-allowed"],
        tracked_ids=["guide-fr-1"],
    )

    assert [g.id for g in guides] == ["guide-fr-1", "guide-en-allowed"]
    assert guides[0].is_tracked is True
    assert guides[1].is_tracked is False
    assert guides[0].documents[0].libelle == "Guide d'application TLS"
    assert guides[0].documents[0].is_pdf is True
    assert "TLS 1.3 & chiffrement." in guides[0].description


def test_parse_api_guides_rejects_invalid_invariants() -> None:
    with pytest.raises(ApiValidationError, match="JSON array"):
        parse_api_guides({}, included_english_ids=[], tracked_ids=[])

    with pytest.raises(ApiValidationError, match="Duplicate guide ID"):
        parse_api_guides(
            [_sample_guide("dup"), _sample_guide("dup")],
            included_english_ids=[],
            tracked_ids=["dup"],
        )

    with pytest.raises(ApiValidationError, match="zero French guides"):
        parse_api_guides(
            [_sample_guide("en-only", langue="EN")],
            included_english_ids=["en-only"],
            tracked_ids=[],
        )

    with pytest.raises(ApiValidationError, match="English-only exception"):
        parse_api_guides(
            [_sample_guide("fr-1")],
            included_english_ids=["missing-en"],
            tracked_ids=["fr-1"],
        )

    with pytest.raises(ApiValidationError, match="Tracked securite-developpement"):
        parse_api_guides(
            [_sample_guide("fr-1")],
            included_english_ids=[],
            tracked_ids=["missing-tracked"],
        )

    bad_url = _sample_guide(
        "fr-1",
        docs=[{"libelle": "HTTP", "url": "http://example.com/guide.pdf"}],
    )
    with pytest.raises(ApiValidationError, match="https URL"):
        parse_api_guides([bad_url], included_english_ids=[], tracked_ids=[])


def test_fetch_api_guides_with_mock_transport() -> None:
    payload = [_sample_guide("guide-a")]

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://messervices.cyber.gouv.fr/api/guides"
        return httpx.Response(
            200,
            content=json.dumps(payload).encode("utf-8"),
            headers={"content-type": "application/json"},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        guides = fetch_api_guides(
            "https://messervices.cyber.gouv.fr/api/guides",
            client=client,
            included_english_ids=[],
            tracked_ids=["guide-a"],
        )

    assert len(guides) == 1
    assert guides[0].id == "guide-a"
    assert guides[0].is_tracked is True
