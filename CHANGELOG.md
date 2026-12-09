# Changelog

## [0.3.0](https://github.com/kaaloo/anssi-guides/compare/anssi-guides-v0.2.0...anssi-guides-v0.3.0) (2026-12-09)


### Features

* **release:** package and publish offline Gemini web skill zip ([d8ea7f1](https://github.com/kaaloo/anssi-guides/commit/d8ea7f1383d86072ac8fd62164648de2b6621a2c))
* **release:** package and publish offline Gemini web skill zip ([abb8c31](https://github.com/kaaloo/anssi-guides/commit/abb8c3142293955ad4f2a26192deee5a7eb3206c))


### Bug Fixes

* **cli:** handle SQLite cache write errors and preserve --section lookup on compact summaries ([623208a](https://github.com/kaaloo/anssi-guides/commit/623208a6222918e5c3bb727ec53d13cbdb6df2be))
* **skill-package:** address Codex review findings on offline fallback, status, binary files, doc summaries, and SHA256SUMS ([4f308b3](https://github.com/kaaloo/anssi-guides/commit/4f308b314ccf5e1f7274230f59fb22dc0647f03c))
* **skill-package:** fit Gemini skill zip within 1.45 MB / 19-file web limit ([8a581c4](https://github.com/kaaloo/anssi-guides/commit/8a581c44f39ba00fc4ebbc213b50ef16d1159938))

## [0.2.0](https://github.com/kaaloo/anssi-guides/compare/anssi-guides-v0.1.0...anssi-guides-v0.2.0) (2026-12-07)


### Features

* **skill:** unify ANSSI & DINUM security checklist, audit workflow, and expanded topics ([6da76ff](https://github.com/kaaloo/anssi-guides/commit/6da76ff988c275a0a2f0aaa987772ce69314f634))
* **skill:** unify ANSSI & DINUM security checklist, audit workflow, and expanded topics ([88a51dc](https://github.com/kaaloo/anssi-guides/commit/88a51dc5a9bb40b2142d9078bb37d48d66850c4a))


### Bug Fixes

* **extractor:** extract doc_version from revision tables and ignore Licence Ouverte ([3d37601](https://github.com/kaaloo/anssi-guides/commit/3d37601d45c4d4eada2865916968eab29a8cfba6))
* **extractor:** extract doc_version from revision tables and ignore Licence Ouverte ([dcc4ca3](https://github.com/kaaloo/anssi-guides/commit/dcc4ca3b8a2c45319dd92c94d772e13ca250cb3e))

## 0.1.0 (2026-12-07)


### Features

* add incremental ANSSI sync pipeline and SQLite FTS5 index builder ([08557ae](https://github.com/kaaloo/anssi-guides/commit/08557ae64b824efeb0922989ab5f0de87d19daba))
* add stdlib query CLI and portable ANSSI Agent Skill ([2205ef8](https://github.com/kaaloo/anssi-guides/commit/2205ef88231f3fb4907cefb9365e6e00f5641802))
* add stdlib query CLI and portable ANSSI Agent Skill ([50ea2a5](https://github.com/kaaloo/anssi-guides/commit/50ea2a5051ddfdde64a9e8bfe37c4aea411ec817))


### Bug Fixes

* **ci:** align folded YAML indentation in dependabot-auto-merge ([5efbb7e](https://github.com/kaaloo/anssi-guides/commit/5efbb7e706016971dabb261dd7756c9f0c7ec254))
* **ci:** align folded YAML indentation in dependabot-auto-merge ([fee154b](https://github.com/kaaloo/anssi-guides/commit/fee154bff78758c1b90759f128b5c417878a5667))
* **ci:** use scoped GitHub App token for Dependabot auto-merge ([31f9dd5](https://github.com/kaaloo/anssi-guides/commit/31f9dd5bfe230683895b2691a2cf2740f953ae65))
* **cli:** address Codex review findings on filters, offline conflict, temp manifest, status DB override, and read timeouts ([c8c173d](https://github.com/kaaloo/anssi-guides/commit/c8c173d9ff85f2b73d5168adc4c8310438a3dda1))
* **cli:** normalize combining accents before tokenizing indexed and live search queries ([8e764d2](https://github.com/kaaloo/anssi-guides/commit/8e764d2456e52d5428bef200978d22f2af79f61b))
* **cli:** preserve Unicode ligatures and accented filters, escape SQLite URIs, reject --rec on live search ([67f2322](https://github.com/kaaloo/anssi-guides/commit/67f23224f711ada843e67c27c818ff2ecf12d6e8))
* **extractor:** preserve exact per-chunk page bounds when splitting oversized segments ([8778183](https://github.com/kaaloo/anssi-guides/commit/877818352efbdabf05ee53da0c333fbad0c0f05a))
* **release:** bump anssi-guides version in uv.lock via release-please ([ae6acb2](https://github.com/kaaloo/anssi-guides/commit/ae6acb255cf2eeed8cedb9c87e58a6a171ac6e50))
* **sync:** fix jq piping, include doc hashes in fingerprint, guard empty corpus, unwrap soft hyphens ([540f015](https://github.com/kaaloo/anssi-guides/commit/540f01514516e3426719c9ece5418e04d39f6e08))
* **sync:** preserve last observed document signatures across transient download failures ([558a3aa](https://github.com/kaaloo/anssi-guides/commit/558a3aa08409f277fd26a6941eef2db3f4439507))
* **sync:** reject empty extractions, generate release-notes.md, and notify before publish ([25e2d8c](https://github.com/kaaloo/anssi-guides/commit/25e2d8c0eea608bd6b893c346ba9bce4c6320b89))
