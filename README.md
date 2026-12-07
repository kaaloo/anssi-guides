*English | [Français](README.fr.md)*

# anssi-guides

<!-- ANSSI-FR transfer note: replace the notice block below with ANSSI-FR/template/modeles/chapo_README_EN.md upon transfer. -->

> **Community project notice:** This repository is an independent, unofficial community toolkit built around [ANSSI](https://cyber.gouv.fr/)'s publicly available guides. It is not yet endorsed by or affiliated with ANSSI, and is structured to be cleanly transferable to the [`ANSSI-FR`](https://github.com/ANSSI-FR) GitHub organization.

A self-contained, cross-harness toolkit for searching, inspecting, and citing official French cybersecurity guides published by ANSSI from the command line and AI coding agents (Gemini CLI, Antigravity, Claude Code, Codex, OpenCode):

1. **Incremental SQLite FTS5 full-text index** *(in progress)* — built from the canonical [MesServicesCyber API](https://messervices.cyber.gouv.fr/api/guides) (French guides plus explicit English-without-French-equivalent exceptions) and published via a rolling GitHub Release tag (`index-latest`).
2. **Stdlib-only query CLI** — single-file Python standard-library CLI (`skills/anssi-guides/scripts/anssi_guides.py`, also packaged as `anssi-guides`) that runs directly with plain `python3` and zero third-party runtime dependencies.
3. **Portable Agent Skill** *(in progress)* — self-contained skill under `skills/anssi-guides/` with progressive-disclosure playbooks for catalogue Q&A, architecture/infrastructure review, code/configuration review, and governance/risk analysis.

## Repository Structure

- `.github/` — Dependabot configuration and GitHub Actions workflows (`quality`, `gitleaks`, `osv-scanner`, `release-please`, `dependabot-auto-merge`).
- `private/` — Gitignored local directory (created on demand) for sensitive local outputs such as audit evidence or local scratch credentials; never committed.
- `skills/` — Portable Agent Skill bundle (`skills/anssi-guides/`), including the canonical stdlib-only CLI (`scripts/anssi_guides.py`) and canonical guide ID lists (`included-english-guide-ids.json`, `tracked-guide-ids.json`).
- `src/` — Python package (`anssi_guides`) bundling the CLI entrypoint and (in follow-up PRs) the incremental sync and SQLite FTS5 index builder.
- `tests/` — Offline deterministic pytest test suite.

## Prerequisites

- **Runtime CLI (end users / AI agents):** Python `>= 3.11` (standard library only).
- **Development & index pipeline:** Python `3.14` (`.python-version`), [`uv`](https://docs.astral.sh/uv/) `>= 0.12.0`, and Go (for the Gitleaks `pre-commit` hook).

## Development Setup

```bash
uv sync --locked --all-extras
uv run pre-commit install --install-hooks
```

## Tests, Lint, Typecheck, and Build

```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest -v
python3 -I skills/anssi-guides/scripts/anssi_guides.py --version
uv build
uv run pre-commit run gitleaks
```

## CI, Security & Release Automation

- **Quality (`.github/workflows/quality.yml`):** Locked `uv sync`, Ruff lint and format checks, Astral `ty` typecheck, pytest, isolated stdlib verification (`python3 -I`), and wheel build smoke test on PRs and pushes to `main`.
- **Gitleaks (`.github/workflows/gitleaks.yml`):** Full-history secret scan using the open-source Gitleaks CLI verified by SHA-256.
- **OSV-Scanner (`.github/workflows/osv-scanner.yml`):** Weekly/default-branch vulnerability inventory reported to GitHub Code Scanning plus a blocking PR differential scan (`fail-on-vuln: true`).
- **Dependency cooldown:** Enforced in both `uv` (`exclude-newer = "1 week"` in `pyproject.toml`, recorded as `exclude-newer-span = "P1W"` in `uv.lock`) and `.github/dependabot.yml` (`default-days: 7`, weekly grouped minor/patch updates). `.github/workflows/dependabot-auto-merge.yml` enables auto-merge (via the scoped GitHub App token so post-merge `main` checks run) for verified Dependabot `minor`/`patch` PRs outside `github-actions`; workflow (`github-actions`), major, and manual PRs remain manual.
- **Code releases (`.github/workflows/release-please.yml`):** Automated semantic releases via `release-please` (`0.1.0` baseline, `default` versioning with `bump-minor-pre-major: true`, `always-update: true`), signed via a scoped GitHub App token. Rolling SQLite index artifacts use the separate `index-latest` tag so code releases and data releases never collide.

## Environment Variables & Secrets

See [`.env.example`](.env.example) for runtime environment variables (never commit real secrets):

| Variable / Secret | Scope | Purpose |
|---|---|---|
| `ANSSI_GUIDES_INDEX_REPO` | Runtime env | Override the GitHub repo slug hosting `index-latest` (default defined once in `skills/anssi-guides/scripts/anssi_guides.py`) |
| `ANSSI_GUIDES_RELEASE_TAG` | Runtime env | Override the rolling index release tag (default: `index-latest`) |
| `ANSSI_GUIDES_CACHE_DIR` | Runtime env | Override local index cache path (defaults to `$XDG_CACHE_HOME/anssi-guides` or `~/.cache/anssi-guides`) |
| `ANSSI_GUIDES_API_URL` | Runtime env | Override the MesServicesCyber API URL |
| `RELEASE_PLEASE_APP_ID` | GitHub Actions variable | GitHub App Client ID (or App ID) used by `release-please.yml` to create signed release PRs |
| `RELEASE_PLEASE_APP_PRIVATE_KEY` | GitHub Actions secret | GitHub App private key paired with `RELEASE_PLEASE_APP_ID` |

## Licensing & Attribution

- **Code, scripts, workflows, and Agent Skill files:** [Apache License 2.0](LICENSE) (see also [NOTICE](NOTICE)).
- **Indexed ANSSI guide content (GitHub Release artifacts only, never committed to git):** Published by **ANSSI** ([cyber.gouv.fr](https://cyber.gouv.fr/) / [messervices.cyber.gouv.fr](https://messervices.cyber.gouv.fr/)) and reusable under [**Licence Ouverte / Open Licence v2.0 (Etalab)**](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) (certain pre-2017 guides remain under Licence Ouverte v1.0). Always refer to the official ANSSI PDF for authoritative text and document version.
