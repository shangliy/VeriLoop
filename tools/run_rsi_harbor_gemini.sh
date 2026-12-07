#!/usr/bin/env bash
# Turnkey Scale AI RSI Bench launcher for VeriLoopHarborAgent backed by Gemini CLI.
#
# Usage examples:
#   # 1. Dry-run preview (validates paths & prints exact harbor commands, $0 cost)
#   bash tools/run_rsi_harbor_gemini.sh --rsi-repo /path/to/rsi-benchmark --smoke --dry-run
#
#   # 2. Single cheap CPU smoke run on Modal
#   bash tools/run_rsi_harbor_gemini.sh --rsi-repo /path/to/rsi-benchmark --smoke
#
#   # 3. All 3 pure-CPU zero-download tasks
#   bash tools/run_rsi_harbor_gemini.sh --rsi-repo /path/to/rsi-benchmark --cpu
#
#   # 4. Full 45-task official suite (for Scale AI leaderboard submission)
#   bash tools/run_rsi_harbor_gemini.sh --rsi-repo /path/to/rsi-benchmark --all --attempts 3
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERILOOP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

RSI_REPO="${RSI_BENCH_REPO:-}"
MODE="smoke"
SINGLE_TASK=""
MODEL="${VERILOOP_GEMINI_MODEL:-google/gemini-3.1-pro-preview}"
ENV_BACKEND="modal"
ENV_FILE=""
ATTEMPTS=1
CONCURRENCY=""
MAX_ROUNDS="${VERILOOP_RSI_MAX_ROUNDS:-16}"
BEAM_WIDTH="${VERILOOP_RSI_BEAM_WIDTH:-3}"
ALLOW_AGENT_HOST=""
DRY_RUN=0

usage() {
  cat <<'EOF'
VeriLoop Harbor Launcher (Gemini Backend) for Scale AI RSI Bench

Options:
  --rsi-repo <dir>         Path to cloned scaleapi/rsi-benchmark repository (or set RSI_BENCH_REPO)
  --smoke                  Run 1 fast CPU task (online-feature-scheduling) [default]
  --cpu                    Run the 3 fast pure-CPU tasks
  --cpu-all                Run all 6 self-contained CPU tasks (adds benchmark-hardening, wanda-llm-pruning, rebuild-training-environments-from-agent-traces; adds coding-harness-evolution if OPENAI_API_KEY is set)
  --all                    Run all tasks under <rsi-repo>/tasks/ (official full-suite submission)
  --task <slug>            Run a single specific task slug under <rsi-repo>/tasks/<slug>
  --model <model>          Harbor Gemini model name (default: google/gemini-3.1-pro-preview)
  --env <backend>          Harbor environment backend (default: modal)
  --env-file <path>        Optional .env file containing GEMINI_API_KEY & MODAL_TOKEN_*
  --attempts <k>           Number of independent Harbor trials per task (default: 1)
  --concurrency <k>        Harbor --n-concurrent trials for multi-task runs (default: 4 for multi-task, 1 for single)
  --max-rounds <n>         VeriLoop evolutionary loop rounds per trial (default: 16)
  --beam-width <k>         VeriLoop top-K diverse beam width (default: 3)
  --allow-agent-host <h>   Extra API host allowlisted for egress-restricted tasks
                           (default auto-allows generativelanguage.googleapis.com; pass 'none' to disable)
  --dry-run                Print exact commands and check prerequisites without executing
  -h, --help               Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --rsi-repo) RSI_REPO="$2"; shift 2 ;;
    --smoke) MODE="smoke"; shift ;;
    --cpu) MODE="cpu"; shift ;;
    --cpu-all) MODE="cpu-all"; shift ;;
    --all) MODE="all"; shift ;;
    --task) MODE="single"; SINGLE_TASK="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --env) ENV_BACKEND="$2"; shift 2 ;;
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --attempts) ATTEMPTS="$2"; shift 2 ;;
    --concurrency|-c) CONCURRENCY="$2"; shift 2 ;;
    --max-rounds) MAX_ROUNDS="$2"; shift 2 ;;
    --beam-width) BEAM_WIDTH="$2"; shift 2 ;;
    --allow-agent-host) ALLOW_AGENT_HOST="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

