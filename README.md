*English | [Français](README.fr.md)*

# anssi-guides

<!-- ANSSI-FR transfer note: replace the notice block below with ANSSI-FR/template/modeles/chapo_README_EN.md upon transfer. -->

> **Community project notice:** This repository is an independent, unofficial community toolkit built around [ANSSI](https://cyber.gouv.fr/)'s publicly available guides. It is not yet endorsed by or affiliated with ANSSI, and is structured to be cleanly transferable to the [`ANSSI-FR`](https://github.com/ANSSI-FR) GitHub organization.

A self-contained, cross-harness toolkit for searching, inspecting, and citing official French cybersecurity guides published by ANSSI from the command line and AI coding agents (Gemini CLI, Antigravity, Claude Code, Codex, OpenCode):

1. **Incremental SQLite FTS5 full-text index** — built from the canonical [MesServicesCyber API](https://messervices.cyber.gouv.fr/api/guides) (French guides plus explicit English-without-French-equivalent exceptions) with section/recommendation-aware sub-page chunking and published via a rolling GitHub Release tag (`index-latest`).
2. **Stdlib-only query CLI** — single-file Python standard-library CLI (`skills/anssi-guides/scripts/anssi_guides.py`, also packaged as `anssi-guides`) that runs directly with plain `python3` and zero third-party runtime dependencies.
3. **Unified Portable Agent Skill** — self-contained skill under `skills/anssi-guides/` (`SKILL.md` + progressive-disclosure `references/` and `references/modules/`) combining 3 modes (**search/reference**, **architecture & coding advice**, and **codebase/architecture compliance audit**), a 17-domain security checklist + 4 conditional modules (C, Rust, CMS, Generative AI/RAG/Agentic) backed by 27 tracked ANSSI guides (★) and DINUM best practices, reconciled numeric reference tables (`valeurs-anssi.md`), and live full-text lookup across all ~133 ANSSI guides.

## Quick Usage (CLI & Agent Skill)

```bash
# Run directly with stdlib Python 3.11+ (no virtualenv required)
python3 skills/anssi-guides/scripts/anssi_guides.py search "TLS 1.3"
python3 skills/anssi-guides/scripts/anssi_guides.py list --need SECURISER --limit 15
python3 skills/anssi-guides/scripts/anssi_guides.py show recommandations-securite-systeme-IA-generative-rag
python3 skills/anssi-guides/scripts/anssi_guides.py read recommandations-securite-systeme-IA-generative-rag --rec R1
python3 skills/anssi-guides/scripts/anssi_guides.py status
```

To install the portable Agent Skill into your AI coding harness, copy `skills/anssi-guides/` into your harness's skills directory (for example `~/.claude/skills/anssi-guides`, `~/.config/opencode/skills/anssi-guides`, or your workspace `.agents/skills/anssi-guides`).

For **Gemini on the web**, download `anssi-guides-skill.zip` from the [latest GitHub Release](https://github.com/kaaloo/anssi-guides/releases/latest) (or the weekly rolling [`index-latest`](https://github.com/kaaloo/anssi-guides/releases/tag/index-latest) release) and upload it directly in Gemini's skill importer. That dedicated archive places `SKILL.md` at the root, keeps only supported file types, and bundles a strictly offline `anssi-index.json` + network-free `anssi_guides.py` so all 133-guide search/show/read commands work without internet access.

## Repository Structure

- `.github/` — Dependabot configuration and GitHub Actions workflows (`quality`, `gitleaks`, `osv-scanner`, `release-please`, `release-skill-zip`, `dependabot-auto-merge`, `sync-index`).
- `private/` — Gitignored local directory (created on demand) for sensitive local outputs such as audit evidence or local scratch credentials; never committed.
- `skills/` — Portable Agent Skill bundle (`skills/anssi-guides/`), including `SKILL.md`, progressive-disclosure `references/` playbooks, the canonical stdlib-only CLI (`scripts/anssi_guides.py`), and canonical guide ID lists (`included-english-guide-ids.json`, `tracked-guide-ids.json`).
- `src/` — Python package (`anssi_guides`) bundling the CLI entrypoint, the Gemini offline skill packager (`python -m anssi_guides.skill_package`), and the incremental sync and SQLite FTS5 index builder (`python -m anssi_guides.sync`).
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
- **Index Sync (`.github/workflows/sync-index.yml`):** Weekly and manual incremental sync publishing `anssi-index.sqlite.gz`, `manifest.json`, `SHA256SUMS`, and the refreshed offline `anssi-guides-skill.zip` (+ `.sha256`) to rolling tag `index-latest` (`--latest=false`), while maintaining a single rolling `tracked-guide-update` issue when a ★ guide changes.
- **Dependency cooldown:** Enforced in both `uv` (`exclude-newer = "1 week"` in `pyproject.toml`, recorded as `exclude-newer-span = "P1W"` in `uv.lock`) and `.github/dependabot.yml` (`default-days: 7`, weekly grouped minor/patch updates). `.github/workflows/dependabot-auto-merge.yml` enables auto-merge (via the scoped GitHub App token so post-merge `main` checks run) for verified Dependabot `minor`/`patch` PRs outside `github-actions`; workflow (`github-actions`), major, and manual PRs remain manual.
- **Code releases (`.github/workflows/release-please.yml` & `.github/workflows/release-skill-zip.yml`):** Automated semantic releases via `release-please` (`0.1.0` baseline, `default` versioning with `bump-minor-pre-major: true`, `always-update: true`), signed via a scoped GitHub App token. Whenever a versioned release is published (or triggered manually via `workflow_dispatch`), `release-skill-zip.yml` builds, validates, and attaches `anssi-guides-skill.zip` (+ `.sha256`) using the verified `index-latest` snapshot. Rolling SQLite index artifacts use the separate `index-latest` tag so code releases and data releases never collide.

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
- **Base security checklist, numeric tables, audit template, and C/Rust/CMS modules:** Incorporates and extends material from DINUM / Etalab's [`etalab-ia/skills`](https://github.com/etalab-ia/skills) (`securite-developpement`, MIT License), augmented with additional ANSSI guides verified against the live FTS5 index.
- **Indexed ANSSI guide content (GitHub Release artifacts only, never committed to git):** Published by **ANSSI** ([cyber.gouv.fr](https://cyber.gouv.fr/) / [messervices.cyber.gouv.fr](https://messervices.cyber.gouv.fr/)) and reusable under [**Licence Ouverte / Open Licence v2.0 (Etalab)**](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) (certain pre-2017 guides remain under Licence Ouverte v1.0). Always refer to the official ANSSI PDF for authoritative text and document version.
