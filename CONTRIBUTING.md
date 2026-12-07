# Contributing

Thank you for your interest in contributing to `anssi-guides`.

<!-- ANSSI-FR transfer note: if transferred to ANSSI-FR, replace or adapt this file according to ANSSI-FR/template/modeles/CONTRIBUTING.md. -->

## Prerequisites

- Python `>= 3.11` (development and CI target Python `3.14`)
- [`uv`](https://docs.astral.sh/uv/) `>= 0.12.0`
- Go (used by the official Gitleaks `pre-commit` hook)

## Local Setup

Install locked dependencies (including sync extras and dev tooling) and activate the `pre-commit` hooks:

```bash
uv sync --locked --all-extras
uv run pre-commit install --install-hooks
```

## Development Workflow

1. Create a topic branch from `main` (direct pushes to `main` are blocked).
2. Follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, `test:`, `ci:`, `build:`).
3. Ensure every commit is **signed and verified** on GitHub (`required_signatures` is enforced on `main`).
4. Never commit downloaded ANSSI PDFs, `.sqlite` index files, or credentials. Keep any local sensitive outputs inside the gitignored `private/` directory.
5. Keep `skills/anssi-guides/scripts/anssi_guides.py` **100% Python standard-library only** so AI agent harnesses can run it with plain `python3`.

## Running Checks Locally

```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest -v
python3 -I skills/anssi-guides/scripts/anssi_guides.py --version
uv build
uv run pre-commit run gitleaks
```

## Dependency Policy

This repository enforces a **7-day dependency release cooldown** across both `uv` (`exclude-newer = "1 week"` in `pyproject.toml`) and Dependabot (`cooldown.default-days: 7`). Security fixes are evaluated promptly; any exception to the cooldown must be documented with a reason and revisit date.

## Security Issues

Do not open public issues for security vulnerabilities. Follow [SECURITY.md](SECURITY.md).
