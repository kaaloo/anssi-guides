# Playbook : Revue de configuration et durcissement

Utiliser ce guide pour vérifier des paramètres techniques concrets (protocoles cryptographiques, transition post-quantique, OpenID Connect, durcissement Linux/Windows/ESXi, serveurs DNS, Wi-Fi, journalisation).

## 1. Arbitrer la frontière ★ avec `securite-developpement`

Avant de lire un PDF pour une question liée au code, aux API, au reverse proxy TLS applicatif, aux bases de données relationnelles ou au DevSecOps :

```bash
python3 scripts/anssi_guides.py list --tracked-only
```

- **Si le sujet relève d'un guide ★ en contexte de développement d'application** : basculer sur `securite-developpement` qui expose déjà les règles chiffrées avec traçabilité (`[TLS R3]`, `[ESS-BDD]`…).
- **Si le sujet porte sur une brique hors ★** (ex. OpenID Connect, transition post-quantique TLS 1.3, DNS, Wi-Fi, ESXi, administration SI) ou sur l'infrastructure système/réseau : poursuivre avec `anssi-guides`.

## 2. Vérifier chaque paramètre chiffré dans le texte source

Ne jamais citer de taille de clé, suite cryptographique, durée de validité ou option de durcissement de mémoire :

```bash
python3 scripts/anssi_guides.py search "suites cryptographiques" --guide <guide_id>
python3 scripts/anssi_guides.py read <guide_id> --rec R3
python3 scripts/anssi_guides.py read <guide_id> --section "chiffrement" --limit 5
```

En cas de doute sur l'édition (ex. fiche « Mécanismes cryptographiques » contenant plusieurs PDF), filtrer par document via `--doc <nom-fichier>` et vérifier la version/année dans l'en-tête renvoyé par `read`.
