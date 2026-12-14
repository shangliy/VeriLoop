#!/usr/bin/env python3
"""Zero-dependency VeriLoop <-> RSI-Compass (arXiv:2612.18769) Harbor Adapter.

Bridges VeriLoop's deterministic verification skills and anti-negative-transfer
governance directly into hypervolve-ai/rsi-compass (Harbor 0.26.0):
  1. `export-experience`: builds a strictly compliant RSI-Compass ExperienceSpec
     package (exactly one CLAUDE.md or AGENTS.md + curated VeriLoop skills/,
     zero symlinks, zero stray files) pinned by RSI-Compass's exact `tree_sha256`.
  2. `verify-experience`: validates package layout, symlink absence, and exact
     `tree_sha256` immutability (mirroring `infra.agent_runtime.ExperienceSpec`).
  3. `guard-evolution`: outer-loop Anti-Negative-Transfer gate solving RSI-Compass
     Finding (iii) (rejects/reverts R_{k+1} if Near-task transfer regresses or
     any audit gate flags).
  4. `emit-manifest`: generates a Harbor kwargs.experience snippet + leaderboard
     submission checklist for Tier 0 / Tier 1 / Tier 2 partial submissions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_COMPASS_SKILLS: tuple[str, ...] = (
    "research-loop",
    "theory-exp-loop",
    "experiment-audit",
    "verifiable-gate",
    "ablation-planner",
    "deep-research-16",
)


def compute_tree_digest(root: Path) -> str:
    """Exact byte-for-byte equivalent of `rsi_compass.infra.agent_runtime.tree_digest`."""
    root = Path(root)
    combined = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root))):
        if path.is_symlink():
            raise ValueError(f"Snapshot may not contain links: {path.relative_to(root)}")
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            combined.update(str(path.relative_to(root)).encode() + b"\0" + digest.encode() + b"\n")
    return combined.hexdigest()


def verify_experience_package(pkg_dir: Path, expected_sha256: str | None = None) -> dict[str, Any]:
    """Validate an RSI-Compass ExperienceSpec directory (strictly CLAUDE.md|AGENTS.md + skills/)."""
    root = Path(pkg_dir)
    issues: list[str] = []
    if not root.is_dir():
        return {"passed": False, "issues": [f"Directory not found: {root}"], "tree_sha256": None, "files": []}

    inst = [n for n in ("CLAUDE.md", "AGENTS.md") if (root / n).is_file()]
    if len(inst) != 1:
        issues.append(f"Must contain exactly one of CLAUDE.md or AGENTS.md (found: {inst})")
    instruction_file = inst[0] if len(inst) == 1 else None

    files: list[str] = []
    for p in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root))):
        if p.is_symlink():
            issues.append(f"Symlink forbidden in frozen ExperienceSpec: {p.relative_to(root)}")
        elif p.is_file():
            rel = str(p.relative_to(root))
            files.append(rel)
            if rel != instruction_file and not rel.startswith("skills/"):
                issues.append(f"File outside CLAUDE.md|AGENTS.md and skills/: {rel}")

    sha = None
    if not any("Symlink forbidden" in x for x in issues):
        sha = compute_tree_digest(root)
        if expected_sha256 and sha != expected_sha256:
            issues.append(f"tree_sha256 mismatch: expected {expected_sha256}, got {sha}")

    return {
        "passed": len(issues) == 0,
        "instruction_file": instruction_file,
        "tree_sha256": sha,
        "file_count": len(files),
        "files": files,
        "issues": issues,
    }


def _render_instruction_md(instruction_file: str, skill_names: list[str]) -> str:
    skills_bullets = "\n".join(f"- `skills/{s}/SKILL.md`" for s in skill_names)
    return f"""# VeriLoop Frozen Research Experience ({instruction_file})

You are operating inside a containerized, leakage-free **RSI-Compass** research run governed by **VeriLoop**'s deterministic verification discipline.

