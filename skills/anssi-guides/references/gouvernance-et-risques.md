# Playbook : Gouvernance, risques, crise cyber et IA générative

Utiliser ce guide pour EBIOS Risk Manager, l'homologation de sécurité, l'organisation d'exercices de gestion de crise cyber, le pilotage de projets de remédiation, ReCyF ou la sécurisation des systèmes d'IA générative / RAG.

## 1. Rechercher par besoin ou thématique

```bash
python3 scripts/anssi_guides.py list --need REAGIR
python3 scripts/anssi_guides.py search "EBIOS Risk Manager"
python3 scripts/anssi_guides.py search "homologation"
python3 scripts/anssi_guides.py search "IA generative RAG"
```

## 2. Distinguer guides prescriptifs, fiches pratiques et modèles annexes

- Les guides de gouvernance et de crise incluent fréquemment des **modèles téléchargeables non-PDF** (tableaux d'ateliers EBIOS RM `.xlsx`, chronogrammes d'exercice `.xls`, plans de remédiation `.xlsx`/`.ods`, profils `.zip`).
- Ces fichiers apparaissent dans `show <guide_id>` avec `status=skipped_non_pdf` et leur URL directe officielle : les mentionner explicitement quand l'utilisateur cherche un gabarit prêt à l'emploi.
- Pour les fiches courtes (« Essentiels », « Fondamentaux », fiches ReCyF), indiquer leur nature de fiche synthétique ou de sensibilisation plutôt que de guide prescriptif exhaustif.

## 3. Vérifier la fraîcheur sur les sujets à évolution rapide

Pour les sujets récents (IA générative / RAG, ReCyF, cryptographie post-quantique), confirmer que la fiche n'a pas été mise à jour depuis la dernière construction de l'index :

```bash
python3 scripts/anssi_guides.py status
python3 scripts/anssi_guides.py show <guide_id> --live
```
