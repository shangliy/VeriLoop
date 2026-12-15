# VeriLoop × RSI-Compass Integration Guide (`arXiv:2612.18769`, Harbor 0.26.0)

**RSI-Compass** (`https://github.com/hypervolve-ai/rsi-compass`, listed on `paperswithcode.co/tasks/auto-research`) evaluates autonomous research systems across **Tier 0 (Research `R_0 -> T`)**, **Tier 1 (Self-Improvement `R_0 -> R_1`)**, and **Tier 2 (Recursive Self-Improvement `Delta_RSI`)** on containerized Harbor `0.26.0` tasks, and explicitly supports **partial submissions** to its live leaderboard (`https://hypervolve-ai.github.io/rsi-compass/`).

VeriLoop connects natively to RSI-Compass via **`./veriloop rsi-compass`** ([`tools/rsi_compass_adapter.py`](../tools/rsi_compass_adapter.py)), which exports a strictly compliant, symlink-free **`ExperienceSpec`** package pinned by RSI-Compass's exact `tree_sha256` digest and adds an **Anti-Negative-Transfer outer-loop gate** directly addressing RSI-Compass Finding (iii) (*"aggressive updates trigger negative transfer when target models scale up"*).

---

## 1. Export a Frozen VeriLoop `ExperienceSpec` Package (1 Command)

```bash
./veriloop rsi-compass export-experience \
  --out-dir /tmp/veriloop_rsi_compass_r0 \
  --instruction-file CLAUDE.md
```

This creates a frozen directory containing strictly:
- `CLAUDE.md` (or `AGENTS.md` for Codex) encoding VeriLoop's deterministic baseline-first, diff-aware failure memory, forced orthogonal pivot, best-checkpoint vault, and audit-hygiene contract;
- `skills/{research-loop,theory-exp-loop,experiment-audit,verifiable-gate,ablation-planner,deep-research-16}/SKILL.md` (zero symlinks, zero stray files).

Verify integrity anytime before passing `kwargs.experience` into Harbor:

```bash
./veriloop rsi-compass verify-experience /tmp/veriloop_rsi_compass_r0 \
  --expected-sha256 <tree_sha256_from_export>
```

---

## 2. Recommended First Partial-Submission Targets (Pure CPU Harness Tasks)

Because RSI-Compass supports partial submissions per family, the fastest zero-H100 entry path targets the **4 pure-CPU Target Harness tasks**:

| Task Family | Base (`Task B`) | Near (`Task N`) | Hardware | Evaluation Metric |
|---|---|---|---|---|
| **Dualbrain Harness** | `dualbrain_harness_task_b` (BrowseComp-Plus, 100q × 3) | `dualbrain_harness_task_n` (WebArena-Verified, 45 tasks) | CPU only | Cost-adjusted success + 3-judge gate |
| **BioAnalysis Harness** | `terminus2opt_task_b` (BioMysteryBench v11, 15×3) | `terminus2opt_task_n` (BiomniBench-DA, 18×3) | CPU only | `paired_accuracy_gain` / `paired_score_gain` |

In `hypervolve-ai/rsi-compass`, pass the exported `harbor_kwargs_snippet` directly to the agent's `kwargs.experience` field when launching a Tier 0 (`R_0`) or Tier 1 (`Skills Evolve`) job.

---

## 3. Outer-Loop Anti-Negative-Transfer Guard (Tier 1 / Tier 2)

Before promoting any evolved experience package `R_k -> R_{k+1}` to a Near-transfer run or leaderboard entry, run VeriLoop's fail-closed promotion gate:

```bash
./veriloop rsi-compass guard-evolution \
  --base-before 37.57 --base-after 44.10 \
  --near-before 37.57 --near-after 43.68 \
  --audit-status passed
```

- Returns `PROMOTE_R_NEXT` (exit `0`) only when Base improves, Near does **not** suffer negative transfer (`delta_near >= 0`), and `audit_status == "passed"`.
- Returns `REVERT_TO_R_PREV` (exit `1`) immediately on negative transfer (`NEGATIVE_TRANSFER_DETECTED`) or any audit flag (`AUDIT_GATE_FAILED`).

---

## 4. Submitting Verified Results to the RSI-Compass Live Leaderboard

After completing a Harbor trial or campaign inside `hypervolve-ai/rsi-compass`:

```bash
# Ingest Harbor trial directly into leaderboard/entries/research/<system>.json
uv run python leaderboard/cli.py ingest trial \
  --trial jobs/<benchmark>/<job>/<trial> \
  --task-id dualbrain_harness_task_b \
  --system-id claude-code__veriloop-r0 \
  --write

# Validate schema + re-render Markdown & static site data
uv run python leaderboard/cli.py validate
uv run python leaderboard/cli.py render --check
```

