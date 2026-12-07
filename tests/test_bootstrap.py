"""Bootstrap verification tests for package wiring, stdlib isolation, and data files."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import anssi_guides
from anssi_guides._query_loader import load_query_cli, resolve_data_file

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_SCRIPT = REPO_ROOT / "skills" / "anssi-guides" / "scripts" / "anssi_guides.py"


def test_version_consistency() -> None:
    pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, flags=re.MULTILINE)
    assert match is not None
    expected = match.group(1)
    manifest = json.loads((REPO_ROOT / ".release-please-manifest.json").read_text(encoding="utf-8"))
    uv_lock = tomllib.loads((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    root_packages = [pkg for pkg in uv_lock["package"] if pkg["name"] == "anssi-guides"]
    query_cli = load_query_cli()

    assert len(root_packages) == 1
    assert root_packages[0]["version"] == expected
    assert anssi_guides.__version__ == expected
    assert query_cli.__version__ == expected
    assert manifest["."] == expected


def test_index_repo_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANSSI_GUIDES_INDEX_REPO", raising=False)
    assert anssi_guides.resolve_index_repo() == anssi_guides.DEFAULT_INDEX_REPO

    monkeypatch.setenv("ANSSI_GUIDES_INDEX_REPO", "ANSSI-FR/anssi-guides")
    assert anssi_guides.resolve_index_repo() == "ANSSI-FR/anssi-guides"


def test_canonical_guide_id_lists() -> None:
    english_ids = json.loads(
        resolve_data_file("included-english-guide-ids.json").read_text(encoding="utf-8")
    )
    tracked_ids = json.loads(
        resolve_data_file("tracked-guide-ids.json").read_text(encoding="utf-8")
    )

    assert english_ids == ["ANSSI-views-on-crypto-agility"]
    assert len(tracked_ids) == 27
    assert len(tracked_ids) == len(set(tracked_ids))


def test_skill_script_runs_isolated_stdlib_only() -> None:
    result = subprocess.run(
        [sys.executable, "-I", str(SKILL_SCRIPT), "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"anssi-guides {anssi_guides.__version__}" in result.stdout