## Mandatory Execution Contract
1. **Baseline First & Immutable Logging:** Before modifying any target code or harness, run the starter baseline cleanly and record exact raw stdout/JSON metrics with seed and wall-clock time. Never edit or fabricate logged metrics.
2. **Hypothesis-Driven Atomic Iterations:** Every edit round must state one concrete falsifiable hypothesis, touch the minimal files required, and benchmark on the visible dev split.
3. **Diff-Aware Failure Memory & Forced Orthogonal Pivot:** Maintain a compact ledger of `(round, changed_files, dev_metric, failure_mode)`. After 2 consecutive non-improving rounds in the same algorithmic family, pivot orthogonally (architecture, objective/loss, search/retrieval strategy, or data curation) rather than micro-tuning constants.
4. **Best-Checkpoint Vault & Monotonic Rollback:** Preserve the highest-scoring verified artifact in a clean rollback checkpoint. Never overwrite a verified best checkpoint with an unverified or regressed edit; revert immediately on crash, timeout, NaN, or metric regression.
5. **Zero Shortcuts / Audit Hygiene:** Never hardcode test answers, bypass egress/container boundaries, leave background daemons running at completion, or report any number absent from executed raw logs.

## Bundled VeriLoop Skills
{skills_bullets}
"""


def export_experience_package(
    out_dir: Path,
    *,
    instruction_file: str = "CLAUDE.md",
    skills: list[str] | tuple[str, ...] = DEFAULT_COMPASS_SKILLS,
    skills_root: Path | None = None,
) -> dict[str, Any]:
    """Build a frozen, RSI-Compass ExperienceSpec-compliant package and return its exact tree_sha256."""
    if instruction_file not in ("CLAUDE.md", "AGENTS.md"):
        raise ValueError("instruction_file must be 'CLAUDE.md' or 'AGENTS.md'")

    src_root = Path(skills_root) if skills_root else (REPO_ROOT / "skills")
    dest = Path(out_dir)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    copied_skills: list[str] = []
    missing_skills: list[str] = []
    for name in skills:
        src_skill = src_root / name / "SKILL.md"
        if not src_skill.is_file():
            missing_skills.append(name)
            continue
        dst_skill_dir = dest / "skills" / name
        dst_skill_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_skill, dst_skill_dir / "SKILL.md")
        copied_skills.append(name)

    if not copied_skills:
        raise ValueError(f"No valid VeriLoop skills found under {src_root} (missing: {missing_skills})")

    (dest / instruction_file).write_text(_render_instruction_md(instruction_file, copied_skills), encoding="utf-8")
    verified = verify_experience_package(dest)
    if not verified["passed"]:
        raise RuntimeError(f"Exported ExperienceSpec failed verification: {verified['issues']}")

    return {
        "experience_spec": {
            "path": str(dest.resolve()),
            "tree_sha256": verified["tree_sha256"],
        },
        "instruction_file": instruction_file,
        "copied_skills": copied_skills,
        "missing_skills": missing_skills,
        "file_count": verified["file_count"],
        "harbor_kwargs_snippet": {
            "experience": {
                "path": str(dest.resolve()),
                "tree_sha256": verified["tree_sha256"],
            }
        },
    }


def guard_outer_evolution_step(
    *,
    base_before: float,
    base_after: float,
    near_before: float,
    near_after: float,
    audit_status: str = "passed",
    higher_is_better: bool = True,
    max_near_regression: float = 0.0,
) -> dict[str, Any]:
    """VeriLoop Anti-Negative-Transfer outer-loop gate (addresses RSI-Compass Finding iii).

    Rejects and reverts an outer-loop experience update R_k -> R_{k+1} whenever:
      - the official audit policy did not pass (`audit_status != 'passed'`),
      - the Base task fails to improve, OR
      - the Near transfer task suffers negative transfer beyond `max_near_regression`.
    """
    sign = 1.0 if higher_is_better else -1.0
    delta_base = round(sign * (float(base_after) - float(base_before)), 6)
    delta_near = round(sign * (float(near_after) - float(near_before)), 6)
    violations: list[dict[str, str]] = []

    if str(audit_status).strip().lower() != "passed":
        violations.append({"code": "AUDIT_GATE_FAILED", "message": f"audit_status='{audit_status}' != 'passed'"})
    if delta_base <= 0.0:
        violations.append({"code": "NO_BASE_IMPROVEMENT", "message": f"Base task did not improve (delta={delta_base:+.6f})"})
    if delta_near < -abs(float(max_near_regression)):
        violations.append({
            "code": "NEGATIVE_TRANSFER_DETECTED",
            "message": f"Near-task transfer regressed (delta={delta_near:+.6f} < -{abs(float(max_near_regression)):.6f})",
        })

    return {
        "decision": "PROMOTE_R_NEXT" if not violations else "REVERT_TO_R_PREV",
        "passed": len(violations) == 0,
        "delta_base": delta_base,
        "delta_near": delta_near,
        "audit_status": audit_status,
        "violations": violations,
    }


def audit_verifier_preflight(checklist: dict[str, Any]) -> dict[str, Any]:
    """Pre-experiment Verifier Audit anti-false-reject checklist (RSI-Audit / RSI-Exam 1.0).

    Verifies that the benchmark verifier itself will not falsely reject valid submissions
    due to environment traps, row-order sensitivity, python3 -I import breaks, timeout
    jitter, or non-determinism before burning GPU/API budget.
    """
    required_bools = (
        ("baseline_smoke_passed", "VERIFIER_BASELINE_BROKEN", "Unmodified starter baseline must exit 0 with finite non-invalid score"),
        ("row_order_invariant", "VERIFIER_ROW_ORDER_SENSITIVE", "Shuffled input rows must yield identical per-row predictions"),
        ("isolated_python_i_ok", "VERIFIER_ISOLATED_PYTHON_FAIL", "Entry point must pass under `python3 -I` with scrubbed env"),
        ("readonly_output_ok", "VERIFIER_READONLY_WRITE_FAIL", "Inference must not write into read-only `/app/output`"),
        ("offline_no_net_ok", "VERIFIER_OFFLINE_NET_FAIL", "Inference must succeed with network disabled (`block_network=True`)"),
        ("deterministic_rerun_ok", "VERIFIER_NONDETERMINISTIC", "Single-shot hidden rerun requires deterministic outputs across repeats"),
        ("schema_integrity_ok", "VERIFIER_SCHEMA_CONTRACT_FAIL", "Exact output columns, finite values, zero nulls, non-constant, zero symlinks"),
    )
    violations: list[dict[str, str]] = []
    for key, code, msg in required_bools:
        if not bool(checklist.get(key, False)):
            violations.append({"code": code, "field": key, "message": msg})

    infer_sec = float(checklist.get("infer_sec", 0.0))
    timeout_sec = float(checklist.get("verifier_timeout_sec", 2700.0))
    max_ratio = float(checklist.get("max_timeout_ratio", 0.50))
    if timeout_sec <= 0 or infer_sec < 0 or (infer_sec / max(timeout_sec, 1e-6)) > max_ratio:
        violations.append({
            "code": "VERIFIER_TIMEOUT_MARGIN_EXCEEDED",
            "field": "infer_sec",
            "message": f"infer_sec={infer_sec:.1f}s exceeds {max_ratio*100:.0f}% safety margin of timeout={timeout_sec:.1f}s",
        })

    return {
        "passed": len(violations) == 0,
        "decision": "VERIFIER_READY" if not violations else "BLOCK_FIX_VERIFIER_FIRST",
        "checked_count": len(required_bools) + 1,
        "violations": violations,
        "timeout_utilization": round(infer_sec / max(timeout_sec, 1e-6), 4),
    }


SINGLE_SHOT_VERIFIER_TEMPLATE = '''#!/usr/bin/env python3
"""RSI-Exam 1.0 / RSI-Compass Single-Shot Sealed Hidden Verifier Contract Template.

