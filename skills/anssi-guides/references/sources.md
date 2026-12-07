# Sources — les 27 guides ANSSI suivis dans la checklist

Table de traçabilité des règles de [`checklist.md`](checklist.md) et des [`modules/`](modules/). Chaque règle porte entre crochets un identifiant qui se résout ici.

Les 14 domaines de base, [`valeurs-anssi.md`](valeurs-anssi.md), [`rapport.md`](rapport.md), [`findings-schema.json`](findings-schema.json) et les modules C / Rust / CMS intègrent et étendent le travail open source de la **DINUM / Etalab** ([`etalab-ia/skills`](https://github.com/etalab-ia/skills), skill `securite-developpement`, licence **MIT**), enrichi par 14 guides ANSSI supplémentaires vérifiés directement dans l'index plein texte SQLite FTS5 de `kaaloo/anssi-guides` (**vérification : 2026-12-07**).

Tous les 27 identifiants MesServicesCyber ci-dessous sont surveillés automatiquement chaque semaine via [`scripts/tracked-guide-ids.json`](../scripts/tracked-guide-ids.json) et le workflow `sync-index.yml` (notification automatique par issue GitHub `tracked-guide-update` en cas de révision ANSSI).

---

## Conventions de citation

| Forme | Signification |
|-------|---------------|
| `[TLS R7]`, `[DOCKER R8]`, `[OIDC R10]`, `[RAG R8]` | Recommandation numérotée d'un guide ANSSI, citée par son identifiant exact |
| `[TLS R7-]`, `[DOCKER R8-]` | **Alternative dégradée** — niveau de sécurité moindre, à n'utiliser que si la recommandation nominale est hors d'atteinte |
| `[LOG R26+]`, `[RAG R3+]` | **Alternative renforcée** — au-delà de l'exigence nominale |
| `[ESS-BDD]`, `[ESS-IDOR]`, `[ESS-IA-AGENTIQUE]` | « Essentiel » de l'ANSSI : ces fiches courtes **ne numérotent pas** leurs recommandations ; le libellé exact fait foi |
| `[ESS-CMS 3]` | Idem, avec repère de position DINUM — le chiffre n'est pas de l'ANSSI |
| `[C RÈGLE 168]` | Guide C : numérotation globale 1–181 avec le type imprimé (`RÈGLE`, `RECOMMANDATION`, `BONNE PRATIQUE`) |
| `[DINUM]` | **Bonne pratique issue du référentiel DINUM sans équivalent dans les guides ANSSI.** Ne jamais la présenter comme une exigence de l'ANSSI |

> **Règle d'or.** Un identifiant ne s'invente pas. Pour lire le texte exact d'une recommandation avant de la citer : `python3 scripts/anssi_guides.py read <guide_id> --rec <ID>`.

---

## Table de correspondance des 27 guides suivis (★)

| Préfixe | Guide ANSSI (`guide_id` MesServicesCyber) | Réf. / Version | Domaines / Modules |
|---------|-------------------------------------------|----------------|--------------------|
| `HYGIENE M<n>` | *Guide d'hygiène informatique (42 mesures)* (`guide-dhygiene-informatique`) | v2.0 (2017) | 1, 3, 4, 6, 7, 9, 12, 13, 14 |
| `WEB R<n>` | *Sécurisation des sites web* (`securiser-un-site-web`) | `ANSSI-PA-009` v2.0 (2021) | 1, 5, 6, 8 |
| `MFA R<n>` | *Authentification multifacteur et mots de passe* (`recommandations-relatives-lauthentification-multifacteur-et-aux-mots-de-passe`) | `ANSSI-PG-078` v2.0 (2021) | 4 |
| `CRYPTO R<n>` | *Guide de sélection d'algorithmes cryptographiques* (`mecanismes-cryptographiques`) | `ANSSI-PA-079` v1.0 (2021) | 2 |
| `CRYPTO-DIM` | *Choix et dimensionnement des mécanismes cryptographiques* (`mecanismes-cryptographiques`) | `ANSSI-PG-083` **v3.00** (2026) | 1, 2 |
| `TLS R<n>` | *Recommandations de sécurité relatives à TLS* (`recommandations-de-securite-relatives-tls`) | `SDE-NT-35` v1.2 (2020) | 1, 2 |
| `PQC-TLS` | *Transition post-quantique de TLS 1.3* (`Transition-post-quantique-protocole-TLS-1-3`) | v1.0 (2026) | 1, 2 |
| `LOG R<n>` | *Architecture d'un système de journalisation* (`recommandations-de-securite-pour-larchitecture-dun-systeme-de-journalisation`) | `ANSSI-PA-012` v2.0 (2022) | 7 |
| `CLOIS R<n>` | *Mise en place de cloisonnement système* (`recommandations-pour-la-mise-en-place-de-cloisonnement-systeme`) | `ANSSI-PG-040` v1.0 (2017) | 5, 9, 10 |
| `DOCKER R<n>` | *Déploiement de conteneurs Docker* (`recommandations-de-securite-relatives-au-deploiement-de-conteneurs-docker`) | v1.0 (2020) | 10 |
| `ESS-DEVSECOPS` | *Les Essentiels — DevSecOps* (`devsecops`) | v1.0 (2024) | 3, 4, 6, 9, 10, 11 |
| `ESS-BDD` | *Les Essentiels — Bases de données relationnelles* (`bases-de-donnees-relationnelles`) | v1.0 (2025) | 5, 13 |
| `ESS-IDOR` | *Les Essentiels — Se protéger des failles de type IDOR* (`essentiels-idor`) | v1.0 (2026) | 5, 7, 8, 11, 14 |
| `ESS-LIBRE` | *Les Essentiels — Sélection d'un logiciel libre* (`selection-dun-logiciel-libre`) | v1.0 (2025) | 6 |
| `ESS-CMS` | *Les Essentiels — Mise en œuvre sécurisée d'un CMS* (`mise-en-oeuvre-securisee-dun-cms`) | v1.1 (2023) | Module CMS |
| `SAUV R<n>` | *Fondamentaux — Sauvegarde des systèmes d'information* (`fondamentaux-sauvegarde-systemes-dinformation`) | `ANSSI-BP-100` v1.1 (2023) | 13, 17 |
| `ESS-SAUV` | *Les Essentiels — Sauvegarde des systèmes d'information* (`sauvegarde-des-systemes-dinformation`) | v1.1 (2023) | 13 |
| `ESS-ARCHI` | *Les Essentiels — Architecture sécurisée de SI* (`architecture-securisee-de-si`) | v1.0 (2025) | 15 |
| `ZERO-TRUST` | *Modèle Zero Trust* (`zero-trust`) | `ANSSI-PA-111` v1.0 (2025) | 15 |
| `INTERCO R<n>` | *Interconnexion d'un SI à Internet* (`recommandations-relatives-linterconnexion-dun-si-internet`) | `ANSSI-PA-066` v3.0 (2020) | 15 |
| `ADMIN R<n>` | *Administration sécurisée des SI* (`recommandations-relatives-ladministration-securisee-des-si`) | `ANSSI-PA-022` v3.0 (2021) | 15 |
| `OIDC R<n>` | *Sécurisation de la mise en œuvre du protocole OpenID Connect* (`recommandations-pour-la-securisation-de-la-mise-en-oeuvre-du-protocole-openid-connect`) | `ANSSI-PA-080` v1.0 (2020) | 16 |
| `CLOUD` | *Hébergement dans le cloud des SI sensibles* (`recommandations-pour-lhebergement-des-si-sensibles-dans-le-cloud`) | 2024 | 17 |
| `IA-GEN R<n>` | *Recommandations de sécurité pour un système d'IA générative* (`recommandations-de-securite-pour-un-systeme-dia-generative`) | `ANSSI-PA-102` v1.0 (2024) | 17, Module IA |
| `RAG R<n>` | *Sécurité pour un système d'IA générative à enrichissement contextuel (RAG)* (`recommandations-securite-systeme-IA-generative-rag`) | `ANSSI-PA-119` v1.0 (2026) | Module IA |
| `ESS-IA-AGENTIQUE` | *Les Essentiels — Sécuriser un système IA agentique* (`essentiels-ia-agentique`) | v1.0 (2026) | Module IA |
| `C RÈGLE/RECO/BP <n>` | *Développement sécurisé de logiciels en langage C* (`regles-de-programmation-pour-le-developpement-securise-de-logiciels-en-langage-c`) | `ANSSI-PA-073` v1.2 (2020) | Module C |
| `RUST R<n>` | *Développement d'applications sécurisées en Rust* (`regles-de-programmation-pour-le-developpement-dapplications-securisees-en-rust`) | `ANSSI-PA-074` v1.0 (2020) | Module Rust |

*(La fiche `mecanismes-cryptographiques` regroupe les deux PDF `ANSSI-PA-079` et `ANSSI-PG-083`, soit 27 identifiants de fiches suivies.)*

---

## Divergences et préséances entre guides ANSSI

| Sujet | Position A | Position B | Arbitrage retenu |
|-------|-----------|-----------|------------------|
| **Stockage des mots de passe** | `MFA R29` recommande une fonction **memory-hard** (`scrypt` ou `Argon2`), PBKDF2 en repli `R29-` | `CRYPTO R15` ne mentionne que PBKDF2 | **`MFA R29` prévaut** : guide spécialisé aligné sur l'état de l'art |
| **Taille des clés RSA** | `TLS R26` (2020) : ≥ 2048 bits jusqu'en 2030 | `CRYPTO-DIM` (`ANSSI-PG-083` v3.00, 2026) : ≥ 2048 jusqu'à fin 2030, **≥ 3072 à partir de 2031**, 3072 recommandé dès maintenant | **`CRYPTO-DIM` v3.00 prévaut** (document le plus récent, intègre la menace quantique) |
| **Conteneurs comme frontière** | `CLOIS` (2017) rappelle qu'un conteneur partage le noyau hôte et recommande l'emboîtement conteneur-dans-VM | `DOCKER` (2020) détaille les 16 mesures de durcissement (`R1`–`R16`) | Appliquer **`DOCKER R1–R16`** et conserver l'**emboîtement** (`CLOIS §4.2.2`) pour les environnements sensibles ou multi-locataires |
| **Zero Trust vs défense périmétrique** | `INTERCO` (2020) impose la passerelle Internet et la segmentation | `ZERO-TRUST` (`ANSSI-PA-111`, 2025) introduit le contrôle d'accès continu ABAC | **Complémentaires** : l'ANSSI précise explicitement que Zero Trust **ne remplace pas** la défense périmétrique |

---

## Vérification et mise à jour via l'index live

Pour inspecter les métadonnées, versions et recommandations exactes de n'importe quel guide suivi (ou des ~106 autres guides du catalogue ANSSI) :

```bash
python3 scripts/anssi_guides.py list --tracked-only
python3 scripts/anssi_guides.py show <guide_id> --live
python3 scripts/anssi_guides.py read <guide_id> --rec <ID>
```
