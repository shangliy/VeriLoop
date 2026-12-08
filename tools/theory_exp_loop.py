#!/usr/bin/env python3
"""VeriLoop Closed-Loop Theory <-> Experiment Refinement Pipeline (`./veriloop refine`).

Operationalizes the No-Premature-Surrender research principle:
  "If our experimental results are poor or fail to beat the baseline, do NOT
   merely disclose and stop. If your theory is right, the experiment should
   work; if it doesn't, either the implementation/protocol is flawed or the
   theory itself has a flaw/missing assumption that must be diagnosed, revised,
   and re-tested."

Closed-loop L1 -> L2 -> L3 escalation workflow:
  - Round 0 : Anchor baseline & initial method on validation split.
              If method already beats baseline by > min_gain -> BEAT_BASELINE (rc=0).
  - Phase L1 (impl_bug / hyperparam): Audit code, loss scale, gradients, LR/schedule,
              data/eval parity; apply fix and re-run.
  - Phase L2 (mechanism_check): Execute optional `--probe-cmd` (or inspect intermediate
              diagnostics) to verify whether the theoretical mechanism actually holds
              empirically.
  - Phase L3 (theory_flaw): If L1 is clean and L2 fails—or moves without lifting the
              primary metric—explicitly revise the theoretical formulation/mechanism,
              record `claims.py diagnose --level theory_flaw --theory-revised`,
              implement the revised theory in `code/`, and re-run.

Every improving mutation is snapshotted in `.veriloop_refine/checkpoints/best/`;
crashing or regressive mutations are automatically rolled back while preserving
failure diagnostics in `.veriloop_refine/loop_history.jsonl` and
`wiki/THEORY_EXP_DIAGNOSIS.md`.

Exit codes:
  0  BEAT_BASELINE (method genuinely beat baseline by > min_gain)
  2  THEORY_FALSIFIED_AFTER_L1_L3 / NEEDS_THEORY_REVISION (blocks method-paper drafting)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
RL_SCRIPTS = ROOT / "skills/research-loop/scripts"

PHASE_SCHEDULE = [
    ("L1_IMPL_AUDIT", "impl_bug"),
    ("L1_HYPERPARAM_PROTOCOL", "hyperparam"),
    ("L2_MECHANISM_PROBE", "mechanism_check"),
    ("L3_THEORY_REVISION", "theory_flaw"),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _finite(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def parse_metric_output(text: str, metric_name: str = "primary_eval_metric") -> tuple[float | None, dict[str, Any]]:
    """Extract primary metric value and optional diagnostic dict from command stdout/stderr."""
    diags: dict[str, Any] = {}
    val: float | None = None

    # 1. Try JSON lines / last JSON object in output
    for line in reversed(text.splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                obj = json.loads(s)
            except Exception:
                continue
            if isinstance(obj, dict):
                for k, v in obj.items():
                    fv = _finite(v)
                    if fv is not None:
                        diags[k] = fv
                    elif isinstance(v, (str, bool)):
                        diags[k] = v
                for key in (metric_name, "metric", "score", "val_score", "accuracy", "acc", "reward", "loss"):
                    if key in obj:
                        fv = _finite(obj[key])
                        if fv is not None:
                            val = fv
                            break
                if val is not None:
                    return val, diags

    # 2. Try explicit metric_name regex (`metric_name = 0.85` or `metric_name: 0.85`)
    escaped = re.escape(metric_name)
    m = re.search(rf"\b{escaped}\s*[:=]\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)", text, re.I)
    if m:
        val = float(m.group(1))
        return val, diags

    # 3. Fallback common metric tokens
    m2 = re.search(
        r"\b(?:val_score|val_acc|accuracy|score|reward|metric|loss|f1|ndcg|auc)\s*[:=]\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)",
        text,
        re.I,
    )
    if m2:
        val = float(m2.group(1))
    return val, diags


def is_better(candidate: float | None, reference: float | None, direction: str, min_gain: float = 0.0) -> bool:
    if candidate is None or not math.isfinite(candidate):
        return False
    if reference is None or not math.isfinite(reference):
        return True
    if direction == "lower":
        return candidate < (reference - abs(min_gain))
    return candidate > (reference + abs(min_gain))


def _snapshot_code(code_dir: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    if code_dir.is_dir():
        shutil.copytree(code_dir, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))
    else:
        dst.mkdir(parents=True, exist_ok=True)


def _restore_code(src: Path, code_dir: Path) -> bool:
    if not src.is_dir():
        return False
    if code_dir.exists():
        shutil.rmtree(code_dir)
    shutil.copytree(src, code_dir)
    return True


def _run_shell(cmd: str, cwd: Path, timeout: int = 1800) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["bash", "-lc", cmd],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return p.returncode, (p.stdout + "\n" + p.stderr).strip()
    except subprocess.TimeoutExpired as exc:
        out_s = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err_s = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return 124, f"Command timed out after {timeout}s\n{(out_s + chr(10) + err_s).strip()}"


def _invoke_provider(provider: str, model: str, prompt: str, cwd: Path, timeout: int = 600) -> tuple[int, str]:
    prov = (provider or "none").strip().lower()
    if prov == "claude-cli":
        cmd = ["claude", "-p", prompt, "--output-format", "text"]
        if model and model != "default":
            cmd.extend(["--model", model])
    elif prov == "codex-cli":
        cmd = ["codex", "exec", prompt]
        if model and model != "default":
            cmd.extend(["-m", model])
    elif prov == "gemini-cli":
        bare = model.split("/", 1)[1] if "/" in model else model
        cmd = ["gemini", "-p", prompt, "--yolo"]
        if bare and bare != "default":
            cmd.extend(["-m", bare])
    else:
        return 1, "No live provider configured."

    if not shutil.which(cmd[0]):
        return 1, f"Provider binary {cmd[0]!r} not found on PATH."
    env = os.environ.copy()
    if prov == "gemini-cli":
        env.setdefault("GEMINI_CLI_TRUST_WORKSPACE", "true")
    try:
        p = subprocess.run(cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + "\n" + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, f"Provider {prov} timed out after {timeout}s"


def _phase_for_round(round_idx: int) -> tuple[str, str]:
    if round_idx <= len(PHASE_SCHEDULE):
        return PHASE_SCHEDULE[round_idx - 1]
    return ("L3_THEORY_REVISION", "theory_flaw")


def _sync_claims_diagnose(
    ws: Path,
    claim_id: str,
    level: str,
    finding: str,
    next_action: str,
    theory_revised: bool = False,
) -> None:
    if not (ws / "claims.json").is_file():
        return
    cmd = [
        sys.executable,
        str(RL_SCRIPTS / "claims.py"),
        "-w",
        str(ws),
        "diagnose",
        claim_id,
        "--level",
        level,
        "--finding",
        finding[:300],
        "--next-action",
        next_action[:300],
    ]
    if theory_revised:
        cmd.append("--theory-revised")
    subprocess.run(cmd, cwd=str(ws), capture_output=True, text=True)


def _sync_claims_evidence(
    ws: Path,
    claim_id: str,
    log_path: Path,
    *,
    metric_value: float | None,
    arm: str | None = None,
    seeds: int = 3,
) -> None:
    if not (ws / "claims.json").is_file() or not log_path.is_file() or log_path.stat().st_size == 0:
        return
    cmd = [
        sys.executable,
        str(RL_SCRIPTS / "claims.py"),
        "-w",
        str(ws),
        "evidence",
        claim_id,
        "--log",
        str(log_path.relative_to(ws) if log_path.is_relative_to(ws) else log_path),
        "--seeds",
        str(seeds),
        "--selected-on",
        "valid",
    ]
    if arm:
        cmd.extend(["--arm", arm])
    if metric_value is not None:
        cmd.extend(["--metric-value", str(metric_value)])
    subprocess.run(cmd, cwd=str(ws), capture_output=True, text=True)


def _build_refinement_prompt(
    *,
    round_idx: int,
    phase_name: str,
    diag_level: str,
    metric_name: str,
    direction: str,
    baseline_score: float | None,
    best_score: float | None,
    history: list[dict[str, Any]],
    probe_output: str,
    last_log_tail: str,
) -> str:
    phase_guidance = {
        "impl_bug": (
            "PHASE L1 (Implementation Audit): Inspect `code/` for subtle bugs, wrong loss scaling, "
            "detached gradients, train/eval mode errors, or data/metric mismatches vs. the baseline. "
            "Fix the exact code defect without gaming evaluation."
        ),
        "hyperparam": (
            "PHASE L1 (Hyperparameter & Protocol Parity): Verify learning rate, warmup, regularization, "
            "and compute budget parity against the baseline. Optimize strictly on validation."
        ),
        "mechanism_check": (
            "PHASE L2 (Intermediate Mechanism Verification): Inspect the probe output and intermediate "
            "quantities predicted by your theory (variance, gradient alignment, rank, convergence speed, "
            "calibration). If the predicted mechanism is NOT occurring, diagnose why and modify `code/` "
            "so the mechanism actually activates."
        ),
        "theory_flaw": (
            "PHASE L3 (Theory Diagnosis & Structural Revision): Prior L1/L2 checks did not beat the baseline. "
            "Assume the current theoretical formulation has a flaw or missing assumption! Explicitly identify "
            "which theoretical assumption fails empirically, revise the mathematical mechanism/objective, "
            "document the revision in `wiki/THEORY_REVISION.md`, and implement the revised method in `code/`."
        ),
    }[diag_level]

    probe_block = f"\nINTERMEDIATE MECHANISM PROBE OUTPUT:\n{probe_output[-1200:]}\n" if probe_output.strip() else ""
    log_block = f"\nLAST EXECUTION LOG TAIL:\n{last_log_tail[-1200:]}\n" if last_log_tail.strip() else ""
    return (
        f"VeriLoop Closed-Loop Theory <-> Experiment Refinement (Round {round_idx} | {phase_name})\n"
        f"Metric: `{metric_name}` ({direction} is better) | Baseline: `{baseline_score}` | Current Best Method: `{best_score}`.\n"
        "CORE RULE: Do NOT merely disclose a poor result and stop. If your theory is right, the experiment should work; "
        "if it doesn't, either the implementation is buggy or the theory itself has a flaw that must be revised.\n\n"
        f"{phase_guidance}\n"
        f"{probe_block}{log_block}\n"
        f"PRIOR ROUNDS & DIAGNOSES (do not repeat failed attempts):\n{json.dumps(history[-5:], indent=2)}\n"
    )


def _write_diagnosis_markdown(ws: Path, report: dict[str, Any]) -> Path:
    md_path = ws / "wiki/THEORY_EXP_DIAGNOSIS.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Theory <-> Experiment Refinement & Root-Cause Diagnosis Ledger",
        "",
        f"- **Final Status:** `{report['status']}`",
        f"- **Primary Metric:** `{report['metric_name']}` (`{report['direction']}` is better, `min_gain={report['min_gain']}`)",
        f"- **Baseline Score:** `{report['baseline_score']}`",
        f"- **Best Method Score:** `{report['best_method_score']}` (Round `{report['best_round']}`)",
        f"- **Escalation Reached:** `{report['highest_phase']}` (`theory_revisions={report['theory_revisions']}`)",
        "",
        "## Round-by-Round Optimization & Theory Revision Trajectory",
        "",
        "| Round | Phase | Level | Method Score | Beats Baseline | Theory Revised | Diagnosis / Finding | Next Action |",
        "|---:|---|---|---:|:---:|:---:|---|---|",
    ]
    for r in report["rounds"]:
        sc = f"`{r['method_score']:.4f}`" if r.get("method_score") is not None else "`ERR`"
        beat = "YES" if r.get("beats_baseline") else "NO"
        trev = "YES" if r.get("theory_revised") else "no"
        finding = str(r.get("finding", "")).replace("|", "\\|").replace("\n", " ")[:120]
        nxt = str(r.get("next_action", "")).replace("|", "\\|").replace("\n", " ")[:100]
        lines.append(
            f"| {r['round']} | `{r['phase']}` | `{r['diag_level']}` | {sc} | {beat} | {trev} | {finding} | {nxt} |"
        )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md_path


def run_theory_exp_loop(
    workspace: str | Path,
    *,
    method_cmd: str,
    metric_name: str = "primary_eval_metric",
    direction: str = "higher",
    baseline_cmd: str = "",
    baseline_value: float | None = None,
    probe_cmd: str = "",
    claim_id: str = "C1_Primary",
    min_gain: float = 0.0,
    max_rounds: int = 6,
    provider: str = "none",
    model: str = "default",
    cmd_timeout: int = 1800,
    executor_hook: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute the closed-loop L1 -> L2 -> L3 theory-experiment optimization pipeline."""
    ws = Path(workspace).resolve()
    code_dir = ws / "code"
    out_dir = ws / "out"
    state_dir = ws / ".veriloop_refine"
    ckpt_best = state_dir / "checkpoints/best"
    out_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)

    # 1. Anchor baseline
    base_score = baseline_value
    if baseline_cmd.strip():
        b_rc, b_out = _run_shell(baseline_cmd, ws, timeout=cmd_timeout)
        b_log = out_dir / "refine_baseline.log"
        b_log.write_text(b_out + "\n", encoding="utf-8")
        if b_rc == 0:
            parsed_b, _ = parse_metric_output(b_out, metric_name)
            if parsed_b is not None:
                base_score = parsed_b
                _sync_claims_evidence(ws, claim_id, b_log, metric_value=base_score, arm="baseline")

    # 2. Round 0: anchor initial method
    _snapshot_code(code_dir, state_dir / "checkpoints/round_0")
    _snapshot_code(code_dir, ckpt_best)

    r0_rc, r0_out = _run_shell(method_cmd, ws, timeout=cmd_timeout)
    r0_log = out_dir / "refine_round_0.log"
    r0_log.write_text(r0_out + "\n", encoding="utf-8")
    r0_score, r0_diags = parse_metric_output(r0_out, metric_name) if r0_rc == 0 else (None, {})
    r0_beats = is_better(r0_score, base_score, direction, min_gain)

    best_score: float | None = r0_score
    best_round: int = 0
    last_log_tail = r0_out[-2000:]
    probe_output = ""
    theory_revisions = 0
    highest_phase = "ROUND_0_ANCHOR"

    history: list[dict[str, Any]] = [
        {
            "round": 0,
            "phase": "ROUND_0_ANCHOR",
            "diag_level": "anchor",
            "exec_rc": 0,
            "method_rc": r0_rc,
            "method_score": r0_score,
            "diagnostics": r0_diags,
            "beats_baseline": r0_beats,
            "promoted_best": r0_score is not None,
            "theory_revised": False,
            "finding": (
                "Initial method beat baseline on Round 0."
                if r0_beats
                else f"Initial method ({r0_score}) did not beat baseline ({base_score}); entering L1->L2->L3 escalation."
            ),
            "next_action": "Proceed to bind/draft" if r0_beats else "Start L1 implementation audit",
            "timestamp_utc": utc_now(),
        }
    ]
    if r0_score is not None:
        _sync_claims_evidence(ws, claim_id, r0_log, metric_value=r0_score)

    status = "BEAT_BASELINE" if r0_beats else "NEEDS_THEORY_REVISION"

    # 3. Rounds 1..max_rounds: L1 -> L2 -> L3 closed-loop optimization & theory revision
    if not r0_beats:
        for r_idx in range(1, max_rounds + 1):
            phase_name, diag_level = _phase_for_round(r_idx)
            highest_phase = phase_name

            # Run L2 intermediate mechanism probe automatically when entering L2 (or whenever probe_cmd provided on L2/L3)
            if probe_cmd.strip() and diag_level in ("mechanism_check", "theory_flaw"):
                _, probe_output = _run_shell(probe_cmd, ws, timeout=cmd_timeout)
                (out_dir / f"refine_probe_round_{r_idx}.log").write_text(probe_output + "\n", encoding="utf-8")

            # Always start round from best verified code checkpoint
            _restore_code(ckpt_best, code_dir)

            prompt = _build_refinement_prompt(
                round_idx=r_idx,
                phase_name=phase_name,
                diag_level=diag_level,
                metric_name=metric_name,
                direction=direction,
                baseline_score=base_score,
                best_score=best_score,
                history=history,
                probe_output=probe_output,
                last_log_tail=last_log_tail,
            )

            finding = f"Round {r_idx} ({phase_name}) attempted optimization."
            next_action = "Re-evaluate on validation and escalate if still below baseline."
            theory_revised = diag_level == "theory_flaw"

            if executor_hook is not None:
                hook_res = executor_hook(
                    {
                        "round": r_idx,
                        "phase": phase_name,
                        "diag_level": diag_level,
                        "workspace": ws,
                        "code_dir": code_dir,
                        "baseline_score": base_score,
                        "best_score": best_score,
                        "probe_output": probe_output,
                        "history": list(history),
                        "prompt": prompt,
                    }
                )
                exec_rc = int(hook_res.get("returncode", 0))
                finding = str(hook_res.get("finding") or finding)
                next_action = str(hook_res.get("next_action") or next_action)
                if "theory_revised" in hook_res:
                    theory_revised = bool(hook_res["theory_revised"])
            elif provider not in ("none", "offline"):
                exec_rc, exec_out = _invoke_provider(provider, model, prompt, ws, timeout=min(900, cmd_timeout))
                (state_dir / f"round_{r_idx}_agent.log").write_text(exec_out + "\n", encoding="utf-8")
                if exec_out.strip():
                    finding = exec_out.strip().splitlines()[-1][:220]
            else:
                break

            if theory_revised:
                theory_revisions += 1

            # Evaluate modified code
            if exec_rc == 0:
                m_rc, m_out = _run_shell(method_cmd, ws, timeout=cmd_timeout)
                m_log = out_dir / f"refine_round_{r_idx}.log"
                m_log.write_text(m_out + "\n", encoding="utf-8")
                m_score, m_diags = parse_metric_output(m_out, metric_name) if m_rc == 0 else (None, {})
                last_log_tail = m_out[-2000:]
            else:
                m_rc, m_score, m_diags = exec_rc, None, {}
                m_log = out_dir / f"refine_round_{r_idx}.log"

            improved_best = (m_rc == 0 and m_score is not None and is_better(m_score, best_score, direction, 0.0))
            beats_base = (m_rc == 0 and m_score is not None and is_better(m_score, base_score, direction, min_gain))

            if improved_best and m_score is not None:
                best_score = m_score
                best_round = r_idx
                _snapshot_code(code_dir, ckpt_best)
                _sync_claims_evidence(ws, claim_id, m_log, metric_value=m_score)
            else:
                # Roll back crashing or regressive code mutations immediately
                _restore_code(ckpt_best, code_dir)

            _sync_claims_diagnose(
                ws,
                claim_id,
                diag_level,
                finding=finding,
                next_action=next_action,
                theory_revised=theory_revised,
            )

            rec = {
                "round": r_idx,
                "phase": phase_name,
                "diag_level": diag_level,
                "exec_rc": exec_rc,
                "method_rc": m_rc,
                "method_score": m_score,
                "diagnostics": m_diags,
                "beats_baseline": beats_base,
                "promoted_best": improved_best,
                "theory_revised": theory_revised,
                "finding": finding,
                "next_action": next_action,
                "timestamp_utc": utc_now(),
            }
            history.append(rec)

            if beats_base:
                status = "BEAT_BASELINE"
                break

        if status != "BEAT_BASELINE":
            _restore_code(ckpt_best, code_dir)
            if theory_revisions > 0:
                status = "THEORY_FALSIFIED_AFTER_L1_L3"
            else:
                status = "NEEDS_THEORY_REVISION"

    # Persist structured history, JSON report & Markdown diagnosis ledger
    hist_path = state_dir / "loop_history.jsonl"
    hist_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in history) + "\n",
        encoding="utf-8",
    )
    report = {
        "status": status,
        "workspace": str(ws),
        "claim_id": claim_id,
        "metric_name": metric_name,
        "direction": direction,
        "min_gain": min_gain,
        "baseline_score": base_score,
        "best_method_score": best_score,
        "best_round": best_round,
        "total_rounds": len(history),
        "highest_phase": highest_phase,
        "theory_revisions": theory_revisions,
        "rounds": history,
        "history_jsonl": str(hist_path),
    }
    md_path = _write_diagnosis_markdown(ws, report)
    report["diagnosis_md"] = str(md_path)
    (state_dir / "refine_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop Closed-Loop Theory <-> Experiment Refinement Pipeline")
    ap.add_argument("--workspace", "-w", required=True, help="Target research workspace directory")
    ap.add_argument("--method-cmd", required=True, help="Command running the method and printing primary metric")
    ap.add_argument("--baseline-cmd", default="", help="Optional command running the baseline to anchor baseline_score")
    ap.add_argument("--baseline-value", type=float, default=None, help="Optional pre-measured baseline primary metric")
    ap.add_argument("--probe-cmd", default="", help="Optional L2 intermediate mechanism probe command")
    ap.add_argument("--metric-name", default="primary_eval_metric", help="Primary metric name to parse from logs/JSON")
    ap.add_argument("--direction", choices=("higher", "lower"), default="higher", help="Optimization direction")
    ap.add_argument("--claim-id", default="C1_Primary", help="Claim ID in claims.json to sync diagnoses & evidence")
    ap.add_argument("--min-gain", type=float, default=0.0, help="Minimum gain over baseline required to declare BEAT_BASELINE")
    ap.add_argument("--max-rounds", type=int, default=6, help="Maximum L1->L2->L3 optimization & theory-revision rounds")
    ap.add_argument("--provider", choices=("none", "offline", "claude-cli", "codex-cli", "gemini-cli"), default="none")
    ap.add_argument("--model", default="default", help="Backing model name for CLI provider")
    ap.add_argument("--timeout", type=int, default=1800, help="Per-command timeout in seconds")
    ap.add_argument("--out-json", default=None, help="Optional explicit JSON report path")
    ap.add_argument("--json", action="store_true", help="Print full JSON report to stdout")
    args = ap.parse_args(argv)

    rep = run_theory_exp_loop(
        args.workspace,
        method_cmd=args.method_cmd,
        metric_name=args.metric_name,
        direction=args.direction,
        baseline_cmd=args.baseline_cmd,
        baseline_value=args.baseline_value,
        probe_cmd=args.probe_cmd,
        claim_id=args.claim_id,
        min_gain=args.min_gain,
        max_rounds=args.max_rounds,
        provider=args.provider,
        model=args.model,
        cmd_timeout=args.timeout,
    )
    if args.out_json:
        Path(args.out_json).write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        print(
            f"THEORY_EXP_LOOP: {rep['status']} | metric={rep['metric_name']} ({rep['direction']}) "
            f"| baseline={rep['baseline_score']} | best={rep['best_method_score']} (round={rep['best_round']}) "
            f"| phase={rep['highest_phase']} | theory_revisions={rep['theory_revisions']} "
            f"| diagnosis={rep['diagnosis_md']}"
        )
    return 0 if rep["status"] == "BEAT_BASELINE" else 2


if __name__ == "__main__":
    sys.exit(main())