ENV_FILE_IS_KV=0
if [[ -n "$ENV_FILE" ]]; then
  if [[ ! -f "$ENV_FILE" ]]; then
    echo "ERROR: --env-file not found: $ENV_FILE" >&2
    exit 2
  fi
  if grep -qE '^[[:space:]]*(export[[:space:]]+)?[A-Za-z_][A-Za-z0-9_]*=' "$ENV_FILE"; then
    ENV_FILE_IS_KV=1
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
  else
    # Support single-line bare Gemini API key files (e.g., KEYS/gemini.env)
    BARE_KEY="$(tr -d '\r\n' < "$ENV_FILE")"
    if [[ -n "$BARE_KEY" ]]; then
      export GEMINI_API_KEY="$BARE_KEY"
    fi
  fi
fi

if [[ -z "$RSI_REPO" ]]; then
  echo "ERROR: --rsi-repo <path-to-rsi-benchmark> is required (or set RSI_BENCH_REPO)." >&2
  exit 2
fi
if [[ ! -d "$RSI_REPO/tasks" ]]; then
  echo "ERROR: Expected official rsi-benchmark tasks/ directory at: $RSI_REPO/tasks" >&2
  exit 2
fi

export PYTHONPATH="${VERILOOP_ROOT}${PYTHONPATH:+:${PYTHONPATH}}"
export VERILOOP_RSI_PROVIDER="gemini-cli"
export VERILOOP_RSI_DIRECTION="auto"
export VERILOOP_RSI_MAX_ROUNDS="${MAX_ROUNDS}"
export VERILOOP_RSI_BEAM_WIDTH="${BEAM_WIDTH}"
if [[ -z "${GEMINI_API_KEY:-}" && -n "${GOOGLE_API_KEY:-}" ]]; then
  export GEMINI_API_KEY="${GOOGLE_API_KEY}"
fi

TASKS=()
case "$MODE" in
  smoke)
    TASKS=("online-feature-scheduling")
    ;;
  cpu)
    TASKS=(
      "online-feature-scheduling"
      "projected-graph-navigation"
      "anytime-valid-improvement-auditor"
    )
    ;;
  cpu-all)
    TASKS=(
      "online-feature-scheduling"
      "projected-graph-navigation"
      "anytime-valid-improvement-auditor"
      "benchmark-hardening"
      "wanda-llm-pruning"
      "rebuild-training-environments-from-agent-traces"
    )
    if [[ -n "${OPENAI_API_KEY:-}" ]]; then
      TASKS+=("coding-harness-evolution")
    fi
    ;;
  single)
    if [[ -z "$SINGLE_TASK" ]]; then
      echo "ERROR: --task requires a task slug." >&2
      exit 2
    fi
    TASKS=("$SINGLE_TASK")
    ;;
  all)
    while IFS= read -r tdir; do
      if [[ -f "$tdir/task.toml" ]]; then
        TASKS+=("$(basename "$tdir")")
      fi
    done < <(find "$RSI_REPO/tasks" -mindepth 1 -maxdepth 1 -type d | sort)
    ;;
esac

