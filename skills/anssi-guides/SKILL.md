---
name: anssi-guides
description: "Skill unifiée de sécurité ANSSI & DINUM : checklist de conformité (17 domaines + 4 modules C, Rust, CMS, IA/RAG), valeurs cryptographiques/TLS/MFA de référence et recherche plein texte (SQLite FTS5 + API MesServicesCyber) dans tous les guides officiels de l'ANSSI. Utiliser cette skill dès qu'on conçoit, développe, configure, revoit ou audite une architecture, un service, un serveur, une CI/CD ou une base de code (architecture design, security/hardening review, system or codebase audit, compliance assessment), ou quand l'utilisateur demande « que recommande l'ANSSI sur… » : TLS/HTTPS, cryptographie & post-quantique, secrets, MFA/mots de passe, IDOR/SQL/BDD, dépendances, journalisation, navigateur/API, cloisonnement, Docker/conteneurs, CI/CD, sauvegardes, incidents, architecture SI/Zero Trust/administration/pare-feu/DNS/AD/Wi-Fi/ICS, OpenID Connect/SSO, cloud SecNumCloud, IA générative/RAG/agentique, EBIOS RM, homologation et gestion de crise."
---

# Guides ANSSI — conception, audit et recherche plein texte officielle

Skill unifiée combinant :
1. **Un référentiel opérationnel de sécurité** — 17 domaines du socle ([`references/checklist.md`](references/checklist.md)), 4 modules conditionnels ([`references/modules/`](references/modules/)), valeurs chiffrées réconciliées ([`references/valeurs-anssi.md`](references/valeurs-anssi.md)) et format de rapport d'audit ([`references/rapport.md`](references/rapport.md)), intégrant le référentiel DINUM (`etalab-ia/skills`, licence MIT) et étendu à 27 guides ANSSI suivis (★).
2. **Un moteur de recherche plein texte SQLite FTS5** sur l'ensemble du catalogue officiel de l'ANSSI (guides français et exceptions anglaises sans équivalent français listées dans [`scripts/included-english-guide-ids.json`](scripts/included-english-guide-ids.json)) via le script autonome en bibliothèque standard [`scripts/anssi_guides.py`](scripts/anssi_guides.py).

---

## Trois modes d'usage

### 1. Mode recherche / référence — « que recommande l'ANSSI sur… ? »

Pour trouver un guide, comparer plusieurs éditions ou citer une recommandation exacte :

1. Rechercher avec les mots-clés et synonymes via `search` (ex. « SSO » → `OpenID Connect` ; « post-quantique » → `transition post-quantique`, `crypto-agility`).
2. Présenter les guides pertinents du plus récent au plus ancien avec `show <guide_id>` (titre, `dateMiseAJour`, `anssi_ref` / version, URL officielle) en signalant les recouvrements entre générations de guides.
3. Lire les passages exacts via `read <guide_id> --rec <ID>` / `--section` / `--pages` avant toute affirmation normative.
4. **Toujours citer** : titre du guide, référence ANSSI et version si connues, identifiant (`R1`, `M5`…), pages et URL. Signaler la fraîcheur (`status` ou `--live` si une garantie au jour même est requise). **Ne jamais attribuer à l'ANSSI une règle qui ne figure pas dans le passage consulté.**

### 2. Mode conception / conseil — pendant l'architecture ou le développement

Quand on conçoit une architecture, qu'on écrit du code ou qu'on configure un serveur, un reverse proxy, une base de données, un conteneur, un client OIDC, un pipeline CI/CD ou un système d'IA/RAG, appliquer directement les règles pertinentes **sans produire de rapport d'audit** :

- Consulter les domaines concernés dans [`references/checklist.md`](references/checklist.md) (et les modules applicables dans [`references/modules/`](references/modules/)).
- Reprendre toute valeur chiffrée (TLS, crypto, post-quantique, mots de passe, cookies/CSP, journaux, 3-2-1) depuis [`references/valeurs-anssi.md`](references/valeurs-anssi.md) — **ne jamais inventer ni approximer ces valeurs de mémoire**.
- Pour tout sujet d'architecture ou d'infrastructure hors des 27 guides suivis (Active Directory, DNS, Wi-Fi, virtualisation/ESXi, ICS/SCADA, EBIOS RM, homologation…), interroger l'index avec `scripts/anssi_guides.py`.
- Signaler à l'utilisateur la règle appliquée et sa source (`[TLS R3]`, `[DOCKER R8]`, `[RAG R8]`, ou `[DINUM]`) quand elle contraint un choix technique.

### 3. Mode audit — conformité d'une base de code ou d'une architecture

Quand l'utilisateur demande un audit, un rapport de conformité ou une revue de sécurité d'un dépôt ou d'une architecture :

