# Checklist de sécurité — les 17 domaines du socle

Référentiel parcouru par le workflow d'audit (voir [`../SKILL.md`](../SKILL.md)) et consulté domaine par domaine en mode conception / conseil. Pour chaque domaine, attribuer un statut **OK / KO / NA / Partiel** et, pour chaque **KO**, qualifier l'exploitabilité (voir [`rapport.md`](rapport.md)).

Chaque règle porte sa source entre crochets — identifiants résolus dans [`sources.md`](sources.md). `[DINUM]` signale une bonne pratique issue du référentiel DINUM (`etalab-ia/skills`, licence MIT) **sans équivalent dans les guides ANSSI** : utile, mais à ne jamais présenter comme une exigence de l'ANSSI.

Les valeurs chiffrées (tailles de clés, suites, longueurs, durées) ne sont pas répétées ici : elles sont consolidées dans [`valeurs-anssi.md`](valeurs-anssi.md), qui fait foi. Pour vérifier le libellé exact d'une recommandation ou explorer un sujet hors socle, interroger l'index via `python3 scripts/anssi_guides.py read <guide_id> --rec <ID>`.

Les modules conditionnels — [langage C](modules/langage-c.md), [Rust](modules/langage-rust.md), [CMS](modules/cms.md), [IA générative / RAG / agentique](modules/ia-generative.md) — ne sont chargés que si le projet est concerné.

---

## 1. TLS / HTTPS

- [ ] HTTPS sur tous les échanges, aucun HTTP en production — [WEB R1] [HYGIENE M18, M21]
- [ ] **TLS 1.3 pris en charge et privilégié, TLS 1.2 accepté** — [TLS R3]
- [ ] SSLv2, SSLv3, TLS 1.0 et TLS 1.1 désactivés — [TLS R4]
- [ ] Suites cryptographiques limitées à celles de [`valeurs-anssi.md`](valeurs-anssi.md) §1 — [TLS R9, R10, R12]
- [ ] **Confidentialité persistante (PFS) assurée** : ECDHE, ou DHE à défaut — [TLS R6, R7]
- [ ] Ordre de suites du serveur prioritaire sur celui du client — [TLS R13]
- [ ] Certificats valides, renouvelés avant expiration, durée ≤ 825 jours — [TLS R25]
- [ ] Extensions `KeyUsage`, `ExtendedKeyUsage`, `SubjectAlternativeName` correctement renseignées — [TLS R27, R28, R29]
- [ ] Sources de révocation présentes (CRLDP ou AIA), agrafage OCSP préféré — [TLS R33, R35]
- [ ] Compression TLS désactivée — [TLS R19]
- [ ] Tickets de session à durée de vie ≤ 24 h — [TLS R20]
- [ ] Données 0-RTT refusées côté serveur — [TLS R23]
- [ ] **HSTS activé** avec `max-age` d'un an et `includeSubDomains` — [WEB R2]
- [ ] Composants TLS maintenus à jour — [TLS R2]
- [ ] Certificats surveillés dans les *Certificate Transparency logs* — [WEB R3]
- [ ] Pour les flux exigeant une confidentialité **au-delà de 2030**, planifier l'échange de clés **hybride post-quantique** sur TLS 1.3 (ex. ECDHE + ML-KEM) — [PQC-TLS §3.2] [CRYPTO-DIM RecoSécuLongTerme]

## 2. Cryptographie et transition post-quantique

