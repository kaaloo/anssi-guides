"""Offline unit tests for PDF extraction, ANSSI metadata parsing, and chunking."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from anssi_guides import extractor
from anssi_guides.extractor import (
    chunk_pages,
    extract_document_metadata,
    extract_pdf_bytes,
    normalize_page_text,
)


def test_normalize_and_metadata_extraction() -> None:
    raw = "ANSSI-PA-119\r\nVersion 2.1\r\nSécuri-\nsation et pro\u00ad\ntection des systèmes."
    norm = normalize_page_text(raw)
    assert "Sécurisation et protection des systèmes." in norm
    ref, version = extract_document_metadata([norm])
    assert ref == "ANSSI-PA-119"
    assert version == "v2.1"


def test_metadata_prefers_revision_table_over_licence_and_product_versions() -> None:
    pages = [
        "ANSSI-BP-031\n02/04/2021\nRECOMMANDATIONS POUR UN PARE-FEU EN VERSION 3.7.17",
        (
            "Attention\n"
            "Production originale de l'ANSSI placée sous le régime de la « Licence Ouverte\n"
            "v2.0 » publiée par la mission Etalab.\n"
            "Évolutions du document :\n"
            "VERSION DATE NATURE DES MODIFICATIONS\n"
            "1.0 27/04/2016 Version initiale\n"
            "2.0 27/12/2017 Intégration SNS v2.7.2\n"
            "3.0 02/04/2021 Intégration SNS v3.7.17\n"
            "Table des matières\n"
            "1 Préambule 4"
        ),
    ]
    ref, version = extract_document_metadata(pages)
    assert ref == "ANSSI-BP-031"
    assert version == "v3.0"


def test_metadata_handles_french_and_english_revision_tables() -> None:
    french_pages = [
        "DAT-NT-19\nNote technique",
        (
            "Évolutions du document :\n"
            "Version Date Nature des modifications\n"
            "1.0 1er octobre 2014 Version initiale\n"
            "1.1 9 octobre 2014 Corrections mineures\n"
            "Pour toute remarque :\n"
            "Contact ANSSI"
        ),
    ]
    assert extract_document_metadata(french_pages) == ("DAT-NT-19", "v1.1")

    english_pages = [
        "ANSSI-PA-120\nEnglish guide",
        (
            "Document history\n"
            "2.1 July 13, 2024 Major update\n"
            "1.0 March 2, 2021 Initial release\n"
            "Table of contents\n"
            "1 Introduction 4"
        ),
    ]
    assert extract_document_metadata(english_pages) == ("ANSSI-PA-120", "v2.1")


def test_metadata_ignores_licence_ouverte_boilerplate_and_prefers_cover_page() -> None:
    boilerplate_only = [
        "ANSSI-PA-119\nGuide ANSSI",
        (
            "Ce document est placé sous Licence Ouverte / Open Licence v2.0.\n"
            "Conformément à la Licence Ouverte v2.0, il peut être réutilisé librement."
        ),
    ]
    assert extract_document_metadata(boilerplate_only) == ("ANSSI-PA-119", "")

    cover_vs_page2 = [
        "FICHE MÉTHODE HOMOLOGATION ET ISO27001\nversion 1.0 \u2013 Mai 2025",
        "Comparaison avec Homologation version 2.1 (2025).",
    ]
    assert extract_document_metadata(cover_vs_page2) == ("", "v1.0")
    assert extract_document_metadata([]) == ("", "")


def test_chunk_pages_splits_sections_and_recommendations() -> None:
    pages = [
        "\n".join(
            [
                "1.1 Sommaire . . . . . . . . . . 4",
                "4 Recommandations",
                "Introduction générale au chapitre.",
                "R1",
                "Effectuer une analyse de risque",
                "Réaliser une analyse de risque EBIOS RM avant déploiement.",
                "R2",
                "Cloisonner les flux réseau",
                "Séparer les flux d'administration des flux utilisateurs.",
            ]
        ),
        "\n".join(
            [
                "Suite de R2 sur la deuxième page.",
                "Recommandation R12 : Journaliser les accès",
                "Centraliser les journaux sur un puits dédié.",
                "Mesure M5 : Mettre à jour les équipements",
                "Appliquer les correctifs de sécurité sans délai.",
            ]
        ),
    ]

    chunks = chunk_pages(pages)
    rec_map = {chunk.rec_id: chunk for chunk in chunks if chunk.rec_id}

    assert set(rec_map) == {"R1", "R2", "R12", "M5"}
    assert rec_map["R1"].section_heading == "R1 — Effectuer une analyse de risque"
    assert rec_map["R1"].page_start == 1
    assert rec_map["R1"].page_end == 1

    # R2 spans pages 1 and 2
    assert rec_map["R2"].page_start == 1
    assert rec_map["R2"].page_end == 2
    assert "deuxième page" in rec_map["R2"].content

    assert rec_map["R12"].page_start == 2
    assert "puits dédié" in rec_map["R12"].content
    assert rec_map["M5"].page_start == 2


def test_chunk_pages_splits_oversized_prose_with_exact_page_bounds() -> None:
    pages = [
        "1 Introduction\n\nAlpha " + ("texte " * 50),
        "Beta " + ("texte " * 50),
        "Gamma " + ("texte " * 50),
    ]
    chunks = chunk_pages(pages, max_chunk_chars=360)
    assert len(chunks) >= 3
    assert all(len(c.content) <= 360 for c in chunks)
    assert all(c.section_heading == "1 Introduction" for c in chunks)

    alpha_chunk = next(c for c in chunks if "Alpha" in c.content)
    gamma_chunk = next(c for c in chunks if "Gamma" in c.content)
    assert alpha_chunk.page_start == 1
    assert alpha_chunk.page_end == 1
    assert gamma_chunk.page_start == 3
    assert gamma_chunk.page_end == 3


def test_extract_pdf_bytes_pypdfium2_and_pypdf_fallback(
    monkeypatch: pytest.MonkeyPatch,
    make_pdf: Callable[[list[list[str]]], bytes],
) -> None:
    pdf_bytes = make_pdf(
        [
            [
                "ANSSI-PG-075",
                "Version 1.3",
                "4 Recommandations",
                "R1",
                "Activer TLS 1.3",
                "Utiliser uniquement TLS 1.2 et TLS 1.3 avec chiffrement fort.",
            ]
        ]
    )

    doc = extract_pdf_bytes(pdf_bytes)
    assert doc.extractor == "pypdfium2"
    assert doc.page_count == 1
    assert doc.anssi_ref == "ANSSI-PG-075"
    assert doc.doc_version == "v1.3"
    assert any(c.rec_id == "R1" and "TLS 1.3" in c.content for c in doc.chunks)

    # Simulate pypdfium2 failure and confirm transparent fallback to pypdf
    def boom(_pdf_bytes: bytes) -> list[str]:
        raise RuntimeError("simulated pypdfium2 failure")

    monkeypatch.setattr(extractor, "_extract_pages_pypdfium2", boom)
    fallback_doc = extract_pdf_bytes(pdf_bytes)
    assert fallback_doc.extractor == "pypdf"
    assert fallback_doc.anssi_ref == "ANSSI-PG-075"
    assert any(c.rec_id == "R1" for c in fallback_doc.chunks)