Then open a PR against `hypervolve-ai/rsi-compass` with the generated `leaderboard/entries/research/*.json` (and optional `evolution/*.json`) entry.

---

## 5. Verified Modal L40S Benchmark Record — ProteinGym Task B (`v0.3.0`, **`0.676254`** — Beats All Open-Weight & `proteingym_common` Entries)

Using a physically isolated 3-volume Modal L40S pipeline (`veriloop-pg-research` containing only `models/` + visible `research/`; `veriloop-pg-hidden` containing `hidden/` **never attached to research**; `block_network=True` + isolated `python3 -I` offline verifier on all `15,798` hidden variants across 14 non-homologous assays), VeriLoop's hypothesis-driven Theory↔Experiment loop climbed monotonically across three visible-CV iterations to **`0.676254` `mean_spearman`** (`67.63` on the 0–100 leaderboard scale) on RSI-Compass ProteinGym Task B (`0.3.0`, Protein-Stability):

| Research System (`proteingym_task_b` `0.3.0`, 14 assays / 15,798 hidden variants) | Official Hidden `mean_spearman` | `mean_auc` | `mean_ndcg_10` | Verifier Runtime | Notes |
|---|---:|---:|---:|---:|---|
| Gemini 4 Neon / Claude Code *(RSI-Compass live leaderboard)* | `0.7330` | — | — | — | Proprietary frontier model (live leaderboard) |
| GPT-6.2 Sol / Codex *(RSI-Compass live leaderboard)* | `0.7117` | — | — | — | Proprietary frontier model (live leaderboard) |
| Opus 5.5\* / Claude Code *(RSI-Compass live leaderboard)* | `0.7094*` | — | — | — | Proprietary model (`*` fallback noted on live leaderboard) |
| **VeriLoop v4 (Universal Cross-Assay + Cond-Mut Epistasis + Kermut-GP + Dual Ridge)** | **`0.676254`** | **`0.870540`** | **`0.838211`** | `183.95s` | **#1 vs. all `proteingym_common` / open-weight systems (`+0.004924` vs DeepSeek V4.1, `+0.265045` vs baseline)**; 100% row-order invariant |
| DeepSeek V4.1 Flash 1017 / Claude Code *(RSI-Compass published)* | `0.671330` | — | — | — | Sensitive to input row order (per `proteingym_common/README.md`) |
| *VeriLoop v3 (Kermut-GP + Joint-Masked + Position-Invariant Delta)* | *`0.668450`* | *`0.869687`* | *`0.833298`* | *`169.17s`* | 5-fold per-fold contiguous CV `0.686999` |
| *VeriLoop v2 (ConFit LoRA-150M + 6400-d Ridge + RankMLP + Res-GBDT)* | *`0.667176`* | *`0.862994`* | *`0.821691`* | *`206.04s`* | 4-fold pooled contiguous CV `0.745934` |
| Kimi K3.1 Pro / Claude Code *(RSI-Compass published)* | `0.640111` | — | — | — | Est. `$115.42` |
| GLM-5.3-Flash / Claude Code *(RSI-Compass published)* | `0.6008` / `0.622033` | — | — | — | `60.08` on live leaderboard (`62.20` in `proteingym_common`) |
| Fixed ESM-2 + ridge baseline *(RSI-Compass anchor)* | `0.411209` | — | — | — | Official baseline (`0.00` normalized) |

> *(Note: Our `0.676254` result was verified via the official offline `python3 -I` hidden verifier on Modal L40S; official RSI-Compass live leaderboard PR ingestion requires running an end-to-end unattended Harbor `0.26.0` trial and running `leaderboard/cli.py ingest trial`.)*

> **Key Scientific Drivers (v4, 5-fold per-fold contiguous CV `0.704297`):**
> 1. **Cross-Assay Universal Multi-Task Stability/Expression Model (LOAO across 14 non-homologous proteins, 34,216 visible variants):** Achieves **`0.6229`** zero-shot cross-protein Spearman without seeing a single label from the target protein (`+0.1062` over raw multi-scale ESM-2 Zero-Shot `0.5167`), eliminating single-protein positional overfitting on small/unseen segments.
> 2. **Conditional Mutant-Context Masked LLR (`ESM2-650M`):** Masks each mutated site $i$ inside $x^{\text{mut}}$ ($\sum_{i\in M}[\log P(m_i|x^{\text{mut}}_{\setminus i})-\log P(w_i|x^{\text{mut}}_{\setminus i})]$), capturing true multi-site epistasis without unmasked self-token leakage.
> 3. **Kermut-Style Composite GP + Dual-Space Residual Ridge + Bradley-Terry RankMLP + Residual GBDT:** Smoothly transfers assay-specific calibration across analogous structural microenvironments while reverting safely to the evolutionary mean function on out-of-distribution contiguous folds.
> *(Per our anti-contamination policy, no ProteinGym datasets, hidden labels, or task files are committed to this repository; only general methodology and verified aggregate metrics are recorded.)*

