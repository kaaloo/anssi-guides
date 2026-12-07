"""Package CLI entrypoint delegating to the canonical stdlib query module."""

from __future__ import annotations

from collections.abc import Sequence

from anssi_guides._query_loader import load_query_cli


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``anssi-guides`` CLI."""
    return load_query_cli().main(argv)
