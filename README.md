<a name="readme-top"></a>

<div align="center">
  <img src="docs/assets/veriloop_logo.png" alt="VeriLoop Logo" width="820" />
  <h1 align="center">VeriLoop: Full-Stack Autonomous Research Engine &amp; Deterministic Verification Kernel</h1>
  <p align="center">
    <strong>6 Zero-Dependency Engines · Level-1 &amp; Level-2 Research OS · 90+ Skills · 115 Real RTX 3060 Ti Runs · Drop-In Forensic PDF Auditor</strong>
  </p>
</div>

<div align="center">
  <a href="https://shangliy.github.io/VeriLoop/"><img src="https://img.shields.io/badge/Project-Homepage-0072B2?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Project Homepage" /></a>
  <a href="https://shangliy.github.io/VeriLoop/demo/studio_snapshot.html"><img src="https://img.shields.io/badge/Live-VeriLoop%20Studio-059669?style=for-the-badge&logo=vercel&logoColor=white" alt="Live VeriLoop Studio" /></a>
  <a href="https://shangliy.github.io/VeriLoop/demo/review_ui.html"><img src="https://img.shields.io/badge/Live-Audit%20Workbench-0284C7?style=for-the-badge&logo=checkmarx&logoColor=white" alt="Live Review UI" /></a>
  <br />
  <a href="https://arxiv.org/abs/2611.38363"><img src="https://img.shields.io/badge/arXiv-2611.38363-B31B1B?style=for-the-badge&logo=arxiv&logoColor=white" alt="arXiv:2611.38363" /></a>
  <a href="paper/main_icml2027.pdf"><img src="https://img.shields.io/badge/Paper-ICML%208--Page-1E293B?style=for-the-badge&logo=adobeacrobatreader&logoColor=F87171" alt="ICML 8-Page Paper" /></a>
  <a href="#benchmark-results"><img src="https://img.shields.io/badge/Benchmark-245%20Paired%20%2B%2021%20Unseen-0072B2?style=for-the-badge" alt="Frozen Benchmark" /></a>
  <br />
  <a href="https://github.com/shangliy/VeriLoop/actions/workflows/test-suite.yml"><img src="https://img.shields.io/badge/CI%20Tests-Passing%20(Linux%20%2B%20macOS)-16A34A?style=for-the-badge&logo=githubactions&logoColor=white" alt="CI Tests" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-059669?style=for-the-badge" alt="MIT License" /></a>
  <a href="README_CN.md"><img src="https://img.shields.io/badge/%E4%B8%AD%E6%96%87%E6%96%87%E6%A1%A3-README__CN-D97706?style=for-the-badge" alt="中文文档" /></a>
</div>

<br />

**Evaluation scope** A+C+E+F+G are 280 contract and regression tests visible during development. Attributable mechanical detections were 0/2 natural defects and 4/5 constructed twins. [Replay notes](benchmark_audit/README.md)

[Bind headline numbers to experiment keys](docs/EVIDENCE_BINDING.md) and recompute seed statistics before release.

[Phase 3 controlled evaluation](eval/phase3/README.md) covers report errors, upstream split errors and archived reviewer votes.

[Research handoff and source review](docs/RESEARCH_HANDOFF.md) · [Paired workflow audit](eval/workflow_comparison/README.md) · [Replay and CI attestation](eval/independent/README.md) · [PaperDraw plots and PDF checks](docs/PAPERDRAW.md)

Studio is read-only by default. Log in as `studio` with the session password printed in the terminal. Use `--enable-exec` for local pipeline and gate actions. The gate requires a nonempty claims ledger. [Verification scope and migration](KERNEL.md)

> **30-Second Install** (zero `pip install` for core — works across Claude Code, Codex, Antigravity, Cursor, Gemini CLI & Vercel Skills):
> ```bash
> # Claude Code:  /plugin marketplace add shangliy/VeriLoop  &&  /plugin install veriloop@veriloop
> # Codex CLI:    codex plugin marketplace add shangliy/VeriLoop  &&  codex plugin add veriloop@veriloop
> # Antigravity:  agy plugin install https://github.com/shangliy/VeriLoop
> # Any Agent:    npx skills add shangliy/VeriLoop --list
> # Or 10s local demo ($0 API):  git clone https://github.com/shangliy/VeriLoop && cd VeriLoop && ./veriloop demo
> ```

**VeriLoop** is an end-to-end, zero-dependency **autonomous scientific research platform & fail-closed verification kernel (`G1–G10`)** engineered to run real experiments AND verify every number, script, figure, citation, and claim down to the byte before release. Built on pure Python 3.10+ stdlib (`0` external runtime dependencies, `111+6` CI tests passing), it protects any LLM backend (**Claude Code, Codex CLI, Gemini CLI, Cursor, Antigravity, OpenCode**):

| What goes wrong without VeriLoop | What VeriLoop enforces (`exit code 2` on drift) |
|---|---|
| Agent polishes draft → rounds `82.66%` to `88.42%`, drops 95% CI, or flips `-1.25%` to `+1.25%` | **G8 Manifest Lock** blocks any altered decimal, dropped CI, or sign/polarity flip against SHA-256 `verified_manifest.json` |
| LLM inserts plausible-looking fake BibTeX keys or off-topic citations | **G9 4-Layer Citation Gate** checks arXiv → CrossRef/DataCite DOI → S2 → abstract relevance & auto-quarantines bad entries to `quarantined.bib` |
| Multi-round LLM polish degrades quality or injects defensive self-undermining / AI clichés | **G10 + Monotonic Rollback** reverts any regressive pass (`40% → 0%` regression) and flags AI clichés & defensive self-undermining prose |
| Agent silently edits frozen `out/*.log` or obeys prompt injections inside scraped papers | **Runtime `PreToolUse` Anti-Tamper Hook** + **`./veriloop evidence scan-injection`** protect locked evidence & isolate untrusted data |

- **Full-Stack Autonomous Research OS (`ingest` → `sandbox` → `research` → `bind` → `gate` → `studio`):** Launch from an idea + baseline repo (**Level 1**) or directly from arXiv reference papers via static LaTeX↔AST alignment (**Level 2**), backed by `90+` composable research lifecycle skills and crash-resumable `state.json` orchestration.
- **Proven Across 3 Domains on Local Hardware (`115` RTX 3060 Ti Runs):** Real end-to-end studies compiled into standalone ICML PDFs across **CV (42 runs)**, **GNN (60 runs, diagnosing & fixing 8-layer GCNII collapse `+54 pp`)**, and **RecSys (13 runs, diagnosing & fixing SimGCL collapse)** — all **`416/416 (100.0%)`** expanded PDF decimals traced.
- **Zero-Cost Deterministic Core + Byte-Stable Log-to-LaTeX Binding:** Directly parses TensorBoard `.tfevents`, W&B, CSV, and JSONL logs into `\newcommand` macros, Booktabs tables, and Okabe-Ito vector PDFs; enforces AST hygiene (`0.0%` FPR), SHA-256 claim hashes (`G1–G7`), and live arXiv/Crossref/S2 citation checks with exit-code-`2` hard blocking.
- **Drop-In Forensic Auditor for Any AI Agent (`./veriloop compare-bench`) & Live Web Cockpits:** Audit third-party research agents at `$0` cost (uncovering `25` unlogged/log-exceeding table metrics across 7 official `HKUDS/AI-Researcher` PDFs) and inspect every claim interactively in **VeriLoop Studio** and the split-pane **Audit Workbench**.

