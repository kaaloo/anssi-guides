*[English](README.md) | Français*

# anssi-guides

<!-- Note de transfert ANSSI-FR : remplacer le bandeau ci-dessous par ANSSI-FR/template/modeles/chapo_README_FR.md en cas de transfert. -->

> **Projet communautaire non officiel :** Ce dépôt est une boîte à outils communautaire indépendante construite autour des guides publics de l'[ANSSI](https://cyber.gouv.fr/). Il n'est pas affilié à l'ANSSI ni endossé par elle, et est structuré pour pouvoir être transféré proprement vers l'organisation GitHub [`ANSSI-FR`](https://github.com/ANSSI-FR).

Boîte à outils autonome et multi-agents pour rechercher, consulter et citer les guides officiels de cybersécurité publiés par l'ANSSI en ligne de commande et depuis des agents IA (Gemini CLI, Antigravity, Claude Code, Codex, OpenCode) :

1. **Index plein texte SQLite FTS5 incrémental** — construit depuis l'[API canonique MesServicesCyber](https://messervices.cyber.gouv.fr/api/guides) (guides français et exceptions anglaises sans équivalent français) avec découpage par section et recommandation, et publié via un tag de GitHub Release glissant (`index-latest`).
2. **CLI de recherche sans dépendance externe** — script Python reposant uniquement sur la bibliothèque standard (`skills/anssi-guides/scripts/anssi_guides.py`, également packagé en `anssi-guides`), exécutable directement avec `python3` sans environnement virtuel.
3. **Skill d'agent portable unifiée** — skill autonome sous `skills/anssi-guides/` (`SKILL.md` + `references/` et `references/modules/`) combinant 3 modes (**recherche / référence**, **conception / conseil**, **audit de conformité d'architecture et de base de code**), une checklist de 17 domaines du socle + 4 modules conditionnels (C, Rust, CMS, IA générative/RAG/agentique) adossée à 27 guides ANSSI suivis (★) et au référentiel DINUM, les tables de valeurs chiffrées réconciliées (`valeurs-anssi.md`) et la recherche plein texte sur l'ensemble des ~133 guides ANSSI.

## Utilisation rapide (CLI et Skill d'agent)

```bash
# Exécution directe avec Python 3.11+ (bibliothèque standard uniquement, sans virtualenv)
python3 skills/anssi-guides/scripts/anssi_guides.py search "TLS 1.3"
python3 skills/anssi-guides/scripts/anssi_guides.py list --need SECURISER --limit 15
python3 skills/anssi-guides/scripts/anssi_guides.py show recommandations-securite-systeme-IA-generative-rag
python3 skills/anssi-guides/scripts/anssi_guides.py read recommandations-securite-systeme-IA-generative-rag --rec R1
python3 skills/anssi-guides/scripts/anssi_guides.py status
```

Pour installer la skill portable dans votre agent IA, copier le répertoire `skills/anssi-guides/` dans son dossier de skills (par exemple `~/.claude/skills/anssi-guides`, `~/.config/opencode/skills/anssi-guides` ou `.agents/skills/anssi-guides`).