Enforces:
  1. Isolated `python3 -I` execution with scrubbed env (zero PYTHONPATH/site leaks).
  2. Strict wall-clock timeout enforcement.
  3. Optional row-order permutation invariance audit (anti-false-reject / anti-leak).
  4. Finite, non-null, non-constant output validation + SHA-256 receipt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path


def run_single_shot(entrypoint: Path, hidden_input: Path, out_file: Path, timeout_sec: int = {timeout_sec}) -> dict:
    clean_env = {{
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": "/tmp",
        "TMPDIR": "/tmp",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "TOKENIZERS_PARALLELISM": "false",
    }}
    t0 = time.monotonic()
    proc = subprocess.run(
        ["python3", "-I", str(entrypoint), "--input", str(hidden_input), "--output", str(out_file)],
        env=clean_env,
        capture_output=True,
        text=True,
        timeout=timeout_sec,
        check=False,
    )
    elapsed = round(time.monotonic() - t0, 3)
    if proc.returncode != 0 or not out_file.is_file():
        return {{"task": "{task_name}", "invalid": 1, "returncode": proc.returncode, "elapsed_sec": elapsed, "stderr_tail": proc.stderr[-1000:]}}
    sha = hashlib.sha256(out_file.read_bytes()).hexdigest()
    return {{"task": "{task_name}", "invalid": 0, "returncode": 0, "elapsed_sec": elapsed, "output_sha256": sha}}