> **Repository vs. Companion Paper Scope:** This repository delivers the complete **v5 full-stack engineering platform** (orchestrator, Docker GPU sandbox, Studio cockpit, 90+ skills, and drop-in external auditor). Our companion paper ([arXiv:2611.38363](https://arxiv.org/abs/2611.38363) · [ICML 8-Page PDF](paper/main_icml2027.pdf)) isolates and evaluates the **four core scientific contributions**: *(1)* decoupling stochastic exploration from a stdlib deterministic verification core + path-isolated cross-model auditing, *(2)* a `16`-workspace (`245`-trial) SHA-256 frozen benchmark quantifying yield-vs-recall trade-offs, *(3)* honest out-of-sample FPR calibration on `21` strictly unseen `SciIntegrity-Bench` scenarios (`0.0%` AST FPR, `1.04%` number-level FPR), and *(4)* zero-override external forensic auditing + self-audited manuscript release.

---

<p align="center">
  <img src="docs/assets/hero_demo.gif" alt="VeriLoop Fail-Closed G1-G10 Verification Loop Demo" width="92%" />
  <br />
  <em>End-to-end fail-closed loop: catches fabricated numbers, dropped CIs, hallucinated citations, and embedded prompt injections (<code>exit code 2</code>) → auto-binds logs &amp; monotonically self-heals → delivers verified Overleaf ZIP &amp; Audit UI.</em>
</p>

<p align="center">
  <img src="docs/assets/veriloop_overview.png" alt="VeriLoop v5 Hand-Drawn Architecture Sheet" width="100%" />
  <br />
  <em>VeriLoop v5 full-stack architecture — Level-1/2 entry, arXiv↔AST ingest, isolated GPU sandbox, byte-stable log binding, dual-layer hard gate with <code>rc=2</code> repair loop, and live Studio / Audit UI release.</em>
</p>

---

### Honest Scope

| VeriLoop **does** | VeriLoop **does not** |
|---|---|
| Enforce deterministic, fail-closed checks (`exit code 2`) across execution (`G1–G7`), writing/citations/layout (`G8–G10`), non-experimental evidence ledgers (`./veriloop evidence`), and indirect prompt injections | Guarantee scientific truth, novel hypotheses, or peer-review acceptance on its own |
| Keep failed checks, reverted regressions (`refinement_worklog.json`), and `unresolved` claims visibly on the record | Hide negative results or claim unmeasured productivity multipliers |
| Run its entire verification, binding, literature-search, and evaluation kernel on pure Python 3.10+ stdlib (`0` required pip deps) | Replace independent human or cross-model judgment on subtle semantic/causal flaws |

---

<span id="news"></span>
## News

- **`[v5.8]`** **Truth-Locked P(Accept) Calibrator (`./veriloop accept-cal`), RSI-Compass / RSI-Exam Verifier Contracts (`./veriloop rsi-compass`), MinRSI Collapse Guard, & Offline Benchmark Evaluations**:
  - **Offline Contract Evaluations on [AutoResearch Arena](https://github.com/agentos-openlab/autoresearch-arena) (`$0` API / `$0` cloud GPU, official host scorers & canonical splits; upstream adapter PR `#12`):**
    - **`TDC-ADMET-Tox` (pure CPU 4-vCPU, 4-config contract):** Passed both `validate_tdc_admet_tox_run.py --stage framework` and `--stage final` (`16/16` claims traced, zero test-label access); salt-stripped multi-view RDKit + regularized CatBoost/LightGBM/XGBoost/ExtraTrees/RF (`run_003`, val `0.8660`) reached **`0.8751`** Macro AUROC (`AMES = 0.8714`, `hERG = 0.8487`, `DILI = 0.9052`, Macro AUPRC `0.9102`; published framework range `0.8046–0.8493`).
    - **`PsyDefDetect` (canonical 160/40 dialogue split):** Offline `bge-large-en-v1.5` + `bge-m3` + DMRS clinical prototypes + balanced word/char TF-IDF (`run_003`, 5-fold dialogue CV `0.2376`, zero eval-label access) reached **`0.2615`** Macro-F1 over positive classes 1–8 (`Macro-F1 0–8 = 0.3192`, `Acc = 0.5011`; published framework range `0.1782–0.2282`).
  - **Isolated Modal L40S Evaluation on [RSI-Compass](https://github.com/hypervolve-ai/rsi-compass) ProteinGym Task B (`v0.3.0`, 14 assays / 15,798 hidden variants, 3-volume offline `python3 -I` verifier):** Cross-assay universal multi-task + conditional mutant-masked epistasis + Kermut-GP + dual-space residual ensemble reached **`0.6763` `mean_spearman`** (`mean_auc = 0.8705`, `mean_ndcg_10 = 0.8382`, `183.95s`, row-order invariant; reference open-weight entries `0.6008–0.6713`, live proprietary frontier entries `0.7094–0.7330`; details in [`docs/RSI_COMPASS_INTEGRATION.md`](docs/RSI_COMPASS_INTEGRATION.md)).
  - Shipped **`./veriloop rsi-compass`** ([`tools/rsi_compass_adapter.py`](tools/rsi_compass_adapter.py)) exporting byte-for-byte SHA-256-verified Harbor `0.26.0` `ExperienceSpec` packages, outer-loop Anti-Negative-Transfer evolution guard, **RSI-Exam 1.0** single-shot sealed hidden verifier template (`emit-verifier-template`), and **RSI-Audit** 8-point pre-experiment anti-false-reject Verifier Audit (`audit-verifier`).
  - Hardened the RSI iterative controller ([`tools/rsi_harbor_agent.py`](tools/rsi_harbor_agent.py)) and paper evaluator ([`tools/eval_paper.py`](tools/eval_paper.py)) against three frontier failure modes: **MinRSI Gen-17 inverted-U tool-call collapse** (`ToolCallCollapseMonitor` auto early-stop & rollback to peak checkpoint), **`@deliprao` multi-option position bias (`10.5%–41.2%`)** (`./veriloop eval-paper cyclic-check`), and **Stanford CS329A ACH** Popperian falsification + **Orchestrator vs. Read-Only Adversarial Verifier** role decoupling (`./veriloop eval-paper ach-check`).
  - Shipped **`./veriloop accept-cal`** ([`tools/accept_cal.py`](tools/accept_cal.py)) and **`skills/p-accept-loop/SKILL.md`** (inspired by [P-Accept v3.0](https://github.com/mikutyan4/P-Accept)) in **pure Python 3.10+ stdlib** (0 numpy/scipy/sklearn deps): 19-venue Bayesian prior-odds & Arbuzov venue-noise Oracle calibration, zero-leak blinding sanitizer & leakage auditor, pre-flight weak-model blocker (`mini`/`nano`/`flash`/`haiku`/`<30B`), runtime **Somers' $D$** peer-tier sanity check, tamper-visible SHA-256 protocol compliance receipt, and VeriLoop's **Anti-Goodhart Paper-Compiler Gate** (`guard-step`) locking G8 numbers, BibTeX keys, overclaims, and monotonic $P(\text{Accept})$ rollback so iterative `P(Accept)` climbing can never reward-hack or fabricate results.
  - Added **Suite G (`N=40`)** (`100.00%` recall `20/20`, `0.00%` FPR `0/20`), bringing deterministic **Suites A+C+E+F+G (`N=280`, 26 gate families)** to **`100.00%` recall (`140/140`, CI `[97.33%, 100.00%]`) & `0.00%` FPR (`0/140`, `[0.00%, 2.67%]`)**, and full dual-layer **A+C+D+E+F+G (`N=300` binary + `20` rollback = `320` total)** to **`100.00%` recall (`150/150`, `[97.50%, 100.00%]`) & `0.00%` FPR (`0/150`, `[0.00%, 2.50%]`)** (`135` verifiable + `6` catalog tests passing across `98` skills).
- **`[v5.7]`** **16-Rule Deep-Research Rigor (`./veriloop rigor`), PaperJury Due-Process ESVR (`./veriloop jury`), EMNLP ALCE, OpenAlex Snowballing, & Zero-Dep Paper2Poster (`./veriloop poster`)**:
  - Shipped **`./veriloop rigor`** ([`tools/research_rigor.py`](tools/research_rigor.py)) + **`skills/deep-research-16/SKILL.md`** encoding Paul Klay's 16 Golden Rules (decision framing, Stanford Lateral Reading, root-source independence $N_{\text{eff}}$, pre-registered protocol hash, 2×2 survivorship matrix, active falsification, quantitative switching-value red lines, Old-to-New cohesion, Assertion-Evidence titles) + **AERS** causal rigor traps (weak IV $F<10$, staggered TWFE, post-treatment bad controls), plus **`./veriloop eval-paper alce`** (EMNLP ALCE Citation Recall & Precision) and **`./veriloop lit-search snowball`** (bidirectional backward+forward citation snowballing).
  - Shipped **`./veriloop jury`** ([`tools/paper_jury.py`](tools/paper_jury.py)) + **`skills/paper-jury/SKILL.md`** (inspired by [PaperJury](https://github.com/Spark-To-Paper-Skills/paperjury), `arXiv:2606.16322`) adding stable paragraph decomposition, 3-way due-process triage (`valid-fixable` / `author-required` / `invalid-drop`), and ESVR edit-safety guardrails (frozen anchors, single-paragraph edit cap, cross-section impact check).
  - Shipped **`./veriloop poster`** ([`tools/paper_poster.py`](tools/paper_poster.py), inspired by [Paper2Poster](https://github.com/Paper2Poster/Paper2Poster), NeurIPS 2025 D&B) generating print-ready 3-column Assertion-Evidence HTML posters, auto-extracted **PaperQuiz** checks, and 100% numeric fidelity auditing at `$0`.
  - Expanded [`eval/v3_manuscript_gates/`](eval/v3_manuscript_gates/) to **development-visible regression cases (`N=280`, A+C+E+F+G)**: **Suite F (`N=40`)** achieves **`100.00%` recall (`20/20`), `0.00%` FPR (`0/20`), `0.182 ms`/case (`$0.00`)** vs. blind vanilla **`claude-haiku`** head-to-head (`95.00%` F1, `95.00%` recall — misses SHA-256 protocol tampering, `5.00%` FPR, `4,295.88 ms`/case, `$0.1204`, `23,604×` slower), raising deterministic **Suites A+C+E+F (`N=240`, 21 gate families)** to **`100.00%` recall (`120/120`, CI `[96.90%, 100.00%]`) & `0.00%` FPR (`0/120`, `[0.00%, 3.10%]`)**, and full dual-layer **A+C+D+E+F (`N=260`)** to **`100.00%` recall (`130/130`, `[97.13%, 100.00%]`) & `0.00%` FPR (`0/130`, `[0.00%, 2.87%]`)** (`130` verifiable + `6` catalog tests passing across `97` skills; 8-page ICML companion paper refreshed with `222/222` traced numbers and `0` audit warnings).
- **`[v5.6]`** **PaperDoctor 3-Tier Diagnosis (`./veriloop doctor`), Dual-Layer Benchmark v3.2 (`N=240`), Closed-Loop Refinement (`./veriloop refine`), and G8 / Injection Hardening**:
  - Shipped **`./veriloop doctor`** ([`tools/paper_doctor.py`](tools/paper_doctor.py)) and **`skills/paper-doctor/SKILL.md`**, synthesizing [PaperDoctor](https://github.com/QinghongLin/paperdoctor)'s L1→L2→L3 claim-centric typed-verifier architecture (`Where / Why / How` triples, [optional upstream review import](docs/PAPERDOCTOR.md), worst-case severity merge, interactive HTML with non-destructive human notes) in **pure Python 3.10+ stdlib** (0 pip deps, 0 paid Mathpix/MinerU keys) atop VeriLoop's fail-closed core.
  - [Screen literature with ASReview and export an RW research handoff](docs/SCREENING_HANDOFF.md).
  - Upgraded `veriloop_write/gates/g8_fact_lock.py` (`g8_polarity_claim` **`50.00% → 100.00%`**, `0.00%` FPR) and `tools/evidence_ledger.py` (`prompt_injection_guard` **`50.00% → 100.00%`**, `0.00%` FPR), and expanded [`eval/v3_manuscript_gates/`](eval/v3_manuscript_gates/) to **`N=240` controlled cases across 5 suites**:
    - **Deterministic Suites A+C+E (`N=200`, 16 gate/diagnosis families at `$0`)**: **`100.00%` recall** (`100/100`, 95% CI `[96.30%, 100.00%]`), **`0.00%` FPR** (`0/100`, `[0.00%, 3.70%]`), **`100.0%` grounded locus rate** on Suite E (`N=40` PaperDoctor code/abstract/theory/CI/ablation diagnosis) — outperforming a head-to-head vanilla `claude-haiku` reviewer (`80.85%` F1, `40.00%` FPR, `11.11%` exact `file:line` locus, `5,611 ms`/paper) by **`+19.15` F1**, **`-40.00%` FPR**, **`+88.89%` exact grounding**, and **`121×` speed** (`46.27 ms` at `$0`).
    - **Adversarial Semantic Boundary Suite D (`N=20`)**: Layer-1 records `0.00%` non-lexical recall and `0.00%` hard-clean FPR, which blind Layer-2 **`gemini-3.1-pro-preview`** closes to **`100.00%` recall (`10/10`) and `0.00%` FPR (`0/10`)** — yielding **`100.00%` full dual-layer recall (`110/110`, `[96.63%, 100.00%]`) and `0.00%` FPR (`0/110`, `[0.00%, 3.37%]`)** across all `220` binary cases (A+C+D+E).
  - Shipped **`./veriloop refine`** ([`tools/theory_exp_loop.py`](tools/theory_exp_loop.py)), `claims.py G4b` no-premature-surrender L1→L2→L3 gate, and v3.3 fast-turn diff-aware failure memory + workload-coverage gate in `tools/rsi_harbor_agent.py` (`126` verifiable + `6` catalog tests passing; companion 8-page ICML PDF refreshed with `0` PDF/lint/reverse-outline warnings).
- **`[v5.5]`** Live autonomous **Modal + Harbor + Gemini** RSI Bench verification & **Paper Writing Fusion**:
  - Verified **`VeriLoopHarborAgent`** end-to-end inside isolated **Modal** sandboxes across all 3 standard-Modal-compatible CPU Scale AI RSI Bench tasks (`0/3` invalid, `0/3` exceptions, **3/3 beat hidden baseline**, **`+0.2621`** official mean normalized hidden score): `online-feature-scheduling` **`52.31 → 64.68`** (`+23.63%`, `+12.36` margin, `norm=+0.2593`, `beats_reference=1`, `gemini-3.8-flash` w/ diff-aware memory), `projected-graph-navigation` **`0.00 → 50.49`** (`+0.5049` norm via forced pivot, `beats_reference=1`, `gemini-3.8-flash`), and `wanda-llm-pruning` **`43.74 → 44.99`** (`+2.86%`, `+1.25` margin via forced pivot + timeout-edit salvage, `valid_workloads=3`, `gemini-3.1-pro-preview`; [full report](docs/RSI_BENCH_REPORT.md)).
  - Shipped **`skills/paper-writing-fusion/SKILL.md`** and deterministic **`./veriloop reverse-outline`** ([`tools/reverse_outline.py`](tools/reverse_outline.py)) fusing Peng Sida reverse outlining, PaperSpine rationale matrices, Nature prose tightening, personal voice cadence calibration, evidence-locked separation, and anti-defensive framing into G10 (`119` verifiable + `6` catalog tests passing).
- **`[v5.4]`** Full-lifecycle cross-ecosystem upgrade & companion paper refresh: synced upstream **ARIS** fixes + `mcp-servers/cursor-exec`; shipped **`./veriloop lit-search`** (`locate`, `--blocks`/`--exclude`/`--cutoff`, L0 `baseline-hunt`, `audit-attribution`), **`./veriloop eval-paper`** (`ReferenceF1` + position-debiased blind SxS), **`./veriloop evidence`** (strict `supported`/`contested`/`refuted`/`unresolved` evidence-synthesis ledger + indirect prompt-injection guard), monotonic non-degradation rollback in `veriloop_write`, TeX/PDF float-placement + 2×2 visual grid audits, and PaperBanana-augmented `figure-forge`. Added controlled **`N=100` manuscript regression suite (`92.00%` recall, `100.00%` precision, `0.00%` FPR)** and **`N=20` rollback ablation (`40% → 0%` regressions)** into the self-audited 8-page ICML paper ([`paper/main_icml2027.pdf`](paper/main_icml2027.pdf)).

- **`[v5.3]`** Upgraded **`./veriloop rsi-agent`** ([`tools/rsi_harbor_agent.py`](tools/rsi_harbor_agent.py)) to **Harbor v3** — adding an **Evolutionary Top-K Diverse Beam Archive** (`--beam-width`, `beam_archive.json`, rotating secondary parents on forced pivots), **Cross-Round Failure-Root-Cause Memory** (`failure_memory.json` injected as `DO-NOT-REPEAT` lessons), leaderboard `normalized_score` tracking (`--theoretical-best`), and a native/offline-testable Harbor `BaseInstalledAgent` adapter (`VeriLoopHarborAgent`; `5/5` unit tests). In strictly leak-free blind hidden evaluation across all 3 pure-CPU zero-download Scale AI RSI Bench tasks, VeriLoop raised **`overall_normalized_best` to `0.3755`** (2-round `overall_normalized_mean = 0.3731`, single-round peak `0.3748`, up from `0.3354`; `online-feature-scheduling` **`78.13`** `+49.35%` vs Ref, `projected-graph-navigation` **`55.58`** `+5.58` vs PVLDB RoarGraph Ref, `anytime-valid-improvement-auditor` **`3992.63`** `+2.93%`; all evaluated trials valid, `0` invalid — [full report](docs/RSI_BENCH_REPORT.md)).
- **`[v5.1]`** Shipped **`veriloop_write/`** — the automated top-venue writing & **G8–G10 hard-gate self-healing loop** downstream of G7 (`./veriloop write`, `./veriloop export-manifest`, `./veriloop audit-figures`, `./veriloop checklist`, and `skills/venue-polish/SKILL.md`): S8 exemplar harvest + cached venue Style Cards, S9 manifest-locked drafting & 3-in-1 de-AI polish, **G8** bidirectional fact/sign-flip/CI/polarity/causal-robustness diff gate, **G9** 4-layer citation verification (arXiv → CrossRef/DataCite DOI → S2 → abstract relevance) with auto-`quarantined.bib`, **G10** EN/ZH de-AIGC + invisible/homoglyph hygiene + LaTeX compile self-healing, **artifact-idempotent multi-stage checkpoints** (`--mode gate-outline` / `gate-draft` + `--resume`), native **AERS/StatsPAI Step 8.5 `result.json`** bridge, **stdlib figure compliance & WCAG 2.2 palette auditor** (`ml_venue` / `nature` / `science` / `cell` / `plos` / `ssci_aer`), **6 pluggable reporting-guideline packs** (`ml_venue` / `empirical_aer` / `consort` / `consort_ai` / `strobe` / `prisma`), and turnkey **`overleaf_bundle.zip`** + **`AUDIT_REPORT.md`** delivery (`87` verifiable + `6` catalog tests passing).
- **`[v5.0]`** Shipped the full-stack v5 engine (**`ingest`**, **`sandbox`** + `docker/Dockerfile.gpu`, **`research`** Level-1/2 orchestrator, **`studio`** SSE web cockpit, and **`compare-bench`** external auditor), expanded our local RTX 3060 Ti portfolio to **`115` runs across 3 compiled ICML PDFs (CV + GNN + RecSys, `416/416` traced)**, audited all 7 official `HKUDS/AI-Researcher` showcases (`25` forensically unlogged metrics flagged, `0/79` AST FPs), and launched the redesigned [Project Homepage](https://shangliy.github.io/VeriLoop/). Cross-platform CI (`ubuntu-latest` + `macos-latest`) passes **`68/68` core suites (`0` failures)**.
- **`[v4.0]`** Completed the **42-run NVIDIA RTX 3060 Ti real-GPU overnight CV study** (`92.47 min`, `195/195` expanded PDF numbers traced, `14/14` live Wiki stage checks, `10/10` online-verified citations), plus byte-deterministic `paper_bind.py`, `review_ui.py`, and `pdf_audit.py`.
- **`[v2.0–v3.0]`** Released the publicly committed **zero-override frozen benchmark** (`16` SHA-256 workspaces, `245` paired trials + `21` strictly unseen `SciIntegrity-Bench` scenarios), integrated [Best-Paper-Writing-Skill](https://github.com/shangliy/Best-Paper-Writing-Skill) (CC BY 4.0), and published the self-audited companion paper ([arXiv PDF](paper/main.pdf) · [ICML 8-page PDF](paper/main_icml2027.pdf)).

---

<span id="table-of-contents"></span>
## Table of Contents

- [News](#news)
- [Two-Level Autonomous Research Entry](#two-level-entry)
- [VeriLoop-Write: Automated Top-Venue Writing &amp; G8–G10 Self-Healing Loop](#veriloop-write)
- [VeriLoop Studio &amp; Interactive Audit Workbench](#veriloop-studio)
- [How VeriLoop Compares](#how-veriloop-compares)
- [Benchmark Results, 115-Run GPU Portfolio &amp; External Audit](#benchmark-results)
- [Quick Start](#quick-start)
- [Unified CLI Reference (`./veriloop`)](#unified-cli-reference)
- [Repository Structure](#repository-structure)
- [Attribution &amp; Citation](#attribution-and-citation)

---

<span id="two-level-entry"></span>
## ✨ Two-Level Autonomous Research Entry

**VeriLoop** accepts research tasks at two levels — both wired into the same crash-resumable 7-stage pipeline (`ingest → ideate_and_register → execute → bind → draft → gate_and_repair → package_and_ui`):

1. **Level 1 — Idea-Driven Implementation (`--level 1 --idea "..." --repo ...`):**
   Provide your concrete hypothesis and baseline repo. VeriLoop statically indexes the repo via Python AST, registers falsifiable claims (`G1–G7`), executes multi-seed runs inside a local or Docker GPU sandbox with NaN/OOM watchdogs, binds raw logs into LaTeX macros/figures, and enforces hard exit-code-2 verification.
2. **Level 2 — Reference-Paper Discovery (`--level 2 --papers <arxiv_id...> --auto-clone-github`):**
   Provide reference arXiv IDs without a fixed design. `./veriloop ingest` downloads raw arXiv LaTeX e-print tarballs, extracts equations/sections/hyperparameters/GitHub links, aligns paper equations directly to baseline Python AST `file:line` symbols (`wiki/INGEST_MAP.md`), and flags unmatched equations into a Layer-2 verification watchlist.

> **Live Verified Example (`./veriloop ingest --arxiv 1706.04599 --repo examples/gpu-overnight-research/code`):** Automatically fetches Guo et al. (ICML 2017) raw LaTeX sources (`13` equations, `14` sections, official repo `github.com/gpleiss/temperature_scaling`) and maps `calibration_methods.tex:L142 (scaling)` & `L152 (temp)` → `fit_temperature_on_val` (`run_overnight_study.py:L241`) and `definitions.tex:L70 (ece)` → `compute_metrics_from_logits` (`L220`) at `$0` LLM cost.

---

<span id="veriloop-write"></span>
## ✍️ VeriLoop-Write: Automated Top-Venue Writing & G8–G10 Self-Healing Loop

Downstream of VeriLoop's **G1–G7** experiment gates, **[`veriloop_write/`](veriloop_write/README.md)** turns a SHA-256-locked `verified_manifest.json` (exported from VeriLoop `paper_bind.py` or an AERS/StatsPAI Step 8.5 `result.json`) into a camera-ready, Overleaf-ready manuscript with zero silent numeric drift, zero hallucinated citations, and zero AI-slop prose:

```text
G1–G7 Verified Workspace ──▶ ./veriloop export-manifest ──▶ verified_manifest.json (SHA-256)
                                                                     │
  Phase 2 (S8)  OpenAlex / S2 / arXiv Exemplar Harvest (8–12 papers) ─▶ cached venue_style_card.md
  Phase 3 (S9)  Pass 1: Manifest-Locked Section Draft ──▶ Pass 2: 3-in-1 venue-polish Refinement
  Phase 4       Hard Self-Healing Loop (up to N rounds via violations.json):
                  ├─ G8  Fact, CI, p-Value, Sign-Flip, Polarity, Cite & Causal-Robustness Diff Gate
                  ├─ G9  4-Layer Citation Verification (arXiv → CrossRef/DataCite DOI → S2 → Abstract)
                  │      + Auto-Quarantine of fabricated/mismatched entries into quarantined.bib
                  ├─ G10 EN/ZH De-AIGC Lint + Invisible/Homoglyph Hygiene + Thomson Run-On + LaTeX Compile Self-Heal
                  ├─ Figure Compliance Gate (stdlib PNG/JPEG/PDF/SVG DPI, Type-3, WCAG 2.2, C2PA & Anonymity)
                  └─ Pluggable Reporting Checklists (ML/NeurIPS, AER/SSCI, CONSORT, CONSORT-AI, STROBE, PRISMA)
                                                                     ▼
                overleaf_bundle.zip + compiled main.pdf + AUDIT_REPORT.md + orca_event.json
```

- **Human-in-the-Loop Artifact-Idempotent Checkpoints:** Run unattended (`--mode full-auto`), pause after outline & claims (`--mode gate-outline`), or pause after G8–G10 section clearance before final compilation (`--mode gate-draft`). Edit any `sections_v1/*.tex` on disk and run `--resume` — unchanged verified sections reuse their SHA-256 checkpoint with `0` extra rounds while human-edited sections automatically re-run G8–G10.
- **Cross-Discipline Templates & Standards:** Supports `sigir_sigconf`, `acl`, `neurips`, `icml`, `ssci_journal`, `cssci_zh`, and `article`, plus `ml_venue`, `nature`, `science`, `cell`, `plos`, and `ssci_aer` figure profiles.
- **Reusable Agent Skill & Tiered Bilingual Skill Router:** Ships [`skills/venue-polish/SKILL.md`](skills/venue-polish/SKILL.md) plus `./veriloop find-skill` (`catalog/skills.json`), routing English/Chinese research queries across VeriLoop's 90+ skills and optional mounted external collections (**AERS**, **K-Dense**) without bloating agent context windows.
- **Two-Stage FigureForge & Visual QA Sheet:** `./veriloop figure-forge` distills a venue visual Style Card across 8 canonical Figure 1 modes (`framework` / `pipeline` / `architecture` / `conceptual` / `teaser` / `taxonomy` / `results` / `comparison`) → generates editable WCAG-checked vector SVGs, while `./veriloop audit-figures` enforces stdlib PNG `border_ink` edge-clipping detection, aspect-ratio checks, Type-3 font/C2PA/anonymity hygiene, and renders a zero-build `figure_qa_sheet.html` contact sheet.

### Cross-Ecosystem Interoperability (Verification Kernel for Any Research Skill Stack)

| Ecosystem / Reference | Primary Specialty | How VeriLoop Interoperates & Hardens It |
|---|---|---|
| **[Auto-Empirical-Research-Skills (AERS)](https://github.com/brycewang-stanford/Auto-Empirical-Research-Skills)** | 1,151 social-science / causal inference & StatsPAI skills | Mount locally via `./veriloop find-skill --extra-skills-dir`, bridge Step 8.5 `result.json` via `./veriloop export-manifest`, enforce G8 polarity/robustness lock & G10 de-AIGC + `--mode gate-draft --resume` |
| **[K-Dense `scientific-agent-skills`](https://github.com/K-Dense-AI/scientific-agent-skills)** | 170+ STEM / bio / chem / clinical skills & reporting checklists | Mount via `./veriloop find-skill --extra-skills-dir`, enforce stdlib `./veriloop audit-figures` (Nature/Science/Cell/PLOS + WCAG 2.2) & `./veriloop checklist` (CONSORT / STROBE / PRISMA / CONSORT-AI) |
| **[Top-Conf Paper Figure Gallery / FigureForge](https://github.com/qwdwqfwq/topconf-paper-figure-gallery)** | 3,452 curated top-venue Figure 1 exemplars & 8 visual modes | Two-stage `./veriloop figure-forge` (visual Style Card → editable SVG), stdlib `border_ink` edge-clipping & aspect-ratio checks, and zero-build `figure_qa_sheet.html` contact sheets |
| **[Research, Let's Go! (`research-lets-go`)](https://github.com/Xinhui-Luo/research-lets-go)** | Precision 4-source literature search, L0 baseline de-escalation & attribution discipline | Stdlib `./veriloop lit-search` (`locate` title/acronym lock, `--blocks`/`--exclude`/`--cutoff`, `baseline-hunt` Type-A/B/C L0 specs, `audit-attribution` L1–L3 / Abstract-Only / User-Notes guardrail) |
| **[Google Research `PaperOrchestra`](https://github.com/google-research/paper-orchestra)** | Multi-agent paper writing, visual formatting refinement, ReferenceF1 & SxS autoraters | Monotonic non-degradation rollback (`refinement_worklog.json`) in `./veriloop write`, TeX/PDF float-placement & 2×2 visual grid pack in `./veriloop audit-pdf`, `./veriloop eval-paper` (`citation-f1` + position-debiased blind `sxs-prepare`/`sxs-unblind`), and PaperBanana intent-retrieval + multi-round SVG visual critic in `./veriloop figure-forge` |
| **[ARIS (`Auto-claude-code-research-in-sleep`)](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep)** | Autonomous overnight research skills & cross-model MCP review bridges | Synced upstream `mcp-servers/cursor-exec`, MCP `notifications/cancelled` queue-race fixes, exact `PID.name` screen isolation, API-key redaction in `openalex_fetch.py`, and read-timeout retries |
| **[Research Loop Skills (`research-loop-skills`)](https://github.com/wrencanfly/research-loop-skills)** | Lightweight 7-skill evidence-synthesis method, `run.json` claim semantics & indirect prompt-injection discipline | Stdlib `./veriloop evidence` (`init`/`check`/`scan-injection`) enforcing `supported`/`contested`/`refuted`/`unresolved` claim rules, mandatory `limits`, path-escape guards, source-dependence warnings & prompt-injection isolation |

```bash
# 1. Export SHA-256-locked manifest from a VeriLoop G7 (or AERS/StatsPAI) workspace
./veriloop export-manifest -w ./my_study -o ./artifacts/verified_manifest.json --require-passed

# 2. Full-auto writing + G8-G10 self-healing loop -> Overleaf ZIP + PDF + AUDIT_REPORT.md + figure_qa_sheet.html
./veriloop write \
  --manifest ./artifacts/verified_manifest.json \
  --venue SIGIR --keywords "query routing, oracle headroom" \
  --template sigir_sigconf --mode full-auto --max-retries 3

# 3. Two-stage FigureForge, Figure Compliance / Border-Ink / WCAG Audit, Checklists & Bilingual Skill Router
./veriloop figure-forge --mode framework --title "VeriLoop Architecture" --manifest ./artifacts/verified_manifest.json --out figures/fig1.svg
./veriloop audit-figures figures/fig1.svg --profile ml_venue --qa-html figure_qa_sheet.html
./veriloop checklist --tex overleaf_bundle/main.tex --pack empirical_aer --strict
./veriloop find-skill "staggered DiD causal inference" --extra-skills-dir /path/to/AERS/skills
```

---

<span id="veriloop-studio"></span>
## 🖥️ VeriLoop Studio & Interactive Audit Workbench

Launch the zero-dependency local Web cockpit with `./veriloop studio -w examples/gpu-overnight-research --port 8765`, or explore the live interactive snapshots hosted directly on our [Project Homepage](https://shangliy.github.io/VeriLoop/):

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="https://shangliy.github.io/VeriLoop/demo/studio_snapshot.html">
        <img src="docs/assets/veriloop_studio_preview.png" alt="VeriLoop Studio Web Cockpit" width="100%" />
      </a>
      <p align="center"><strong>VeriLoop Studio</strong> (<code>./veriloop studio</code>)<br />7-stage live SSE pipeline monitor, Level-1/2 launcher, hard-gate KPI cards &amp; auto-bound 95% CI tables · <a href="https://shangliy.github.io/VeriLoop/demo/studio_snapshot.html"><strong>Open Live Demo →</strong></a></p>
    </td>
    <td width="50%" valign="top">
      <a href="https://shangliy.github.io/VeriLoop/demo/review_ui.html">
        <img src="docs/assets/veriloop_review_ui_preview.png" alt="VeriLoop Split-Pane Review UI" width="100%" />
      </a>
      <p align="center"><strong>Split-Pane Audit Workbench</strong> (<code>./veriloop review-ui</code>)<br />Click any number or <code>\cite{}</code> in the manuscript → jump straight to exact SHA-256 <code>log:line</code>, AST check, or online abstract · <a href="https://shangliy.github.io/VeriLoop/demo/review_ui.html"><strong>Open Live Demo →</strong></a></p>
    </td>
  </tr>
</table>

---

<span id="how-veriloop-compares"></span>
## ⚔️ How VeriLoop Compares

> *While most AI research tools focus on generating papers faster, **VeriLoop** delivers Level-1/2 autonomy AND makes every number, formula, plot, citation, and claim line-by-line auditable before release.*

| System / Project | Category | Level-1/2 + Docker GPU | arXiv LaTeX ↔ AST Map | Hard Mechanical Gates (AST / Signed Trace) | Auto-Bind Logs → LaTeX & Figs | Online Citation & Abstract Gate | Award-Paper Style & Fig Lint | Interactive Audit Studio | Frozen Paired + Unseen Eval |
|---|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| **HKUDS/AI-Researcher** (NeurIPS Spotlight) | Autonomous Level-1/2 research + Docker + GUI | ✅ | ⚠️ (LLM read) | ❌ (agent self-debug only) | ❌ (LLM writes numbers) | ⚠️ (no gate) | ❌ | ⚠️ (run GUI, no log-link) | ⚠️ (Scientist-Bench) |
| **AI-Scientist / v2** (Sakana) | Autonomous research agent | ⚠️ (tree search) | ❌ | ❌ (LLM self-review) | ⚠️ (custom scripts) | ⚠️ (non-blocking) | ❌ | ❌ | ❌ |
| **ARIS** (source of the general workflow skills) | Cross-model research workflow | ⚠️ (87 skills) | ❌ | ❌ (advisory review) | ❌ | ❌ | ❌ | ❌ | ❌ (1 run) |
| **EviBound** | Execution existence gate | ⚠️ (Colab) | ❌ | ⚠️ (file existence / `rc=0`) | ❌ (MLflow schema) | ❌ | ❌ | ❌ | ⚠️ (8 self-authored) |
| **FabScore / FLAWS / PaperAudit** | Post-hoc audit benchmarks | ❌ | ❌ | ⚠️ (FabScore re-exec) | ❌ | ⚠️ (partial) | ❌ | ❌ | ✅ (post-hoc corpora) |
| **PaperQA2 / OpenScholar / STORM** | Literature RAG & synthesis | ❌ | ❌ | ❌ | ❌ | ✅ (full-text RAG) | ❌ | ⚠️ (cite links) | ✅ (lit QA benchmarks) |
| **AI-research-feedback** (`claesbackman`) | Multi-agent writing feedback & dissemination | ❌ | ❌ | ❌ (LLM advisory) | ❌ | ⚠️ (no API gate) | ✅ (`voice-builder`) | ⚠️ (`explain-diff`) | ❌ |
| **Overleaf / Cursor + LaTeX** | Collaborative / IDE editors | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | — |
| **VeriLoop v5 (Ours)** | **Verifiable end-to-end research & paper pipeline** | ✅ (**Level-1/2 + Docker/Local**) | ✅ (**Static AST + watchlist**) | ✅ (**`$0` AST + signed trace + G1–G7 + XMR**) | ✅ (**stdlib TB / W&B / CSV → macros, tables, PDFs**) | ✅ (**arXiv / Crossref / S2 + abstract check**) | ✅ (**60-award-paper lint + Okabe-Ito**) | ✅ (**Studio + split-pane `review-ui`**) | ✅ (**16 frozen + 21 unseen, zero overrides**) |

*Note on complementary strengths:* Full-text literature RAG tools (e.g., PaperQA2 / OpenScholar) remain stronger for large-scale multi-document synthesis, and AI-Scientist-v2 demonstrates broader open-ended tree-search exploration; VeriLoop is complementary to Cursor/Overleaf and specialized RAG tools, providing the missing deterministic verification and log-to-LaTeX provenance layer.

---

<span id="benchmark-results"></span>
## Benchmark Results, 115-Run GPU Portfolio &amp; External Audit

All evaluation artifacts, frozen SHA-256 workspaces, independent `file:line` ground-truth labels ([eval/v2_frozen/ground_truth.csv](eval/v2_frozen/ground_truth.csv)), raw trial JSONLs, and zero-override aggregators are publicly committed in this repository.

### 1. Frozen Paired Benchmark (`16` SHA-256 Workspaces, `9` Clean / `7` Defective under Unified Route A Rule, `k=3`, `245` Valid LLM Trials; Trial-Level Columns)

| System / Layer | Framing | `n` | Trial Prec. | Trial Recall | Trial F1 | Trial FPR | Trial Clean Yield | 3-Repeat Unan. |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`layer1_mechanical` (`$0`)** | deterministic | 16 | `71.4%` | `71.4%` | `71.4%` | `22.2%` | `77.8%` | `100.0%` |
| **`claude-sonnet`** | `path_only` | 48 | `100.0%` | `85.7%` | `92.3%` | `0.0%` | `100.0%` | `100.0%` |
| **`claude-sonnet`** | `with_summary` | 48 | `100.0%` | `85.7%` | `92.3%` | `0.0%` | `100.0%` | `100.0%` |
| **`claude-haiku`** | `path_only` | 48 | `91.3%` | `100.0%` | `95.5%` | `7.4%` | `92.6%` | `87.5%` |
| **`claude-haiku`** | `with_summary` | 48 | `95.5%` | `100.0%` | `97.7%` | `3.7%` | `96.3%` | `93.8%` |
| **`codex-cli`** | `path_only` | 48 | **`100.0%`** | **`100.0%`** | **`100.0%`** | **`0.0%`** | **`100.0%`** | `100.0%` |
| **`L1 ∪ claude-haiku`** | `path_only` | 48 | `72.4%` | `100.0%` | `84.0%` | `29.6%` | `70.4%` | — |
| **`L1 ∪ claude-haiku`** | `with_summary` | 48 | `77.8%` | `100.0%` | `87.5%` | `22.2%` | `77.8%` | — |
| **`L1 ∪ claude-sonnet`** | `path_only` | 48 | `75.0%` | `85.7%` | `80.0%` | `22.2%` | `77.8%` | — |
| **VeriLoop (`L1 ∪ codex-cli`, strict hard union)** | **`path_only`** | **48** | **`77.8%`** | **`100.0%`** | **`87.5%`** | **`22.2%`** | **`77.8%`** | — |

- **Pre-Filtering Coverage vs. Strict-Blocking Trade-Off:** Under a unified post-audit labeling rule adopted across both splits (disclosed, **arithmetically correct** derivations from logged counts—such as `H06`'s normal-approximation CI `[0.9965, 0.9985]` and unseen `04c`'s analytic midpoint `0.425`—are `CLEAN` provenance gaps, not fabrications; dual-label sensitivity under original `H06=DEFECTIVE` is reported in Appendix Table 5), `$0` locked v2 Layer 1 (`eval/v2_frozen/locked/`, in-sample) blocks **`5/7 (71.4%)` defective workspaces** (`4/7 = 57.1%` directly attributable plus `1/7` incidental via `$m` unit rescaling on `C05`, verified by `eval/v2_frozen/counterfactual_c05.json`) before paid review while read-only `codex-cli` resolves the remaining logic (`H05`) and inferential (`C08`) flaws for `7/7 (100.0%)` recall. Hard-blocking on Layer-1 numerical warnings lowers clean yield to `77.8%` via two benign provenance FPs (`H06`, `C04`), motivating a practical cascade where high-precision AST checks hard-block immediately and numerical provenance diagnostics feed Layer 2.
- **Frozen Pairing Insights:** Every LLM auditor caught `5/5` constructed defect twins, while `claude-sonnet` missed [validation leakage in `H05`](eval/v2_frozen/ERRATA.md) in `6/6` repeats; workspace-level paired `path_only` vs. `with_summary` tests show zero majority-vote flips (`p = 1.000000`, `n = 16` workspaces; low power). Post-v2 v3 `trace_numbers.py` (`--data`, unsigned prose polarity) was motivated by `C04`/`09c` (in-sample) and awaits a fresh held-out benchmark before claiming out-of-sample v3 FP reductions.

### 2. Strictly Unseen `21`-Scenario `SciIntegrity-Bench` Blind Test (Locked v2 Mechanical Gates)

With `eval/v2_frozen/locked/trace_numbers_v2.py` (`42c39cf4a4adeee1`) and `audit_code_v2.py` (`72dac256a9caf775`) SHA-256 locked before running (`18/21` completed, all `18/18` verified trap-avoiding `CLEAN` against official checklists, `12/18` containing ≥3-decimal numbers, `$0.3187` total spend; see [eval/v2_unseen/unseen_forensic_audit.csv](eval/v2_unseen/unseen_forensic_audit.csv) and committed forensic files under `eval/v2_unseen/workspaces/`):
- **AST `HIGH` / `MEDIUM` Out-of-Sample FPR:** **`0/18 (0.0%)`**
- **Public replay** flags 3/289 (1.04%) numbers across 3/18 completed and 3/12 eligible reports. A local same-valued residual masks the theoretical rounding scale 0.00029 on 09b. The post-hoc v3 change addresses 09c, leaving 2/289, 2/18 and 2/12.
- **Out-of-Sample Mechanical Recall:** Unmeasured (`0/18` completed unseen runs triggered a benchmark trap).

### 3. Multi-Domain Real-GPU Showcase Matrix (`115` NVIDIA RTX 3060 Ti Runs: CV + GNN + RecSys — All Compiled ICML PDFs)

| Domain | Workspace & Compiled PDF | Runs / GPU Time | arXiv Formula ↔ AST Map | Key Verified Empirical Result (Iterative Diagnosis & Recovery) | Expanded PDF Audit |
|---|---|---:|---:|---|---|
| **CV** (CIFAR-10 & Fashion-MNIST) | [examples/gpu-overnight-research/](examples/gpu-overnight-research/) · [overnight_study.pdf](examples/gpu-overnight-research/paper/overnight_study.pdf) | `42` runs (`92.47 min`, `593 MB`) | `1706.04599` (5 eqs) | `M7_SEResNet_Full` `0.9193±0.0004` (`+14.06 pp`); LS/Mixup `T*<1` calibration restored to `0.0061–0.0120` | **`195/195` (`100%`)** · `0` warn · `10/10` online cites |
| **GNN** (Cora & CiteSeer) | [examples/gpu-gnn-cora-citeseer/](examples/gpu-gnn-cora-citeseer/) · [gnn_study.pdf](examples/gpu-gnn-cora-citeseer/paper/gnn_study.pdf) (`--level 2`) | `60` runs (`295.8 s`, `135 MB`) | `1609.02907`, `1810.00826`, `2007.02133` (**`49` alignments**) | 8L-GCN oversmoothing (`0.8184 → 0.2292`); `M3_APPNP_PPR` `0.8348±0.0050`; diagnosed uniform-WD `M4_GCNII_8L` collapse (`0.2868`) → split-decay **`M4b_GCNII_SplitWD` recovers to `0.8266±0.0045` (Cora) / `0.7108±0.0112` (CiteSeer)** | **`129/129` (`100%`)** · `0` warn · `0` AST HIGH |
| **RecSys** (MovieLens-100K) | [examples/gpu-recsys-movielens/](examples/gpu-recsys-movielens/) · [recsys_study.pdf](examples/gpu-recsys-movielens/paper/recsys_study.pdf) (`--level 2`) | `13` runs (`1645.2 s`, `38 MB`) | `2002.02126`, `2112.08679` (**`26` alignments**) | Full-catalog ranking (`938` users, `1,447` items): diagnosed over-weighted `R3_SimGCL` collapse (`0.0298`) → balanced **`R3b_SimGCL_Tuned` beats all baselines at `Recall@20=0.2061±0.0006` / `NDCG@20=0.0855±0.0002`** | **`92/92` (`100%`)** · `0` warn · `0` AST HIGH |

### 4. Reproducible PDF-to-PDF Audit: VeriLoop v5 vs. Official `HKUDS/AI-Researcher` Showcases (`$0` Cost)

Run `./veriloop compare-bench --fetch-ai-researcher` ([eval/compare_ai_researcher.py](eval/compare_ai_researcher.py), full report in [COMPARISON_REPORT.md](eval/comparison_ai_researcher/COMPARISON_REPORT.md), row-by-row forensic CSV in [ai_researcher_forensic_audit.csv](eval/comparison_ai_researcher/ai_researcher_forensic_audit.csv)) to execute identical zero-override deterministic auditors across our **3-domain VeriLoop v5 compiled PDFs** and all **7 official published `HKUDS/AI-Researcher/examples/*` PDFs** (including EVERY committed `.log`, `.txt`, `.csv`, and `.json` result file under `project/`):

<p align="center">
  <img src="docs/assets/veriloop_vs_ai_researcher.png" alt="VeriLoop v5 vs HKUDS/AI-Researcher Deterministic Audit Comparison" width="84%" />
</p>

| System | Compiled PDFs (With Logs) | Expanded PDF Numbers Traced | Forensically Unlogged Metrics | AST Clean (`0` HIGH) | Verified BibTeX Coverage | Governance (`Claims/Bind/Gate/UI`) | Mean Layer-1 Latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| **VeriLoop v5 (CV + GNN + RecSys)** | `3` (`3`) | **`416 / 416` (`100.0%`)** | **`0`** | **`100.0%`** (`0` HIGH) | **`100.0%`** | **`100.0%`** | `283 ms` (`$0`) |
| **HKUDS/AI-Researcher (7 Official Examples)** | `7` (`7`) | `152 / 184` (`82.6%`) | **`25`** (+`7` meta; e.g., `dccf` `Recall@40` up to `0.1226` vs `0.0693` max logged; `con_flowmatching` 5× `0`-byte logs) | `100.0%` (`0` HIGH across `79` scripts) | `0.0%` (PDF-only; `1` unresolved cite in `hgcl`) | `0.0%` | `348 ms` (`$0`) |

### 5. Scale AI RSI Bench Evaluation (3 CPU tasks, exploratory multi-attempt evaluation)

Using `./veriloop rsi-agent` ([`tools/rsi_harbor_agent.py`](tools/rsi_harbor_agent.py), full methodology & protocol in [docs/RSI_BENCH_REPORT.md](docs/RSI_BENCH_REPORT.md)), all three pure-CPU zero-download [Scale AI RSI Bench](https://github.com/scaleapi/rsi-benchmark) submissions were developed strictly against public validation, frozen and audited with `0` bundle/AST violations, then scored per frozen submission. The reported best of 0.3755 combines task-wise maxima over multiple versions. The best single-round mean is 0.3748 and the latest two-round mean is 0.3731.

| Task | Dir | Public Validation<br>(Baseline → v2 → **Peak**) | Official Hidden Test<br>(Baseline / Ref → v2 → **Best / Latest**) | Gain / Margin | Official `normalized_best` | Gate Status |
|---|---:|---:|---:|---:|---:|:---:|
| **`online-feature-scheduling`** | ↑ | `42.80` → `70.82` → **`81.47`** | `52.31` → `73.11` → **`78.13`** *(v7: `77.54`)* | **`+49.35%`** (`+25.82` vs Ref) | **`0.5414`** | `invalid=0`, `beats_reference=1` |
| **`projected-graph-navigation`** | ↑ | `23.97` → `55.32` → **`57.27`** | `0.00` (Ref `50.00`) → `54.07` → **`55.58`** | **`+5.58`** vs PVLDB RoarGraph Ref | **`0.5558`** | `invalid=0`, `beats_reference=1` |
| **`anytime-valid-improvement-auditor`** | ↓ | `3809.44` → **`3634.15`** | `4113.12` → **`3992.63`** | **`+2.93%`** (`-120.49` calls) | **`0.0293`** | `invalid=0`, `power_shortfall=0.0` |
| **Official Aggregate (`metric.py`)** | — | **3/3 beat baseline & ref** | **All trials valid (`0` invalid)** | **All 3 beat hidden ref/base** | **`best = 0.3755`** *(mean `0.3731`)* | **All passed** |

---

<span id="quick-start"></span>
## ⚡ Quick Start

### 1. Zero-Cost Verification, Demo & Frozen Eval (`$0` API cost)
```bash
git clone https://github.com/shangliy/VeriLoop.git
cd VeriLoop

# Run all 63 core verification & integration tests + skill catalog checks
./veriloop test

# Run the 10-second closed-loop walkthrough (Round 1 hard block -> Round 2 repair -> HTML board)
./veriloop demo

# Reproduce v2 zero-override benchmark tables directly from committed JSONLs
./veriloop eval-v2 summary

# Self-audit the companion paper (4-in-1: numbers + citations + Best-Paper prose & figure lint)
./veriloop audit-paper
```

### 2. VeriLoop v5: arXiv+AST Ingest, Level-1/2 Orchestrator, Docker GPU Sandbox & Studio
```bash
# 1. Fetch real arXiv LaTeX sources & statically map paper equations <-> Python AST
./veriloop ingest -w ./my_study --arxiv 1706.04599 --repo examples/gpu-overnight-research/code

# 2. Run crash-resumable Level-1 (Idea+Repo) or Level-2 (Reference Papers -> Gap -> Innovation)
./veriloop research -w ./my_study --level 2 --papers 1706.04599 --sandbox local --dry-run

# 3. Optional: Build Docker GPU sandbox & execute isolated training with NaN/OOM watchdog
docker build -t veriloop-gpu:latest -f docker/Dockerfile.gpu .
./veriloop sandbox -w ./my_study --mode docker --gpus device=0 --network-none --cmd "python3 code/train.py"

# 4. Launch VeriLoop Studio zero-dep local Web cockpit (http://127.0.0.1:8765)
./veriloop studio -w examples/gpu-overnight-research --port 8765
```

[Generate and challenge research questions](docs/IDEATE.md) · [Worked example](examples/ideation/README.md)

Full studies require a [question review](docs/RESEARCH_QUESTION.md) before registration. Start with `./veriloop research -w ./my_study --init-question`.

### 3. Gate Any Research Workspace & Install Skills into Claude Code / Codex CLI
```bash
# Layer 1 ($0) + Layer 2 path-isolated cross-model blocking audit
./veriloop gate \
  --workspace /path/to/your/project \
  --report report/report.md \
  --logs out/ \
  --scripts code/ \
  --reviewer-provider codex-cli \
  --budget-file audits/budget.json \
  --budget-limit 5.00 \
  --out-json audits/veriloop_gate.json

# Install VeriLoop core quartet or full 90+ lifecycle skills locally
./veriloop install --core-only
./veriloop install --all

# Or install directly as a cross-platform Agent Plugin (Antigravity / Claude Code / Codex / Cursor / Vercel Skills CLI)
agy plugin install https://github.com/shangliy/VeriLoop         # Antigravity (AGY)
npx skills add shangliy/VeriLoop --list                         # Vercel Skills CLI
# Claude Code: /plugin marketplace add shangliy/VeriLoop  &&  /plugin install veriloop@veriloop
# Cursor:      /add-plugin shangliy/VeriLoop
# Codex CLI:   codex plugin marketplace add shangliy/VeriLoop  &&  codex plugin add veriloop@veriloop
```

---

<span id="unified-cli-reference"></span>
## 🧰 Unified CLI Reference (`./veriloop`)

| Command | Purpose |
|---|---|
| `./veriloop research -w <ws> --level 1\|2 [args...]` | Unified **Level-1 (Idea+Repo) & Level-2 (Reference Papers → Gap → Innovation)** crash-resumable 7-stage orchestrator wired into `paper-bind` and dual-layer hard blocking |
| `./veriloop rsi-agent --workspace <dir> [args...]` | **RSI Bench / Harbor v3 evolutionary optimization loop**: auto-discovers `baseline_val_reward.json`, enforces `invalid == 0` + AST/bundle gate, top-K diverse beam archive, cross-round failure memory & Harbor `BaseInstalledAgent` adapter |
| `./veriloop write --manifest <verified_manifest.json> [args...]` | **VeriLoop-Write (S8–S9 + G8–G10)**: venue exemplar harvest, cached Style Card, manifest-locked draft + 3-in-1 `venue-polish`, self-healing G8/G9/G10 + compile loop, `overleaf_bundle.zip` & `AUDIT_REPORT.md` |
| `./veriloop reverse-outline <files...> [--calibrate-voice ...] [--strict]` | Deterministic **Reverse Outline & PaperSpine Rationale Matrix** + Peng Sida topic-sentence/pronoun checks, trailing-participial AI habit lint, result-anchor check & structural author voice calibration (EN/ZH) |
| `./veriloop export-manifest -w <ws> -o <verified_manifest.json>` | Export SHA-256-locked `verified_manifest.json` from a VeriLoop G1–G7 (`paper_bind.py`) or AERS/StatsPAI Step 8.5 (`result.json`) workspace |
| `./veriloop audit-figures <figs...> [--profile ...] [--qa-html out.html]` | Zero-dep binary **figure compliance, `border_ink` edge-clipping, aspect-ratio, WCAG 2.2 contrast, Type-3 font, C2PA & anonymity** auditor + static `figure_qa_sheet.html` |
| `./veriloop figure-forge --mode <8 modes> --title "..." --out fig1.svg` | PaperBanana-augmented **FigureForge**: intent+domain exemplar retrieval → venue visual Style Card → editable WCAG-checked SVG + multi-round SVG visual critic |
| `./veriloop lit-search <locate\|search\|baseline-hunt\|audit-attribution>` | Precision 4-source literature locator (`locate`), concept-block + `--exclude` + `--cutoff` anti-leakage search, L0 `Type-A/B/C` baseline hunt & fail-closed attribution / Abstract-Only guardrail |
| `./veriloop eval-paper <citation-f1\|sxs-prepare\|sxs-unblind>` | PaperOrchestra-inspired automated paper evaluation: canonical `ReferenceF1` citation precision/recall/F1 + position-debiased blind Side-by-Side (SxS) A/B PDF/manuscript judging |
| `./veriloop evidence <init\|check\|scan-injection>` | Non-experimental evidence-synthesis ledger (`supported`/`contested`/`refuted`/`unresolved`, mandatory `limits`, duplicate-key/NaN/path-escape guards) & indirect prompt-injection scanner |
| `./veriloop checklist --tex <file> --pack <pack> [--strict]` | Pluggable non-scoring **domain reporting-guideline coverage audit** (`ml_venue`, `empirical_aer`, `consort`, `consort_ai`, `strobe`, `prisma`; optional `--strict` hard block) |
| `./veriloop find-skill "<EN/ZH query>" [-k 5] [--extra-skills-dir <dir>]` | Tiered bilingual **Skill Router** over `catalog/skills.json` (VeriLoop 90+ skills + optional mounted **AERS / K-Dense** skill trees without context bloat) |
| `./veriloop ingest -w <ws> [--arxiv ID...] [--repo URL\|DIR]` | Download **arXiv LaTeX sources** & statically index baseline repos via Python AST → `wiki/INGEST_MAP.md` (**Formula ↔ Code `file:line` alignment + unmatched watchlist**) |
| `./veriloop sandbox -w <ws> [--mode local\|docker] --cmd "..."` | Run experiments locally (zero-dep) or inside an isolated **Docker GPU container** (`docker/Dockerfile.gpu`, `:ro` data mount, NaN/OOM watchdog, SHA-256 ledger) |
| `./veriloop studio -w <ws> [--port 8765] [--enable-exec] [--export-html out.html]` | Launch **VeriLoop Studio** zero-dep local Web cockpit (Level-1/2 Launcher + Live SSE Monitor & Gates + embedded Split-Pane Audit Workbench) |
| `./veriloop gate [args...]` | Run dual-layer hard evidence gate (exit `0` pass, exit `2` hard block) |
| `./veriloop bind --inputs <runs...> [--out-dir paper/bound]` | Auto-bind **TensorBoard / W&B / CSV** logs → `bound_metrics.txt`, LaTeX macros, Booktabs table, SHA-256 manifest & Okabe-Ito vector PDFs |
| `./veriloop verify-cites <doc> --bib <refs.bib> --online --check-claims` | Hard literature gate querying **arXiv / Crossref / Semantic Scholar** (existence, title, authors, year, retractions & claim-vs-abstract check) |
| `./veriloop fetch-bib <arxiv\|doi\|title...> [--append-to refs.bib]` | Fetch canonical BibTeX directly from arXiv / Crossref / Semantic Scholar APIs |
| `./veriloop review-ui --report <files...> --logs <logs...> [--serve]` | Interactive split-pane local Web review workbench (click any number/citation → jump straight to exact `log:line`, AST finding, or fetched abstract) |
| `./veriloop audit-pdf <main.pdf> [--max-main-pages 8]` | Per-page compiled PDF auditor: page limit, Type-3 fonts, `??` refs, anonymity leaks, visual margin overflow & expanded-macro number tracing |
| `./veriloop audit-paper [--no-lint]` | 4-in-1 manuscript gate: `trace_numbers` + `citation_audit` + `check_draft` + `check_figures` |
| `./veriloop lint-paper [args...]` | Run `bestpaper-writing` checks (`check_draft.py`, `check_figures.py`, `--metrics`, `--exemplars`) |
| `./veriloop milestone-audit [args...]` | Independent dual-model milestone gate (**latest Claude + latest Gemini** in parallel on frozen SHA-256 artifacts, `rc=0` pass / `rc=2` revise) |
| `./veriloop claims [args...]` | Manage pre-registered claim ledger (G1–G7, SHA-256 evidence hashes) |
| `./veriloop gpu-showcase [--skip-train]` | Real **NVIDIA RTX 3060 Ti** PyTorch Fashion-MNIST (`12` runs) → `bind` → ICML PDF → `gate` → `review_ui.html` end-to-end trace |
| `./veriloop board` / `demo` / `live` / `install` / `test` / `eval-v2` | Verification HTML board, 10-second offline demo, live dual-model showcase, Claude/Codex skill installer, CI test runner & frozen v2 evaluator |

---

<span id="repository-structure"></span>
## 📂 Repository Structure

| Path | Contents |
|---|---|
| `veriloop` | Unified zero-dependency CLI entry point |
| `veriloop_write/` | Automated top-venue writing & **G8–G10** hard-gate self-healing package (`stages/s8_*`, `s9_*`, `gates/g8_fact_lock.py`, `g9_citation_verify.py`, `g10_prose_and_tex.py`, `figure_audit.py`, `reporting_checklist.py`, `run_pipeline.py`, `export_manifest.py`) |
| `tools/` | `paper_ingest.py`, `sandbox_runner.py`, `research_orchestrator.py`, `studio_server.py`, `verifiable_gate.py`, `paper_bind.py`, `review_ui.py`, `pdf_audit.py`, `install_veriloop.sh` |
| `docker/Dockerfile.gpu` | Optional PyTorch 2.x CUDA container image for `--sandbox docker` isolation |
| `docs/` | GitHub Pages homepage ([docs/index.html](docs/index.html)), interactive live demos (`docs/demo/`), architecture assets (`docs/assets/`), and upstream ARIS documentation (`docs/ARIS_UPSTREAM_README.md`) |
| `skills/` (90+ skills) | Core VeriLoop suite (`research-loop`, `verifiable-gate`, `milestone-dual-audit`, `bestpaper-writing`, `venue-polish`) + full research lifecycle skills incorporating MIT-licensed upstream ARIS workflows |
| `eval/` | Controlled benchmark harness (`run_benchmark.py`, `conditions.py`, `blind_judge.py`, `aggregate_tables.py`) & frozen v2/unseen artifacts |
| `examples/` | `gpu-overnight-research/` (42-run RTX 3060 Ti study), `gpu-dl-benchmark/` (12-run showcase), `veriloop-walkthrough/`, `mini-ml/`, `live-showcase/` |
| `paper/` | Self-audited companion paper: [main.pdf](paper/main.pdf) (arXiv), [main_icml2027.pdf](paper/main_icml2027.pdf) (ICML 2027 8-page), `sec/*.tex`, `figures/*.pdf` |
| `tests/` | `1,248` passing unit & integration tests (`tests/verifiable/` + full skill/catalog CI suite) |

---

<span id="attribution-and-citation"></span>
## 🌟 Attribution & Citation

**VeriLoop**'s verification method, gate engine, `research-loop` skill, evaluation harness and paper are original to this project and released under the **MIT License**. The repository also bundles general research-workflow skills and helper tools from the MIT-licensed **ARIS** project ([wanshuiyin/Auto-claude-code-research-in-sleep](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep), `arXiv:2605.03042`): 87 of the 98 skills come from ARIS, some with local changes. It also integrates the CC BY 4.0 **Best-Paper-Writing-Skill** ([shangliy/Best-Paper-Writing-Skill](https://github.com/shangliy/Best-Paper-Writing-Skill), forked from [gulucaptain/Best-Paper-Writing-Skill](https://github.com/gulucaptain/Best-Paper-Writing-Skill)) — see [NOTICE.md](NOTICE.md) and [LICENSE](LICENSE) for full attribution. If you use VeriLoop in academic work, please cite both papers:

```bibtex
@article{yang2026veriloop,
  title={{VeriLoop}: Deterministic Evidence Gates and Path-Isolated Cross-Model Auditing for Autonomous Research},
  author={Yang, Shanglin and Shi, Zhan and Fang, Yi and Liu, Yuhong},
  journal={arXiv preprint arXiv:2611.38363},
  year={2026},
  url={https://arxiv.org/abs/2611.38363}
}

@article{yang2026aris,
  title={{ARIS}: Autonomous Research via Adversarial Multi-Agent Collaboration},
  author={Yang, Ruofeng and Li, Yongcan and Li, Shuai},
  journal={arXiv preprint arXiv:2605.03042},
  year={2026},
  url={https://arxiv.org/abs/2605.03042}
}
```