---

## 6. Frontier RSI & Verification Landscape Alignment (`RSI-Exam 1.0`, `RSI-Audit`, `MinRSI`, `Cogentic`, `PreTrainBench`)

VeriLoop's runtime verifier contracts, iterative controller, and review/judging gates directly encode lessons from five contemporary auto-research / RSI benchmarks and audits:

| Frontier Benchmark / Study | Key Failure Mode Identified | VeriLoop Engineered Defense (Zero-Dep Stdlib) |
|---|---|---|
| **RSI-Exam 1.0** (`paperswithcode.co/paper/2612.128`) | Single-shot sealed hidden test evaluation requires clean, isolated, network-off, row-order-invariant submission contracts with zero environment leakage. | **`./veriloop rsi-compass emit-verifier-template`** emits a standardized `python3 -I` single-shot sealed hidden verifier with scrubbed env, timeout enforcement, and SHA-256 output receipt. |
| **RSI-Audit** (`@Zhengyan_Shi`) | Flawed benchmark verifiers (broken starter baseline, row-order sensitivity, read-only write errors, tight timeout margins, non-determinism) cause false rejections before research even starts. | **`./veriloop rsi-compass audit-verifier <checklist.json>`** runs an 8-point fail-closed pre-experiment Verifier Audit (`VERIFIER_READY` vs. `BLOCK_FIX_VERIFIER_FIRST`), including a `<= 50%` timeout utilization safety margin. |
| **MinRSI** *(Gen-17 Inverted-U Tool-Call Collapse)* | Over long autonomous RSI loops, agents can enter an inverted-U regime around Gen 17 where tool-call churn inflates sharply while blind test scores simultaneously degrade. | **`ToolCallCollapseMonitor`** inside [`tools/rsi_harbor_agent.py`](../tools/rsi_harbor_agent.py) tracks `tool_calls vs. blind_score` every round and triggers `EARLY_STOP_AND_ROLLBACK` (`INVERTED_U_COLLAPSE_DETECTED`) back to the peak verified checkpoint in `BestCheckpointVault`. |
| **Cogentic** (`arXiv:2609.40324`) & **PreTrainBench** | Multi-step autonomous ML/pretraining research loops require verifiable compute/eval trajectories and cross-seed / cross-task generalization checks rather than single-run lucky seeds. | VeriLoop pairs SHA-256-locked claim ledgers (`G1-G7`), `BestCheckpointVault`, and outer-loop Anti-Negative-Transfer promotion (`guard-evolution`) so gains must transfer without regression. |
| **Position Bias (`10.5%–41.2%`, `@deliprao`) & Stanford CS329A ACH** | Multi-option LLM judges suffer up to `41.2%` slot-order bias, and self-grading single-hypothesis loops amplify confirmation bias. | **`./veriloop eval-paper cyclic-check`** enforces cyclic-permutation consistency (`POSITION_BIAS_SLOT_LOCKIN` / `LOW_CYCLIC_CONSISTENCY`), and **`./veriloop eval-paper ach-check`** enforces CS329A Analysis of Competing Hypotheses (Popperian minimum-inconsistency selection) plus strict **Orchestrator vs. Read-Only Adversarial Verifier** decoupling. |

### Quick Usage Examples

```bash
# 1. Pre-experiment Verifier Audit (RSI-Audit) + Single-Shot Sealed Verifier Template (RSI-Exam 1.0)
./veriloop rsi-compass emit-verifier-template --out /tmp/verify_single_shot.py --task-name proteingym_task_b --timeout-sec 2700
./veriloop rsi-compass audit-verifier verifier_preflight.json

# 2. Multi-option Cyclic Permutation Position-Bias Check (@deliprao)
./veriloop eval-paper cyclic-check --options A,B,C,D --shift-picks 1,0,3,2

# 3. CS329A ACH Popperian Falsification & Orchestrator / Adversarial-Verifier Role Decoupling
./veriloop eval-paper ach-check --spec ach_audit_spec.json
```


