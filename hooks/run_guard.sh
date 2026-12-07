#!/bin/sh
# VeriLoop PreToolUse Anti-Tamper Guard Launcher (POSIX sh, graceful degradation).
# Invokes hooks/veriloop_write_guard.py using a real Python 3 interpreter.
# Set VERILOOP_GUARD_DISABLE=1 to bypass intentionally during human maintenance.
set -u

PASS_THROUGH='{"hookSpecificOutput":{"hookEventName":"PreToolUse"}}'

if [ "${VERILOOP_GUARD_DISABLE:-0}" = "1" ]; then
  printf '%s\n' "$PASS_THROUGH"
  exit 0
fi

SELF_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || {
  printf '%s\n' "$PASS_THROUGH"
  exit 0
}
GUARD="$SELF_DIR/veriloop_write_guard.py"
if [ ! -f "$GUARD" ]; then
  printf '%s\n' "$PASS_THROUGH"
  exit 0
fi

PY_BIN=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
      PY_BIN="$cand"
      break
    fi
  fi
done

if [ -z "$PY_BIN" ]; then
  printf '%s\n' "$PASS_THROUGH"
  exit 0
fi

exec "$PY_BIN" "$GUARD"
