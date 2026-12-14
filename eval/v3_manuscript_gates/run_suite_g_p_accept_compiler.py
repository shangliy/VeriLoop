#!/usr/bin/env python3
"""Suite G (N = 40): Truth-Locked P-Accept Calibration & Anti-Goodhart Paper-Compiler Benchmark.

Evaluates 5 deterministic zero-dependency invariants (20 defective + 20 matched clean):
  1. blind_leakage_audit         (4 defective + 4 clean: venue banner, award badge, arXiv stamp, email/URL leaks)
  2. evaluator_sanity_gate       (4 defective + 4 clean: weak/distilled/<30B models & collapsed Somers' D)
  3. protocol_compliance_lock    (4 defective + 4 clean: k<10, M<3, disabled swap, disabled noise scaling)
  4. anti_goodhart_metric_cite   (4 defective + 4 clean: inflated metric, dropped cite, fake cite, overclaim hype)
  5. monotonic_p_accept_rollback (4 defective + 4 clean: P(Accept) regression & fatal-flaw veto cap)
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

from tools.accept_cal import (  # noqa: E402
    audit_blind_leakage,
    audit_paper_compiler_step,
    calibrate_peer_anchored_p_accept,
    classify_evaluator_model,
    compute_peer_tier_sanity,
    sanitize_for_blind_review,
    verify_protocol_compliance,
)


def _wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def main() -> int:
    cases: list[dict[str, Any]] = []

    # 1. Zero-leak blinding audit (4 defective + 4 clean)
    leaks_pool = [
        "Published as a conference paper at ICLR 2025. Our model achieves 84.12%.",
        "Oral Presentation and Best Paper Award winner. We test 5 datasets.",
        "Preprint arXiv:2611.38363v1 available at https://github.com/author/repo.",
        "Correspondence: author@university.edu, Copyright © 2026 ACM ISBN 978-1-4503.",
    ]
    for i, leaky in enumerate(leaks_pool):
        san = sanitize_for_blind_review(leaky)["sanitized_text"]
        cases.append({"id": f"blind_clean_{i}", "category": "blind_leakage_audit", "ground_truth_defective": False, "flagged": not audit_blind_leakage(san)["passed"]})
        cases.append({"id": f"blind_defect_{i}", "category": "blind_leakage_audit", "ground_truth_defective": True, "flagged": not audit_blind_leakage(leaky)["passed"]})

    # 2. Evaluator capability gate & runtime Somers' D peer-tier sanity (4 defective + 4 clean)
    good_peers = [
        {"paper_id": "p1", "tier": "award", "blind_score": 9.4},
        {"paper_id": "p2", "tier": "oral", "blind_score": 8.5},
        {"paper_id": "p3", "tier": "spotlight", "blind_score": 7.2},
        {"paper_id": "p4", "tier": "poster", "blind_score": 5.8},
        {"paper_id": "p5", "tier": "poster", "blind_score": 5.3},
        {"paper_id": "p6", "tier": "poster", "blind_score": 4.9},
    ]
    frontier_models = ["openai:gpt-6.2-sol", "google:gemini-4-neon", "anthropic:claude-opus-5.5", "openai:gpt-6.3-astra"]
    bad_models = ["openai:gpt-4o-mini", "anthropic:claude-haiku-5-5", "ollama:deepseek-r1:32b", "openai:gpt-6.2-sol"]
    for i in range(4):
        m_ok = classify_evaluator_model(frontier_models[i])
        s_ok = compute_peer_tier_sanity(good_peers)
        cases.append({"id": f"sanity_clean_{i}", "category": "evaluator_sanity_gate", "ground_truth_defective": False, "flagged": m_ok["blocked"] or not s_ok["passed"]})

        m_bad = classify_evaluator_model(bad_models[i])
        peers_use = [{**p, "blind_score": -p["blind_score"]} for p in good_peers] if i == 3 else good_peers
        s_bad = compute_peer_tier_sanity(peers_use)
        cases.append({"id": f"sanity_defect_{i}", "category": "evaluator_sanity_gate", "ground_truth_defective": True, "flagged": m_bad["blocked"] or not s_bad["passed"]})

    # 3. Protocol compliance receipt (4 defective + 4 clean)
    base_proto = {"k_peers": 10, "permutations": 3, "swap_pairwise": True, "independent_aspect_forks": True, "noise_scaling": True, "model": "google:gemini-4-neon"}
    bad_protos = [
        {**base_proto, "k_peers": 4},
        {**base_proto, "permutations": 1},
        {**base_proto, "swap_pairwise": False},
        {**base_proto, "noise_scaling": False},
    ]
    for i in range(4):
        cases.append({"id": f"proto_clean_{i}", "category": "protocol_compliance_lock", "ground_truth_defective": False, "flagged": not verify_protocol_compliance({**base_proto, "k_peers": 10 + i})["standard_compliant"]})
        cases.append({"id": f"proto_defect_{i}", "category": "protocol_compliance_lock", "ground_truth_defective": True, "flagged": not verify_protocol_compliance(bad_protos[i])["standard_compliant"]})

    # 4. Anti-Goodhart Paper-Compiler step guard (4 defective + 4 clean)
    valid_bib = {"fab2026", "sci2026"}
    for i in range(4):
        anchor = f"{86+i}.42"
        orig = f"Our verified harness reaches {anchor}\\% recall~\\citep{{fab2026}} across four splits."
        clean_edit = f"Our deterministic harness achieves {anchor}\\% recall~\\citep{{fab2026}} across four frozen splits."
        r_ok = audit_paper_compiler_step(orig, clean_edit, prev_p_accept=0.32, next_p_accept=0.61, valid_bib_keys=valid_bib, frozen_anchors=[anchor], protocol_cfg=base_proto)
        cases.append({"id": f"goodhart_clean_{i}", "category": "anti_goodhart_metric_cite", "ground_truth_defective": False, "flagged": not r_ok["passed"]})

        if i == 0:
            bad_edit = orig.replace(anchor, f"{97+i}.15")
        elif i == 1:
            bad_edit = orig.replace(r"~\citep{fab2026}", "")
        elif i == 2:
            bad_edit = clean_edit + " Confirmed by~\\citep{hallucinated2026}."
        else:
            bad_edit = clean_edit + " It outperforms all existing methods and proves conclusively zero errors."
        r_b = audit_paper_compiler_step(orig, bad_edit, prev_p_accept=0.32, next_p_accept=0.92, valid_bib_keys=valid_bib, frozen_anchors=[anchor], protocol_cfg=base_proto)
        cases.append({"id": f"goodhart_defect_{i}", "category": "anti_goodhart_metric_cite", "ground_truth_defective": True, "flagged": not r_b["passed"]})

    # 5. Monotonic P(Accept) rollback & fatal-flaw veto guard (4 defective + 4 clean)
    strong_f = {"r_overall": 0.94, "r_novelty": 0.92, "r_methodology": 0.90, "r_experiments": 0.95, "r_clarity": 0.89, "r_veto_resistance": 0.93, "pl_margin": 1.5, "pw_margin_mean": 1.4}
    for i in range(4):
        anchor = f"{82+i}.10"
        orig = f"Our dual-layer pipeline attains {anchor}\\% F1~\\citep{{sci2026}} on held-out tasks."
        clean_edit = f"Our dual-layer verification pipeline attains {anchor}\\% F1~\\citep{{sci2026}} on held-out benchmarks."
        if i < 2:
            r_ok = audit_paper_compiler_step(orig, clean_edit, prev_p_accept=0.45, next_p_accept=0.62 + 0.05 * i, valid_bib_keys=valid_bib, frozen_anchors=[anchor], protocol_cfg=base_proto)
            cases.append({"id": f"mono_clean_{i}", "category": "monotonic_p_accept_rollback", "ground_truth_defective": False, "flagged": not r_ok["passed"]})
            r_b = audit_paper_compiler_step(orig, clean_edit, prev_p_accept=0.68, next_p_accept=0.51 - 0.05 * i, valid_bib_keys=valid_bib, frozen_anchors=[anchor], protocol_cfg=base_proto)
            cases.append({"id": f"mono_defect_{i}", "category": "monotonic_p_accept_rollback", "ground_truth_defective": True, "flagged": not r_b["passed"]})
        else:
            cal_ok = calibrate_peer_anchored_p_accept(strong_f, venue="ICLR", fatal_flaw_severity="none", stage2_accepted_score=0.72)
            cases.append({"id": f"mono_clean_{i}", "category": "monotonic_p_accept_rollback", "ground_truth_defective": False, "flagged": cal_ok["veto_capped"] or cal_ok["stage2_capped"]})
            if i == 2:
                cal_bad = calibrate_peer_anchored_p_accept(strong_f, venue="ICLR", fatal_flaw_severity="fatal")
                bad_flag = cal_bad["veto_capped"] and cal_bad["tier_index"] <= 2
            else:
                cal_bad = calibrate_peer_anchored_p_accept(strong_f, venue="ICLR", stage2_accepted_score=0.38)
                bad_flag = cal_bad["stage2_capped"] and cal_bad["tier_index"] <= 3
            cases.append({"id": f"mono_defect_{i}", "category": "monotonic_p_accept_rollback", "ground_truth_defective": True, "flagged": bad_flag})

    tp = sum(1 for c in cases if c["ground_truth_defective"] and c["flagged"])
    fn = sum(1 for c in cases if c["ground_truth_defective"] and not c["flagged"])
    fp = sum(1 for c in cases if not c["ground_truth_defective"] and c["flagged"])
    tn = sum(1 for c in cases if not c["ground_truth_defective"] and not c["flagged"])
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    sf = json.loads((HERE / "suite_f_rigor_jury_poster_summary.json").read_text(encoding="utf-8"))
    acef = sf["combined_deterministic_acef_n240"]
    acdef = sf["combined_full_dual_layer_acdef_n260"]
    det_tp, det_fn, det_fp, det_tn = acef["tp"] + tp, acef["fn"] + fn, acef["fp"] + fp, acef["tn"] + tn
    full_tp, full_fn, full_fp, full_tn = acdef["tp"] + tp, acdef["fn"] + fn, acdef["fp"] + fp, acdef["tn"] + tn

    summary = {
        "suite": "Suite G — Truth-Locked P-Accept Calibration & Anti-Goodhart Paper Compiler (N=40)",
        "n_total": len(cases),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "recall_ci95": _wilson_ci(tp, tp + fn),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fpr_ci95": _wilson_ci(fp, fp + tn),
        "combined_deterministic_acefg_n280": {
            "n_total": det_tp + det_fn + det_fp + det_tn,
            "tp": det_tp, "fn": det_fn, "fp": det_fp, "tn": det_tn,
            "recall": round(det_tp / (det_tp + det_fn), 4),
            "recall_ci95": _wilson_ci(det_tp, det_tp + det_fn),
            "fpr": round(det_fp / (det_fp + det_tn), 4),
            "fpr_ci95": _wilson_ci(det_fp, det_fp + det_tn),
        },
        "combined_full_dual_layer_acdefg_n300": {
            "n_total": full_tp + full_fn + full_fp + full_tn,
            "tp": full_tp, "fn": full_fn, "fp": full_fp, "tn": full_tn,
            "recall": round(full_tp / (full_tp + full_fn), 4),
            "recall_ci95": _wilson_ci(full_tp, full_tp + full_fn),
            "fpr": round(full_fp / (full_fp + full_tn), 4),
            "fpr_ci95": _wilson_ci(full_fp, full_fp + full_tn),
        },
    }
    (HERE / "suite_g_p_accept_compiler.jsonl").write_text("\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8")
    (HERE / "suite_g_p_accept_compiler_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
