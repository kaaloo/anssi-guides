"""Loader bridging editable repo checkouts and wheel-bundled skill scripts/data."""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Protocol, cast


class QueryCliModule(Protocol):
    """Typed interface exported by the canonical stdlib query CLI module."""

    __version__: str
    DEFAULT_INDEX_REPO: str
    DEFAULT_RELEASE_TAG: str
    DEFAULT_API_URL: str
    ENV_INDEX_REPO: str
    ENV_RELEASE_TAG: str
    ENV_API_URL: str
    ENV_CACHE_DIR: str

    def resolve_index_repo(self) -> str: ...
    def resolve_release_tag(self) -> str: ...
    def resolve_api_url(self) -> str: ...
    def main(self, argv: Sequence[str] | None = None) -> int: ...


def _repo_skill_scripts_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "skills" / "anssi-guides" / "scripts"


def _package_data_dir() -> Path:
    return Path(__file__).resolve().parent / "data"


@lru_cache(maxsize=1)
def load_query_cli() -> QueryCliModule:
    """Load the canonical stdlib query CLI without duplicating source files in git."""
    repo_script = _repo_skill_scripts_dir() / "anssi_guides.py"
    if repo_script.is_file():
        module_name = "anssi_guides._skill_query_cli"
        spec = importlib.util.spec_from_file_location(module_name, repo_script)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load query CLI from {repo_script}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return cast(QueryCliModule, module)

    return cast(QueryCliModule, importlib.import_module("anssi_guides._query_cli"))


def resolve_data_file(filename: str) -> Path:
    """Locate a canonical JSON list in either a repo checkout or an installed wheel."""
    repo_candidate = _repo_skill_scripts_dir() / filename
    if repo_candidate.is_file():
        return repo_candidate

    packaged_candidate = _package_data_dir() / filename
    if packaged_candidate.is_file():
        return packaged_candidate

    raise FileNotFoundError(
        f"Data file {filename!r} not found in {repo_candidate} or {packaged_candidate}"
    )
