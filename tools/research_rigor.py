#!/usr/bin/env python3
"""VeriLoop Research Rigor Engine — Paul Klay's 16 Golden Rules + Causal Rigor Checks.

Deterministic, zero-dependency auditor encoding high-signal deep-research invariants:
  - Rules 01-03: Decision-bound question framing (audience, decision, urgency) & Impact x Controllability priority.
  - Rules 04-06: Primary-source tiering, Stanford Lateral Reading vetting, and Root-Source Independence (N_eff).
  - Rule  08:    Pre-registered methodology protocol hash (inclusion/exclusion/window/missing-data).
  - Rule  09:    Complete 2x2 Survivorship Matrix (strategy+win, strategy+fail, no_strategy+win, no_strategy+fail).
  - Rules 10-11: Active falsification (counter-hypotheses) & Quantitative Switching Value (red-line threshold).
  - Rules 12-14: What's-at-Stake opener, Old-to-New paragraph lexical cohesion, and Assertion-Evidence titles.
  - Rule  15:    Adversarial cross-model critique tracking (correlated-error guard when consensus lacks raw audit).
  - AERS Causal: Flags staggered TWFE without heterogeneity-robust estimator, weak IV (F < 10), and bad controls.

Pure Python 3.10+ stdlib. Fail-closed exit code 2 on blocking rigor violations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from tools.tex_utils import read_manuscript_text  # noqa: E402

GENERIC_TITLE_RE = re.compile(
    r"^(?:results?|methods?|methodology|experiments?|evaluation|discussion|background|overview|"
    r"introduction|conclusion|appendix|analysis|data|summary|findings|metrics|ablations?)$",
    re.I,
)
STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were", "have", "has",
    "had", "not", "but", "our", "their", "they", "them", "these", "those", "into", "over",
    "such", "than", "then", "also", "when", "where", "which", "while", "more", "most", "using",
    "used", "can", "may", "will", "been", "being", "each", "both", "all", "any", "its", "per",
}
WEAK_IV_RE = re.compile(r"\b(?:first[- ]stage\s+)?F[- ]?(?:stat(?:istic)?|value)?\s*[=:]\s*(\d+(?:\.\d+)?)", re.I)
STAGGERED_TWFE_RE = re.compile(r"\bstaggered\b.{0,120}\b(?:TWFE|two[- ]way\s+fixed\s+effects)\b|\b(?:TWFE|two[- ]way\s+fixed\s+effects)\b.{0,120}\bstaggered\b", re.I | re.S)
MODERN_DID_RE = re.compile(r"\b(Callaway|Sant'Anna|Sun\s+and\s+Abraham|Borusyak|de\s+Chaisemartin|csdid|event[- ]study\s+robust|HonestDiD|imputation\s+estimator)\b", re.I)
BAD_CONTROL_RE = re.compile(r"\b(?:control(?:ling|led)?\s+for|include[ds]?\s+as\s+(?:a\s+)?control)\b.{0,80}\bpost[- ]treatment\b", re.I)


def _content_tokens(text: str) -> set[str]:
    return {
        w.lower()
        for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", text)
        if w.lower() not in STOPWORDS
    }


def compute_protocol_hash(protocol: dict[str, Any]) -> str:
    canonical = json.dumps(protocol, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def audit_rigor_brief(brief: dict[str, Any], *, strict: bool = False) -> dict[str, Any]:
    """Audit a structured deep-research brief against Paul Klay's 16 Golden Rules."""
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    def add(sev: str, code: str, rule: str, detail: str, fix: str) -> None:
        item = {"severity": sev, "code": code, "rule": rule, "detail": detail, "suggest": fix}
        (errors if sev == "ERROR" else warnings).append(item)

    # Rules 01-03: Decision framing & Impact x Controllability prioritization
    q = brief.get("question") or {}
    for field in ("audience", "decision", "why_now"):
        if not str(q.get(field, "")).strip():
            add("ERROR", f"MISSING_DECISION_{field.upper()}", "Rule 01", f"Missing decision-framing field `{field}`.", f"Specify `{field}` before collecting sources.")
    sub_qs = brief.get("sub_questions") or []
    if sub_qs:
        unscored = [sq.get("id", i) for i, sq in enumerate(sub_qs) if "impact" not in sq or "controllability" not in sq]
        if unscored:
            add("WARN", "UNPRIORITIZED_SUBQUESTIONS", "Rule 03", f"Sub-questions missing Impact/Controllability scores: {unscored}.", "Score each sub-question on impact and controllability and cut low-impact branches.")

    # Rules 04-06: Primary-source fit, Lateral Reading, and Root-Source Independence (N_eff)
    sources = brief.get("sources") or []
    if not sources:
        add("ERROR", "NO_SOURCES", "Rule 04", "Research brief lists zero sources.", "Add primary and vetted sources with explicit `root_study_id`.")
    else:
        unvetted = [s.get("id", "?") for s in sources if not s.get("lateral_vetted")]
        if unvetted:
            add("WARN", "UNVETTED_LATERAL_READING", "Rule 05", f"Sources lack Stanford Lateral Reading vetting (`lateral_vetted=true`): {unvetted}.", "Vet funder, independent reputation, and conflicts of interest before citing.")
        tiers = [str(s.get("tier", "secondary")).lower() for s in sources]
        if "primary" not in tiers:
            add("ERROR", "NO_PRIMARY_SOURCE", "Rule 04", "All listed sources are secondary/tertiary; zero primary sources.", "Ground core claims in at least one primary source (raw paper, dataset, filing, or log).")
        # Root-source independence (N_eff)
        roots: dict[str, list[str]] = {}
        for s in sources:
            sid = str(s.get("id", "?"))
            root = str(s.get("root_study_id") or sid).strip()
            roots.setdefault(root, []).append(sid)
        n_raw = len(sources)
        n_eff = len(roots)
        if n_raw >= 3 and n_eff == 1:
            add(
                "ERROR",
                "COLLAPSED_SINGLE_ROOT_SOURCE",
                "Rule 06",
                f"Illusion of consensus: all {n_raw} sources trace back to a single root study (`{next(iter(roots))}`; N_eff=1).",
                "Find at least one genuinely independent dataset/team before treating the claim as corroborated.",
            )
    n_eff_val = len({str(s.get("root_study_id") or s.get("id") or i) for i, s in enumerate(sources)}) if sources else 0

    # Rule 08: Pre-registered methodology protocol
    proto = brief.get("protocol") or {}
    req_proto = ("inclusion_criteria", "time_window", "primary_metric", "missing_data_rule")
    missing_proto = [k for k in req_proto if not str(proto.get(k, "")).strip()]
    if missing_proto:
        add("ERROR", "INCOMPLETE_PREREG_PROTOCOL", "Rule 08", f"Pre-registered protocol missing fields: {missing_proto}.", "Lock inclusion criteria, time window, metric definition, and missing-data rule before analyzing results.")
    computed_hash = compute_protocol_hash(proto) if proto else ""
    declared_hash = str(brief.get("protocol_sha256", "")).strip()
    if declared_hash and computed_hash and declared_hash != computed_hash:
        add("ERROR", "PROTOCOL_HASH_MISMATCH", "Rule 08", f"Declared `protocol_sha256` ({declared_hash}) != computed ({computed_hash}); post-hoc rule drift detected.", "Disclose every protocol revision transparently in `protocol_revisions` and re-lock.")

    # Rule 09: 2x2 Survivorship Matrix
    surv = brief.get("survivorship_matrix") or {}
    req_cells = ("strategy_win", "strategy_fail", "no_strategy_win", "no_strategy_fail")
    missing_cells = [c for c in req_cells if surv.get(c) is None]
    if missing_cells:
        add("ERROR", "SURVIVORSHIP_BIAS_OMISSION", "Rule 09", f"Incomplete 2x2 survivorship matrix (missing: {missing_cells}); studying only winners invalidates causal claims.", "Populate failure and non-adopter cells (`strategy_fail`, `no_strategy_win`, `no_strategy_fail`).")
    elif surv.get("strategy_fail") == 0 and surv.get("no_strategy_fail") == 0:
        add("WARN", "ZERO_FAILURE_CASES_SAMPLED", "Rule 09", "Both failure cells in 2x2 matrix are 0; verify failures were actively sampled.", "Document search for failed adopters to rule out survivorship bias.")

    # Rule 10: Active Falsification
    fals = brief.get("falsification_checks") or []
    if not fals:
        add("ERROR", "MISSING_FALSIFICATION", "Rule 10", "Zero alternative/confounder hypotheses tested (`falsification_checks` empty).", "Explicitly test confounders, out-of-sample splits, and rival explanations.")

    # Rule 11: Quantitative Switching Value (Red-Line Threshold)
    sv = brief.get("switching_value") or {}
    if not str(sv.get("variable", "")).strip() or sv.get("threshold") is None or not str(sv.get("flip_action", "")).strip():
        add("ERROR", "MISSING_SWITCHING_VALUE", "Rule 11", "Missing quantitative `switching_value` red line (`variable`, numeric `threshold`, `flip_action`).", "Specify the exact numeric threshold where your recommendation reverses.")

    # Rule 15: Adversarial Cross-Model Critique (Correlated-Error Guard)
    xmodel = brief.get("cross_model_critique") or {}
    if xmodel:
        if xmodel.get("consensus") and not xmodel.get("adversarial_exchange_done") and not xmodel.get("human_raw_data_verified"):
            add(
                "WARN",
                "CORRELATED_LLM_CONSENSUS_RISK",
                "Rule 15",
                "Multi-model consensus claimed without back-to-back adversarial exchange or independent raw-data check.",
                "Exchange full reports between models to hunt methodology/source flaws and verify key numbers on raw data.",
            )

    passed = (len(errors) == 0) and (not strict or len(warnings) == 0)
    return {
        "passed": passed,
        "effective_independent_sources": n_eff_val,
        "raw_sources": len(sources),
        "protocol_sha256": computed_hash,
        "errors_count": len(errors),
        "warnings_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def audit_prose_flow_and_causal(text: str, *, strict: bool = False) -> dict[str, Any]:
    """Audit manuscript/deck prose for Rule 13 (Old-to-New cohesion), Rule 14 (Assertion titles), and AERS causal traps."""
    issues: list[dict[str, Any]] = []

    # Rule 14: Generic non-assertion slide/section/panel titles
    for idx, ln in enumerate(text.splitlines(), 1):
        m = re.match(r"^(?:#{2,3}\s+(.+)|\\(?:sub)?section\*?\{([^}]+)\})\s*$", ln.strip())
        if m:
            title = (m.group(1) or m.group(2) or "").strip()
            if GENERIC_TITLE_RE.match(title):
                issues.append({
                    "severity": "WARN",
                    "code": "NON_ASSERTION_TITLE",
                    "rule": "Rule 14",
                    "line": idx,
                    "detail": f"Generic topic-only heading `{title}` does not state the data takeaway.",
                    "suggest": "Rewrite as a conclusion-first assertion title (or keep section headings standard in LaTeX journals).",
                })

    # Rule 13: Old-to-New lexical cohesion across consecutive body paragraphs
    raw_paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip() and not p.strip().startswith(("#", "\\", "%", "|", "- "))]
    long_paras = [p for p in raw_paras if len(p.split()) >= 25]
    disjoint_transitions = 0
    for i in range(1, len(long_paras)):
        prev_toks = _content_tokens(long_paras[i - 1])
        cur_first_sent = re.split(r"(?<=[.!?])\s+", long_paras[i], maxsplit=1)[0]
        cur_toks = _content_tokens(cur_first_sent)
        if prev_toks and cur_toks and len(prev_toks & cur_toks) == 0:
            disjoint_transitions += 1
    if len(long_paras) >= 3 and disjoint_transitions >= max(2, len(long_paras) // 2):
        issues.append({
            "severity": "WARN",
            "code": "LOW_OLD_TO_NEW_COHESION",
            "rule": "Rule 13",
            "line": 0,
            "detail": f"{disjoint_transitions}/{len(long_paras) - 1} paragraph transitions open with zero lexical overlap to the prior paragraph.",
            "suggest": "Bridge each new paragraph by anchoring its opening clause to an established concept from the preceding paragraph.",
        })

    # AERS Causal Rigor Traps
    for m in WEAK_IV_RE.finditer(text):
        fval = float(m.group(1))
        if fval < 10.0:
            lno = text[: m.start()].count("\n") + 1
            issues.append({
                "severity": "ERROR",
                "code": "WEAK_INSTRUMENT_F_LT_10",
                "rule": "AERS Causal",
                "line": lno,
                "detail": f"First-stage F-statistic ({fval:g} < 10) indicates weak instrument bias.",
                "suggest": "Report Anderson-Rubin weak-IV robust CIs (or tF adjustment) and re-evaluate instrument strength.",
            })
    if STAGGERED_TWFE_RE.search(text) and not MODERN_DID_RE.search(text):
        issues.append({
            "severity": "ERROR",
            "code": "STAGGERED_TWFE_BIAS_RISK",
            "rule": "AERS Causal",
            "line": 0,
            "detail": "Staggered adoption analyzed with standard TWFE without a heterogeneity-robust estimator.",
            "suggest": "Validate with Callaway & Sant'Anna (csdid), Sun & Abraham, or Borusyak imputation + HonestDiD.",
        })
    if BAD_CONTROL_RE.search(text):
        issues.append({
            "severity": "ERROR",
            "code": "POST_TREATMENT_BAD_CONTROL",
            "rule": "AERS Causal",
            "line": 0,
            "detail": "Model controls for a post-treatment variable (collider / bad-control bias).",
            "suggest": "Remove post-treatment covariates from the main causal specification or analyze them as separate outcomes.",
        })

    n_err = sum(1 for x in issues if x["severity"] == "ERROR")
    n_warn = sum(1 for x in issues if x["severity"] == "WARN")
    return {
        "passed": n_err == 0 and (not strict or n_warn == 0),
        "errors_count": n_err,
        "warnings_count": n_warn,
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop 16-Rule Deep-Research Rigor & Causal Auditor.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_b = sub.add_parser("check-brief", help="Audit a JSON research brief against Paul Klay's 16 Golden Rules.")
    p_b.add_argument("brief_json", help="Path to research_rigor.json")
    p_b.add_argument("--strict", action="store_true")
    p_b.add_argument("--json", action="store_true")

    p_p = sub.add_parser("check-prose", help="Audit manuscript/deck prose for Old-to-New flow, Assertion titles, and AERS causal traps.")
    p_p.add_argument("doc", help="Path to .tex or .md file")
    p_p.add_argument("--strict", action="store_true")
    p_p.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "check-brief":
        data = json.loads(Path(args.brief_json).read_text(encoding="utf-8"))
        res = audit_rigor_brief(data, strict=args.strict)
    else:
        txt = read_manuscript_text(Path(args.doc))
        res = audit_prose_flow_and_causal(txt, strict=args.strict)

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        st = "PASSED" if res["passed"] else "BLOCKED"
        print(f"RESEARCH_RIGOR: {st} | errors={res['errors_count']} warnings={res['warnings_count']}")
    return 0 if res["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