- [ ] **Aucune construction cryptographique maison** — bibliothèques éprouvées uniquement — [CRYPTO §2.2.5, §2.2.6]
- [ ] Chiffrement symétrique : **AES** ou **ChaCha20**, clé ≥ 128 bits (≥ 192 bits en visée post-quantique) — [CRYPTO R1, R2] [CRYPTO-DIM RègleTailleCléSym]
- [ ] **Mode de chiffrement authentifié** (GCM, CCM, EAX, ChaCha20-Poly1305, Encrypt-then-MAC) — jamais un mode de chiffrement seul — [CRYPTO R4, R12]
- [ ] Si GCM : IV de **96 bits exactement**, construction déterministe, jamais réutilisé, MAC non tronqué (≥ 128 bits) — [CRYPTO notes 4.5.c à 4.5.f]
- [ ] Unicité de la paire (clé, IV/nonce) garantie pour tout mode à flot ou authentifié — [CRYPTO notes 3.2.a, 4.1.b]
- [ ] Hachage : **SHA-2 ou SHA-3, sortie ≥ 256 bits** (SHA3-384 en visée post-quantique). SHA-1 et MD5 absents — [CRYPTO R3] [CRYPTO-DIM RecoPQHachage]
- [ ] MAC : CMAC, HMAC (clé ≥ 128 bits) ou GMAC ; troncature ≥ 96 bits — [CRYPTO R7, R8, R9, R10]
- [ ] Tailles de clés asymétriques conformes à [`valeurs-anssi.md`](valeurs-anssi.md) §2 — [CRYPTO R16, R17, R18] [CRYPTO-DIM]
- [ ] `RSA PKCS#1 v1.5` non utilisé (chiffrement comme signature) — [CRYPTO R20, R21]
- [ ] **Aléa issu d'un DRBG conforme** (HMAC-DRBG, Hash-DRBG, CTR-DRBG), germe ≥ 128 bits d'entropie — [CRYPTO R23]
- [ ] Aucun générateur non cryptographique pour un usage de sécurité (`Math.random`, `rand()`) — [CRYPTO R23]
- [ ] **« Une clé, un usage »** : clés distinctes pour chiffrement, MAC, signature, authentification — [CRYPTO §2.2.3]
- [ ] Si la donnée doit rester protégée **au-delà de 2030** : dimensionnement post-quantique, et tout mécanisme post-quantique **hybridé** avec un schéma classique (sauf `SLH-DSA`) — [CRYPTO R19] [CRYPTO-DIM RecoSécuLongTerme]

## 3. Gestion des secrets

