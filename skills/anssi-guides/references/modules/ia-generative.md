# Module conditionnel — IA générative, RAG et systèmes agentiques

**Charger uniquement si** le projet intègre un modèle de langage (LLM), une architecture RAG (base vectorielle, embeddings, indexation de documents), des appels d'outils / MCP ou des agents autonomes.

Dérivé des trois guides officiels ANSSI vérifiés dans l'index :
- *Recommandations de sécurité pour un système d'IA générative* (`ANSSI-PA-102` v1.0, 2024) — `[IA-GEN R<n>]`
- *Recommandations de sécurité pour un système d'IA générative à enrichissement contextuel (RAG)* (`ANSSI-PA-119` v1.0, 2026) — `[RAG R<n>]`
- *Les Essentiels — Sécuriser un système IA agentique* (v1.0, 2026) — `[ESS-IA-AGENTIQUE]`

Pour consulter le texte intégral d'une recommandation avant de la citer :
```bash
python3 scripts/anssi_guides.py read recommandations-securite-systeme-IA-generative-rag --rec R8
python3 scripts/anssi_guides.py read recommandations-de-securite-pour-un-systeme-dia-generative --rec R25
```

---

## 1. Gouvernance, analyse de risque et hébergement

- [ ] **Analyse de risque menée** avant entraînement, intégration ou déploiement ; sécurité intégrée à toutes les phases du cycle de vie — [IA-GEN R1, R2] [RAG R1]
- [ ] **Périmètre informationnel et cartographie** du système d'IA / RAG strictement définis ; architectures simples et maîtrisées privilégiées — [RAG R4, R9, R10]
- [ ] **Hébergement maîtrisé** dans des environnements de confiance cohérents ; privilégier **SecNumCloud** pour un déploiement cloud sensible ; encadrer strictement les flux vers un générateur SaaS — [IA-GEN R11, R14] [RAG R11, R12, R12+]
- [ ] **Mode dégradé** prévu permettant aux services métier de fonctionner sans le système d'IA — [IA-GEN R15]
- [ ] **Évaluations et audits de sécurité** (et tests fonctionnels métier) réalisés avant mise en production et renouvelés régulièrement — [IA-GEN R23, R24] [RAG R5, R5+]

## 2. Confiance, filtrage et contrôle des actions (agents & outils)

- [ ] **Sorties du modèle et du RAG considérées comme non fiables** ; entrées et sorties filtrées (protection contre l'injection de prompt et l'exfiltration) — [IA-GEN R25] [RAG R2, R27]
- [ ] **Actions critiques jamais automatisées sans contrôle** : classer les actions en *autonome / approbation humaine obligatoire / interdite* et soumettre toute action sensible (données sensibles, droits, production) à une **approbation humaine indépendante** — [IA-GEN R9, R27] [RAG R3, R3+] [ESS-IA-AGENTIQUE §3]
- [ ] **Garde-fou déterministe et externe au modèle** devant chaque outil ou ressource, non contournable par l'agent ; refus par défaut ; vérification des effets d'un enchaînement d'actions autorisées individuellement — [ESS-IA-AGENTIQUE §5] [IA-GEN R26]
- [ ] **Aucun privilège ni confiance implicite** accordé aux agents ; revue régulière des droits et de l'inventaire des outils — [IA-GEN R35] [ESS-IA-AGENTIQUE §2, §5]

## 3. Données, droits d'accès et pipeline RAG

- [ ] **Aucun contournement des droits d'accès aux documents** : contrôle d'accès appliqué et filtrage documentaire fin respectant le besoin d'en connaître lors de la récupération — [RAG R8, R30, R30+] [IA-GEN R8]
- [ ] **Sources, connecteurs et indexation automatique restreints** ; documents filtrés avant ingestion (quarantaine pour les contenus de provenance non maîtrisée) et cycle de vie tracé — [RAG R7, R25, R25+, R26] [IA-GEN R4]
- [ ] **Minimisation et confidentialité des données** dès la conception (anonymisation/pseudonymisation, gestion du cycle de vie RGPD, pas d'entraînement sur des données non légitimement accessibles aux utilisateurs) — [IA-GEN R7, R18] [RAG R22, R23, R24]
- [ ] **Représentations vectorielles (embeddings) et données stockées protégées et chiffrées** ; maintenance et reconstruction des index anticipées — [RAG R31, R32, R33]
- [ ] **Intégrité des données d'entraînement et des fichiers du modèle** vérifiée ; formats de modèles sécurisés utilisés (éviter les formats sérialisés exécutant du code arbitraire) ; pas de ré-entraînement en production — [IA-GEN R6, R19, R20, R21]

## 4. Cloisonnement, chaîne logicielle et observabilité

- [ ] **Cloisonnement strict** entre domaines/phases du système d'IA ; **flux sortants du générateur bloqués par défaut** ; connexions entre composants chiffrées et authentifiées ; secret distinct par composant — [IA-GEN R12, R28] [RAG R13, R14, R20, R21, R21-, R35]
- [ ] **Chaîne de dépendance maîtrisée** (évaluation des bibliothèques externes, nomenclature logicielle et d'IA / SBOM + AI-BOM, MCS) — [IA-GEN R3, R5, R22] [RAG R16, R16+, R17]
- [ ] **Limitation d'usage et de ressources** des composants (quotas, budgets, prévention du déni de service) — [RAG R18]
- [ ] **Observabilité et journalisation intègres** : journaliser l'ensemble des traitements et la séquence agentique (`demande → autorisation → action → résultat`) **hors de portée de modification par l'agent**, avec détection des dérives comportementales — [IA-GEN R29] [RAG R19] [ESS-IA-AGENTIQUE §6]
- [ ] **Code généré par IA systématiquement relu** par des humains et limité pour les modules critiques — [IA-GEN R30, R31, R32]
