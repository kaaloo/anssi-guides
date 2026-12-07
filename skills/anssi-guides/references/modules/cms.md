# Module conditionnel — CMS

**Charger uniquement si** un CMS est détecté : `wp-config.php` (WordPress), Drupal, Joomla, ou hébergement CMS géré.

Dérivé de l'Essentiel *Mise en œuvre sécurisée d'un CMS* (ANSSI, V1.1, 12/2023) — voir [`../sources.md`](../sources.md). Les repères `[ESS-CMS 1]` à `[ESS-CMS 10]` sont des repères de position DINUM ; le libellé exact du guide fait foi.

---

## 1. Choix et installation

- [ ] Offre CMS évaluée au regard des critères de sécurité de ce module avant adoption — [ESS-CMS 1]
- [ ] **HTTPS activé** conformément à l'annexe B du guide TLS ; configuration vérifiée par un outil automatisé — [ESS-CMS 2] → domaine 1
- [ ] **Utilisateur par défaut du CMS désactivé** et valeurs par défaut changées (comptes, secrets) — [ESS-CMS 5] → domaine 4

## 2. Extensions et thèmes

- [ ] Extensions (*plugins*) et thèmes limités **au strict nécessaire**, **activement maintenus** et validés par l'éditeur — [ESS-CMS 3]

> Une politique de mise à jour datée des extensions relève du `[DINUM]` et du chapitre 6 du guide *Sécurisation des sites web* (`ANSSI-PA-009`).

## 3. Administration et authentification

- [ ] **MFA en place pour les administrateurs fonctionnels du site** — [ESS-CMS 5] → domaine 4
- [ ] Compatibilité du CMS vérifiée sur la politique et le stockage des mots de passe, la limitation des tentatives et l'innocuité des messages d'erreur — [ESS-CMS 5] → domaine 4
- [ ] Poste d'administration durci, ports en écoute minimisés, protocoles sécurisés (SSH, TLS), **comptes d'administration dédiés**, MCS — [ESS-CMS 4] → domaine 15

> Le changement ou la dissimulation de l'URL d'administration (`/wp-admin`) ne figure pas dans l'Essentiel ANSSI.

## 4. Exposition réseau

- [ ] Flux d'interconnexion du CMS avec Internet et ports ouverts **limités au strict nécessaire** ; résilience DDoS et récupération de contenus externes maîtrisées — [ESS-CMS 8] → domaine 15

## 5. Sécurité côté navigateur

- [ ] **HSTS**, **Content Security Policy** et **sécurisation des cookies de session** mis en œuvre — [ESS-CMS 7] → domaine 8

## 6. Durcissement de l'environnement d'exécution

- [ ] Moindre privilège appliqué aux trois couches : **runtime** (ex. PHP), **base de données** (→ domaine 5) et **système GNU/Linux** (→ domaines 9 et 10) — [ESS-CMS 10]

## 7. Journalisation et sauvegarde

- [ ] **Journaux du CMS collectés, analysés, avec alertes** (annexes A et C du guide journalisation) — [ESS-CMS 9] → domaine 7
- [ ] **Contenu du site et configuration du CMS sauvegardés** (base de données + fichiers de configuration) — [ESS-CMS 6] → domaine 13
