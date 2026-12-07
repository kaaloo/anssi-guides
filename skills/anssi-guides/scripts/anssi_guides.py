#!/usr/bin/env python3
"""Stdlib-only query CLI and shared defaults for ANSSI guides.

This single module is the canonical source for repository defaults and the
runtime query CLI. It must remain 100% Python standard-library only so any AI
agent harness can execute it directly with ``python3`` without a virtualenv.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

__version__ = "0.0.0"  # x-release-please-version

# Single centralized default for the GitHub repository hosting the rolling index release.
DEFAULT_INDEX_REPO = "kaaloo/anssi-guides"
DEFAULT_RELEASE_TAG = "index-latest"
DEFAULT_API_URL = "https://messervices.cyber.gouv.fr/api/guides"

ENV_INDEX_REPO = "ANSSI_GUIDES_INDEX_REPO"
ENV_RELEASE_TAG = "ANSSI_GUIDES_RELEASE_TAG"
ENV_API_URL = "ANSSI_GUIDES_API_URL"
ENV_CACHE_DIR = "ANSSI_GUIDES_CACHE_DIR"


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entrypoint for the standalone stdlib CLI."""
    parser = build_parser()
    parser.parse_args(list(argv) if argv is not None else None)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
