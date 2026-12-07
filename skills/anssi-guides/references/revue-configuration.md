# Playbook : Revue de configuration et durcissement

Utiliser ce guide pour vérifier des paramètres techniques concrets (protocoles cryptographiques, transition post-quantique, OpenID Connect, durcissement Linux/Windows/ESXi, serveurs DNS, Wi-Fi, journalisation).

## 1. Consulter d'abord les valeurs consolidées et la checklist (guides ★)

Les 27 guides suivis dans la checklist (marqués ★) disposent déjà de leurs règles et valeurs chiffrées consolidées dans [`checklist.md`](checklist.md) et [`valeurs-anssi.md`](valeurs-anssi.md) :

```bash
python3 scripts/anssi_guides.py list --tracked-only
```

- Pour TLS, cryptographie/PQC, MFA/mots de passe, navigateur/API, journalisation, Docker, OIDC, sauvegarde ou IA/RAG : consulter [`valeurs-anssi.md`](valeurs-anssi.md) et [`checklist.md`](checklist.md), puis utiliser `read --rec <ID>` pour citer le libellé exact si nécessaire.
- Pour toute brique hors des 27 guides suivis (ex. DNS, Wi-Fi, ESXi, Stormshield, OpenSSH, Active Directory, IPsec/SSHv2 post-quantique) : rechercher directement dans l'index complet.

## 2. Vérifier chaque paramètre chiffré dans le texte source

Ne jamais citer de taille de clé, suite cryptographique, durée de validité ou option de durcissement de mémoire :

```bash
python3 scripts/anssi_guides.py search "suites cryptographiques" --guide <guide_id>
python3 scripts/anssi_guides.py read <guide_id> --rec R3
python3 scripts/anssi_guides.py read <guide_id> --section "chiffrement" --limit 5
```

En cas de doute sur l'édition (ex. fiche « Mécanismes cryptographiques » contenant `ANSSI-PA-079` et `ANSSI-PG-083` v3.00), filtrer par document via `--doc <nom-fichier>` et vérifier la version/année dans l'en-tête renvoyé par `read`.
