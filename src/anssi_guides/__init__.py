"""ANSSI guides SQLite FTS5 index builder, stdlib CLI, and Agent Skill toolkit."""

from __future__ import annotations

from anssi_guides._query_loader import load_query_cli, resolve_data_file

__version__ = "0.1.0"

_query_cli = load_query_cli()

DEFAULT_INDEX_REPO: str = _query_cli.DEFAULT_INDEX_REPO
DEFAULT_RELEASE_TAG: str = _query_cli.DEFAULT_RELEASE_TAG
DEFAULT_API_URL: str = _query_cli.DEFAULT_API_URL
resolve_index_repo = _query_cli.resolve_index_repo
resolve_release_tag = _query_cli.resolve_release_tag
resolve_api_url = _query_cli.resolve_api_url

__all__ = [
    "DEFAULT_API_URL",
    "DEFAULT_INDEX_REPO",
    "DEFAULT_RELEASE_TAG",
    "__version__",
    "load_query_cli",
    "resolve_api_url",
    "resolve_data_file",
    "resolve_index_repo",
    "resolve_release_tag",
]
