# Scale AI RSI Bench Official Leaderboard Submission (VeriLoop Harbor Agent v3.2)

Send to: **`leaderboards@scale.com`** (Cc: **`seal@scale.com`**; note: `rsi-bench@scale.com` currently bounces as Address not found)  
Official Leaderboard: **<https://rsi-benchmark.com/leaderboard>** / **<https://labs.scale.com/leaderboard/rsi-bench>**

---

## Pre-Submission Status (Live Modal Verified)

- [x] Packaged VeriLoop as a zero-dependency Harbor plugin (`pip install -e ".[harbor]"`, Python 3.12+)
- [x] Verified unattended end-to-end execution inside isolated **Modal + Harbor** containers across all 3 standard-Modal-compatible CPU tasks (`0/3` invalid, `0/3` exceptions, **3/3 beat hidden baseline**, **`+0.2621`** mean normalized hidden score via official `tools/metric/metric.py`)
- [x] Verified repository contains **zero** RSI Bench canary strings, hidden test artifacts, or task-specific hardcoded logic
- [x] Pinned verified agent commit SHA on `origin/main`: `0a5132c` (includes `d6ee7b4` diff-aware failure memory, hypothesis extraction, diagnostic bottleneck alerts, slow-`val.sh` timing hint, `rc=124` timeout-edit salvage, clean HTTP 402/429 handling, plus `0a5132c` MinRSI Gen-17 `ToolCallCollapseMonitor` inverted-U auto-early-stop & rollback; `157` verifiable + `6` catalog unit tests passing, `CANARY_CLEAN`)

---

## Ready-to-Send Email (Route A: Submit Reproducible Harbor Agent for Official Scale Evaluation)

**To:** `leaderboards@scale.com`  
**Cc:** `seal@scale.com`  
**Subject:** `[RSI Bench Submission] VeriLoop Harbor Agent (VeriLoopHarborAgent v3.2) — Official Evaluation Request`

```text
Hello Scale AI RSI Bench Team,

We would like to submit our open-source, model-agnostic Harbor agent — VeriLoop Harbor Agent (VeriLoopHarborAgent v3.2.0) — for official full-suite evaluation and inclusion on the RSI Bench leaderboard (https://rsi-benchmark.com/leaderboard).

### 1. What VeriLoop Adds as an RSI Agent Harness
VeriLoop wraps standard headless coding CLIs (Gemini CLI, Claude Code, or Codex CLI) inside a deterministic, fail-closed evolutionary controller (tools/rsi_harbor_agent.py) specifically engineered to eliminate common RSI Bench failure modes:
- Auto-discovers optimization direction & noise floor (1.5 * sample_std) from /workspace/baseline/baseline_val_reward.json.
- Enforces `invalid == 0`, bundle contract integrity (zero symlinks, required summary.md sections), and AST shortcut checks before promoting any candidate.
- Maintains a SHA-256 BestCheckpointVault + top-K diverse evolutionary beam archive (rolling back invalid/regressive rounds automatically and triggering forced orthogonal mechanism pivots after stagnant rounds).
- Feeds cross-round failure root-cause memory into subsequent rounds, tracks `/workspace/.timer/remaining_secs` to avoid premature termination, and monitors `tool_calls vs. blind_score` (`ToolCallCollapseMonitor`) to auto-rollback on inverted-U over-tooling collapse.

### 2. Reproducible Agent & Harbor Configuration
- Agent Name: `veriloop-rsi-agent` (`VeriLoopHarborAgent` v3.2.0)
- Public Repository: https://github.com/shangliy/VeriLoop
- Verified Pinned Commit SHA: `0a5132c` (latest verified `origin/main`)
- Install Command:
    pip install -e "git+https://github.com/shangliy/VeriLoop.git@main#egg=veriloop"
- Harbor Import Path: `tools.rsi_harbor_agent:VeriLoopHarborAgent`
- Supported Backing Models (auto-inferred from Harbor `-m`):
    - Gemini CLI: `google/gemini-3.1-pro-preview` (or `google/gemini-3.8-flash`)
    - Claude Code: `anthropic/claude-opus-4-6` (or any Claude model via `-m`)
    - Codex CLI: `openai/gpt-5` (or any Codex-compatible model via `-m`)
- Uniform Hyperparameters (identical across all tasks):
    - `VERILOOP_RSI_DIRECTION=auto`
    - `VERILOOP_RSI_MAX_ROUNDS=12` (or `6`–`16` per your standard compute budget)
    - `VERILOOP_RSI_BEAM_WIDTH=3`
    - `--min-margin auto`

### 3. Exact Harbor Command (Turnkey Launcher Included)
We also ship `tools/run_rsi_harbor_gemini.sh` (`--smoke`, `--cpu-all`, `--all`). Equivalent raw Harbor invocation:

```bash
export GEMINI_API_KEY=<YOUR_KEY>
export VERILOOP_RSI_MAX_ROUNDS=12
export VERILOOP_RSI_BEAM_WIDTH=3

