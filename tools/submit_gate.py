#!/usr/bin/env python3
"""VeriLoop Unified Fail-Closed Submission & Anti-Premature-Stop Gate (`./veriloop submit-gate`).

Prevents autonomous research loops from stopping prematurely on ad-hoc, context-contaminated
"looks good" reviews or thin LaTeX wrapper files by enforcing BOTH:

  1. Full Deterministic Gate Suite (with automatic recursive `\\input`/`\\include` expansion):
       - `verifiable_gate.py`      (numerical provenance, AST audit, citations, claims G1-G7)
       - `paper_doctor.py`         (3-tier claim-centric diagnosis)
       - `pdf_audit.py`            (optional compiled PDF layout / Type-3 font / page-cap check)
       - `figure_audit.py`         (optional vector figure width / contrast / clipping check)
       - `research_rigor.py`       (16-rule prose & causal rigor)
       - `reporting_checklist.py`  (strict venue reporting checklist, e.g. `ml_venue` 5/5)
       - `accept_cal.py blind`     (zero-leak blinding + canonical `source_sha256` stamp)

  2. Anti-Premature-Stop Cold Blind Lock (`--require-blind-accept` or when blind files passed):
       - Rejects completion if cold zero-leak `accept-cal` calibration or `PaperJury` ledger is missing.
       - Rejects stale reviews whose `source_sha256` does not match the current expanded manuscript.
       - Rejects completion if `p_accept_single_shot < --min-p-accept` (default 0.50),
         `tier_key` is reject/borderline_reject, `fatal_flaw_severity` is major/critical/fatal,
         or any open critical/major `PaperJury` blocker remains unresolved.

Exit codes:
  0  READY_TO_SUBMIT     (all enabled deterministic + blind acceptance gates passed)
  2  CONTINUE_ITERATING  (one or more hard blockers remain; DO NOT stop the loop)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.accept_cal import CANONICAL_BLIND_PROMPT_SHA256, sanitize_for_blind_review  # noqa: E402
from tools.tex_utils import expand_latex_file  # noqa: E402


def _run(cmd: list[str], cwd: Path | None = None) -> tuple[int, str, str]:
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def evaluate_blind_readiness(
    *,
    current_source_sha256: str,
    calibration: dict[str, Any] | None,
    jury_ledger: dict[str, Any] | None,
    require_blind_accept: bool = False,
    min_p_accept: float | None = 0.50,
    max_open_major_jury: int = 0,
    min_cyclic_consistency: float = 0.85,
    require_locked_prompt: bool = False,
    require_visual_audit: bool = False,
    min_evaluators: int = 1,
    min_distinct_models: int = 1,
    max_evaluator_spread: float | None = None,
) -> dict[str, Any]:
    """Fail-closed evaluation of cold zero-leak blind acceptance & PaperJury blockers.

    RSI-Audit fairness: when `min_p_accept is None`, applies a venue-prior-calibrated
    acceptance gate (`tier_key in {accept, strong_accept}` OR `p_accept_oracle >= 0.50`
    and `p_accept_single_shot >= max(1.5 * venue_accept_rate, 0.30)`) so genuine Clear
    Accept papers at low-prior venues (e.g. SIGIR 0.20, SOSP 0.17) are never unfairly
    rejected by a fixed 0.50 single-shot cutoff.
    """
    blockers: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "require_blind_accept": require_blind_accept,
        "current_source_sha256": current_source_sha256,
        "min_p_accept": min_p_accept,
    }

    if calibration is None:
        if require_blind_accept:
            blockers.append({
                "code": "MISSING_COLD_BLIND_CALIBRATION",
                "message": "Cold zero-leak `accept-cal calibrate` JSON is required before stopping (context-aware reviews cannot acquit).",
            })
    else:
        cal_sha = str(calibration.get("source_sha256") or "").strip()
        p_single = float(calibration.get("p_accept_single_shot", 0.0))
        p_oracle = float(calibration.get("p_accept_oracle", 0.0))
        pi_v = float(calibration.get("venue_accept_rate", 0.25))
        tier_key = str(calibration.get("tier_key") or "reject").lower()
        fatal_sev = str(calibration.get("fatal_flaw_severity") or "none").lower()
        champ_str = str(calibration.get("champion_strength") or "moderate").lower()
        cyc_cons = calibration.get("cyclic_consistency")
        summary["calibration"] = {
            "venue": calibration.get("venue"),
            "venue_accept_rate": pi_v,
            "p_accept_single_shot": p_single,
            "p_accept_oracle": p_oracle,
            "tier_key": tier_key,
            "fatal_flaw_severity": fatal_sev,
            "champion_strength": champ_str,
            "source_sha256": cal_sha or None,
            "cyclic_consistency": cyc_cons,
        }
        if not cal_sha:
            if require_blind_accept:
                blockers.append({
                    "code": "MISSING_BLIND_SOURCE_SHA256",
                    "message": "Blind calibration JSON lacks `source_sha256`; fail-closed to prevent recycling stale reviews.",
                })
        elif cal_sha != current_source_sha256:
            blockers.append({
                "code": "STALE_BLIND_CALIBRATION_HASH_MISMATCH",
                "message": f"Blind calibration source_sha256 ({cal_sha}) != current manuscript ({current_source_sha256}); re-run cold blind review.",
            })

        if min_p_accept is not None:
            if p_single < min_p_accept:
                blockers.append({
                    "code": "P_ACCEPT_BELOW_THRESHOLD",
                    "message": f"Cold blind p_accept_single_shot ({p_single:.4f}) < required threshold ({min_p_accept:.4f}).",
                })
        else:
            # Venue-prior-calibrated fairness threshold (prevents RSI-Audit false-rejects at 17-20% venues)
            venue_floor = max(round(pi_v * 1.5, 4), 0.30)
            passes_venue_accept = (
                tier_key in {"accept", "strong_accept"}
                and p_oracle >= 0.50
                and p_single >= venue_floor
            )
            if not passes_venue_accept:
                blockers.append({
                    "code": "P_ACCEPT_BELOW_VENUE_CALIBRATED_BAR",
                    "message": (
                        f"Cold blind standing ({tier_key}, p_single={p_single:.4f} vs floor {venue_floor:.4f}, "
                        f"p_oracle={p_oracle:.4f}) has not reached venue-calibrated Accept bar."
                    ),
                })

        if tier_key in {"reject", "borderline_reject"}:
            blockers.append({
                "code": "REJECT_TIER_VERDICT",
                "message": f"Cold blind positioning tier is '{tier_key}' (must be borderline_accept or higher).",
            })
        if any(tok in fatal_sev for tok in ("fatal", "critical")):
            blockers.append({
                "code": "UNRESOLVED_FATAL_OR_MAJOR_FLAW",
                "message": f"Cold blind review flagged fatal_flaw_severity='{fatal_sev}'; resolve before stopping.",
            })
        elif "major" in fatal_sev and (max_open_major_jury == 0 or champ_str in {"none", "weak"}):
            blockers.append({
                "code": "UNRESOLVED_FATAL_OR_MAJOR_FLAW",
                "message": f"Cold blind review flagged fatal_flaw_severity='{fatal_sev}'; resolve before stopping.",
            })
        if cyc_cons is not None and float(cyc_cons) < min_cyclic_consistency:
            blockers.append({
                "code": "JUDGE_POSITION_BIAS_VIOLATION",
                "message": (
                    f"Blind judge cyclic-permutation consistency ({float(cyc_cons):.3f}) < {min_cyclic_consistency:.2f} "
                    "(position-biased judge cannot acquit; Rao & Callison-Burch arXiv:2612.17970)."
                ),
            })

        # Version-locked prompt consistency check (always blocks drift if prompt_sha256 is present)
        p_sha = str(calibration.get("prompt_sha256") or "").strip()
        summary["calibration"]["prompt_sha256"] = p_sha or None
        if p_sha and p_sha != CANONICAL_BLIND_PROMPT_SHA256:
            blockers.append({
                "code": "BLIND_PROMPT_DRIFT",
                "message": (
                    f"Blind review prompt_sha256 ({p_sha}) != canonical locked prompt "
                    f"({CANONICAL_BLIND_PROMPT_SHA256}); ad-hoc prompt rewriting is forbidden."
                ),
            })
        elif require_locked_prompt and not p_sha:
            blockers.append({
                "code": "MISSING_LOCKED_BLIND_PROMPT",
                "message": "Blind calibration lacks version-locked prompt_sha256 from `accept-cal packet`.",
            })

        # Mandatory visual PDF page inspection audit
        vis_ok = calibration.get("visual_pages_inspected")
        summary["calibration"]["visual_pages_inspected"] = vis_ok
        if require_visual_audit and vis_ok is not True:
            blockers.append({
                "code": "MISSING_VISUAL_PAGE_AUDIT",
                "message": "Blind review did not inspect rendered PDF pages (visual_pages_inspected != true).",
            })

        # Multi-evaluator / dual-model consensus & inter-evaluator variance lock
        n_eval = int(calibration.get("n_evaluators", 1))
        n_dist = int(calibration.get("n_distinct_models", 1))
        spread_info = calibration.get("inter_panel_spread")
        r_spread = float(spread_info.get("r_overall_spread", 0.0)) if isinstance(spread_info, dict) else 0.0
        summary["calibration"]["n_evaluators"] = n_eval
        summary["calibration"]["n_distinct_models"] = n_dist
        summary["calibration"]["r_overall_spread"] = r_spread
        if n_eval < min_evaluators:
            blockers.append({
                "code": "INSUFFICIENT_BLIND_EVALUATORS",
                "message": f"Blind calibration used {n_eval} evaluator(s) < required min_evaluators={min_evaluators}.",
            })
        if n_dist < min_distinct_models:
            blockers.append({
                "code": "INSUFFICIENT_DISTINCT_EVALUATOR_MODELS",
                "message": f"Blind calibration used {n_dist} distinct model(s) < required min_distinct_models={min_distinct_models}.",
            })
        if max_evaluator_spread is not None and r_spread > max_evaluator_spread:
            blockers.append({
                "code": "HIGH_INTER_EVALUATOR_VARIANCE",
                "message": (
                    f"Inter-evaluator r_overall spread ({r_spread:.3f}) > max_evaluator_spread ({max_evaluator_spread:.3f}); "
                    "add tie-breaker evaluator or peer-pool anchoring."
                ),
            })

    if jury_ledger is None:
        if require_blind_accept:
            blockers.append({
                "code": "MISSING_PAPER_JURY_LEDGER",
                "message": "PaperJury triage ledger JSON is required before stopping.",
            })
    else:
        items = jury_ledger.get("items") or jury_ledger.get("ledger") or []
        open_critical: list[str] = []
        open_major: list[str] = []
        open_fixable: list[str] = []
        for it in items:
            verdict = str(it.get("verdict") or "").lower()
            status = str(it.get("status") or "open").lower()
            sev = str(it.get("severity") or "major").lower()
            cid = str(it.get("id") or "?")
            if verdict == "invalid-drop" or status in {"closed", "resolved", "fixed"}:
                continue
            if sev == "minor" and status in {"waived", "addressed"}:
                continue
            if verdict == "valid-fixable":
                open_fixable.append(cid)
            if sev in {"critical", "fatal"}:
                open_critical.append(cid)
            elif sev == "major":
                open_major.append(cid)
        summary["jury"] = {
            "total_items": len(items),
            "open_critical": open_critical,
            "open_major": open_major,
            "open_valid_fixable": open_fixable,
        }
        if open_critical:
            blockers.append({
                "code": "JURY_OPEN_CRITICAL_BLOCKERS",
                "message": f"{len(open_critical)} unresolved critical PaperJury blocker(s): {open_critical}.",
            })
        if len(open_major) > max_open_major_jury:
            blockers.append({
                "code": "JURY_OPEN_MAJOR_BLOCKERS",
                "message": f"{len(open_major)} unresolved major PaperJury blocker(s) exceed cap {max_open_major_jury}: {open_major}.",
            })
        if open_fixable:
            blockers.append({
                "code": "JURY_OPEN_VALID_FIXABLE",
                "message": f"{len(open_fixable)} grounded valid-fixable PaperJury item(s) still open: {open_fixable}.",
            })

    return {"passed": len(blockers) == 0, "blockers": blockers, "summary": summary}


def evaluate_hidden_and_cross_domain_eval(
    *,
    hidden_eval: dict[str, Any] | None,
    require_hidden_eval: bool = False,
    min_domains: int = 1,
    min_hidden_ratio: float = 0.70,
    min_cyclic_consistency: float = 0.85,
) -> dict[str, Any]:
    """RSI-Exam 1.0 (hidden-input single-shot verifier) + RSI-Audit (verifier preflight) + cross-domain check."""
    blockers: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "require_hidden_eval": require_hidden_eval,
        "min_domains": min_domains,
        "min_hidden_ratio": min_hidden_ratio,
    }
    if hidden_eval is None:
        if require_hidden_eval:
            blockers.append({
                "code": "MISSING_HIDDEN_INPUT_VERIFIER_RECEIPT",
                "message": "RSI-Exam hidden-input / cross-domain blind verification receipt JSON is required.",
            })
        return {"passed": len(blockers) == 0, "blockers": blockers, "summary": summary}

    # 1. RSI-Audit: verifier preflight integrity (guards against unfair tests falsely rejecting valid solutions)
    if hidden_eval.get("verifier_audit_passed") is False:
        blockers.append({
            "code": "VERIFIER_PREFLIGHT_FAILED",
            "message": "RSI-Audit verifier preflight failed; fix unfair/brittle verifier tests before trusting scores.",
        })

    # 2. RSI-Exam 1.0: single-shot sealed hidden-input pass & zero invalid predictions
    invalid_n = int(hidden_eval.get("invalid", 0))
    if invalid_n > 0 or hidden_eval.get("hidden_input_passed") is False:
        blockers.append({
            "code": "HIDDEN_INPUT_VERIFICATION_FAILED",
            "message": f"Hidden-input single-shot verifier failed (invalid={invalid_n}, passed={hidden_eval.get('hidden_input_passed')}).",
        })

    # 3. Cross-domain blind coverage & per-domain integrity check
    domains_raw = hidden_eval.get("domains")
    if domains_raw is None:
        domains_raw = hidden_eval.get("blind_domains")
    if isinstance(domains_raw, list):
        n_domains = len(domains_raw)
    elif isinstance(domains_raw, dict):
        n_domains = len(domains_raw)
        failed_domains = [
            str(k) for k, v in domains_raw.items()
            if isinstance(v, dict) and v.get("passed") is False
        ]
        if failed_domains:
            blockers.append({
                "code": "HIDDEN_DOMAIN_VERIFICATION_FAILED",
                "message": f"Blind hidden-input verification failed in domain(s): {failed_domains}.",
            })
    else:
        n_domains = int(hidden_eval.get("n_domains", 0))
    summary["n_domains"] = n_domains
    if n_domains < min_domains:
        blockers.append({
            "code": "INSUFFICIENT_CROSS_DOMAIN_COVERAGE",
            "message": f"Hidden/blind evaluation covers {n_domains} domain(s) < required min_domains={min_domains}.",
        })

    # 4. Anti-Goodhart visible-vs-hidden generalization gap (RSI-Exam 1.0 core invariant)
    vis_sc = hidden_eval.get("visible_score")
    hid_sc = hidden_eval.get("hidden_score")
    if vis_sc is not None and hid_sc is not None and float(vis_sc) > 1e-6:
        ratio = float(hid_sc) / float(vis_sc)
        summary["hidden_to_visible_ratio"] = round(ratio, 4)
        if ratio < min_hidden_ratio:
            blockers.append({
                "code": "HIDDEN_INPUT_GENERALIZATION_COLLAPSE",
                "message": (
                    f"Hidden-input score ({float(hid_sc):.4f}) collapsed vs. visible score ({float(vis_sc):.4f}); "
                    f"ratio={ratio:.3f} < {min_hidden_ratio:.2f} (RSI-Exam visible-metric Goodharting detected)."
                ),
            })

    # 5. Cyclic permutation position-bias check on multi-option evaluators
    cyc_c = hidden_eval.get("cyclic_consistency")
    if cyc_c is not None:
        summary["cyclic_consistency"] = float(cyc_c)
        if float(cyc_c) < min_cyclic_consistency:
            blockers.append({
                "code": "JUDGE_POSITION_BIAS_VIOLATION",
                "message": f"Cyclic permutation consistency ({float(cyc_c):.3f}) < {min_cyclic_consistency:.2f}.",
            })

    return {"passed": len(blockers) == 0, "blockers": blockers, "summary": summary}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="VeriLoop Unified Fail-Closed Submission & Anti-Premature-Stop Gate."
    )
    ap.add_argument("--tex", required=True, help="Main manuscript .tex or .md file (auto-expands \\input/\\include)")
    ap.add_argument("--workspace", "-w", default=".", help="Project workspace root")
    ap.add_argument("--logs", nargs="*", default=[], help="Raw log file(s)/dir(s) for verifiable_gate")
    ap.add_argument("--data", nargs="*", default=[], help="Optional raw data/JSON file(s)/dir(s) for trace_numbers")
    ap.add_argument("--scripts", nargs="*", default=[], help="Code file(s)/dir(s) for AST & PaperDoctor audit")
    ap.add_argument("--bib", default=None, help="BibTeX file for citation_audit & PaperDoctor")
    ap.add_argument("--pdf", default=None, help="Compiled PDF for audit-pdf")
    ap.add_argument("--max-main-pages", type=int, default=9, help="Max main-body pages for audit-pdf")
    ap.add_argument("--figures", nargs="*", default=[], help="Figure PDF/PNG/SVG files for audit-figures")
    ap.add_argument("--figure-profile", default="ml_venue", help="Profile for audit-figures")
    ap.add_argument("--checklist-pack", default="ml_venue", help="Reporting checklist pack")
    ap.add_argument("--strict-doctor", action="store_true", help="Block on PaperDoctor warnings as well as errors")
    ap.add_argument("--strict-rigor", action="store_true", help="Block on ResearchRigor warnings as well as errors")
    ap.add_argument("--calibration-json", default=None, help="Cold zero-leak `accept-cal calibrate` output JSON")
    ap.add_argument("--jury-ledger", default=None, help="PaperJury `jury triage` ledger JSON")
    ap.add_argument("--require-blind-accept", action="store_true",
                    help="Anti-premature-stop lock: require cold blind calibration + PaperJury passing thresholds")
    ap.add_argument("--min-p-accept", type=float, default=None,
                    help="Minimum single-shot P(Accept) (omit to use venue-prior-calibrated RSI-Audit fairness bar)")
    ap.add_argument("--max-open-major-jury", type=int, default=0, help="Max allowed unresolved major PaperJury items")
    ap.add_argument("--hidden-eval-json", default=None,
                    help="Optional RSI-Exam 1.0 hidden-input / cross-domain blind verification receipt JSON")
    ap.add_argument("--require-hidden-eval", action="store_true",
                    help="Fail-closed unless --hidden-eval-json passes RSI-Exam & RSI-Audit checks")
    ap.add_argument("--min-domains", type=int, default=1, help="Minimum blind domains required in --hidden-eval-json")
    ap.add_argument("--min-hidden-ratio", type=float, default=0.70, help="Min hidden/visible score ratio (anti-Goodhart)")
    ap.add_argument("--min-cyclic-consistency", type=float, default=0.85, help="Min cyclic-permutation judge consistency")
    ap.add_argument("--require-locked-prompt", action="store_true",
                    help="Require version-locked canonical prompt_sha256 from `accept-cal packet`")
    ap.add_argument("--require-visual-audit", action="store_true",
                    help="Require visual_pages_inspected=true (rendered PDF pages audited)")
    ap.add_argument("--min-evaluators", type=int, default=1, help="Minimum independent blind evaluators merged")
    ap.add_argument("--min-distinct-models", type=int, default=1, help="Minimum distinct evaluator model families")
    ap.add_argument("--max-evaluator-spread", type=float, default=None,
                    help="Optional maximum allowed inter-evaluator r_overall spread (e.g. 0.15)")
    ap.add_argument("--out-dir", default=None, help="Optional directory to save PaperDoctor & blinded artifacts")
    ap.add_argument("--out-json", default=None, help="Optional path to save full submit-gate JSON report")
    args = ap.parse_args(argv)

    ws = Path(args.workspace).resolve()
    tex_p = Path(args.tex) if Path(args.tex).is_absolute() else (ws / args.tex)
    if not tex_p.is_file():
        print(f"SUBMIT_GATE: ERROR — manuscript not found: {tex_p}", file=sys.stderr)
        return 2

    if tex_p.suffix.lower() == ".tex":
        expanded_txt, _, includes = expand_latex_file(tex_p)
    else:
        expanded_txt = tex_p.read_text(encoding="utf-8", errors="ignore")
        includes = []
    source_sha = hashlib.sha256(expanded_txt.encode("utf-8")).hexdigest()[:16]

    out_dir = (Path(args.out_dir) if Path(args.out_dir).is_absolute() else (ws / args.out_dir)).resolve() if args.out_dir else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    blockers: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}

    # 1. Zero-leak blinding check on full expanded manuscript
    blind_res = sanitize_for_blind_review(expanded_txt)
    if out_dir:
        (out_dir / "blinded_paper.txt").write_text(blind_res["sanitized_text"], encoding="utf-8")
        meta = {k: v for k, v in blind_res.items() if k != "sanitized_text"}
        (out_dir / "blind_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    checks["blind_audit"] = {
        "passed": blind_res["leakage_audit"]["passed"],
        "leak_count": blind_res["leakage_audit"]["leak_count"],
        "source_sha256": blind_res["source_sha256"],
        "content_sha256": blind_res["content_sha256"],
        "expanded_includes": includes,
    }
    if not blind_res["leakage_audit"]["passed"]:
        blockers.append({
            "code": "BLIND_LEAKAGE_DETECTED",
            "message": f"Zero-leak blinding still has {blind_res['leakage_audit']['leak_count']} leak(s).",
        })

    # 2. Verifiable Gate (trace_numbers + audit_code + citation_audit + claims.py)
    if args.logs:
        cmd = [sys.executable, str(REPO_ROOT / "tools/verifiable_gate.py"), "-w", str(ws), "--report", str(tex_p), "--strict"]
        cmd.extend(["--logs", *args.logs])
        if args.data:
            cmd.extend(["--data", *args.data])
        if args.scripts:
            cmd.extend(["--scripts", *args.scripts])
        if args.bib:
            cmd.extend(["--bib", args.bib])
        gate_json_p = (out_dir / "verifiable_gate.json") if out_dir else None
        if gate_json_p:
            cmd.extend(["--out-json", str(gate_json_p)])
        rc, out, err = _run(cmd, cwd=ws)
        checks["verifiable_gate"] = {"passed": rc == 0, "returncode": rc, "stdout": out.strip(), "stderr": err.strip()}
        if rc != 0:
            blockers.append({"code": "VERIFIABLE_GATE_BLOCKED", "message": out.strip() or err.strip() or f"rc={rc}"})

    # 3. PaperDoctor 3-tier diagnosis
    cmd_doc = [sys.executable, str(REPO_ROOT / "tools/paper_doctor.py"), str(tex_p)]
    if args.scripts:
        cmd_doc.extend(["--code", args.scripts[0]])
    if args.logs:
        cmd_doc.extend(["--logs", args.logs[0]])
    if args.bib:
        cmd_doc.extend(["--bib", str(Path(args.bib) if Path(args.bib).is_absolute() else (ws / args.bib))])
    if out_dir:
        cmd_doc.extend(["--out-dir", str(out_dir / "paper_doctor")])
    if args.strict_doctor:
        cmd_doc.append("--strict")
    rc, out, err = _run(cmd_doc, cwd=ws)
    checks["paper_doctor"] = {"passed": rc == 0, "returncode": rc, "stdout": out.strip(), "stderr": err.strip()}
    if rc != 0:
        blockers.append({"code": "PAPER_DOCTOR_BLOCKED", "message": out.strip() or err.strip() or f"rc={rc}"})

    # 4. Reporting Checklist (--strict)
    cmd_chk = [
        sys.executable, str(REPO_ROOT / "veriloop_write/gates/reporting_checklist.py"),
        "--tex", str(tex_p), "--pack", args.checklist_pack, "--strict",
    ]
    if out_dir:
        cmd_chk.extend(["--out-json", str(out_dir / "checklist.json")])
    rc, out, err = _run(cmd_chk, cwd=ws)
    checks["reporting_checklist"] = {"passed": rc == 0, "returncode": rc, "stdout": out.strip()}
    if rc != 0:
        blockers.append({"code": "REPORTING_CHECKLIST_INCOMPLETE", "message": out.strip() or f"rc={rc}"})

    # 5. Research Rigor (16-rule prose & causal check)
    cmd_rig = [sys.executable, str(REPO_ROOT / "tools/research_rigor.py"), "check-prose", str(tex_p)]
    if args.strict_rigor:
        cmd_rig.append("--strict")
    rc, out, err = _run(cmd_rig, cwd=ws)
    checks["research_rigor"] = {"passed": rc == 0, "returncode": rc, "stdout": out.strip()}
    if rc != 0:
        blockers.append({"code": "RESEARCH_RIGOR_BLOCKED", "message": out.strip() or f"rc={rc}"})

    # 6. Optional PDF audit
    if args.pdf:
        pdf_p = Path(args.pdf) if Path(args.pdf).is_absolute() else (ws / args.pdf)
        cmd_pdf = [
            sys.executable, str(REPO_ROOT / "tools/pdf_audit.py"), str(pdf_p),
            "--max-main-pages", str(args.max_main_pages),
        ]
        rc, out, err = _run(cmd_pdf, cwd=ws)
        checks["audit_pdf"] = {"passed": rc == 0, "returncode": rc, "stdout": out.strip()[-600:]}
        if rc != 0:
            blockers.append({"code": "PDF_AUDIT_BLOCKED", "message": out.strip()[-300:] or f"rc={rc}"})

    # 7. Optional Figure audit
    if args.figures:
        fig_paths = [str(Path(f) if Path(f).is_absolute() else (ws / f)) for f in args.figures]
        cmd_fig = [
            sys.executable, str(REPO_ROOT / "veriloop_write/gates/figure_audit.py"),
            *fig_paths, "--profile", args.figure_profile,
        ]
        rc, out, err = _run(cmd_fig, cwd=ws)
        checks["audit_figures"] = {"passed": rc == 0, "returncode": rc, "stdout": out.strip()[-800:]}
        if rc != 0:
            blockers.append({"code": "FIGURE_AUDIT_BLOCKED", "message": out.strip()[-400:] or f"rc={rc}"})

    # 8. Anti-Premature-Stop Cold Blind Acceptance & PaperJury Lock
    cal_data = None
    if args.calibration_json:
        cp = Path(args.calibration_json) if Path(args.calibration_json).is_absolute() else (ws / args.calibration_json)
        cal_data = json.loads(cp.read_text(encoding="utf-8"))
    jury_data = None
    if args.jury_ledger:
        jp = Path(args.jury_ledger) if Path(args.jury_ledger).is_absolute() else (ws / args.jury_ledger)
        jury_data = json.loads(jp.read_text(encoding="utf-8"))

    blind_gate = evaluate_blind_readiness(
        current_source_sha256=source_sha,
        calibration=cal_data,
        jury_ledger=jury_data,
        require_blind_accept=args.require_blind_accept,
        min_p_accept=args.min_p_accept,
        max_open_major_jury=args.max_open_major_jury,
        min_cyclic_consistency=args.min_cyclic_consistency,
        require_locked_prompt=args.require_locked_prompt,
        require_visual_audit=args.require_visual_audit,
        min_evaluators=args.min_evaluators,
        min_distinct_models=args.min_distinct_models,
        max_evaluator_spread=args.max_evaluator_spread,
    )
    checks["blind_readiness"] = blind_gate
    blockers.extend(blind_gate["blockers"])

    # 9. RSI-Exam 1.0 hidden-input & cross-domain blind verification + RSI-Audit preflight check
    hidden_data = None
    if args.hidden_eval_json:
        hp = Path(args.hidden_eval_json) if Path(args.hidden_eval_json).is_absolute() else (ws / args.hidden_eval_json)
        hidden_data = json.loads(hp.read_text(encoding="utf-8"))
    hidden_gate = evaluate_hidden_and_cross_domain_eval(
        hidden_eval=hidden_data,
        require_hidden_eval=args.require_hidden_eval,
        min_domains=args.min_domains,
        min_hidden_ratio=args.min_hidden_ratio,
        min_cyclic_consistency=args.min_cyclic_consistency,
    )
    checks["hidden_and_cross_domain"] = hidden_gate
    blockers.extend(hidden_gate["blockers"])

    passed = len(blockers) == 0
    decision = "READY_TO_SUBMIT" if passed else "CONTINUE_ITERATING"
    report = {
        "decision": decision,
        "passed": passed,
        "manuscript": str(tex_p),
        "source_sha256": source_sha,
        "expanded_includes": includes,
        "blocker_count": len(blockers),
        "blockers": blockers,
        "checks": checks,
    }
    if args.out_json:
        oj = Path(args.out_json) if Path(args.out_json).is_absolute() else (ws / args.out_json)
        oj.parent.mkdir(parents=True, exist_ok=True)
        oj.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"SUBMIT_GATE: {decision} (source_sha256={source_sha}, includes={len(includes)}, blockers={len(blockers)})")
    for b in blockers:
        print(f"  - [{b['code']}] {b['message']}")
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