Pour **Gemini sur le web**, télécharger `anssi-guides-skill.zip` depuis la [dernière release GitHub](https://github.com/kaaloo/anssi-guides/releases/latest) (ou la release glissante hebdomadaire [`index-latest`](https://github.com/kaaloo/anssi-guides/releases/tag/index-latest)) et l'importer directement dans Gemini. Cette archive dédiée place `SKILL.md` à la racine, ne contient que des types de fichiers pris en charge et embarque `anssi-index.json` + un script `anssi_guides.py` strictement hors ligne permettant d'exécuter les recherches sur les 133 guides sans accès réseau.

## Structure du dépôt

- `.github/` — Configuration Dependabot et workflows GitHub Actions (`quality`, `gitleaks`, `osv-scanner`, `release-please`, `release-skill-zip`, `dependabot-auto-merge`, `sync-index`).
- `private/` — Répertoire local ignoré par Git (créé à la demande) pour les sorties locales sensibles (preuves d'audit, identifiants locaux) ; jamais versionné.
- `skills/` — Skill d'agent portable (`skills/anssi-guides/`), incluant `SKILL.md`, les guides `references/`, le script CLI standard-library canonique (`scripts/anssi_guides.py`) et les listes canoniques d'identifiants (`included-english-guide-ids.json`, `tracked-guide-ids.json`).
- `src/` — Paquet Python (`anssi_guides`) exposant le point d'entrée CLI, l'outil de packaging hors ligne pour Gemini (`python -m anssi_guides.skill_package`) et le pipeline de synchronisation incrémentale et de construction de l'index SQLite FTS5 (`python -m anssi_guides.sync`).
- `tests/` — Suite de tests unitaires déterministes et hors ligne (`pytest`).

## Prérequis

- **Utilisation du CLI (utilisateurs / agents IA) :** Python `>= 3.11` (bibliothèque standard uniquement).
- **Développement et pipeline d'indexation :** Python `3.14` (`.python-version`), [`uv`](https://docs.astral.sh/uv/) `>= 0.12.0` et Go (pour le hook `pre-commit` Gitleaks).

## Installation locale (développement)

```bash
uv sync --locked --all-extras
uv run pre-commit install --install-hooks
```

## Tests, qualité et packaging

```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest -v
python3 -I skills/anssi-guides/scripts/anssi_guides.py --version
uv build
uv run pre-commit run gitleaks
```

## CI, sécurité et gestion des versions

- **Quality (`.github/workflows/quality.yml`) :** `uv sync --locked --all-extras`, lint/format Ruff, vérification de types Astral `ty`, tests `pytest`, vérification d'isolation stdlib (`python3 -I`) et test du wheel généré.
- **Gitleaks (`.github/workflows/gitleaks.yml`) :** Analyse complète de l'historique Git avec le CLI open source Gitleaks vérifié par SHA-256.
- **OSV-Scanner (`.github/workflows/osv-scanner.yml`) :** Inventaire hebdomadaire / branche principale remonté dans GitHub Code Scanning et contrôle bloquant sur les PR (`fail-on-vuln: true`).
- **Index Sync (`.github/workflows/sync-index.yml`) :** Synchronisation incrémentale hebdomadaire et manuelle publiant `anssi-index.sqlite.gz`, `manifest.json`, `SHA256SUMS` ainsi que l'archive hors ligne `anssi-guides-skill.zip` (+ `.sha256`) sur le tag glissant `index-latest` (`--latest=false`), tout en maintenant une issue unique `tracked-guide-update` lorsqu'un guide ★ évolue.
- **Délai de maturité des dépendances (7 jours) :** Appliqué à la fois dans `uv` (`exclude-newer = "1 week"` dans `pyproject.toml`, enregistré comme `exclude-newer-span = "P1W"` dans `uv.lock`) et dans `.github/dependabot.yml` (`default-days: 7`, mises à jour mineures/correctifs regroupées). `.github/workflows/dependabot-auto-merge.yml` active la fusion automatique (via le jeton GitHub App dédié afin de déclencher les vérifications post-fusion sur `main`) pour les PR Dependabot vérifiées `minor`/`patch` hors `github-actions` ; les mises à jour de workflows (`github-actions`), majeures et manuelles restent manuelles.
- **Releases de code (`.github/workflows/release-please.yml` et `.github/workflows/release-skill-zip.yml`) :** Releases sémantiques automatisées via `release-please` (base `0.1.0`, stratégie `default` avec `bump-minor-pre-major: true`, `always-update: true`) signées via un jeton GitHub App dédié. Lorsqu'une release versionnée est publiée (ou via `workflow_dispatch`), `release-skill-zip.yml` construit, valide et attache `anssi-guides-skill.zip` (+ `.sha256`) à partir du snapshot vérifié `index-latest`. L'index SQLite glissant utilise le tag séparé `index-latest` afin d'éviter toute collision avec les releases de code.

## Variables d'environnement et secrets

Voir [`.env.example`](.env.example) pour les variables d'environnement (ne jamais versionner de secrets réels) :

| Variable / Secret | Portée | Rôle |
|---|---|---|
| `ANSSI_GUIDES_INDEX_REPO` | Env. d'exécution | Surcharge le dépôt GitHub hébergeant `index-latest` (valeur par défaut centralisée dans `skills/anssi-guides/scripts/anssi_guides.py`) |
| `ANSSI_GUIDES_RELEASE_TAG` | Env. d'exécution | Surcharge le tag de release glissant de l'index (défaut : `index-latest`) |
| `ANSSI_GUIDES_CACHE_DIR` | Env. d'exécution | Surcharge le répertoire de cache local (défaut : `$XDG_CACHE_HOME/anssi-guides` ou `~/.cache/anssi-guides`) |
| `ANSSI_GUIDES_API_URL` | Env. d'exécution | Surcharge l'URL de l'API MesServicesCyber |
| `RELEASE_PLEASE_APP_ID` | Variable GitHub Actions | Client ID (ou App ID) de la GitHub App utilisée par `release-please.yml` pour signer les PR de release |
| `RELEASE_PLEASE_APP_PRIVATE_KEY` | Secret GitHub Actions | Clé privée de la GitHub App associée à `RELEASE_PLEASE_APP_ID` |

## Licence et attribution

- **Code, scripts, workflows et fichiers de la skill :** [Licence Apache 2.0](LICENSE) (voir également [NOTICE](NOTICE)).
- **Socle de checklist, tables de valeurs, gabarit de rapport et modules C/Rust/CMS :** Intègre et étend le travail open source de la DINUM / Etalab ([`etalab-ia/skills`](https://github.com/etalab-ia/skills), `securite-developpement`, licence MIT), enrichi par des guides ANSSI supplémentaires vérifiés dans l'index FTS5.
- **Contenu indexé des guides ANSSI (artefacts GitHub Releases uniquement, jamais versionnés dans Git) :** Publié par l'**ANSSI** ([cyber.gouv.fr](https://cyber.gouv.fr/) / [messervices.cyber.gouv.fr](https://messervices.cyber.gouv.fr/)) et réutilisable sous [**Licence Ouverte / Open Licence v2.0 (Etalab)**](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) (certains guides antérieurs à 2017 restent sous Licence Ouverte v1.0). Toujours se référer au PDF officiel de l'ANSSI pour la formulation faisant foi et le numéro de version.