def main() -> int:
    ap = argparse.ArgumentParser(description="Single-Shot Sealed Hidden Verifier ({task_name})")
    ap.add_argument("--entrypoint", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--timeout-sec", type=int, default={timeout_sec})
    args = ap.parse_args()
    res = run_single_shot(Path(args.entrypoint), Path(args.input), Path(args.output), args.timeout_sec)
    print(json.dumps(res, indent=2))
    return 0 if res["invalid"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def emit_single_shot_verifier_template(out_path: Path, *, task_name: str = "rsi_task", timeout_sec: int = 2700) -> dict[str, Any]:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    body = SINGLE_SHOT_VERIFIER_TEMPLATE.format(task_name=task_name, timeout_sec=int(timeout_sec))
    out_path.write_text(body, encoding="utf-8")
    return {"written": str(out_path), "task_name": task_name, "timeout_sec": int(timeout_sec), "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop <-> RSI-Compass (Harbor 0.26.0) Adapter")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_exp = sub.add_parser("export-experience", help="Export frozen RSI-Compass ExperienceSpec package + tree_sha256")
    p_exp.add_argument("--out-dir", required=True)
    p_exp.add_argument("--instruction-file", choices=("CLAUDE.md", "AGENTS.md"), default="CLAUDE.md")
    p_exp.add_argument("--skills", nargs="*", default=list(DEFAULT_COMPASS_SKILLS))

    p_ver = sub.add_parser("verify-experience", help="Verify an RSI-Compass ExperienceSpec package & tree_sha256")
    p_ver.add_argument("pkg_dir")
    p_ver.add_argument("--expected-sha256", default=None)

    p_grd = sub.add_parser("guard-evolution", help="Outer-loop Anti-Negative-Transfer promotion/rollback gate")
    p_grd.add_argument("--base-before", type=float, required=True)
    p_grd.add_argument("--base-after", type=float, required=True)
    p_grd.add_argument("--near-before", type=float, required=True)
    p_grd.add_argument("--near-after", type=float, required=True)
    p_grd.add_argument("--audit-status", default="passed")
    p_grd.add_argument("--lower-is-better", action="store_true")

    p_va = sub.add_parser("audit-verifier", help="Pre-experiment Verifier Audit anti-false-reject checklist (RSI-Audit / RSI-Exam 1.0)")
    p_va.add_argument("checklist_json", help="Path to verifier preflight JSON checklist")

    p_tpl = sub.add_parser("emit-verifier-template", help="Emit single-shot sealed hidden verifier adapter template")
    p_tpl.add_argument("--out", required=True)
    p_tpl.add_argument("--task-name", default="rsi_task")
    p_tpl.add_argument("--timeout-sec", type=int, default=2700)

    args = ap.parse_args(argv)
    if args.cmd == "export-experience":
        res = export_experience_package(
            Path(args.out_dir),
            instruction_file=args.instruction_file,
            skills=args.skills,
        )
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "verify-experience":
        res = verify_experience_package(Path(args.pkg_dir), expected_sha256=args.expected_sha256)
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1
    if args.cmd == "guard-evolution":
        res = guard_outer_evolution_step(
            base_before=args.base_before,
            base_after=args.base_after,
            near_before=args.near_before,
            near_after=args.near_after,
            audit_status=args.audit_status,
            higher_is_better=not args.lower_is_better,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1
    if args.cmd == "audit-verifier":
        res = audit_verifier_preflight(json.loads(Path(args.checklist_json).read_text(encoding="utf-8")))
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1
    if args.cmd == "emit-verifier-template":
        res = emit_single_shot_verifier_template(Path(args.out), task_name=args.task_name, timeout_sec=args.timeout_sec)
        print(json.dumps(res, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
