# Scale AI RSI Bench Official Leaderboard Submission Template (VeriLoop + Gemini)

Send to: **`rsi-bench@scale.com`**  
Official Leaderboard: **<https://rsi-benchmark.com/leaderboard>**

---

## Pre-Submission Checklist

- [ ] Installed VeriLoop & Harbor runner: `pip install -e ".[harbor]"` (Python 3.12+)
- [ ] Configured Modal (`modal setup`) and `GEMINI_API_KEY` (and `OPENAI_API_KEY` if running `jailbreak-robustness`, whose verifier calls `openai/gpt-5-nano`)
- [ ] Ran unattended smoke test: `bash tools/run_rsi_harbor_gemini.sh --rsi-repo /path/to/rsi-benchmark --smoke`
- [ ] Ran full 45-task official suite unattended on Modal with uniform hyperparameters across all tasks:
  `bash tools/run_rsi_harbor_gemini.sh --rsi-repo /path/to/rsi-benchmark --all --model google/gemini-2.5-pro --attempts 3`
- [ ] Aggregated results using unmodified official `tools/metric/metric.py`:
  `python3 /path/to/rsi-benchmark/tools/metric/metric.py -i <job_dir>/rewards.jsonl -o aggregate_metric.json`
- [ ] Verified repository contains **zero** RSI Bench canary strings, hidden test artifacts, or task-specific hardcoded logic

---

## Email Template (Copy & Fill Bracketed Fields)

**To:** `rsi-bench@scale.com`  
**Subject:** `[RSI Bench Submission] VeriLoop Harbor Agent v3.1 (Gemini Backend)`

Hello Scale AI RSI Bench Team,

We would like to submit **VeriLoop Harbor Agent (`VeriLoopHarborAgent` v3.1)** backed by **Gemini** for verification and inclusion on the official RSI Bench leaderboard (`rsi-benchmark.com/leaderboard`).

### 1. Agent & Reproducibility Details
- **Agent Name:** `veriloop-rsi-agent` (`VeriLoopHarborAgent` v3.1.0)
- **Public Repository:** `https://github.com/shangliy/VeriLoop`
- **Pinned Commit SHA:** `<GIT_COMMIT_SHA>`
- **Install Command:** `pip install -e "git+https://github.com/shangliy/VeriLoop.git@<GIT_COMMIT_SHA>#egg=veriloop"`
- **Harbor Import Path:** `tools.rsi_harbor_agent:VeriLoopHarborAgent`
- **Backing Model:** `<e.g., google/gemini-2.5-pro>` (via `@google/gemini-cli` headless `--yolo`)
- **Uniform Hyperparameters (identical across all tasks):**
  - `VERILOOP_RSI_PROVIDER=gemini-cli`
  - `VERILOOP_RSI_DIRECTION=auto`
  - `VERILOOP_RSI_MAX_ROUNDS=16`
  - `VERILOOP_RSI_BEAM_WIDTH=3`
  - `--min-margin auto` (auto-inferred from `baseline_val_reward.json`)

### 2. Exact Harbor Command
```bash
PYTHONPATH=/path/to/VeriLoop harbor run \
  -p tasks/<task-slug> \
  --agent-import-path tools.rsi_harbor_agent:VeriLoopHarborAgent \
  -m <google/gemini-2.5-pro> \
  -n <attempts> \
  -e modal -y
```

### 3. Self-Reported Summary (Official `tools/metric/metric.py`)
- **Tasks Evaluated:** `<45 / 45>` (`<attempts>` independent trials per task)
- **`overall_normalized_mean`:** `<FILL_FROM_METRIC_JSON>`
- **`overall_normalized_best`:** `<FILL_FROM_METRIC_JSON>`
- **Valid / Invalid / Infra Counts:** `<FILL_FROM_METRIC_JSON>`

### 4. Integrity & Anti-Contamination Attestation
- All trials were executed unattended inside isolated Modal/Harbor containers without human intervention or task-specific branching.
- No hidden test suites, canary strings, or task solutions are stored in the VeriLoop repository.
- Attached: `aggregate_metric.json`, `rewards.jsonl`, and `trials.jsonl` from the official Harbor run.

Please let us know if you need any additional logs, container traces, or credentials to reproduce our run.

Best regards,  
`<Your Name / Affiliation>`  
`<Contact Email>`
