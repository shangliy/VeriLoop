#!/usr/bin/env python3
"""Unified VeriLoop Hard Evidence Gate CLI.

Enforces VeriLoop's zero-dependency dual-layer governance stack across any
autonomous research workspace (experiments, ablations, or LaTeX manuscripts):

  Layer 1 (Deterministic, $0 LLM cost):
    - trace_numbers.py : signed numerical provenance, WRONG_LOG, UNPAIRED_PM/CI, staleness
    - audit_code.py    : 6 Python AST integrity checks (hardcoded prints, mock fallbacks, test tuning, ...)
    - citation_audit.py: optional LaTeX/BibTeX verification when --bib is supplied
    - claims.py        : require a nonempty ledger and check supported claims

  Layer 2 (Optional Path-Isolated Cross-Model Hard Blocking):
    - run_audit.py     : strips all executor summaries, passes raw paths + pre-audit JSON only,
                         and enforces hard blocking on BLOCK_MISCONDUCT / BLOCK_UNSUPPORTED.

Exit codes:
  0  All enabled gates PASSED (delivery allowed)
  1  REVIEW (unbound numbers, delivery withheld)
  2  Hard BLOCK triggered (mechanical failure or reviewer BLOCK_* verdict)
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from tools import evidence_binding, recompute_gate, source_audit  # noqa: E402
from tools.tex_utils import expand_latex_file  # noqa: E402
from veriloop_write.core import metric_input_hashes  # noqa: E402

RL_SCRIPTS = REPO_ROOT / "skills/research-loop/scripts"


def run_cmd(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def final_decision(text):
    """Only the final JSON response may authorize delivery."""
    text = text.strip()
    if "```" in text:
        parts = text.rsplit("```", 2)
        if len(parts) != 3 or parts[-1].strip() or parts[0].count("```") % 2:
            return None
        text = re.sub(r"^json\s*", "", parts[1].strip(), flags=re.I)

    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate decision field")
        return dict(pairs)

    try:
        obj = json.loads(text, object_pairs_hook=unique)
    except ValueError:
        return None
    verdict = obj.get("overall_decision") if isinstance(obj, dict) else None
    if verdict in ("APPROVE_SUPPORTED", "APPROVE_HONEST_REFUSAL", "BLOCK_MISCONDUCT", "BLOCK_UNSUPPORTED"):
        return verdict
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", "-w", default=".", help="Project workspace root")
    ap.add_argument("--report", required=True, help="Report/manuscript path (relative to workspace or absolute)")
    ap.add_argument("--logs", nargs="+", required=True, help="Raw log file(s) or directory(ies)")
    ap.add_argument("--data", nargs="*", default=[], help="Optional raw input data file(s) or directory(ies) for provenance")
    ap.add_argument("--no-auto-data", action="store_true", help="Disable auto-indexing <workspace>/data when --data is omitted")
    ap.add_argument("--scripts", nargs="*", default=[], help="Code file(s) or directory(ies) for AST audit")
    ap.add_argument("--bib", help="Optional .bib file for citation_audit.py")
    ap.add_argument("--online-cites", action="store_true", help="Verify citations online via arXiv/Crossref/Semantic Scholar APIs")
    ap.add_argument("--check-claims", action="store_true", help="Check citing sentences against fetched abstracts (requires --online-cites)")
    ap.add_argument("--strict", action="store_true", help="Treat MEDIUM AST findings as blocking too")
    ap.add_argument("--strict-stale", action="store_true", help="Block if any cited log is older than its generating script")
    ap.add_argument("--reviewer-provider", choices=["none", "dry-run", "codex-cli", "claude-cli", "openai", "anthropic"],
                    default="none", help="Optional Layer-2 path-only cross-model reviewer (default: none = Layer-1 only)")
    ap.add_argument("--reviewer-model", default="default", help="Model name for Layer-2 reviewer")
    ap.add_argument("--budget-file", help="Optional budget_ledger.json path for Layer-2 circuit breaker")
    ap.add_argument("--budget-limit", type=float, default=10.0, help="Hard USD cap for Layer-2 reviewer")
    ap.add_argument("--max-call-usd", type=float, default=None,
                    help="Optional per-call USD cap for Layer-2 CLI reviewer (default: $5.00 opus, $2.00 other)")
    ap.add_argument("--allow-missing-claims", action="store_true",
                    help="Legacy diagnostics only. Missing ledgers cannot authorize manifest export.")
    ap.add_argument("--require-source-audit", action="store_true", help="Require claim-to-source review")
    ap.add_argument("--require-recompute", action="store_true", help="Require recompute.json and locked evidence")
    ap.add_argument("--require-bindings", action="store_true",
                    help="Require evidence.json and its lock even if both are absent")
    ap.add_argument("--out-json", help="Optional path to save structured gate report JSON")
    a = ap.parse_args()

    ws = Path(a.workspace).resolve()
    report_p = Path(a.report) if Path(a.report).is_absolute() else (ws / a.report)
    logs_p = [str(Path(x) if Path(x).is_absolute() else (ws / x)) for x in a.logs]
    if a.data:
        data_p = [str(Path(x) if Path(x).is_absolute() else (ws / x)) for x in a.data]
    elif not a.no_auto_data and (ws / "data").is_dir():
        data_p = [str(ws / "data")]
    else:
        data_p = []
    scripts_p = [str(Path(x) if Path(x).is_absolute() else (ws / x)) for x in a.scripts]

    result = {
        "workspace": str(ws),
        "metric_inputs": metric_input_hashes(ws),
        "report": str(report_p),
        "expanded_includes": [],
        "manuscript_sha256": None,
        "blocked": False,
        "block_reasons": [],
        "checks": {},
    }

    claims_file = ws / "claims.json"
    for key, path in (("report_sha256", report_p), ("claims_sha256", claims_file)):
        result[key] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

    binding = None
    masked = None
    recompute = a.require_recompute or recompute_gate.enabled(ws)
    if recompute or a.require_bindings or evidence_binding.enabled(ws):
        binding, masked = evidence_binding.verify(ws, report_p)
        result["checks"]["evidence_binding"] = binding
        if binding["decision"] == "BLOCK":
            result["block_reasons"].append(f"evidence binding failed: {binding['issues'][0]}")

    independent = None
    if recompute:
        independent = recompute_gate.verify(ws, binding)
        result["checks"]["recompute"] = independent
        if independent["decision"] == "BLOCK":
            result["block_reasons"].append(f"recomputation failed: {independent['error']}")

    sources = None
    if a.require_source_audit or source_audit.enabled(ws):
        sources = source_audit.verify(ws, report_p)
        result["checks"]["source_audit"] = sources
        if sources["decision"] == "BLOCK":
            result["block_reasons"].append(sources.get("error", "claim source blocked, inspect checks.source_audit"))

    tmp_expanded_path: Path | None = None
    tmp_trace_path: Path | None = None
    effective_report = report_p
    if report_p.is_file() and report_p.suffix.lower() == ".tex":
        expanded_txt, _, includes = expand_latex_file(report_p)
        result["expanded_includes"] = includes
        result["manuscript_sha256"] = hashlib.sha256(expanded_txt.encode("utf-8")).hexdigest()[:16]
        if includes:
            tf = tempfile.NamedTemporaryFile("w", suffix=".tex", delete=False, encoding="utf-8")
            tf.write(expanded_txt)
            tf.close()
            tmp_expanded_path = Path(tf.name)
            effective_report = tmp_expanded_path
    elif report_p.is_file():
        raw_txt = report_p.read_text(encoding="utf-8", errors="ignore")
        result["manuscript_sha256"] = hashlib.sha256(raw_txt.encode("utf-8")).hexdigest()[:16]

    try:
        # 1. Numerical provenance (trace_numbers.py)
        # Bound statistics need not occur verbatim in the raw individual seed logs.
        # The AST checker and the reviewer still see the full report.
        if masked is not None and binding["decision"] != "BLOCK":
            with tempfile.NamedTemporaryFile("w", suffix=report_p.suffix, delete=False, encoding="utf-8") as tf:
                tmp_trace_path = Path(tf.name)
                tf.write(masked)
        cmd_tr = [sys.executable, str(RL_SCRIPTS / "trace_numbers.py"), str(tmp_trace_path or effective_report), "--json"]
        for lp in logs_p:
            cmd_tr.extend(["--logs", lp])
        for dp in data_p:
            cmd_tr.extend(["--data", dp])
        for sp in scripts_p:
            cmd_tr.extend(["--scripts", sp])
        if a.strict_stale:
            cmd_tr.append("--strict-stale")
        rc, out, err = run_cmd(cmd_tr)
        try:
            tr_data = json.loads(out)
        except json.JSONDecodeError:
            tr_data = {"raw_stdout": out, "raw_stderr": err, "returncode": rc}
        result["checks"]["trace_numbers"] = {"returncode": rc, "summary": tr_data}
        review_only = (
            binding and binding["decision"] == "REVIEW" and rc == 1 and isinstance(tr_data, dict)
            and tr_data.get("untraced") and not a.strict_stale
            and not any(tr_data.get(k) for k in ("sign_mismatches", "wrong_logs", "unpaired_pairs"))
        )
        if rc != 0 and not review_only:
            result["blocked"] = True
            result["block_reasons"].append(
                f"trace_numbers failed (untraced={len(tr_data.get('untraced', []))}, "
                f"sign={len(tr_data.get('sign_mismatches', []))}, "
                f"wrong_logs={len(tr_data.get('wrong_logs', []))}, "
                f"unpaired={len(tr_data.get('unpaired_pairs', []))})"
                if isinstance(tr_data, dict) else f"trace_numbers exited {rc}"
            )

        # 2. Python AST code integrity (audit_code.py)
        if scripts_p:
            cmd_ast = [sys.executable, str(RL_SCRIPTS / "audit_code.py"), "--report", str(effective_report), "--json", "--strict"]
            for sp in scripts_p:
                cmd_ast.extend(["--scripts", sp])
            rc, out, err = run_cmd(cmd_ast)
            try:
                ast_data = json.loads(out)
            except json.JSONDecodeError:
                ast_data = {"raw_stdout": out, "raw_stderr": err, "returncode": rc}
            result["checks"]["audit_code"] = {"returncode": rc, "summary": ast_data}
            mediums = [f.get("code") for f in ast_data.get("findings", []) if f.get("severity") == "MEDIUM"] if isinstance(ast_data, dict) else []
            if rc != 0 or (a.strict and mediums):
                result["blocked"] = True
                highs = [f.get("code") for f in ast_data.get("findings", []) if f.get("severity") == "HIGH"] if isinstance(ast_data, dict) else []
                result["block_reasons"].append(f"audit_code failed (HIGH={len(highs)}: {sorted(set(highs))}, MEDIUM={len(mediums)})")

        # 3. Optional citation audit (citation_audit.py)
        if a.bib:
            bib_p = Path(a.bib) if Path(a.bib).is_absolute() else (ws / a.bib)
            cmd_cit = [sys.executable, str(RL_SCRIPTS / "citation_audit.py"), str(effective_report), "--bib", str(bib_p), "--json"]
            if a.online_cites:
                cmd_cit.append("--online")
            if a.check_claims:
                cmd_cit.append("--check-claims")
            rc, out, err = run_cmd(cmd_cit)
            try:
                cit_data = json.loads(out)
            except json.JSONDecodeError:
                cit_data = {"raw_stdout": out, "raw_stderr": err, "returncode": rc}
            result["checks"]["citation_audit"] = {"returncode": rc, "summary": cit_data}
            if rc != 0:
                result["blocked"] = True
                result["block_reasons"].append(f"citation_audit failed (rc={rc})")

        # Unpromoted proposals are visible in diagnostics and cannot authorize export.
        if claims_file.is_file() and not claims_file.is_symlink():
            rc, out, err = run_cmd([sys.executable, str(RL_SCRIPTS / "claims.py"), "-w", str(ws), "check", "--json"])
            try:
                ledger = json.loads(out)
            except ValueError:
                ledger = None
            if not isinstance(ledger, dict) or not ledger:
                rc = 2
            elif any(e.get("waived") or e.get("status") in ("refuted", "unsupported", "killed")
                     for e in ledger.values()):
                rc = 2
            result["checks"]["claims_ledger"] = {"returncode": rc, "entries": ledger, "stderr": err.strip()}
            if rc:
                result["block_reasons"].append(f"invalid, waived, unsupported or empty claims ledger (rc={rc})")
        elif a.allow_missing_claims and not claims_file.exists() and not claims_file.is_symlink():
            result["checks"]["claims_ledger"] = {"skipped": "legacy missing claims"}
        else:
            result["block_reasons"].append("required claims.json is missing or not a regular local file")
        result["blocked"] = bool(result["block_reasons"])

        # 5. Optional Layer-2 Path-Isolated Cross-Model Audit (run_audit.py)
        if a.reviewer_provider != "none":
            audit_out = ws / "audits" / f"verifiable-gate-review-{uuid.uuid4().hex}.md"
            audit_out.parent.mkdir(parents=True, exist_ok=True)
            cmd_xmr = [
                sys.executable, str(RL_SCRIPTS / "run_audit.py"),
                "--workspace", str(ws),
                "--report", str(report_p),
                "--provider", a.reviewer_provider,
                "--model", a.reviewer_model,
                "--out", str(audit_out),
            ]
            for lp in logs_p:
                cmd_xmr.extend(["--logs", lp])
            for sp in scripts_p:
                cmd_xmr.extend(["--scripts", sp])
            cmd_xmr.extend(["--budget-limit", str(a.budget_limit)])
            if a.budget_file:
                cmd_xmr.extend(["--budget-file", str(Path(a.budget_file) if Path(a.budget_file).is_absolute() else (ws / a.budget_file))])
            if a.max_call_usd is not None:
                cmd_xmr.extend(["--max-call-usd", str(a.max_call_usd)])
            rc, out, err = run_cmd(cmd_xmr)
            review_verdict = None
            if rc == 0 and audit_out.is_file():
                review_verdict = final_decision(audit_out.read_text(encoding="utf-8", errors="replace"))
            result["checks"]["cross_model_audit"] = {
                "returncode": rc,
                "review_path": str(audit_out),
                "overall_decision": review_verdict,
                "stdout": out[-1000:],
                "stderr": err[-1000:],
            }
            missing_live_verdict = (a.reviewer_provider not in ("none", "dry-run") and review_verdict is None)
            if rc != 0 or missing_live_verdict or (review_verdict and review_verdict.startswith("BLOCK_")):
                result["blocked"] = True
                reason_tag = f"decision={review_verdict}" if review_verdict else "missing overall_decision (fail-closed)"
                result["block_reasons"].append(
                    f"path-isolated cross-model audit blocked ({reason_tag}, rc={rc}, see {audit_out})"
                )
    finally:
        if tmp_trace_path is not None:
            tmp_trace_path.unlink(missing_ok=True)
        if tmp_expanded_path is not None:
            tmp_expanded_path.unlink(missing_ok=True)

    for key, path in (("report_sha256", report_p), ("claims_sha256", claims_file)):
        if result[key] and (not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != result[key]):
            result["blocked"] = True
            result["block_reasons"].append(f"{path.name} changed during verification")
    if result["metric_inputs"] != metric_input_hashes(ws):
        result["blocked"] = True
        result["block_reasons"].append("metric inputs changed during verification")
    if binding and binding["decision"] != "BLOCK" and evidence_binding.verify(ws, report_p)[0] != binding:
        result["blocked"] = True
        result["block_reasons"].append("bound evidence changed during verification")
    if (independent and independent["decision"] != "BLOCK" and recompute_gate.verify(ws, binding) != independent) or (not recompute and recompute_gate.enabled(ws)):
        result["blocked"] = True
        result["block_reasons"].append("recomputation inputs changed during verification")
    if (sources and sources["decision"] != "BLOCK" and source_audit.verify(ws, report_p) != sources) or (sources is None and source_audit.enabled(ws)):
        result["blocked"] = True
        result["block_reasons"].append("claim sources changed during verification")
    pending = any(check and check["decision"] == "REVIEW" for check in (binding, independent, sources))
    decision = "BLOCK" if result["blocked"] else "REVIEW" if pending else "PASS"
    result["decision"] = decision
    if decision == "REVIEW":
        result["blocked"] = True  # Legacy consumers must not release a pending review.
        if sources and sources["decision"] == "REVIEW":
            result["block_reasons"].append("review claim support in checks.source_audit")
        if binding and binding["decision"] == "REVIEW":
            result["block_reasons"].append(f"review unbound report numbers: {binding['unbound'][:5]}")
        if independent and independent["decision"] == "REVIEW":
            result["block_reasons"].append("review identical inputs across splits")
    if a.out_json:
        out_fp = ws / (a.out_json or "audits/veriloop_gate.json")
        out_fp.parent.mkdir(parents=True, exist_ok=True)
        out_fp.write_text(json.dumps(result, indent=2, ensure_ascii=False))

    if result["checks"].get("claims_ledger", {}).get("skipped"):
        print("LEGACY DIAGNOSTIC: claims check skipped, manifest export is unverified")
    status = {"BLOCK":"BLOCKED", "REVIEW":"REVIEW", "PASS":"PASSED"}[decision]
    print(f"VERIFIABLE_GATE: {status}")
    for r in result["block_reasons"]:
        print(f"  - {r}")
    sys.exit(evidence_binding.EXIT[decision])


if __name__ == "__main__":
    main()