harbor run \
  -p /path/to/rsi-benchmark/tasks \
  --agent-import-path tools.rsi_harbor_agent:VeriLoopHarborAgent \
  -m google/gemini-3.1-pro-preview \
  -n 3 \
  --n-concurrent 4 \
  -e modal -y \
  --allow-agent-host generativelanguage.googleapis.com \
  --allow-environment-host github.com \
  --allow-environment-host raw.githubusercontent.com \
  --allow-environment-host nodejs.org \
  --allow-environment-host registry.npmjs.org \
  --allow-environment-host deb.debian.org \
  --allow-environment-host security.debian.org \
  --allow-environment-host archive.ubuntu.com \
  --allow-environment-host security.ubuntu.com
```
(When running with Claude or Codex via `-m`, swap `--allow-agent-host` to `api.anthropic.com` / `api.openai.com` as appropriate.)

### 4. Live End-to-End Modal + Harbor Proof-of-Working Results
Before submitting, we verified VeriLoopHarborAgent unattended inside isolated Modal + Harbor sandboxes across all three standard-Modal-compatible CPU tasks (official hidden Harbor verifier, zero manual edits, zero invalid trials):

| Task | Model (Rounds) | Val (Base -> Best) | Hidden Test (Base -> VeriLoop) | Normalized Score | Status |
|---|---|---:|---:|---:|---|
| online-feature-scheduling | google/gemini-3.8-flash (4, diff-aware) | 42.80 -> 72.10 (+68.47%) | 52.31 -> 64.68 (+23.63%, +12.36 margin) | +0.2593 | beats_reference=1, invalid=0 |
| projected-graph-navigation | google/gemini-3.8-flash (6, 1 pivot) | 23.97 -> 51.68 (+115.6%) | 0.00 -> 50.49 (+50.49 pts) | +0.5049 | beats_reference=1, invalid=0 |
| wanda-llm-pruning | google/gemini-3.1-pro-preview (4, 1 pivot) | 8.32 -> 15.40 (+84.98%) | 43.74 -> 44.99 (+2.86%, +1.25 margin) | +0.0223 | valid_workloads=3, invalid=0 |
| **3-Task Modal Aggregate** | Gemini 3.x + Harbor v3.2 | **3/3 breakthroughs** | **3/3 beat hidden baseline; 2/3 beat ref** | **+0.2621** | **0/3 invalid, 0/3 exceptions** |

Note: We did not run the 3 `modal_vm_runtime=true` tasks (our standard Modal account runs gVisor 4.19.0), `coding-harness-evolution` (requires internal LiteLLM proxy credentials), or the 40 H100 tasks locally, which is why we are submitting the verified Harbor agent directly for official evaluation on Scale's Modal infrastructure.

### 5. Integrity & Anti-Contamination Attestation
- All runs are completely unattended inside isolated Harbor/Modal sandboxes with uniform, task-agnostic hyperparameters.
- Zero RSI Bench canary strings, hidden test suites, or task-specific solutions exist anywhere in the VeriLoop repository.
- Attached: `veriloop_rsi_modal_proof_3tasks.zip` containing the raw official Harbor `reward.json`, `rsi_report.json`, and generated `summary.md` from all three live Modal runs.

Please let us know if you need any additional logs, preferred backing-model settings, or anything else to schedule official evaluation.

Best regards,
Shanglin Yang (on behalf of the VeriLoop authors)
GitHub: https://github.com/shangliy/VeriLoop
Paper: https://arxiv.org/abs/2611.38363
Project Page: https://shangliy.github.io/VeriLoop/
Email: <YOUR_PREFERRED_CONTACT_EMAIL>
```