- [ ] **Aucun secret dans le code source** (clés d'API, mots de passe, jetons) — [ESS-DEVSECOPS 4]
- [ ] Aucun secret dans les **journaux de *jobs*** ni dans l'historique du dépôt — [ESS-DEVSECOPS 4]
- [ ] **Gestionnaire de secrets distinct par environnement** (hors production / production) — [ESS-DEVSECOPS 4]
- [ ] Fichiers `.env` et équivalents dans `.gitignore` — [DINUM]
- [ ] Détection automatique de secrets en pré-commit ou en CI — [DINUM]
- [ ] Éléments d'authentification par défaut changés sur tous les équipements et services — [HYGIENE M12]
- [ ] Mots de passe stockés protégés sur les systèmes — [HYGIENE M11]
- [ ] **Capacité à révoquer et régénérer un secret en urgence**, procédure connue — [DINUM]
- [ ] Rotation périodique des secrets planifiée — [DINUM]

> Un secret exposé accidentellement doit être **révoqué et régénéré**, pas seulement retiré du code : l'historique Git le conserve.

## 4. Authentification, MFA et mots de passe

- [ ] **MFA sur tous les accès à privilèges** — administration, dépôts de code, cloud, back-office — [MFA R1] [ESS-DEVSECOPS 8] [HYGIENE M13]
- [ ] Les facteurs relèvent de **catégories différentes** (connaissance / possession / inhérent) — [MFA §2.4]
- [ ] **SMS non utilisé** comme canal de réception d'un facteur — [MFA R8]
- [ ] Biométrie jamais employée comme facteur unique — [MFA R40, R41]
- [ ] Longueurs de mots de passe conformes au niveau de sensibilité — [MFA R21]
- [ ] **Aucune longueur maximale contraignante** imposée — [MFA R22]
- [ ] **Sel aléatoire ≥ 128 bits par compte** — [MFA R28]
- [ ] **Dérivation *memory-hard*** (Argon2, scrypt) ; PBKDF2 à forte itération en repli — [MFA R29, R29-]
- [ ] Politique d'expiration adaptée : pas d'expiration par défaut sur les comptes ordinaires, expiration sur les comptes à privilèges — [MFA R24, R25]
- [ ] **Limitation des tentatives** d'authentification sur une période donnée — [MFA R10]
- [ ] **Messages d'erreur non discriminants** : ne pas révéler quel facteur a échoué ni si le compte existe — [MFA R14]
- [ ] Durée de session limitée, invalidation côté serveur à la déconnexion — [MFA R12]
- [ ] Authentification réalisée au travers d'un canal sécurisé — [MFA R11]
- [ ] Historique d'utilisation des facteurs conservé — [MFA R9]
- [ ] Processus de **révocation** des facteurs en place, délais définis — [MFA R18, R19]
- [ ] Méthode de recouvrement d'accès prévue, sans transmission du mot de passe en clair — [MFA R30]
- [ ] Chaque personne identifiée nommément, rôles utilisateur et administrateur distincts — [HYGIENE M8]
- [ ] **Moindre privilège** sur les ressources sensibles — [HYGIENE M9] [CLOIS R1]
- [ ] Inventaire des comptes privilégiés tenu à jour — [HYGIENE M5]
- [ ] Procédures d'arrivée, de départ et de changement de fonction appliquées — [HYGIENE M6]

## 5. Validation des entrées, contrôle d'accès (IDOR) et bases de données

- [ ] **Autorisation vérifiée systématiquement côté serveur** sur chaque ressource, fonction et propriété (protection contre BOLA / BFLA / BOPLA / IDOR) — l'authentification ne suffit jamais — [ESS-IDOR §1]
- [ ] Cadre d'autorisation centralisé et **tests de cas non passant** (utilisateur B refusé sur la ressource de l'utilisateur A) sur tous les points de terminaison HTTP — [ESS-IDOR §1]
- [ ] **Toutes** les entrées validées côté serveur — le client n'est jamais de confiance — [DINUM]
- [ ] Schémas de validation explicites (Zod, Joi, Pydantic…) — [DINUM]
- [ ] Conformité vérifiée pour les données issues de sources externes — [WEB R8]
- [ ] Échappement des contenus inclus vérifié — [WEB R7]
- [ ] **Requêtes préparées / paramétrées**, aucune concaténation de chaînes SQL — [ESS-BDD]
- [ ] Taille des requêtes bornée (corps, téléversements, chaînes de requête) — [DINUM]
- [ ] `Content-Type` explicite sur chaque réponse — [WEB R6]
- [ ] **Comptes de base de données distincts** pour les humains et pour les applications — [ESS-BDD]
- [ ] Droits limités au strict nécessaire, rôles définis — [ESS-BDD] [CLOIS R1]
- [ ] Compte administrateur natif du SGBD réservé au dernier recours — [ESS-BDD]
- [ ] **MFA pour les administrateurs de base de données** — [ESS-BDD]
- [ ] Chiffrement des données **en transit et au repos** — [ESS-BDD]
- [ ] **Aucune donnée de production dans les environnements de développement** ou assimilés — [ESS-BDD]
- [ ] Fonctions avancées du SGBD permettant de lire, écrire ou exécuter des fichiers système **désactivées** — [ESS-BDD]
- [ ] Typage des données imposé au niveau du schéma — [ESS-BDD]
- [ ] Données isolées des fichiers de configuration (partitions ou répertoires distincts) — [ESS-BDD]
- [ ] Accès aux données restreints par des mécanismes internes au SGBD (vues) — [ESS-BDD]
- [ ] SGBD maintenu à jour depuis les dépôts officiels ; extensions et outils d'administration minimisés — [ESS-BDD]
- [ ] Supervision du SGBD en place (stockage, CPU, RAM, événements suspects) — [ESS-BDD]
- [ ] SGBD non exposé directement sur Internet — [DINUM]
- [ ] Migrations de schéma versionnées et réversibles — [DINUM]

## 6. Dépendances et composants tiers