1. **Analyser le périmètre** (code source, configuration, IaC, conteneurs, CI/CD, dossier d'architecture).
2. **Sélectionner les modules conditionnels** (aucun n'est chargé par défaut) :
   - [`references/modules/langage-c.md`](references/modules/langage-c.md) si fichiers `*.c` ou build C détectés ;
   - [`references/modules/langage-rust.md`](references/modules/langage-rust.md) si `Cargo.toml` / `Cargo.lock` présents ;
   - [`references/modules/cms.md`](references/modules/cms.md) si CMS détecté (`wp-config.php`, Drupal, Joomla) ;
   - [`references/modules/ia-generative.md`](references/modules/ia-generative.md) si appels LLM, RAG, embeddings/base vectorielle, MCP ou agents IA détectés.
3. **Parcourir les 17 domaines** de [`references/checklist.md`](references/checklist.md), puis les modules retenus. Compléter par des requêtes `scripts/anssi_guides.py` sur les guides ANSSI spécifiques au périmètre (ex. Active Directory, DNS, ICS/SCADA, pare-feu).
4. **Attribuer un statut par domaine** (**OK** / **KO** / **Partiel** / **NA** justifié) et **qualifier l'exploitabilité** de chaque KO (*Exploitable* vs *Bonne pratique manquante*).
5. **Valider les constats** : re-vérifier chaque KO contre le code ou la configuration réels (`fichier:ligne`), écarter les faux positifs et vérifier chaque citation ANSSI dans [`references/sources.md`](references/sources.md) ou via `scripts/anssi_guides.py read`.
6. **Produire et exporter le rapport** selon [`references/rapport.md`](references/rapport.md) dans `audits/anssi-audit-AAAA-MM-JJ.md` (+ sortie JSON optionnelle conforme à [`references/findings-schema.json`](references/findings-schema.json)) et l'afficher dans la conversation.

---

## Commandes CLI (Python ≥ 3.11, bibliothèque standard uniquement)

```bash
# Rechercher dans les titres, descriptions et extraits PDF indexés (FTS5)
python3 scripts/anssi_guides.py search "pare-feu cloisonnement"
python3 scripts/anssi_guides.py search "Active Directory" --limit 10 --json

# Lister le catalogue (ou les 27 guides ★ intégrés dans la checklist)
python3 scripts/anssi_guides.py list --need SECURISER --limit 20
python3 scripts/anssi_guides.py list --tracked-only

# Inspecter une fiche complète (métadonnées, PDF + modèles non-PDF OASIS/Excel/ZIP)
python3 scripts/anssi_guides.py show recommandations-securite-systeme-IA-generative-rag

# Lire une recommandation, une section ou des pages précises déjà indexées
python3 scripts/anssi_guides.py read recommandations-securite-systeme-IA-generative-rag --rec R8
python3 scripts/anssi_guides.py read recommandations-de-securite-relatives-au-deploiement-de-conteneurs-docker --rec R12

# Vérifier l'état du cache local ou forcer une mise à jour depuis GitHub Releases (index-latest)
python3 scripts/anssi_guides.py status
python3 scripts/anssi_guides.py refresh
```

Le script télécharge et vérifie automatiquement (`SHA256SUMS`) l'index `anssi-index.sqlite.gz` dans le cache XDG (`~/.cache/anssi-guides`, surchargeable par `ANSSI_GUIDES_CACHE_DIR`). Ajouter `--live` sur `search`, `list` ou `show` pour interroger l'API MesServicesCyber en temps réel.

---

## Les 17 domaines du socle

| # | Domaine | # | Domaine |
|---|---------|---|---------|
| 1 | TLS / HTTPS | 10 | Conteneurs et déploiement (Docker) |
| 2 | Cryptographie et transition post-quantique | 11 | Chaîne de développement (CI/CD) |
| 3 | Gestion des secrets | 12 | Poste de développement |
| 4 | Authentification, MFA et mots de passe | 13 | Sauvegarde et continuité |
| 5 | Validation des entrées, contrôle d'accès (IDOR) et BDD | 14 | Gestion des incidents |
| 6 | Dépendances et composants tiers | 15 | Architecture SI, segmentation, Zero Trust et administration |
| 7 | Journalisation et supervision | 16 | Authentification fédérée / SSO (OpenID Connect) |
| 8 | Sécurité navigateur et API | 17 | Cloud et hébergement |
| 9 | Cloisonnement système | | |

---

## Références et playbooks (chargement à la demande)

| Besoin | Fichier |
|--------|---------|
| Checklist des 17 domaines du socle (conception & audit) | [`references/checklist.md`](references/checklist.md) |
| Valeurs chiffrées de référence (TLS, crypto/PQC, MFA, navigateur, journaux, 3-2-1) | [`references/valeurs-anssi.md`](references/valeurs-anssi.md) |
| Traçabilité des 27 guides ANSSI suivis (★), conventions `[DINUM]` et arbitrages | [`references/sources.md`](references/sources.md) |
| Format du rapport d'audit, grille de priorités et export Markdown / JSON | [`references/rapport.md`](references/rapport.md) · [`references/findings-schema.json`](references/findings-schema.json) |
| Modules conditionnels (charger uniquement si détectés) | [`langage-c.md`](references/modules/langage-c.md) · [`langage-rust.md`](references/modules/langage-rust.md) · [`cms.md`](references/modules/cms.md) · [`ia-generative.md`](references/modules/ia-generative.md) |
| Playbooks de recherche approfondie dans l'index (133 guides) | [`architecture-et-infra.md`](references/architecture-et-infra.md) · [`revue-configuration.md`](references/revue-configuration.md) · [`gouvernance-et-risques.md`](references/gouvernance-et-risques.md) |
