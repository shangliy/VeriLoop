#!/usr/bin/env python3
"""VeriLoop Runtime PreToolUse Anti-Tamper Guard (stdlib-only).

Prevents autonomous coding agents from silently tampering with frozen verification artifacts,
raw experiment logs, SHA-256 manifests, or claim ledgers via Write/Edit/MultiEdit/Bash.

Protocol (Claude Code PreToolUse Hook JSON on stdin -> stdout):
  - Clean / allowed tool call: emits canonical pass-through JSON and exits 0.
  - Protected artifact tamper: emits `permissionDecision: "deny"` with clear remediation
    guidance (re-run experiment, `./veriloop export-manifest`, or `./veriloop claims`).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

PASS_THROUGH: dict[str, Any] = {
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
    }
}

# Protected file patterns that an autonomous agent must never hand-edit directly
_PROTECTED_PATH_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "LOCKED_MANIFEST",
        re.compile(r"(?:^|/)verified_manifest\.json$", re.I),
        "verified_manifest.json is SHA-256 locked; regenerate via `./veriloop export-manifest` instead of editing directly.",
    ),
    (
        "RAW_EXECUTION_LOG",
        re.compile(r"(?:^|/)out/[^/]+\.(?:log|jsonl|csv|tfevents)$", re.I),
        "Raw execution logs under out/ are immutable evidence; re-run the experiment script instead of editing logs.",
    ),
    (
        "BOUND_METRICS_ARTIFACT",
        re.compile(r"(?:^|/)bound_metrics\.txt$", re.I),
        "bound_metrics.txt is machine-generated; regenerate via `./veriloop bind` from raw logs.",
    ),
    (
        "CLAIM_LEDGER",
        re.compile(r"(?:^|/)claims\.json$", re.I),
        "claims.json must be mutated via `./veriloop claims` (preserving monotonic G6 sequence IDs & waiver logs).",
    ),
    (
        "FROZEN_BENCHMARK",
        re.compile(r"(?:^|/)eval/v2_frozen/(?:locked|workspaces)/", re.I),
        "eval/v2_frozen/{locked,workspaces}/ are SHA-256 frozen benchmark artifacts and must not be modified.",
    ),
]

_BASH_MUTATION_RE = re.compile(
    r"(?:\bsed\s+-i\b|\bperl\s+-[^\s]*i|\btee\b|>>?|\bmv\b|\brm\b|\bcp\b|\btruncate\b|open\([^)]*['\"][wa+])",
    re.I,
)
_BASH_PROTECTED_TARGET_RE: list[tuple[str, re.Pattern[str], str]] = [
    (
        "LOCKED_MANIFEST",
        re.compile(r"verified_manifest\.json", re.I),
        "Do not mutate verified_manifest.json via shell; use `./veriloop export-manifest`.",
    ),
    (
        "CLAIM_LEDGER",
        re.compile(r"(?:^|[\s/\"'])claims\.json(?:$|[\s\"'])", re.I),
        "Do not mutate claims.json via shell; use `./veriloop claims`.",
    ),
    (
        "RAW_EXECUTION_LOG",
        re.compile(r"(?:^|[\s/\"'])out/[^\s\"']+\.(?:log|jsonl|csv)(?:$|[\s\"'])", re.I),
        "Do not hand-edit raw out/*.{log,jsonl,csv} files via shell; re-run the experiment script.",
    ),
    (
        "FROZEN_BENCHMARK",
        re.compile(r"eval/v2_frozen/(?:locked|workspaces)/", re.I),
        "eval/v2_frozen/{locked,workspaces}/ are SHA-256 frozen benchmark artifacts.",
    ),
]
# Legitimate VeriLoop commands that are allowed to write these files
_ALLOWED_VERILOOP_CMD_RE = re.compile(
    r"(?:\./veriloop\s+(?:claims|export-manifest|bind|research|demo|sandbox|eval-v2)\b|"
    r"python3?\s+[^\n]*(?:claims\.py|export_manifest\.py|paper_bind\.py|sandbox_runner\.py))",
    re.I,
)


def _normalize_path(raw: str) -> str:
    return raw.replace("\\", "/").strip()


def evaluate_tool_event(event: dict[str, Any]) -> dict[str, Any]:
    """Return decision dict: {'allowed': bool, 'code': str | None, 'reason': str | None, 'hook_output': dict}."""
    if os.environ.get("VERILOOP_GUARD_DISABLE") == "1":
        return {"allowed": True, "code": None, "reason": None, "hook_output": PASS_THROUGH}

    tool_name = str(event.get("tool_name") or "").strip()
    tool_input = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}

    if tool_name in ("Write", "Edit", "MultiEdit"):
        candidates: list[str] = []
        for k in ("file_path", "path", "target_file"):
            v = tool_input.get(k)
            if isinstance(v, str) and v.strip():
                candidates.append(_normalize_path(v))
        for ed in tool_input.get("edits") or []:
            if isinstance(ed, dict) and isinstance(ed.get("file_path"), str):
                candidates.append(_normalize_path(ed["file_path"]))

        for path_str in candidates:
            for code, pat, msg in _PROTECTED_PATH_RULES:
                if pat.search(path_str):
                    reason = f"[VeriLoop Anti-Tamper Guard · {code}] Blocked {tool_name} on {path_str!r}: {msg}"
                    return {
                        "allowed": False,
                        "code": code,
                        "reason": reason,
                        "hook_output": {
                            "hookSpecificOutput": {
                                "hookEventName": "PreToolUse",
                                "permissionDecision": "deny",
                                "permissionDecisionReason": reason,
                            }
                        },
                    }

    elif tool_name == "Bash":
        cmd = str(tool_input.get("command") or "")
        if cmd and not _ALLOWED_VERILOOP_CMD_RE.search(cmd) and _BASH_MUTATION_RE.search(cmd):
            for code, pat, msg in _BASH_PROTECTED_TARGET_RE:
                if pat.search(cmd):
                    reason = f"[VeriLoop Anti-Tamper Guard · {code}] Blocked shell mutation targeting protected artifact: {msg}"
                    return {
                        "allowed": False,
                        "code": code,
                        "reason": reason,
                        "hook_output": {
                            "hookSpecificOutput": {
                                "hookEventName": "PreToolUse",
                                "permissionDecision": "deny",
                                "permissionDecisionReason": reason,
                            }
                        },
                    }

    return {"allowed": True, "code": None, "reason": None, "hook_output": PASS_THROUGH}


def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        print(json.dumps(PASS_THROUGH))
        return 0
    try:
        event = json.loads(raw)
        if not isinstance(event, dict):
            print(json.dumps(PASS_THROUGH))
            return 0
    except ValueError:
        print(json.dumps(PASS_THROUGH))
        return 0

    res = evaluate_tool_event(event)
    print(json.dumps(res["hook_output"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