- [ ] **Nombre de dépendances directes minimisé** — [ESS-DEVSECOPS 5] [WEB R61]
- [ ] Dépendances **évaluées avant adoption** sur la vitalité du projet, le MCO et le MCS — [ESS-LIBRE]
- [ ] Réactivité du projet amont sur les vulnérabilités vérifiée : point de contact sécurité, procédure publique de divulgation, délai de correction — [ESS-LIBRE]
- [ ] **Correctifs de sécurité appliqués avant déploiement** — [ESS-DEVSECOPS 5]
- [ ] Composants tiers maintenus à jour — [WEB R62] [HYGIENE M34]
- [ ] **Cœur des composants tiers jamais modifié** (sinon les mises à jour deviennent impossibles) — [WEB R63]
- [ ] **SBOM disponible** au format SPDX ou CycloneDX — [ESS-LIBRE]
- [ ] Outil de gestion des dépendances enrichi en données de vulnérabilité (`npm audit`, `pip-audit`, Dependabot, `osv-scanner`, `trivy`) — [ESS-LIBRE]
- [ ] **Audit régulier de l'évolution des contributions** du projet amont, analyse manuelle et outillée — [ESS-LIBRE]
- [ ] Fin de maintenance anticipée, adhérences logicielles limitées — [HYGIENE M35]
- [ ] Fichier de verrouillage présent et versionné (`package-lock.json`, `uv.lock`, `Cargo.lock`) — [DINUM]
- [ ] Versions épinglées, mises à jour revues plutôt qu'automatiques en production — [DINUM]
- [ ] Risques propres aux registres pris en compte : typosquatting, compromission de compte de publication, scripts `postinstall` — [DINUM]
- [ ] Bibliothèques publiques obscurcies effectuant des appels CORS écartées, ou isolées — [WEB R42, R42-]

> **Ce que l'ANSSI ne dit pas.** Le guide *Sélection d'un logiciel libre* ne traite ni la **licence**, ni la **réversibilité / plan de sortie**, ni les risques propres aux registres de paquets. Ces critères restent pertinents mais relèvent du `[DINUM]`.

## 7. Journalisation et supervision

