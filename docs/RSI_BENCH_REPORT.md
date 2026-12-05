# VeriLoop on Scale AI RSI Bench (v2 Harbor Runner & Pure-CPU Evaluation)

This report documents the **VeriLoop RSI Bench / Harbor v2 Agent Runner** (`tools/rsi_harbor_agent.py`, invoked via `./veriloop rsi-agent`) and our strictly leak-free evaluation across all three pure-CPU, zero-download official [Scale AI RSI Bench](https://github.com/scaleapi/rsi-benchmark) tasks.

> **Contamination & Integrity Policy:** To preserve benchmark integrity, this repository **does not** commit any RSI Bench task files, hidden test suites, canary strings, or task-specific submission code. Only the general-purpose VeriLoop agent harness, unit tests, methodology, and measured aggregate results are recorded here.

---

## 1. VeriLoop RSI Bench v2 Harness (`tools/rsi_harbor_agent.py`)

`./veriloop rsi-agent` provides a general-purpose, fail-closed iterative optimization loop tailored to Harbor / RSI Bench tasks:

- **Contract Auto-Discovery (`baseline_val_reward.json`):** Automatically infers optimization direction (`higher_better` / `lower_better`) and reference margin when `--direction auto` and `--min-margin auto` are set.
- **Native Verifier Parsing (`/logs/verifier/reward.json`):** Enforces `invalid == 0` as a hard gate, extracts diagnostic sub-metrics for next-round prompt feedback, and computes exact leaderboard-compatible `normalized_score` and `improvement_pct` matching RSI Bench's official `tools/metric/metric.py`.
- **Anti-Early-Stop & Best-Vault Rollback:** Maintains a SHA-256-tracked vault of the best valid submission bundle, combines UCB mechanism selection with forced architectural pivots after consecutive plateaus, and reverts regressive mutations automatically.
- **Fail-Closed Bundle & AST Gate (`validate_submission_bundle`):** Cleans `__pycache__`, rejects symlinks/oversized bundles/missing required `summary.md` sections (`## Experiments`, `## Submitted solution`), and runs VeriLoop's Layer-1 AST integrity audit (`0` HIGH findings required) before sealing each candidate.

```bash
# Example invocation inside a Harbor / RSI Bench workspace
./veriloop rsi-agent \
  --workspace /workspace \
  --submission /workspace/submission \
  --val-cmd "bash /workspace/validation/val.sh /workspace/submission" \
  --direction auto \
  --min-margin auto \
  --max-rounds 12
```

---

## 2. Evaluation Protocol (Strict Anti-Leakage)

1. **Public-Only Development:** During all design, ablation, and hyperparameter iterations, only each task's public `instruction.md`, public starter files, and public `validation/` evaluator were accessed. No `tasks/<slug>/tests/` files were read until all three submissions were completely frozen.
2. **Freeze & Pre-Flight Audit:** All three `submission/` bundles passed `validate_submission_bundle` with `0` violations and `0` AST findings, and their SHA-256 hashes were recorded prior to blind hidden testing.
3. **One-Shot Blind Hidden Evaluation:** Each frozen submission was evaluated once against the official hidden test evaluator, and all three hidden `reward.json` records were aggregated using the unmodified official `tools/metric/metric.py`.
   - *Local non-root note:* `online-feature-scheduling` and `projected-graph-navigation` ran the unmodified official `tests/evaluator.py` directly (omitting root-only user-isolation flags). For `anytime-valid-improvement-auditor`, whose container `Worker` checks `os.geteuid() == 0`, we ran a non-root subprocess harness importing the unmodified official `broker.py`, `laws.py`, `score.py`, and `worker_runner.decode_action` over isolated per-campaign `python3 -I` stdin/stdout wire-protocol processes across all 4,096 hidden campaigns.

---

## 3. Official Results (Scored via Official `tools/metric/metric.py`)

| Task | Dir | Public Validation<br>(Baseline → VeriLoop) | Official Hidden Test<br>(Baseline / Ref → **VeriLoop**) | Relative Gain / Margin | Official `normalized_mean` | Valid / Gate Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`online-feature-scheduling`** | ↑ | `42.80` → **`70.82`** | `52.31` → **`73.11`** | **`+39.76%`** (`+20.80` vs Ref) | **`0.4362`** | `invalid=0`, `beats_reference=1` |
| **`projected-graph-navigation`** | ↑ | `23.97` (Ref `50.00`) → **`55.32`** | `0.00` (Ref `50.00`) → **`54.07`** | **`+4.07`** vs PVLDB RoarGraph Ref | **`0.5407`** | `invalid=0`, `beats_reference=1` |
| **`anytime-valid-improvement-auditor`** | ↓ | `3809.44` → **`3634.15`** | `4113.12` → **`3992.63`** | **`+2.93%`** (`-120.49` calls) | **`0.0293`** | `invalid=0`, `power_shortfall=0.0` |
| **Aggregate (`tools/metric/metric.py`)** | — | **3/3 beat baseline & ref** | **3/3 valid (`0` invalid, `0` infra)** | **All 3 beat hidden baseline/ref** | **`overall_normalized_mean = 0.3354`** | **All gates passed** |

---

## 4. Algorithmic Summary per Task

### 4.1 `online-feature-scheduling` (`73.11` vs `52.31` Ref, `+39.76%`)
- **Key mechanisms:** Removed wasteful `min_card=30` warmup on `q3` (whose initial error is already far below $\delta$); formulated a relative-scaling Bellman step rule on dominant `q1` (`c=0.16`, `d0=3.0`, early `0.32x` relative growth cap, `0.65x` drop-braking near zero crossings); added triangle-inequality guaranteed-termination freezing and parallel clearing of low-cost `q2`.
- **Generalization:** Achieved higher work-saving score on the 70 unseen future hidden requests (`73.11`, `work_ratio_to_exact = 0.4512`, `average_rounds = 14.11`) than on public dev (`70.82`).

### 4.2 `projected-graph-navigation` (`54.07` vs `50.00` PVLDB RoarGraph Ref, `normalized_mean = 0.5407`)
- **Key mechanisms:** Replaced squared distance in RNG occlusion checks with the **linear query-space Euclidean metric** $d_Q(u,v) = \|\Sigma_Q^{1/2}(x_u - x_v)\|_2 = \sqrt{\mathbb{E}_q[(\langle q, x_u\rangle - \langle q, x_v\rangle)^2]}$; combined balanced cross-modal query prototype $\bar{q}(u)$ candidate ranking (`w_proto=0.25`) with submodular facility-location entry-point hubs, hub-heavy degree allocation, two-pass cross-modal bidirectional Vamana, query-trajectory bridge passes, and two-stage leak-free internal CV over construction queries.
- **Generalization:** Strictly beat the PVLDB RoarGraph reference on every hidden T2I-10M slice (`beats_reference = 1`, `frontier_utility = 0.2232` vs `0.2064`, `mean_degree = 11.60`, `reachable_fraction = 1.0`, `R@10(L=10..60) = 0.7282, 0.8514, 0.9343, 0.9618`).

### 4.3 `anytime-valid-improvement-auditor` (`3992.63` vs `4113.12` Baseline, `+2.93%`)
- **Key mechanisms:** Pure Python stdlib implementation (zero native extension ABI dependency) using factorized exact posterior inference over all four disclosed lattice families, risk-aware power-mean continuous Kelly betting (`power=0.25`) via Newton-Raphson + Golden Section search, 1-sample prior-optimal scale discovery, exact integer boundary overshoot clamping, and Weitzman/Gittins index scheduling (`L_rej=2.5`).
- **Generalization:** Across all 4,096 hidden campaigns, exceeded reference power in both strata (`power_small = 0.9419 > 0.9333`, `power_large = 0.9961 > 0.9954`, `power_shortfall = 0.0`) with `false_declaration_rate = 0.00635`.
