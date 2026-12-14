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
