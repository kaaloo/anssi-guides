---
name: anssi-guides
description: "Recherche plein texte (SQLite FTS5 + API MesServicesCyber) dans tous les guides officiels de l'ANSSI pour localiser, lire et citer les recommandations exactes. Utiliser cette skill dès qu'on conçoit, revoit ou audite une architecture ou une base de code (architecture design, system or codebase security audit, compliance and hardening review), ou quand l'utilisateur demande « que recommande l'ANSSI sur… » ou cherche un guide officiel : architecture SI/réseau, Zero Trust, pare-feu, DNS, Active Directory, Wi-Fi, virtualisation, conteneurs Docker, OpenID Connect / SSO, cloud, administration, journalisation, nomadisme, systèmes industriels, gestion de crise, remédiation, homologation, EBIOS RM, IA générative / RAG / agentique, cryptographie post-quantique. En conception ou audit applicatif, l'utiliser en complément de securite-developpement (qui consolide les 13 guides ★) pour couvrir les sujets hors ★ et vérifier les citations ANSSI exactes."
---

# Guides ANSSI — rechercher, consulter et citer la source officielle

Cette skill interroge l'index plein texte SQLite FTS5 des guides officiels publiés par l'ANSSI (construit depuis l'API MesServicesCyber pour les guides français et les publications anglaises sans équivalent français listées dans [`scripts/included-english-guide-ids.json`](scripts/included-english-guide-ids.json)) via le script autonome en bibliothèque standard [`scripts/anssi_guides.py`](scripts/anssi_guides.py).

Elle **localise, lit et cite les sources ANSSI sans pré-digérer**. En conception ou audit d'architecture et de base de code, elle s'utilise **en complément** de [`securite-developpement`](../securite-developpement/SKILL.md) : `securite-developpement` fournit la checklist des 14 domaines issus des 13 guides ★, tandis qu'`anssi-guides` couvre tout le reste du catalogue ANSSI (architecture SI, Zero Trust, OpenID Connect / SSO, conteneurs Docker, administration sécurisée, cloud/hébergement, IA générative / RAG / agentique, cryptographie post-quantique, EBIOS RM, remédiation…) et permet de vérifier le texte exact des recommandations citées.

## Commandes CLI (Python ≥ 3.11, bibliothèque standard uniquement)

Exécuter directement le script embarqué (ou la commande `anssi-guides` si le paquet est installé) :

```bash
# Rechercher dans les titres, descriptions et extraits PDF indexés (FTS5)
python3 scripts/anssi_guides.py search "pare-feu cloisonnement"
python3 scripts/anssi_guides.py search "Active Directory" --limit 10 --json

# Lister le catalogue trié du plus récent au plus ancien (avec filtres optionnels)
python3 scripts/anssi_guides.py list --need SECURISER --limit 20
python3 scripts/anssi_guides.py list --theme "IA générative"

# Inspecter une fiche complète (métadonnées, description, PDF + modèles non-PDF OASIS/Excel/ZIP)
python3 scripts/anssi_guides.py show recommandations-securite-systeme-IA-generative-rag

# Lire une recommandation, une section ou des pages précises déjà indexées
python3 scripts/anssi_guides.py read recommandations-securite-systeme-IA-generative-rag --rec R1
python3 scripts/anssi_guides.py read recommandations-securite-systeme-IA-generative-rag --pages 21-22

# Vérifier l'état du cache local ou forcer une mise à jour depuis GitHub Releases (index-latest)
python3 scripts/anssi_guides.py status
python3 scripts/anssi_guides.py refresh
```

Le script télécharge automatiquement l'index `anssi-index.sqlite.gz` vérifié par `SHA256SUMS` dans le cache XDG (`~/.cache/anssi-guides`, surchargeable par `ANSSI_GUIDES_CACHE_DIR`). Ajouter `--live` sur `search`, `list` ou `show` pour interroger directement l'API MesServicesCyber en temps réel.

## Workflow obligatoire

1. **Rechercher avec les mots-clés et synonymes du sujet** via `search` (ex. « SSO » → `OpenID Connect` ; « conteneurs » → `Docker`, `cloisonnement`, `virtualisation` ; « post-quantique » → `transition post-quantique`, `crypto-agility`). Filtrer au besoin par `--need` (`ETRE_SENSIBILISE`, `REAGIR`, `SECURISER`, `SE_FORMER`), `--collection` ou `--theme`.

2. **Articuler avec `securite-developpement` (frontière ★) en conception et en audit.** Les 13 guides listés dans [`scripts/tracked-guide-ids.json`](scripts/tracked-guide-ids.json) apparaissent marqués ★ dans les sorties du CLI : leurs règles et valeurs chiffrées sont déjà consolidées dans `securite-developpement`. En conception ou audit d'architecture / de base de code, utiliser `securite-developpement` pour les 14 domaines ★ (sans refaire ce travail depuis les PDF) et utiliser `anssi-guides` pour tout composant ou risque **hors ★** (ex. architecture SI, Zero Trust, OpenID Connect / SSO, conteneurs Docker, cloud/hébergement, RAG / IA générative / agentique, administration sécurisée, cryptographie post-quantique) ainsi que pour vérifier le texte exact des références ANSSI citées.

3. **Présenter les guides pertinents du plus récent au plus ancien** avec `show <guide_id>` : titre exact, date de mise à jour API (`dateMiseAJour`), référence ANSSI (`ANSSI-PA/PG/BP-...`) et version si extraites, collections, besoins, thématique et URL de la fiche officielle. Signaler les recouvrements entre générations de guides (ex. TLS 2020 et Transition post-quantique de TLS 1.3 2026 ; DDoS 2015 et 2024 ; Active Directory 2014 et 2022-2024).

4. **Consulter les passages pertinents avant toute affirmation normative** :
   - Utiliser `read <guide_id> --rec <ID>`, `--section <terme>` ou `--pages <debut-fin>` pour lire le texte exact de la recommandation dans l'index.
   - Si un document est un modèle non-PDF (`status=skipped_non_pdf`, ex. classeur OASIS `.xlsx`, `.ods`, `.zip`) ou si le texte indexé semble incomplet, donner l'URL exacte du document renvoyée par `show`.
   - **Toujours citer** : titre du guide, référence ANSSI et version si connues, identifiant de recommandation (`R1`, `R12`, `M5`…), numéro de page et URL de la fiche. **Ne jamais attribuer à l'ANSSI une règle qui ne figure pas dans le passage consulté.**

5. **Signaler la fraîcheur** : distinguer `dateMiseAJour` (métadonnée de la fiche API), la date de construction de l'index (`status`) et la version imprimée dans le document PDF. Si la réponse doit être garantie à jour au jour même, vérifier la fiche avec `show <guide_id> --live` ou `search ... --live`.

## Pièges connus

- `dateMiseAJour` indique la date de mise à jour de la fiche catalogue, pas nécessairement la date ou version imprimée dans le PDF.
- Une même fiche peut contenir plusieurs PDF distincts (ex. « Mécanismes cryptographiques » : éditions 2021 et 2026) ainsi que des fichiers annexes non-PDF (`skipped_non_pdf`, ex. matrices OASIS `.xlsx`).
- Les « Essentiels » et « Fondamentaux » sont des fiches de sensibilisation courtes (1–2 pages), pas des guides prescriptifs détaillés : le préciser en les citant.

## Guides d'usage spécialisés (chargement à la demande)

Charger uniquement la référence correspondant à la tâche demandée :

| Besoin | Référence |
|--------|-----------|
| Revue d'architecture réseau, pare-feu, DNS, Active Directory, Wi-Fi, virtualisation, nomadisme, ICS/SCADA | [`references/architecture-et-infra.md`](references/architecture-et-infra.md) |
| Revue ciblée de configuration ou de durcissement (TLS/PQC, OIDC, journalisation, OS/hyperviseur) et frontière ★ | [`references/revue-configuration.md`](references/revue-configuration.md) |
| Gouvernance, EBIOS RM, homologation, gestion de crise cyber, remédiation, IA/RAG et modèles OASIS | [`references/gouvernance-et-risques.md`](references/gouvernance-et-risques.md) |
