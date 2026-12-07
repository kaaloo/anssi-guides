# Module conditionnel — Rust

**Charger uniquement si** le projet contient un `Cargo.toml` ou un `Cargo.lock`.

Dérivé de *Règles de programmation pour le développement d'applications sécurisées en Rust* (ANSSI-PA-074 v1.0, 09/06/2020) — voir [`../sources.md`](../sources.md). Le guide compte **51 items R1 à R51** répartis en **RÈGLE** (obligatoire, 34 items) et **RECO** (recommandation, 17 items). Ce module retient les 36 items vérifiables par inspection du code, du `Cargo.toml` ou de la CI.

> Le guide est maintenu à ciel ouvert sur https://github.com/ANSSI-FR/rust-guide et indexé dans `anssi-guides` (`regles-de-programmation-pour-le-developpement-dapplications-securisees-en-rust`).

---

## 1. Chaîne d'outils et profils de compilation

- [ ] Chaîne d'outils **stable** utilisée (pas de nightly en production) — [RUST R1 · RÈGLE]
- [ ] `debug-assertions` et `overflow-checks` **non modifiées** dans `[profile.dev]` et `[profile.test]` du `Cargo.toml` — [RUST R2 · RÈGLE]
- [ ] `RUSTC`, `RUSTC_WRAPPER` et `RUSTFLAGS` laissées à leurs valeurs par défaut — [RUST R3 · RÈGLE]
- [ ] Un *linter* (`clippy`) est exécuté régulièrement, idéalement en CI — [RUST R4 · RÈGLE]
- [ ] Les réparations automatiques de `rustfix` sont **relues par un développeur**, jamais appliquées en aveugle — [RUST R6 · RÈGLE]

## 2. Dépendances

- [ ] `cargo-outdated` exécuté pour détecter les dépendances obsolètes — [RUST R7 · RÈGLE]
- [ ] `cargo-audit` exécuté pour détecter les vulnérabilités connues des dépendances — [RUST R8 · RÈGLE]

## 3. Code `unsafe`

- [ ] `#![forbid(unsafe_code)]` présent à la racine de chaque crate (`main.rs`, `lib.rs`) ou configuré via `Cargo.toml` (`[lints.rust] unsafe_code = "forbid"`) — [RUST R10 · RÈGLE]
- [ ] Si `unsafe` est présent, il relève de l'un des **trois cas tolérés** par le guide (FFI encapsulée, embarqué sur adresses fixes, fonction globalement marquée `unsafe`) et est justifié — [RUST R10 · RÈGLE]

## 4. Arithmétique entière

- [ ] Toute opération susceptible de déborder utilise `overflowing_<op>`, `checked_<op>`, `wrapping_<op>` ou le type `Wrapping` — [RUST R11 · RÈGLE]

## 5. Gestion des erreurs et `panic`

- [ ] Pas de fonction pouvant provoquer un `panic` sur une entrée non maîtrisée (`unwrap`, `expect`, `assert`, accès tableau non vérifié, division par zéro, `format!`) — [RUST R14 · RÈGLE]
- [ ] Indices d'accès aux tableaux testés, ou méthode `get` utilisée — [RUST R15 · RÈGLE]
- [ ] Un type `Error` personnalisé couvre toutes les erreurs possibles, implémentant `Error + Send + Sync + 'static` et `Display` — [RUST R12 · RECO]

## 6. Mémoire et secrets

- [ ] `std::mem::forget` / `core::mem::forget` non utilisée — [RUST R17 · RÈGLE]
- [ ] Lint `#![deny(clippy::mem_forget)]` activé — [RUST R18 · RECO]
- [ ] Pas de fuite mémoire ou de ressource via `Box::leak` — [RUST R19 · RÈGLE]
- [ ] Valeurs encapsulées dans `ManuallyDrop` correctement libérées — [RUST R20 · RÈGLE]
- [ ] Tout `into_raw` a son `from_raw` correspondant — [RUST R21 · RÈGLE]
- [ ] `std::mem::uninitialized` et `std::mem::MaybeUninit` non utilisés, ou explicitement justifiés — [RUST R22 · RÈGLE]
- [ ] **Données sensibles mises à zéro après usage** via `std::ptr::write_volatile` ou la crate `zeroize` — [RUST R23 · RÈGLE]

## 7. Traits critiques et concurrence

- [ ] Toute implémentation de `Drop` est justifiée, documentée et relue par des pairs — [RUST R24 · RECO]
- [ ] Aucun `panic` dans une implémentation de `Drop` — [RUST R25 · RÈGLE]
- [ ] Pas de cycle de références à compteurs (`Rc`/`Arc`) incluant des valeurs implémentant `Drop` — [RUST R26 · RÈGLE]
- [ ] L'effacement des secrets cryptographiques **ne repose pas uniquement sur `Drop`** — [RUST R27 · RECO]
- [ ] Implémentation manuelle de `Send` / `Sync` évitée ; si nécessaire, justifiée, documentée et relue — [RUST R28 · RECO]

## 8. Interfaçage avec du code externe (FFI)

À évaluer uniquement si le projet expose ou consomme une FFI.

- [ ] Types compatibles C exclusivement et cohérents des deux côtés de l'interface ; alias `c_*` utilisés — [RUST R32, R33, R35 · RÈGLE]
- [ ] Valeurs de types non-robustes, références, pointeurs et pointeurs de fonction externes vérifiés ; pointeurs de fonction marqués `extern` et `unsafe` — [RUST R36, R38, R40, R41, R42 · RÈGLE]
- [ ] Aucun type implémentant `Drop` traversant une FFI ; responsabilité de libération explicitement identifiée — [RUST R46, R47 · RÈGLE]
- [ ] `panic` contenus aux frontières FFI (`catch_unwind` / `std::panic`) — [RUST R16, R49 · RÈGLE]

> **`miri` et `cargo-fuzz`** sont absents du guide ANSSI v1.0 : les recommander relève du `[DINUM]`.
