#!/usr/bin/env python3
"""Pluggable Domain Reporting-Guideline Coverage Gate (stdlib-only).

Absorbs K-Dense `scientific-writing` & `peer-review` (`select_reporting_guidelines.py`,
`reporting_guidelines.json`) non-scoring coverage discipline and extends it across
six domain reporting packs:

  - `ml_venue`      : NeurIPS / ICML / ICLR / SIGIR / ACL checklist
  - `empirical_aer` : AER / QJE / SSCI / CSSCI causal & empirical economics checklist
  - `consort`       : CONSORT 2025 (Randomized Trials)
  - `consort_ai`    : CONSORT-AI Extension (AI Clinical Interventions)
  - `strobe`        : STROBE (Observational Studies)
  - `prisma`        : PRISMA 2020 (Systematic Reviews & Meta-Analyses)

Epistemic guardrail (from K-Dense):
  Automated coverage detection locates candidate manuscript evidence for each topic
  (`addressed` vs `missing`) and NEVER claims official guideline adherence or assigns
  a quality score. Human verification against the official guideline remains required.

Exit codes:
  0  Checklist passed (or advisory-only mode)
  2  Hard BLOCK when `--strict` is enabled and required topics are missing
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from tools.tex_utils import read_manuscript_text  # noqa: E402

REPORTING_PACKS: dict[str, dict[str, Any]] = {
    "ml_venue": {
        "name": "ML/CS Top-Venue Reproducibility & Ethics Checklist (NeurIPS/ICML/SIGIR/ACL)",
        "version": "2026",
        "topics": [
            {
                "id": "claim-scope-and-problem",
                "label": "Explicit problem framing and scoped claims",
                "patterns": [r"\b(?:benchmark|problem|hypothesis|claim|scope|evaluated|tested)\b", r"(?:问题|假设|基准|评测)"],
            },
            {
                "id": "uncertainty-and-error-bars",
                "label": "Uncertainty intervals, variance, seeds, or statistical tests",
                "patterns": [r"(?:\b95\\?%\s*CI\b|\bconfidence\s+interval\b|\\pm|\bstd\b|\bseeds?\b|\bp\s*[<>=])", r"(?:置信区间|标准差|标准误|随机种子)"],
            },
            {
                "id": "methodology-and-protocol",
                "label": "Explicit methodology, experimental setup, or verification protocol",
                "patterns": [r"\b(?:method(?:ology)?|protocol|algorithm|baseline|ablation|hyperparameter|manifest)\b", r"(?:方法|实验设计|基线|消融)"],
            },
            {
                "id": "limitations-and-scope",
                "label": "Explicit limitations, negative/boundary cases, or generalizability bounds",
                "patterns": [r"\b(?:limitation|future\s+work|scoped|boundary|threat|generaliz|failure\s+mode|caveat)\b", r"(?:局限|不足|未来工作|边界条件)"],
            },
            {
                "id": "reproducibility-and-provenance",
                "label": "Reproducibility, code/data availability, or audit provenance",
                "patterns": [r"\b(?:reproducib|traceable|audited|execution\s+log|code\s+availab|open[- ]source|artifact)\b", r"(?:可复现|代码公开|数据可得|溯源)"],
            },
        ],
    },
    "empirical_aer": {
        "name": "Applied Economics & Social Science Empirical Reporting Pack (AER/SSCI/CSSCI)",
        "version": "2026",
        "topics": [
            {
                "id": "identification-strategy",
                "label": "Identification strategy, estimand, or estimating equation",
                "patterns": [r"\b(?:identification|estimand|difference-in-differences|DiD|instrumental\s+variable|RDD|synthetic\s+control|fixed\s+effects|panel|regression)\b", r"(?:识别策略|双重差分|工具变量|断点回归|固定效应|回归方程)"],
            },
            {
                "id": "sample-and-data-construction",
                "label": "Sample construction, observation count (N), and variable definitions",
                "patterns": [r"\b(?:sample|observations?|n_obs|dataset|panel\s+data|covariates?|controls?)\b", r"(?:样本|观测值|数据来源|控制变量|变量定义)"],
            },
            {
                "id": "uncertainty-and-inference",
                "label": "Standard errors, clustering, confidence intervals, or p-values",
                "patterns": [r"(?:\bstandard\s+error|\bclustered|\b95\\?%\s*CI\b|\bconfidence\s+interval|\bp\s*[<>=])", r"(?:标准误|聚类稳健|置信区间|显著性检验)"],
            },
            {
                "id": "robustness-and-sensitivity",
                "label": "Robustness checks (placebo, parallel trends, sensitivity, subsamples)",
                "patterns": [r"\b(?:robustness|placebo|parallel\s+trend|sensitivity|subsample|heterogeneity|oster|alternative\s+specification)\b", r"(?:稳健性检验|安慰剂检验|平行趋势|异质性分析|敏感性)"],
            },
            {
                "id": "limitations-and-external-validity",
                "label": "Limitations, endogeneity caveats, and external validity bounds",
                "patterns": [r"\b(?:limitation|external\s+validity|endogeneity|confound|scoped|future\s+work)\b", r"(?:局限性|外部有效性|内生性|未来研究)"],
            },
        ],
    },
    "consort": {
        "name": "CONSORT 2025 Randomized Trial Reporting Pack",
        "version": "2025",
        "topics": [
            {
                "id": "design-and-randomization",
                "label": "Trial design, randomization, allocation concealment, and masking",
                "patterns": [r"\b(?:randomiz(?:ed|ation)|allocation|blinding|masking|control\s+arm|trial\s+design)\b"],
            },
            {
                "id": "participants-and-flow",
                "label": "Eligibility criteria, recruitment, and participant flow / denominators",
                "patterns": [r"\b(?:eligib|inclusion|exclusion|enrolled|attrition|drop[- ]?out|intention[- ]to[- ]treat|participants?)\b"],
            },
            {
                "id": "outcomes-and-harms",
                "label": "Prespecified outcomes, effect sizes with uncertainty, and harms/adverse events",
                "patterns": [r"\b(?:primary\s+outcome|effect\s+size|confidence\s+interval|adverse\s+event|harm|risk\s+difference)\b"],
            },
            {
                "id": "registration-and-protocol",
                "label": "Trial registration, protocol, and statistical analysis plan",
                "patterns": [r"\b(?:registr(?:ation|y)|NCT\d+|ISRCTN|protocol|analysis\s+plan|pre-?registered)\b"],
            },
            {
                "id": "ethics-and-declarations",
                "label": "Ethics/IRB approval, informed consent, funding, and conflicts",
                "patterns": [r"\b(?:ethics|IRB|institutional\s+review|informed\s+consent|funding|conflict\s+of\s+interest)\b"],
            },
        ],
    },
    "consort_ai": {
        "name": "CONSORT-AI Clinical AI Intervention Extension",
        "version": "2020",
        "topics": [
            {
                "id": "ai-intervention-spec",
                "label": "AI intervention version, inputs, outputs, and intended clinical use",
                "patterns": [r"\b(?:model\s+version|input\s+data|intended\s+use|AI\s+intervention|algorithmic\s+output)\b"],
            },
            {
                "id": "human-ai-interaction",
                "label": "Human oversight, user expertise, and clinical workflow integration",
                "patterns": [r"\b(?:human[- ]in[- ]the[- ]loop|oversight|clinician|workflow\s+integration|user\s+expertise)\b"],
            },
            {
                "id": "error-analysis-and-failures",
                "label": "Performance errors, failure cases, and subgroup analysis",
                "patterns": [r"\b(?:error\s+analysis|failure\s+(?:case|mode)|subgroup|false\s+(?:positive|negative)|calibration)\b"],
            },
        ],
    },
    "strobe": {
        "name": "STROBE Observational Study Reporting Pack",
        "version": "2007/2026",
        "topics": [
            {
                "id": "study-design-setting",
                "label": "Observational study design, setting, and follow-up dates",
                "patterns": [r"\b(?:cohort|case[- ]control|cross[- ]sectional|observational|follow[- ]up|setting)\b"],
            },
            {
                "id": "bias-and-confounding",
                "label": "Bias mitigation, confounders, and sensitivity analyses",
                "patterns": [r"\b(?:confound|selection\s+bias|sensitivity\s+analys|propensity|matching|stratifi)\b"],
            },
            {
                "id": "missing-data-and-stats",
                "label": "Statistical methods, missing data handling, and uncertainty intervals",
                "patterns": [r"\b(?:missing\s+data|imputation|complete[- ]case|confidence\s+interval|regression)\b"],
            },
            {
                "id": "limitations-and-generalizability",
                "label": "Limitations, residual confounding, and generalizability",
                "patterns": [r"\b(?:limitation|residual\s+confounding|generalizab|external\s+validity)\b"],
            },
        ],
    },
    "prisma": {
        "name": "PRISMA 2020 Systematic Review Reporting Pack",
        "version": "2020",
        "topics": [
            {
                "id": "eligibility-and-sources",
                "label": "Eligibility criteria, databases searched, and search dates",
                "patterns": [r"\b(?:eligibility|inclusion\s+criteria|database|PubMed|OpenAlex|Semantic\s+Scholar|arXiv|search\s+strategy)\b"],
            },
            {
                "id": "selection-and-extraction",
                "label": "Study selection flow, screening, and data extraction protocol",
                "patterns": [r"\b(?:screened|duplicates?\s+removed|data\s+extraction|selection\s+process|flow\s+diagram)\b"],
            },
            {
                "id": "risk-of-bias-and-synthesis",
                "label": "Risk-of-bias assessment, synthesis method, and certainty (GRADE)",
                "patterns": [r"\b(?:risk\s+of\s+bias|Cochrane|GRADE|heterogeneity|meta-?analysis|synthesis)\b"],
            },
        ],
    },
}

VENUE_TO_DEFAULT_PACK: dict[str, str] = {
    "SIGIR": "ml_venue",
    "ACL": "ml_venue",
    "EMNLP": "ml_venue",
    "NEURIPS": "ml_venue",
    "ICML": "ml_venue",
    "ICLR": "ml_venue",
    "KDD": "ml_venue",
    "WWW": "ml_venue",
    "CVPR": "ml_venue",
    "AER": "empirical_aer",
    "QJE": "empirical_aer",
    "SSCI": "empirical_aer",
    "CSSCI": "empirical_aer",
    "NATURE": "ml_venue",
    "SCIENCE": "ml_venue",
    "CELL": "ml_venue",
}


def select_pack_for_venue(venue: str, explicit_pack: str | None = None) -> str | None:
    if explicit_pack and explicit_pack.lower() == "none":
        return None
    if explicit_pack and explicit_pack.lower() != "auto":
        return explicit_pack if explicit_pack in REPORTING_PACKS else "ml_venue"
    return VENUE_TO_DEFAULT_PACK.get(venue.strip().upper(), "ml_venue")


def audit_reporting_checklist(
    manuscript_text: str,
    pack_id: str,
    *,
    strict: bool = False,
    not_applicable_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Run non-scoring domain reporting-guideline coverage audit on manuscript text."""
    if pack_id not in REPORTING_PACKS:
        raise ValueError(f"Unknown reporting checklist pack: {pack_id!r}. Available: {sorted(REPORTING_PACKS)}")

    pack = REPORTING_PACKS[pack_id]
    na_set = not_applicable_ids or set()
    lines = manuscript_text.splitlines()
    topics_out: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []

    for topic in pack["topics"]:
        tid = topic["id"]
        if tid in na_set:
            topics_out.append({"id": tid, "label": topic["label"], "status": "not_applicable", "matched_lines": []})
            continue
        matched_lines: list[int] = []
        for lineno, ln in enumerate(lines, 1):
            if ln.strip().startswith("%"):
                continue
            if any(re.search(pat, ln, re.I) for pat in topic["patterns"]):
                matched_lines.append(lineno)
                if len(matched_lines) >= 3:
                    break
        status = "addressed" if matched_lines else "missing"
        topics_out.append({"id": tid, "label": topic["label"], "status": status, "matched_lines": matched_lines})
        if status == "missing" and strict:
            violations.append(
                {
                    "gate": "G10_CHECKLIST",
                    "code": "REPORTING_TOPIC_MISSING",
                    "severity": "ERROR",
                    "line": None,
                    "offending": tid,
                    "message": f"Reporting checklist ({pack_id}) topic '{tid}' ({topic['label']}) has no detectable coverage in manuscript.",
                    "fix_hint": f"Add explicit evidence/discussion addressing: {topic['label']} (or mark N/A with rationale).",
                }
            )

    addressed_n = sum(1 for t in topics_out if t["status"] == "addressed")
    missing_n = sum(1 for t in topics_out if t["status"] == "missing")
    return {
        "pack_id": pack_id,
        "pack_name": pack["name"],
        "version": pack["version"],
        "strict": strict,
        "passed": len(violations) == 0,
        "summary": {
            "total": len(topics_out),
            "addressed": addressed_n,
            "missing": missing_n,
            "not_applicable": len(topics_out) - addressed_n - missing_n,
        },
        "notice": (
            "Non-scoring coverage screen only (inspired by K-Dense scientific-writing). "
            "Human verification against the official reporting guideline remains mandatory."
        ),
        "topics": topics_out,
        "violations": violations,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pluggable Domain Reporting-Guideline Coverage Audit")
    ap.add_argument("--tex", required=True, help="Manuscript .tex or .md file")
    ap.add_argument("--pack", choices=sorted(REPORTING_PACKS.keys()), default="ml_venue")
    ap.add_argument("--strict", action="store_true", help="Return exit code 2 if any required topic is missing")
    ap.add_argument("--na", nargs="*", default=[], help="Topic IDs explicitly marked not applicable")
    ap.add_argument("--out-json", default=None, help="Optional JSON output path")
    args = ap.parse_args(argv)

    text = read_manuscript_text(Path(args.tex))
    res = audit_reporting_checklist(text, args.pack, strict=args.strict, not_applicable_ids=set(args.na))
    if args.out_json:
        op = Path(args.out_json)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    status = "PASSED" if res["passed"] else "BLOCKED"
    s = res["summary"]
    print(f"REPORTING_CHECKLIST ({args.pack}): {status} (addressed={s['addressed']}/{s['total']}, missing={s['missing']})")
    for v in res["violations"]:
        print(f"  - [{v['code']}] {v['message']}")
    return 0 if res["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
