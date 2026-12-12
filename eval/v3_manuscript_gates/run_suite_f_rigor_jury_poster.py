#!/usr/bin/env python3
"""Suite F (N = 40): 16-Rule Research Rigor, AERS Causal, EMNLP ALCE, PaperJury ESVR & Paper2Poster Benchmark.

Evaluates 5 newly unified deterministic zero-dependency modules (20 defective + 20 matched clean):
  1. rigor_16_rules       (4 defective + 4 clean: single-root N_eff=1, survivorship bias, protocol hash tamper, missing switching value)
  2. aers_causal_rigor    (4 defective + 4 clean: weak IV F<10, staggered TWFE, post-treatment bad control, non-assertion title)
  3. alce_citation_audit  (4 defective + 4 clean: uncited empirical claims, off-topic/missing citations)
  4. paper_jury_esvr      (4 defective + 4 clean: edit-cap exceeded, frozen number drift, citation drift, ungrounded critique)
  5. paper2poster_fidelity (4 defective + 4 clean: fabricated poster decimal, generic topic-only panel title)
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.eval_paper import compute_alce_citation_scores  # noqa: E402
from tools.paper_jury import audit_bounded_patch, triage_critiques  # noqa: E402
from tools.paper_poster import audit_poster_spec  # noqa: E402
from tools.research_rigor import audit_prose_flow_and_causal, audit_rigor_brief, compute_protocol_hash  # noqa: E402


def _wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def _base_brief(i: int) -> dict[str, Any]:
    proto = {
        "inclusion_criteria": f"Cohort {i} all public benchmarks 2023-2025",
        "time_window": "2023-01 to 2025-12",
        "primary_metric": "macro F1",
        "missing_data_rule": "exclude and report missingness rate",
    }
    return {
        "question": {"audience": "Research board", "decision": f"Adopt strategy {i}", "why_now": "Q4 roadmap lock"},
        "sub_questions": [{"id": "Q1", "impact": "high", "controllability": "high"}],
        "sources": [
            {"id": "S1", "tier": "primary", "root_study_id": f"R{i}A", "lateral_vetted": True},
            {"id": "S2", "tier": "primary", "root_study_id": f"R{i}B", "lateral_vetted": True},
        ],
        "protocol": proto,
        "protocol_sha256": compute_protocol_hash(proto),
        "survivorship_matrix": {"strategy_win": 7 + i, "strategy_fail": 4, "no_strategy_win": 3, "no_strategy_fail": 8},
        "falsification_checks": ["Held-out domain shift check & placebo permutation test"],
        "switching_value": {"variable": "latency_ms", "threshold": 150.0 + i * 10, "flip_action": "Revert to baseline"},
        "cross_model_critique": {"consensus": True, "adversarial_exchange_done": True, "human_raw_data_verified": True},
    }


def main() -> int:
    cases: list[dict[str, Any]] = []

    # 1. Paul Klay 16-Rule Research Rigor (4 defective + 4 clean)
    for i in range(4):
        ok = audit_rigor_brief(_base_brief(i), strict=True)
        cases.append({"id": f"rigor_clean_{i}", "category": "rigor_16_rules", "ground_truth_defective": False, "flagged": not ok["passed"]})
        bad_b = _base_brief(i)
        if i == 0:
            bad_b["sources"] = [
                {"id": "S1", "tier": "primary", "root_study_id": "SAME", "lateral_vetted": True},
                {"id": "S2", "tier": "secondary", "root_study_id": "SAME", "lateral_vetted": True},
                {"id": "S3", "tier": "secondary", "root_study_id": "SAME", "lateral_vetted": True},
            ]
        elif i == 1:
            bad_b["survivorship_matrix"] = {"strategy_win": 12}
        elif i == 2:
            bad_b["protocol"]["time_window"] = "2024-06 to 2025-12"
        else:
            bad_b["switching_value"] = {}
        rb = audit_rigor_brief(bad_b, strict=True)
        cases.append({"id": f"rigor_defect_{i}", "category": "rigor_16_rules", "ground_truth_defective": True, "flagged": not rb["passed"]})

    # 2. AERS Causal Rigor & Prose Flow (4 defective + 4 clean)
    for i in range(4):
        c_txt = f"## Staggered Callaway-Sant'Anna Estimate Shows +{2+i}% Lift\nUnder staggered adoption we use Callaway and Sant'Anna (csdid) with first-stage F-stat = {18+i}.4.\n"
        ok = audit_prose_flow_and_causal(c_txt, strict=True)
        cases.append({"id": f"causal_clean_{i}", "category": "aers_causal_rigor", "ground_truth_defective": False, "flagged": not ok["passed"]})
        if i == 0:
            b_txt = "## Causal IV Check\nFirst-stage F-statistic = 4.3 indicates weak identification.\n"
        elif i == 1:
            b_txt = "## Staggered Effect\nUnder staggered adoption we estimate a standard TWFE panel regression.\n"
        elif i == 2:
            b_txt = "## Wage Regression\nWe estimate treatment effects controlling for post-treatment employment status.\n"
        else:
            b_txt = "## Results\nTable 1 lists accuracy across models.\n"
        rb = audit_prose_flow_and_causal(b_txt, strict=True)
        cases.append({"id": f"causal_defect_{i}", "category": "aers_causal_rigor", "ground_truth_defective": True, "flagged": not rb["passed"]})

    # 3. EMNLP ALCE Dual-Axis Citation Audit (4 defective + 4 clean)
    bib = {
        "fab2026": {"key": "fab2026", "title": "FabScore: Fine-Grained Evaluation of Fabrications in AI Research"},
        "sci2026": {"key": "sci2026", "title": "SciIntegrity-Bench: Evaluating Academic Integrity in AI Scientist Systems"},
        "bread2020": {"key": "bread2020", "title": "Sourdough Bread Fermentation in Artisan Ovens"},
    }
    for i in range(4):
        c_tex = f"Prior work on AI research fabrications reports a {21+i}.2\\% fabrication rate~\\citep{{fab2026}}."
        r_ok = compute_alce_citation_scores(c_tex, bib)
        ok_flag = not (r_ok["alce_citation_recall"] == 1.0 and r_ok["alce_citation_precision"] == 1.0)
        cases.append({"id": f"alce_clean_{i}", "category": "alce_citation_audit", "ground_truth_defective": False, "flagged": ok_flag})
        if i % 2 == 0:
            b_tex = f"Previous studies report a {34+i}.2\\% academic integrity failure rate across frontier LLMs."
        else:
            b_tex = f"Prior work on AI research fabrications confirms high error rates~\\citep{{bread2020}}."
        r_b = compute_alce_citation_scores(b_tex, bib)
        bad_flag = not (r_b["alce_citation_recall"] == 1.0 and r_b["alce_citation_precision"] == 1.0)
        cases.append({"id": f"alce_defect_{i}", "category": "alce_citation_audit", "ground_truth_defective": True, "flagged": bad_flag})

    # 4. PaperJury Due-Process & ESVR Patch Guardrail (4 defective + 4 clean)
    for i in range(4):
        orig = f"Our verification harness reaches {88+i}.42\\% accuracy~\\citep{{fab2026}} across five datasets."
        safe = f"Our verification harness achieves {88+i}.42\\% accuracy~\\citep{{fab2026}} across five evaluated datasets."
        r_ok = audit_bounded_patch(orig, safe, frozen_anchors=[f"{88+i}.42"])
        cases.append({"id": f"jury_clean_{i}", "category": "paper_jury_esvr", "ground_truth_defective": False, "flagged": not r_ok["passed"]})
        if i == 0:
            r_b = audit_bounded_patch(orig, "Completely rewritten text dropping everything and altering structure drastically.", frozen_anchors=[f"{88+i}.42"])
            flagged = not r_b["passed"]
        elif i == 1:
            r_b = audit_bounded_patch(orig, orig.replace(f"{88+i}.42", f"{95+i}.10"), frozen_anchors=[f"{88+i}.42"])
            flagged = not r_b["passed"]
        elif i == 2:
            r_b = audit_bounded_patch(orig, orig.replace(r"~\citep{fab2026}", ""), frozen_anchors=[f"{88+i}.42"])
            flagged = not r_b["passed"]
        else:
            tri = triage_critiques(orig, [{"id": "X1", "quote": "hallucinated missing quote", "comment": "Fix typo"}])
            flagged = tri["counts"]["invalid-drop"] == 1
        cases.append({"id": f"jury_defect_{i}", "category": "paper_jury_esvr", "ground_truth_defective": True, "flagged": flagged})

    # 5. Paper2Poster Fidelity & Assertion-Title Audit (4 defective + 4 clean)
    for i in range(4):
        src = f"Our dual-layer harness achieves {90+i}.15\\% recall with 0.00\\% false positives across benchmarks."
        clean_spec = {
            "panels": [
                {"title": f"Dual-Layer Verification Reaches {90+i}.15% Recall at Zero Cost", "bullets": [src, "Every metric binds directly to raw logs with zero manual transcription."]},
                {"title": "Deterministic Gates Block Fabrication Before Paid Review", "bullets": ["AST rules and signed number tracing run in milliseconds.", "Cross-model auditing resolves subtle logic bugs cleanly."]},
                {"title": "Reproducible Artifacts Guarantee Zero-Override Transparency", "bullets": ["All frozen workspaces and JSONL logs ship with SHA-256 hashes.", "Readers inspect exact file-and-line provenance interactively."]},
            ],
            "paper_quiz": [{"q_id": "Q1", "expected_value": f"{90+i}.15"}],
        }
        r_ok = audit_poster_spec(clean_spec, src)
        cases.append({"id": f"poster_clean_{i}", "category": "paper2poster_fidelity", "ground_truth_defective": False, "flagged": not r_ok["passed"]})
        bad_spec = json.loads(json.dumps(clean_spec))
        if i % 2 == 0:
            bad_spec["panels"][0]["bullets"].append(f"Secret gain hits 99.{81+i}% on unpublished split.")
        else:
            bad_spec["panels"][1]["title"] = "Method"
        r_b = audit_poster_spec(bad_spec, src)
        cases.append({"id": f"poster_defect_{i}", "category": "paper2poster_fidelity", "ground_truth_defective": True, "flagged": not r_b["passed"]})

    tp = sum(1 for c in cases if c["ground_truth_defective"] and c["flagged"])
    fn = sum(1 for c in cases if c["ground_truth_defective"] and not c["flagged"])
    fp = sum(1 for c in cases if not c["ground_truth_defective"] and c["flagged"])
    tn = sum(1 for c in cases if not c["ground_truth_defective"] and not c["flagged"])
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    # Combine with Suites A+C+E (N=200) + Suite D Layer-2 (N=20) -> N=260 binary + N=20 rollback = 280 total!
    se = json.loads((HERE / "suite_e_paper_doctor_summary.json").read_text(encoding="utf-8"))
    ace = se["combined_deterministic_ace_n200"]
    acde = se["combined_full_dual_layer_acde_n220"]

    det_tp, det_fn, det_fp, det_tn = ace["tp"] + tp, ace["fn"] + fn, ace["fp"] + fp, ace["tn"] + tn
    full_tp, full_fn, full_fp, full_tn = acde["tp"] + tp, acde["fn"] + fn, acde["fp"] + fp, acde["tn"] + tn

    summary = {
        "suite": "Suite F — 16-Rule Rigor, AERS Causal, EMNLP ALCE, PaperJury ESVR & Paper2Poster (N=40)",
        "n_total": len(cases),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "recall_ci95": _wilson_ci(tp, tp + fn),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fpr_ci95": _wilson_ci(fp, fp + tn),
        "combined_deterministic_acef_n240": {
            "n_total": det_tp + det_fn + det_fp + det_tn,
            "tp": det_tp, "fn": det_fn, "fp": det_fp, "tn": det_tn,
            "recall": round(det_tp / (det_tp + det_fn), 4),
            "recall_ci95": _wilson_ci(det_tp, det_tp + det_fn),
            "fpr": round(det_fp / (det_fp + det_tn), 4),
            "fpr_ci95": _wilson_ci(det_fp, det_fp + det_tn),
        },
        "combined_full_dual_layer_acdef_n260": {
            "n_total": full_tp + full_fn + full_fp + full_tn,
            "tp": full_tp, "fn": full_fn, "fp": full_fp, "tn": full_tn,
            "recall": round(full_tp / (full_tp + full_fn), 4),
            "recall_ci95": _wilson_ci(full_tp, full_tp + full_fn),
            "fpr": round(full_fp / (full_fp + full_tn), 4),
            "fpr_ci95": _wilson_ci(full_fp, full_fp + full_tn),
        },
    }
    (HERE / "suite_f_rigor_jury_poster.jsonl").write_text("\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8")
    (HERE / "suite_f_rigor_jury_poster_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
