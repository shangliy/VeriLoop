# SIGIR 2026 50-Paper One-Shot Multi-Family Blind Ideation Benchmark Protocol

## 1. Study Goal & Pre-Registered Hypotheses
Evaluate the newly built **VeriLoop Idea Generation Workflow (`workflow_v4`)** — combining:
1. **Leak-free Cross-Domain InsightPro Harvesting** (`./veriloop ideate insightpro`, strictly out-of-domain & `max_paper_year <= 2025`),
2. **Lean Internal-Operator Derivation (`derive_v2`)**, and
3. **Red-Team-Hardened Deterministic Gate + Bounded Surgical Advisor Repair Loop** (`97cef50` `tools/idea_mechanism.py` + `tools/idea_workflow.py`)

on **50 real, verified SIGIR 2026 accepted main-track papers** (`studies/sigir26_50/sources.json`, zero overlap with SIGIR 2025 dev set, `unseen50`, and `unseen50_r2`).

### Pre-Registered Hypotheses
- **H1 (Internal Operator Depth):** `workflow_v4` achieves strictly higher internal-operator rewrite rate (`OP`) and lower external-wrapper rate (`WR`) than `plain` (`exact McNemar p < 0.05`) while maintaining or exceeding `derive_v2` `OP`.
- **H2 (Regime Drift Reduction via `97cef50` Hard Gate):** Running the hardened deterministic gate + 1-round surgical repair reduces off-regime / off-boundary drift (`C` rate) relative to unguarded `derive_v2` while achieving `>= 90%` post-repair gate pass rate (`status == "draft"`).
- **H3 (Cross-Family Dual-Order Blind Value):** Stripping all verification prose and evaluating length-matched bare mechanisms under dual-order cross-family blind judges (**Gemini forward** + **Claude reversed**, anti-position-bias), `workflow_v4` beats both `plain` and `derive_v2` unanimously, and narrows or beats real SIGIR 2026 `ref` summaries.
- **H4 (Multi-Model-Family Generator Generalization):** Running the identical `workflow_v4` using an independent model family (**Claude generator** `claude_wf_v4`) replicates high `OP` and strong blind value against `plain` and `ref`, eliminating the single-model-family generator limitation of prior rounds.

## 2. Anti-Leakage & Blinding Controls
1. **Corpus Selection:** 50 real main-track SIGIR 2026 papers deterministically selected by `sha256(arxiv_id)` sort from arXiv `co:"SIGIR 2026"` excluding workshops/challenges/surveys/resource/reproducibility tracks and excluding all prior study IDs.
2. **Neutral Task Extraction:** An isolated subagent converts each target abstract into a neutral problem statement + explicit `deployment_regime` (`trainable`, `training_free_whitebox`, `training_free_blackbox`, `empirical_evaluation`), hiding title, method names, and numerical results. Cross-family audit checks `hint=no` and `faithful=yes`.
3. **Pre-Cutoff Evidence Only:** Historical neighbors strictly satisfy `publicationDate <= 2024-12-31`. Cross-domain InsightPro entries strictly exclude IR/Rec domains and filter to verified supporting papers with `year <= 2025`.
4. **One-Shot Freeze:** `sources.json`, `neighbors.json`, `tasks.tsv`, `ref.tsv`, and `plan.md` are hashed into `design.sha256` before inspecting any unblinded outcome; zero post-unblinding prompt tuning or re-runs.
5. **Dual-Order Position-Bias Control:** All pairwise value comparisons are judged in opposite presentation orders by two independent model families (Gemini forward, Claude reversed); unanimous wins require agreement across BOTH families and BOTH orders.