- [ ] Journalisation prise en compte **dès la conception** du projet — [LOG R1, §2.1]
- [ ] **Socle minimal couvert** : authentification, gestion des comptes, stratégies de sécurité, accès aux ressources sensibles, activité des processus et des systèmes — [LOG annexe A]
- [ ] Événements liés à la sécurité **et** activité du service journalisés — [LOG §2.1]
- [ ] Granularité de journalisation explicitement choisie — [LOG R6]
- [ ] **Horodatage sur tous les événements**, paramètres homogènes, précision ≥ seconde — [LOG R3, R4]
- [ ] Horloges synchronisées sur des sources cohérentes — [LOG R5]
- [ ] Format **interprétable** : champs fixes, grammaire définie, source identifiable et intelligible — [LOG §2.1]
- [ ] **Aucune donnée personnelle superflue**, mécanisme de suppression automatique prévu — [LOG §2.1, R25]
- [ ] **Aucun secret dans les journaux** ; modes `debug`/`verbose` désactivés en production — [LOG §2.1]
- [ ] Journaux **centralisés** — [LOG R9, R9-] [HYGIENE M36]
- [ ] Transfert **en temps réel**, sur TCP, via un canal chiffré et authentifié — [LOG R14, R16, R17]
- [ ] Durées de rétention conformes à la réglementation — [LOG R25]
- [ ] Politique de rotation définie et appliquée — [LOG R24]
- [ ] Droits d'accès aux journaux restreints en **écriture**, **suppression** et **lecture** — [LOG R26, R26+, R27]
- [ ] Espace disque de stockage supervisé — [LOG R22]
- [ ] Couverture de la chaîne de collecte contrôlée régulièrement — [LOG R12]
- [ ] Règles de détection en production sur les pics d'appels et énumérations séquentielles d'identifiants (exploitation d'IDOR) — [ESS-IDOR §3]
- [ ] Alertes sur les événements anormaux (pics de 401/403, tentatives de force brute) — [DINUM]

## 8. Sécurité navigateur et API

- [ ] **CSP déclarée par en-tête HTTP**, avec `default-src` définie et jamais à `*` — [WEB R14, R16]
- [ ] CSP sans `'unsafe-inline'`, `'unsafe-eval'` ni `data:` — [WEB R15]
- [ ] Composition des pages dissociée : **pas de CSS ni de JavaScript *inline*** — [WEB R5]
- [ ] Protection anti-*clickjacking* par `frame-ancestors`, complétée par `X-Frame-Options` — [WEB R17, R18]
- [ ] `Referrer-Policy` définie ; stratégie par défaut et `unsafe-url` écartées — [WEB R21]
- [ ] Attributs de cookies corrects : `Secure`, `HttpOnly`, `SameSite` — [WEB R29, R30, R31, R32, R33]
- [ ] **Aucune information sensible en `localStorage`, `sessionStorage`, `IndexedDB` ou cookie** (hors jeton de session) — [WEB R23, R24, R26]
- [ ] **`eval()` et constructions équivalentes proscrites** — [WEB R9, R10]
- [ ] API DOM utilisée sûrement : `textContent` plutôt qu'`innerHTML` — [WEB R4]
- [ ] Intégrité des ressources internes et tierces contrôlée par **SRI** — [WEB R11, R12]
- [ ] `Origin` vérifiée côté serveur pour toute requête CORS ; pas de `Access-Control-Allow-Origin: *` — [WEB R40]
- [ ] **Jeton anti-CSRF d'au moins 128 bits d'entropie** sur les appels modifiants — [WEB R38]
- [ ] `target="_blank"` accompagné de `rel="noopener"` — [WEB R45]
- [ ] `postMessage` avec origine explicite ; origine et format contrôlés en réception — [WEB R54, R55]
- [ ] Écriture de `document.domain` et usage de JSON-P proscrits — [WEB R57, R58]
- [ ] Traitements de faible confiance cloisonnés en iframe `sandbox` ou Web Worker — [WEB R48, R50, R51]
- [ ] **Profils de déploiement distincts par contexte**, profil non durci impossible à déployer en production — [WEB R59, R60]
- [ ] Aucun détail technique dans les messages d'erreur en production — [WEB R59]
- [ ] `X-Content-Type-Options: nosniff` — [DINUM]
- [ ] Authentification et contrôle d'autorisation sur tous les points d'entrée (hors santé et métadonnées publiques) — [ESS-IDOR §1] [DINUM]
- [ ] **Limitation de débit** (*rate limiting*) en place — [DINUM]
- [ ] Pagination obligatoire sur les points d'entrée de liste — [DINUM]
- [ ] API versionnées (`/v1/`, `/v2/`) — [DINUM]

## 9. Cloisonnement système

- [ ] **Besoins de cloisonnement traités dès l'initiation du projet**, au même titre que les besoins fonctionnels — [CLOIS R2]
- [ ] **Interdiction par défaut**, autorisation explicite du strict nécessaire — [CLOIS R1, R22]
- [ ] Usages identifiés et **cloisonnés entre eux** — [CLOIS R6, R8]
- [ ] **Administration traitée comme un usage à part entière**, dans son propre domaine — [CLOIS §3.2]
- [ ] Surface d'attaque minimisée : chaque domaine n'expose que les interfaces utiles à son usage — [CLOIS R7]
- [ ] Surface de friction minimisée : **appels système inutilisés interdits** — [CLOIS R9]
- [ ] Le mécanisme de cloisonnement s'exécute à un **privilège supérieur** aux tâches cloisonnées — [CLOIS R21]
- [ ] Solutions choisies pour leur prise en compte du moindre privilège — [CLOIS R3]
- [ ] Le composant **ne dégrade pas la sécurité du système hôte** et n'exige pas d'abaisser son durcissement — [CLOIS R25]
- [ ] Cloisonnement **emboîté** en défense en profondeur (ex. conteneur dans machine virtuelle) — [CLOIS §4.2.2]
- [ ] Isolation réseau entre services ; aucune interface réseau exposée à un domaine qui n'en a pas besoin — [CLOIS §5]
- [ ] Services exposés sur Internet cloisonnés du reste du système — [HYGIENE M23]
- [ ] Environnements dev / staging / production séparés, avec des accès distincts — [ESS-DEVSECOPS 9] [DINUM]

> **Ne pas surestimer les conteneurs.** Pour l'ANSSI, un conteneur *est* une frontière de sécurité, mais sa robustesse dépend du **durcissement du noyau partagé** et de la configuration effective. Un conteneur non durci sur noyau standard n'équivaut pas à une machine virtuelle — d'où la recommandation d'emboîtement.

## 10. Conteneurs et déploiement

- [ ] Images basées sur des images **minimales** (Alpine, distroless), composants inutilisés supprimés — [CLOIS R18] [DINUM]
- [ ] **Processus non exécutés en root** ; aucun conteneur privilégié ; namespace USER ID dédié par conteneur — [DOCKER R7, R7-] [CLOIS R21]
- [ ] Namespaces PID, IPC et UTS dédiés par conteneur — [DOCKER R6]
- [ ] **Capabilities Linux interdites** (`--cap-drop=ALL`), ou limitées au strict nécessaire — [DOCKER R8, R8-] [CLOIS §5]
- [ ] Systèmes de fichiers sensibles et périphériques de l'hôte isolés du conteneur — [DOCKER R1, R2, R15]
- [ ] Connexion au réseau bridge par défaut `docker0` interdite ; interface réseau de l'hôte isolée ; réseau dédié par connexion — [DOCKER R3, R4, R5]
- [ ] **Système de fichiers racine en lecture seule** (`--read-only`), stockages dédiés pour données temporaires et persistantes — [DOCKER R12, R13, R14] [CLOIS §5]
- [ ] **Ressources limitées par cgroups** dédiés (mémoire et CPU bornés par conteneur) — [DOCKER R9, R10, R11] [CLOIS §5]
- [ ] Appels système inutilisés interdits (`seccomp`) ; techniques de durcissement actives (ASLR, W⊕X, canaris) — [CLOIS R19, §5]
- [ ] Journaux des conteneurs exportés hors du conteneur — [DOCKER R16, R16-]
- [ ] Règles de durcissement appliquées aux OS hébergeant les applications — [ESS-DEVSECOPS 13]
- [ ] Images scannées avant déploiement (`trivy image`) — [DINUM]
- [ ] Sondes de vivacité et de disponibilité configurées — [DINUM]

## 11. Chaîne de développement (CI/CD)

- [ ] **La CI/CD de production est traitée comme un système d'administration** : moindre privilège, journalisation et supervision — [ESS-DEVSECOPS 3]
- [ ] Jetons **générés à la demande**, pas de jeton permanent à large portée — [ESS-DEVSECOPS 3]
- [ ] **MFA pour l'accès aux dépôts et la signature des *commits*** — [ESS-DEVSECOPS 8]
- [ ] **Infrastructures CI/CD de développement et de production séparées**, non exposées directement sur Internet — [ESS-DEVSECOPS 9]
- [ ] Infrastructure CI/CD **réinstanciée régulièrement**, sans données persistantes — [ESS-DEVSECOPS 10]
- [ ] Besoins de confidentialité évalués vis-à-vis de l'infrastructure CI/CD (localisation, SaaS public) — [ESS-DEVSECOPS 11]
- [ ] **Tests de sécurité automatisés** dans la CI : non-régression, étanchéité entre profils d'utilisateurs (dont tests IDOR non passants), analyses statique (SAST) et dynamique (DAST), conformité de l'IaC — [ESS-DEVSECOPS 6] [ESS-IDOR §1, §2]
- [ ] **Intégrité du code maintenue de bout en bout** ; tags de version des artefacts signés et signatures vérifiées — [ESS-DEVSECOPS 7]
- [ ] Cartographie des applications, droits, flux et rôles maintenue à jour — [ESS-DEVSECOPS 1]
- [ ] Analyse de risque globale menée, incluant postes des développeurs, sous-traitance et chaîne CI/CD — [ESS-DEVSECOPS 2]
- [ ] Règles de développement sécurisé imposées dans l'équipe ; revue par les pairs incluant le contrôle des droits d'accès — [ESS-DEVSECOPS 12] [ESS-IDOR §1]
- [ ] Branches protégées, revue de code obligatoire avant fusion — [DINUM]
- [ ] Contrôles bloquants positionnés avant le déploiement, pas seulement informatifs — [DINUM]

## 12. Poste de développement

- [ ] **Chiffrement du disque activé** (FileVault, LUKS, BitLocker) — [HYGIENE M31]
- [ ] Niveau de sécurité minimal sur tout le parc : verrouillage de session, mises à jour, antivirus — [HYGIENE M14]
- [ ] Pare-feu local activé et configuré — [HYGIENE M17]
- [ ] **Pas de compte administrateur pour l'usage quotidien** — [HYGIENE M29]
- [ ] Sécurisation physique des terminaux nomades — [HYGIENE M30]
- [ ] Connexion réseau sécurisée en situation de nomadisme (VPN, aucun flux en clair sur Wi-Fi public) — [HYGIENE M32]
- [ ] Équipes opérationnelles formées à la sécurité et au développement sécurisé — [HYGIENE M1]

## 13. Sauvegarde et continuité

- [ ] **Politique de sauvegarde définie et appliquée** sur les composants critiques (données, configurations et médias d'installation) — [HYGIENE M37] [ESS-BDD] [ESS-SAUV]
- [ ] **Règle « 3-2-1 »** : 3 copies distinctes sur 2 supports différents dont **1 copie hors ligne** (déconnectée du SI) — [SAUV R11, R12] [ESS-SAUV]
- [ ] Serveurs et flux de sauvegarde **cloisonnés** dans le SI d'administration (ou VLAN / zone dédiée), instance dédiée par niveau de sensibilité — [SAUV R1, R2, R3, R4]
- [ ] Flux de sauvegarde protégés par **chiffrement et authentification mutuelle** (ex. TLS) ; protection au repos alignée sur la production et gestion étudiée des clés (coffre-fort, sauvegarde hors ligne des clés) — [SAUV R28, R29, R30]
- [ ] **Restauration testée régulièrement** avec stratégie et ordre de restauration documentés ; contrôle systématique des sauvegardes (volumes, anomalies) — [SAUV R21, R22, R23] [ESS-SAUV]
- [ ] Opérations de sauvegarde traitées comme opérations d'administration sécurisée ; procédure d'isolation d'urgence du système de sauvegarde en cas d'attaque — [SAUV R13] [ESS-SAUV]
- [ ] Si sauvegardes externalisées : localisation en UE et chiffrement maîtrisé par l'entité avant envoi — [SAUV §3.5]

## 14. Gestion des incidents

- [ ] **Procédure de gestion des incidents de sécurité définie** — [HYGIENE M40]
- [ ] **Référent sécurité désigné** et connu de l'équipe — [HYGIENE M39]
- [ ] Contact CERT ministériel identifié — [DINUM]
- [ ] Capacité à révoquer des accès et rotater des secrets en urgence — [DINUM]
- [ ] Contrôles et audits de sécurité réguliers (dont tests d'intrusion), avec application des actions correctives — [HYGIENE M38 · *renforcé*] [ESS-IDOR §2]
- [ ] Analyse de risque formelle menée — [HYGIENE M41 · *renforcé*]
- [ ] Produits et services qualifiés par l'ANSSI privilégiés — [HYGIENE M42 · *renforcé*]

> Les mesures 38, 41 et 42 relèvent du niveau **renforcé** du guide d'hygiène : leur absence n'est pas une non-conformité au niveau standard, mais une marge de progression à signaler.

## 15. Architecture SI, segmentation, Zero Trust et administration

- [ ] **Dossier d'architecture technique** et cartographie / inventaire tenus à jour (sensibilité des données, flux, interconnexions, cloisonnement, MCS, PRA, supervision) — [ESS-ARCHI §2] [ADMIN R3]
- [ ] **Zones de confiance** explicitement définies et cloisonnées ; choix d'architecture motivés par des besoins métiers avérés — [ADMIN R5] [ESS-ARCHI]
- [ ] **Passerelle Internet sécurisée incontournable** pour les services exposés : double niveau de filtrage (pare-feu externe + pare-feu interne non mutualisés encadrant une DMZ), rupture protocolaire et masquage de l'architecture interne — [INTERCO R1, R2, R3, R4, R8, R13, R21]
- [ ] Aucun annuaire du SI interne exposé aux ressources de la passerelle Internet — [INTERCO R10]
- [ ] **Modèle Zero Trust** adopté comme complément à la défense périmétrique (jamais en remplacement), fondé sur des attributs de sécurité maîtrisés et à jour (ABAC : sujet, ressource, contexte) et une trajectoire progressive par cas d'usage — [ZERO-TRUST §2.3, §3.2]
- [ ] **Plan d'administration isolé** : réseau dédié (ou VPN IPsec dédié), filtrage interne/périmétrique, protocoles sécurisés et blocage des flux latéraux entre ressources administrées — [ADMIN R15, R15-, R16, R19, R20, R24]
- [ ] **Comptes d'administration individuels et dédiés**, réservés exclusivement aux tâches d'administration, protégés dans leur annuaire et journalisés — [ADMIN R27, R28, R29, R30, R31]
- [ ] **Poste d'administration dédié** (ou multi-niveaux en repli), durci, chiffré et sans accès Internet — [ADMIN R9, R9-, R10, R11, R14]

## 16. Authentification fédérée / SSO (OpenID Connect)

> Marquer **NA** uniquement si l'application n'agit ni comme client (RP) ni comme fournisseur d'identité (OP) OpenID Connect / OAuth 2.0.

- [ ] **Cinématique `Authorization Code`** utilisée en priorité (proscrire le flux *Implicit*) — [OIDC R1]
- [ ] Échanges protégés par **HTTPS / TLS conforme ANSSI** avec vérification du nom de domaine — [OIDC R3, R4, R5, R6]
- [ ] Paramètres **`state`** et **`nonce`** envoyés systématiquement, générés aléatoirement, associés à la session utilisateur et vérifiés à réception (requêtes sans `state`/`nonce` rejetées) — [OIDC R10, R11, R12, R14, R15, R16, R22]
- [ ] **Protection contre les redirections ouvertes** (`redirect_uri` strictement validée contre une liste exacte pré-enregistrée) — [OIDC R17]
- [ ] **`authorization_code`** généré aléatoirement, durée de vie très courte, lié au client OIDC, stocké sous forme d'empreinte et rendu immédiatement inutilisable après usage unique — [OIDC R18, R19, R20, R21, R30]
- [ ] **Intégrité et contenu de l'ID Token vérifiés** (`iss`, `aud`, `exp`, `nonce`, niveau d'authentification `acr`/`amr`) ; **algorithme JWS explicitement fixé** (prévention de la confusion d'algorithme / `alg: none`) — [OIDC R8, R8+, R26, R28, R29, R42, R43, R44]
- [ ] **`access_token`** transmis uniquement via l'en-tête HTTP `Authorization`, durée de validité restreinte, stocké sous forme d'empreinte côté serveur et **jamais écrit dans les journaux** — [OIDC R24, R25, R31, R32, R33]
- [ ] **Secrets clients** distincts par client OIDC, générés aléatoirement, renouvelés périodiquement, accès restreint ; secret HMAC distinct du `client_secret` — [OIDC R27, R35, R36, R37, R38]
- [ ] **Découverte automatisée et enrôlement dynamique désactivés** en production ; identité des fournisseurs de service vérifiée — [OIDC R48, R49, R51]
- [ ] Événements OIDC critiques journalisés — [OIDC R46, R47]

## 17. Cloud et hébergement

> Marquer **NA** uniquement pour une bibliothèque pure sans infrastructure ni hébergement déployé.

- [ ] **Étude d'impact métier/juridique et analyse de risques** réalisées avant toute migration ou choix d'hébergement cloud, validées au niveau approprié — [CLOUD §3]
- [ ] **Qualification SecNumCloud** alignée sur la sensibilité du SI : offres qualifiées **SecNumCloud** privilégiées pour les SI sensibles, et **infrastructures dédiées** (SecNumCloud privé/non commercial) préconisées pour les SI DR ou SIIV afin d'écarter les risques de latéralisation multi-locataires — [CLOUD §5] [IA-GEN R14]
- [ ] Localisation des données et réplications maîtrisées (territoire de l'Union européenne pour les données sensibles) — [SAUV §3.5] [CLOUD §3]
- [ ] **Maîtrise du chiffrement et des clés** en environnement non maîtrisé (chiffrement par des moyens propres à l'entité avant envoi ou gestion de clés souveraine) — [SAUV §3.5] [DINUM]
- [ ] Formation des équipes techniques et de la chefferie de projet aux technologies cloud et à leur modèle de responsabilité partagée — [CLOUD §3]
- [ ] **Réversibilité et plan de sortie** documentés (portabilité des données, de l'IaC et absence de verrouillage propriétaire critique) — [DINUM]
