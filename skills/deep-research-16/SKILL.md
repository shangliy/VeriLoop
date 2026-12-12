---
name: deep-research-16
description: Paul Klay's 16 Golden Rules of Deep Research + AERS causal rigor + EMNLP ALCE citation recall/precision + OpenAlex bidirectional snowballing, enforced deterministically via `./veriloop rigor`, `./veriloop eval-paper alce`, and `./veriloop lit-search snowball`.
---

# Deep Research 16 Golden Rules (`./veriloop rigor`)

Operationalizes high-signal research discipline into deterministic fail-closed gates (`exit code 2`) before writing or publishing any report:

1. **Decision Framing & Prioritization (Rules 01–03):** Require explicit `audience`, `decision`, `why_now`, and `impact × controllability` sub-question pruning.
2. **Source Quality, Lateral Reading & Independence (Rules 04–06):** Require primary sources, Stanford Lateral Reading vetting (`lateral_vetted=true`), and compute effective independent root-study count $N_{\text{eff}}$ (blocking single-root echo chambers).
3. **Bidirectional Citation Snowballing (Rule 07):** Run `./veriloop lit-search snowball <doi_or_arxiv>` to trace both backward foundational references and forward citing critiques.
4. **Pre-Registration, 2×2 Survivorship, Falsification & Switching Values (Rules 08–11):** Lock methodology protocol hash (`protocol_sha256`), require all 4 cells of the 2×2 survivorship matrix, test rival confounders (`falsification_checks`), and state quantitative `switching_value` red lines.
5. **Narrative Flow, Assertion-Evidence Titles & Martini Glass Visuals (Rules 12–14):** Audit Old-to-New paragraph cohesion and assertion-first titles (`./veriloop rigor check-prose`), and render assertion-evidence posters (`./veriloop poster`).
6. **Adversarial Cross-Model Critique & EMNLP ALCE Citations (Rules 15–16):** Guard against correlated LLM consensus without raw-data verification, and score independent **ALCE Citation Recall & Precision** via `./veriloop eval-paper alce`.
7. **AERS Causal Rigor:** Flag weak instruments ($F < 10$), staggered TWFE without heterogeneity-robust estimators, and post-treatment bad controls.
