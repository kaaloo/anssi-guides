# Playbook : Architecture réseau et infrastructure

Utiliser ce guide en complément des **domaines 15 à 17** de [`checklist.md`](checklist.md) pour les revues approfondies d'architecture SI, passerelles Internet, pare-feu, DNS, Active Directory, Wi-Fi, virtualisation, nomadisme ou systèmes industriels (ICS/SCADA).

## 1. Repérer les guides de référence par domaine

```bash
python3 scripts/anssi_guides.py search "interconnexion internet passerelle"
python3 scripts/anssi_guides.py search "administration securisee"
python3 scripts/anssi_guides.py search "Active Directory" --exclude-tracked
python3 scripts/anssi_guides.py search "architecture DNS" --exclude-tracked
python3 scripts/anssi_guides.py search "virtualisation" --exclude-tracked
python3 scripts/anssi_guides.py search "systemes industriels" --exclude-tracked
```

## 2. Vérifier la chronologie et les recouvrements

Plusieurs domaines d'infrastructure comportent des guides d'époques différentes (Active Directory 2014 vs 2022–2024, virtualisation 2012–2024, DDoS 2015 vs 2024) :
- Exécuter `show <guide_id>` sur les candidats retenus pour comparer `dateMiseAJour`, `anssi_ref`, `doc_version` et la liste des PDF.
- Citer en priorité l'édition la plus récente, et mentionner explicitement si un guide plus ancien traite un sous-périmètre encore non remplacé.

## 3. Extraire les recommandations exactes

```bash
# Lister les IDs de recommandations indexés d'un guide
python3 scripts/anssi_guides.py show <guide_id>

# Lire une recommandation précise ou chercher dans ce guide uniquement
python3 scripts/anssi_guides.py search "cloisonnement administration" --guide <guide_id>
python3 scripts/anssi_guides.py read <guide_id> --rec R12
```

## 4. Restitution attendue

Pour chaque point d'architecture évalué, structurer la réponse avec :
1. **Constat / exigence** formulé fidèlement au texte lu.
2. **Citation exacte** : titre du guide, `anssi_ref` / version, identifiant de recommandation (`R..` / `M..`), pages et URL officielle.
3. **Annexes exploitables** : signaler les matrices OASIS (`.xlsx`, `status=skipped_non_pdf`) quand `show <guide_id>` en expose une.