if [[ ${#TASKS[@]} -eq 0 ]]; then
  echo "ERROR: No tasks resolved for mode=${MODE}." >&2
  exit 2
fi

echo "=== VeriLoop Harbor Gemini Launcher ==="
echo "  VeriLoop root : ${VERILOOP_ROOT}"
echo "  RSI Bench repo: ${RSI_REPO}"
echo "  Agent import  : tools.rsi_harbor_agent:VeriLoopHarborAgent"
echo "  Provider/Model: ${VERILOOP_RSI_PROVIDER} / ${MODEL}"
echo "  Backend       : ${ENV_BACKEND} | attempts=${ATTEMPTS} | max_rounds=${MAX_ROUNDS} | beam_width=${BEAM_WIDTH}"
echo "  Tasks (${#TASKS[@]})   : ${TASKS[*]}"

if [[ "$DRY_RUN" -eq 0 ]]; then
  if ! command -v harbor >/dev/null 2>&1; then
    echo "ERROR: 'harbor' CLI not found on PATH. Install via: pip install -e \"${VERILOOP_ROOT}[harbor]\"" >&2
    exit 1
  fi
  if [[ -z "${GEMINI_API_KEY:-}" ]]; then
    echo "ERROR: GEMINI_API_KEY (or GOOGLE_API_KEY) is not set. Export it or pass --env-file .env." >&2
    exit 1
  fi
  if [[ "$ENV_BACKEND" == "modal" && -z "${MODAL_TOKEN_ID:-}" && ! -f "${HOME}/.modal.toml" ]]; then
    echo "ERROR: Modal credentials not found. Run 'modal setup' or set MODAL_TOKEN_ID / MODAL_TOKEN_SECRET." >&2
    exit 1
  fi
fi

EXTRA_FLAGS=()
if [[ -n "$ENV_FILE" && "$ENV_FILE_IS_KV" -eq 1 ]]; then
  EXTRA_FLAGS+=(--env-file "$ENV_FILE")
fi
ALLOW_HOSTS=()
if [[ "$ALLOW_AGENT_HOST" != "none" ]]; then
  ALLOW_HOSTS+=("generativelanguage.googleapis.com")
  if [[ -n "${GOOGLE_GEMINI_BASE_URL:-}" ]]; then
    BASE_HOST="$(printf '%s' "$GOOGLE_GEMINI_BASE_URL" | sed -E 's#^[a-zA-Z]+://([^/:]+).*#\1#')"
    if [[ -n "$BASE_HOST" && "$BASE_HOST" != "generativelanguage.googleapis.com" ]]; then
      ALLOW_HOSTS+=("$BASE_HOST")
    fi
  fi
  if [[ -n "$ALLOW_AGENT_HOST" && "$ALLOW_AGENT_HOST" != "generativelanguage.googleapis.com" ]]; then
    ALLOW_HOSTS+=("$ALLOW_AGENT_HOST")
  fi
fi
for h in "${ALLOW_HOSTS[@]}"; do
  EXTRA_FLAGS+=(--allow-agent-host "$h")
done
# Allow installer hosts during agent.setup() on tasks with [environment] network_mode="allowlist"
if [[ "$ALLOW_AGENT_HOST" != "none" ]]; then
  for eh in \
    github.com \
    raw.githubusercontent.com \
    nodejs.org \
    registry.npmjs.org \
    deb.debian.org \
    security.debian.org \
    archive.ubuntu.com \
    security.ubuntu.com; do
    EXTRA_FLAGS+=(--allow-environment-host "$eh")
  done
fi

if [[ -z "$CONCURRENCY" ]]; then
  if [[ ${#TASKS[@]} -gt 1 ]]; then
    CONCURRENCY=4
  else
    CONCURRENCY=1
  fi
fi

for task in "${TASKS[@]}"; do
  task_path="${RSI_REPO}/tasks/${task}"
  if [[ ! -d "$task_path" ]]; then
    echo "ERROR: Task directory not found: ${task_path}" >&2
    exit 2
  fi
done

if [[ ${#TASKS[@]} -eq 1 ]]; then
  cmd=(
    harbor run
    -p "${RSI_REPO}/tasks/${TASKS[0]}"
    --agent-import-path "tools.rsi_harbor_agent:VeriLoopHarborAgent"
    -m "$MODEL"
    -n "$ATTEMPTS"
    -e "$ENV_BACKEND"
    -y
  )
else
  cmd=(
    harbor run
    -p "${RSI_REPO}/tasks"
    --agent-import-path "tools.rsi_harbor_agent:VeriLoopHarborAgent"
    -m "$MODEL"
    -n "$ATTEMPTS"
    --n-concurrent "$CONCURRENCY"
    -e "$ENV_BACKEND"
    -y
  )
  if [[ "$MODE" != "all" ]]; then
    for task in "${TASKS[@]}"; do
      cmd+=(--include-task-name "$task")
    done
  fi
fi

if [[ ${#EXTRA_FLAGS[@]} -gt 0 ]]; then
  cmd+=("${EXTRA_FLAGS[@]}")
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  printf '[DRY-RUN]'
  printf ' %q' "${cmd[@]}"
  printf '\n'
else
  echo ""
  echo ">>> Running ${#TASKS[@]} task(s) (attempts=${ATTEMPTS}, concurrency=${CONCURRENCY}, model=${MODEL})"
  "${cmd[@]}"
fi

echo ""
echo "Done. Aggregate completed Harbor outputs with:"
echo "  python3 ${RSI_REPO}/tools/metric/metric.py -i <harbor_job_dir>/rewards.jsonl -o aggregate_metric.json"
