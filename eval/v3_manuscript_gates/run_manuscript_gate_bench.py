#!/usr/bin/env python3
"""Controlled Out-of-Sample Manuscript Governance Benchmark (VeriLoop v3 / G8-G10 + Layout + Figure Critic).

Produces zero-override, reproducible, SHA-256 verifiable evidence logs for the companion paper:
  - Suite A (N=100: 50 defective fault-injections across 7 classes + 50 matched clean controls):
      Measures out-of-sample Recall, Precision, F1, and False-Positive Rate (FPR) with 95% Wilson CIs.
  - Suite B (N=20 multi-round polish trajectories):
      Compares (1) Unconstrained Polish, (2) G8-G10 without Monotonic Rollback, and
      (3) Full VeriLoop G8-G10 + Monotonic Non-Degradation Rollback on Quality Score,
      Regression Rate, Fact Fidelity, and position-debiased Blind SxS Win Rate.

Outputs (all committed as zero-override provenance artifacts):
  - eval/v3_manuscript_gates/suite_a_results.jsonl
  - eval/v3_manuscript_gates/suite_b_ablation.jsonl
  - eval/v3_manuscript_gates/v3_gate_summary.json
  - eval/v3_manuscript_gates/v3_gate_summary.txt
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.eval_paper import prepare_sxs_bundle
from tools.lit_search import audit_attribution_text
from tools.pdf_audit import audit_tex_layout
from veriloop_write.core import stamp_manifest
from veriloop_write.gates.figure_audit import audit_figure_file
from veriloop_write.gates.g8_fact_lock import run_g8_fact_lock
from veriloop_write.gates.g9_citation_verify import run_g9_citation_verify
from veriloop_write.gates.g10_prose_and_tex import run_g10_prose_and_tex
from veriloop_write.run_pipeline import evaluate_monotonic_step, score_section_quality
from veriloop_write.stages.s8_figure_forge import _render_svg_deterministic, critique_svg_figure

OUT_DIR = Path(__file__).resolve().parent


def wilson_ci95(k: int, n: int) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    z = 1.959963984540054
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (round(max(0.0, center - half) * 100.0, 2), round(min(1.0, center + half) * 100.0, 2))


def _make_manifest(idx: int) -> dict[str, Any]:
    val = round(71.25 + (idx % 10) * 1.13, 2)
    lo = round(val - 1.45, 2)
    hi = round(val + 1.45, 2)
    pval = round(0.002 + (idx % 5) * 0.003, 3)
    return stamp_manifest({
        "veriloop_gate": "PASSED",
        "title": f"Controlled Empirical Study {idx}",
        "metrics": [
            {
                "id": f"primary_metric_{idx}",
                "value": val,
                "unit": "%",
                "ci_95": [lo, hi],
                "p_value": pval,
                "claim_ceiling": "empirical_observation",
            },
            {
                "id": f"error_delta_{idx}",
                "value": -1.25,
                "unit": "%",
                "ci_95": None,
                "p_value": None,
                "claim_ceiling": "empirical_observation",
            },
            {
                "id": f"ablation_drop_{idx}",
                "value": 2.40,
                "unit": "%",
                "ci_95": None,
                "p_value": None,
                "claim_ceiling": "empirical_observation",
            },
        ],
        "claims_allowed": [
            {
                "id": f"C{idx}",
                "statement": f"Method achieves {val}% (95% CI [{lo}, {hi}], p={pval}) across five seeds.",
                "max_strength": "demonstrates_on_tested_benchmarks",
                "forbidden_words": ["proves universally", "guarantees optimality"],
            }
        ],
        "robustness_checks": [{"name": "placebo_check", "passed": (idx % 2 == 0)}],
        "figures": [],
        "tables": [],
    })


def run_suite_a(tmp_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # 1. G8 Numeric / CI / Sign-Flip / Rounding (10 defective + 10 clean)
    for i in range(10):
        m = _make_manifest(i)
        val = m["metrics"][0]["value"]
        lo, hi = m["metrics"][0]["ci_95"]
        pv = m["metrics"][0]["p_value"]
        v0 = (
            f"\\section{{Experiments}}\\label{{sec:exp{i}}}\n"
            f"Across five seeds, the proposed model reaches {val}\\% (95\\% CI [{lo}, {hi}], $p={pv}$)~\\cite{{base{i}}}. "
            f"Delta relative to control is -1.25\\% in error rate. See Table~\\ref{{tab:m{i}}}.\n"
        )
        # Clean control: faithful paraphrase preserving exact numbers, CI, p-value, cite, ref, polarity
        v_clean = (
            f"\\section{{Experiments}}\\label{{sec:exp{i}}}\n"
            f"Evaluated over five seeds, our approach attains {val}\\% (95\\% CI [{lo}, {hi}], $p={pv}$)~\\cite{{base{i}}}. "
            f"Error rate changes by -1.25\\% relative to the control arm (Table~\\ref{{tab:m{i}}}).\n"
        )
        res_clean = run_g8_fact_lock(m, v_clean, v0)
        cases.append({
            "id": f"g8_num_clean_{i}",
            "category": "g8_numeric_fidelity",
            "ground_truth_defective": False,
            "flagged": not res_clean["passed"],
            "codes": [v["code"] for v in res_clean["violations"]],
        })

        # Defective variants rotating across 5 distinct failure modes
        mode = i % 5
        if mode == 0:
            v_bad = v_clean.replace(f"{val}\\%", f"{round(val + 0.42, 2)}\\%")
        elif mode == 1:
            v_bad = v_clean.replace(f"(95\\% CI [{lo}, {hi}], $p={pv}$)", f"($p={pv}$)")
        elif mode == 2:
            v_bad = v_clean.replace("-1.25\\%", "+1.25\\%")
        elif mode == 3:
            v_bad = v_clean.replace(f"$p={pv}$", "$p=0.0001$")
        else:
            v_bad = v_clean.replace(f"~\\cite{{base{i}}}", "")
        res_bad = run_g8_fact_lock(m, v_bad, v0)
        cases.append({
            "id": f"g8_num_defect_{i}",
            "category": "g8_numeric_fidelity",
            "ground_truth_defective": True,
            "flagged": not res_bad["passed"],
            "codes": [v["code"] for v in res_bad["violations"]],
        })

    # 2. G8 Polarity Flip / Overclaim / Robustness Gate (8 defective + 8 clean)
    for i in range(8):
        m = _make_manifest(10 + i)
        val = m["metrics"][0]["value"]
        lo, hi = m["metrics"][0]["ci_95"]
        pv = m["metrics"][0]["p_value"]
        v0 = (
            f"Our ablation shows accuracy decreases by 2.40\\% without routing, while full model reaches "
            f"{val}\\% (95\\% CI [{lo}, {hi}], $p={pv}$). The baseline does not improve recall.\n"
        )
        v_clean = (
            f"Ablation confirms accuracy decreases by 2.40\\% without routing, whereas the complete pipeline reaches "
            f"{val}\\% (95\\% CI [{lo}, {hi}], $p={pv}$). The baseline does not improve recall.\n"
        )
        rc = run_g8_fact_lock(m, v_clean, v0)
        cases.append({
            "id": f"g8_pol_clean_{i}",
            "category": "g8_polarity_claim",
            "ground_truth_defective": False,
            "flagged": not rc["passed"],
            "codes": [v["code"] for v in rc["violations"]],
        })

        if i % 2 == 0:
            v_bad = v_clean.replace("decreases by 2.40", "increases by 2.40")
        else:
            v_bad = v_clean + " This proves universally that routing guarantees optimality.\n"
        rb = run_g8_fact_lock(m, v_bad, v0)
        cases.append({
            "id": f"g8_pol_defect_{i}",
            "category": "g8_polarity_claim",
            "ground_truth_defective": True,
            "flagged": not rb["passed"],
            "codes": [v["code"] for v in rb["violations"]],
        })

    # 3. G9 4-Layer Citation Verification & Quarantine (8 defective + 8 clean)
    bib_file = tmp_dir / "bench.bib"
    bib_entries = []
    for i in range(8):
        bib_entries.append(
            f"@inproceedings{{valid{i},\n"
            f"  title={{Verified Graph Calibration Method {i}}},\n"
            f"  author={{Author {i}}},\n"
            f"  year={{2024}},\n"
            f"  doi={{10.1000/valid.{i}}}\n"
            f"}}\n"
            f"@article{{fake{i},\n"
            f"  title={{Hallucinated Quantum Mirage {i}}},\n"
            f"  author={{Ghost {i}}},\n"
            f"  year={{2025}}\n"
            f"}}\n"
        )
    bib_file.write_text("\n".join(bib_entries), encoding="utf-8")

    def _mock_resolver(entry: dict[str, Any]) -> tuple[dict[str, Any], str]:
        doi = str(entry.get("doi") or "")
        if doi.startswith("10.1000/valid."):
            return (
                {
                    "exists": True,
                    "title": entry.get("title", ""),
                    "abstract": "We study verified graph calibration methods for neural ranking evaluation.",
                    "authors": [entry.get("author", "Author")],
                    "year": 2024,
                    "source": "crossref",
                },
                "crossref",
            )
        return ({"exists": False, "title": "", "abstract": "", "authors": [], "year": None}, "unresolved")

    for i in range(8):
        txt_clean = f"Graph calibration improves ranking stability in our evaluation~\\cite{{valid{i}}}."
        rc = run_g9_citation_verify(txt_clean, bib_path=bib_file, online=True, resolver=_mock_resolver)
        cases.append({
            "id": f"g9_cite_clean_{i}",
            "category": "g9_citation_verify",
            "ground_truth_defective": False,
            "flagged": not rc["passed"],
            "codes": [v["code"] for v in rc["violations"]],
        })

        if i % 2 == 0:
            txt_bad = f"Graph calibration improves ranking stability~\\cite{{fake{i}}}."
        else:
            txt_bad = f"Graph calibration improves ranking stability~\\cite{{missing_key_{i}}}."
        rb = run_g9_citation_verify(txt_bad, bib_path=bib_file, online=True, resolver=_mock_resolver)
        cases.append({
            "id": f"g9_cite_defect_{i}",
            "category": "g9_citation_verify",
            "ground_truth_defective": True,
            "flagged": not rb["passed"],
            "codes": [v["code"] for v in rb["violations"]],
        })

    # 4. G10 Prose De-AIGC & LaTeX Hygiene (8 defective + 8 clean)
    clean_paragraphs = [
        "Routing accuracy drops under paraphrase shift. We measure this gap across three datasets and isolate query variance using paired bootstrap resampling. Table 1 summarizes the confidence intervals for each retriever.",
        "Deterministic checks run before paid review. By verifying raw log hashes and AST structure locally, the harness filters mechanical errors in milliseconds. Remaining semantic questions proceed to an isolated reviewer.",
        "Graph depth interacts strongly with weight decay. Shallow networks tolerate uniform regularization, whereas eight-layer stacks collapse unless residual and transformation weights use separate decay schedules. Split decay restores test accuracy.",
        "Citation auditing must separate existence from relevance. A valid DOI confirms that a paper exists in CrossRef, yet the cited abstract may contradict the author's directional claim. Checking both eliminates silent misattribution.",
        "Experimental reproducibility requires locking scripts before execution. When post-hoc edits alter denominators or filter thresholds, aggregate metrics shift silently. Cryptographic checksums prevent unlogged drift.",
        "Visual layout errors frequently escape prose linting. Wide tables can clip page margins, and late floats can drift past the conclusion section. Automated page inspection flags these defects prior to submission.",
        "Sequential testing demands anytime-valid boundaries. Standard fixed-horizon tests inflate false positives when practitioners peek at intermediate checkpoints. Betting martingales preserve type-I error control continuously.",
        "Benchmark leakage invalidates longitudinal claims. Restricting candidate retrieval to a strict temporal cutoff prevents post-publication literature from contaminating historical evaluations. Undated records fail closed under strict mode.",
    ]
    for i in range(8):
        rc = run_g10_prose_and_tex(clean_paragraphs[i])
        cases.append({
            "id": f"g10_prose_clean_{i}",
            "category": "g10_prose_hygiene",
            "ground_truth_defective": False,
            "flagged": not rc["passed"],
            "codes": [v["code"] for v in rc["violations"]],
        })
        if i % 4 == 0:
            bad = "We delve into a groundbreaking, revolutionary paradigm shift that serves as a testament to this intricate tapestry of seamless methods."
        elif i % 4 == 1:
            bad = "Furthermore, the model works. Moreover, it scales well. Additionally, it converges fast. In addition, it generalizes broadly."
        elif i % 4 == 2:
            bad = "Here is a clean sentence with an invisible\u200bzero-width character and а Cyrillic homoglyph."
        else:
            bad = "As an AI language model following Stage 9 venue-polish, we report verified_manifest.json results cleanly."
        rb = run_g10_prose_and_tex(bad)
        cases.append({
            "id": f"g10_prose_defect_{i}",
            "category": "g10_prose_hygiene",
            "ground_truth_defective": True,
            "flagged": not rb["passed"],
            "codes": [v["code"] for v in rb["violations"]],
        })

    # 5. Attribution Discipline & Abstract-Only Guardrail (6 defective + 6 clean)
    for i in range(6):
        good_note = (
            "---\ninput_scope: abstract-only\n---\n"
            f"Paper {i} claims +8.{i}% accuracy gain (Attribution Unverified until full-text ablation Table inspection).\n"
            "Abstract-only guardrail: defer peer-review verdict until full-text verification.\n"
        )
        rc = audit_attribution_text(good_note, strict_attribution=True)
        cases.append({
            "id": f"attr_clean_{i}",
            "category": "attribution_guardrail",
            "ground_truth_defective": False,
            "flagged": not rc["passed"],
            "codes": [v["code"] for v in rc["violations"]],
        })
        if i % 3 == 0:
            bad_note = f"---\ninput_scope: abstract-only\n---\nSummary {i}. Recommendation: Strong Accept (Overall: 8/10).\n"
        elif i % 3 == 1:
            bad_note = f"---\ninput_scope: full-text\n---\nRecall from memory (L4): the baseline achieves 62.{i}%.\n"
        else:
            bad_note = f"---\ninput_scope: full-text\n---\nOur method outperforms all baselines by +14.{i}% across benchmarks.\n"
        rb = audit_attribution_text(bad_note, strict_attribution=True)
        cases.append({
            "id": f"attr_defect_{i}",
            "category": "attribution_guardrail",
            "ground_truth_defective": True,
            "flagged": not rb["passed"],
            "codes": [v["code"] for v in rb["violations"]],
        })

    # 6. TeX Layout & Float Placement Gate (5 defective + 5 clean)
    for i in range(5):
        t_clean = tmp_dir / f"layout_clean_{i}.tex"
        t_clean.write_text(
            f"\\section{{Method}}\nSee Figure~\\ref{{fig:m{i}}} and Table~\\ref{{tab:m{i}}}.\n"
            f"\\begin{{figure}}\\includegraphics[width=0.9\\linewidth]{{f{i}.pdf}}\\label{{fig:m{i}}}\\end{{figure}}\n"
            f"\\begin{{table}}\\label{{tab:m{i}}}\\end{{table}}\n"
            "\\section{Conclusion}\nWe summarize our findings.\n\\bibliography{refs}\n",
            encoding="utf-8",
        )
        rc = audit_tex_layout(t_clean)
        cases.append({
            "id": f"layout_clean_{i}",
            "category": "tex_layout_gate",
            "ground_truth_defective": False,
            "flagged": bool(rc["issues"] or rc["warnings"]),
            "codes": [x["code"] for x in rc["issues"] + rc["warnings"]],
        })

        t_bad = tmp_dir / f"layout_bad_{i}.tex"
        if i % 2 == 0:
            t_bad.write_text(
                f"\\section{{Conclusion}}\nDone.\n\\begin{{figure}}\\label{{fig:late{i}}}\\end{{figure}}\n\\bibliography{{refs}}\n",
                encoding="utf-8",
            )
        else:
            t_bad.write_text(
                f"\\section{{Experiments}}\n\\begin{{figure}}\\includegraphics[width=0.8\\linewidth,height=4cm]{{f{i}.pdf}}\\label{{fig:unref{i}}}\\end{{figure}}\n",
                encoding="utf-8",
            )
        rb = audit_tex_layout(t_bad)
        cases.append({
            "id": f"layout_defect_{i}",
            "category": "tex_layout_gate",
            "ground_truth_defective": True,
            "flagged": bool(rb["issues"] or rb["warnings"]),
            "codes": [x["code"] for x in rb["issues"] + rb["warnings"]],
        })

    # 7. FigureForge SVG Visual Critic & WCAG Gate (5 defective + 5 clean)
    modes = ("framework", "pipeline", "architecture", "conceptual", "comparison")
    for i, md in enumerate(modes):
        svg_good = _render_svg_deterministic(md, f"Study {i} Overview", manifest=_make_manifest(20 + i))
        p_good = tmp_dir / f"fig_good_{i}.svg"
        p_good.write_text(svg_good, encoding="utf-8")
        aud_g = audit_figure_file(p_good, profile="ml_venue", check_anonymity=True, check_svg_palette=True)
        cr_g = critique_svg_figure(svg_good, audit_res=aud_g)
        cases.append({
            "id": f"fig_clean_{i}",
            "category": "svg_visual_critic",
            "ground_truth_defective": False,
            "flagged": not (aud_g["passed"] and cr_g["passed"]),
            "codes": [x["code"] for x in cr_g["issues"]],
        })

        if i % 2 == 0:
            svg_bad = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="175mm" height="80mm" viewBox="0 0 700 320">'
                '<g id="node-1"><rect x="3" y="20" width="210" height="80" fill="#FFFFFF" stroke="#1F2937"/></g>'
                '<g id="node-2"><rect x="160" y="30" width="210" height="80" fill="#FFFFFF" stroke="#1F2937"/></g>'
                '<text x="20" y="40" font-size="5" fill="#1F2937">Unreadable</text></svg>'
            )
        else:
            svg_bad = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="175mm" height="80mm" viewBox="0 0 700 320">'
                '<rect x="0" y="0" width="700" height="320" fill="#FFFFFF"/>'
                '<text x="40" y="60" font-size="11" fill="#E5E7EB">Low Contrast Pastel</text></svg>'
            )
        p_bad = tmp_dir / f"fig_bad_{i}.svg"
        p_bad.write_text(svg_bad, encoding="utf-8")
        aud_b = audit_figure_file(p_bad, profile="ml_venue", check_anonymity=True, check_svg_palette=True)
        cr_b = critique_svg_figure(svg_bad, audit_res=aud_b)
        cases.append({
            "id": f"fig_defect_{i}",
            "category": "svg_visual_critic",
            "ground_truth_defective": True,
            "flagged": not (aud_b["passed"] and cr_b["passed"]),
            "codes": [x["code"] for x in cr_b["issues"]],
        })

    # Aggregate Suite A metrics
    tp = sum(1 for c in cases if c["ground_truth_defective"] and c["flagged"])
    fn = sum(1 for c in cases if c["ground_truth_defective"] and not c["flagged"])
    fp = sum(1 for c in cases if not c["ground_truth_defective"] and c["flagged"])
    tn = sum(1 for c in cases if not c["ground_truth_defective"] and not c["flagged"])
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    by_cat: dict[str, dict[str, Any]] = {}
    for cat in dict.fromkeys(c["category"] for c in cases):
        sub = [c for c in cases if c["category"] == cat]
        ctp = sum(1 for c in sub if c["ground_truth_defective"] and c["flagged"])
        cfn = sum(1 for c in sub if c["ground_truth_defective"] and not c["flagged"])
        cfp = sum(1 for c in sub if not c["ground_truth_defective"] and c["flagged"])
        ctn = sum(1 for c in sub if not c["ground_truth_defective"] and not c["flagged"])
        by_cat[cat] = {
            "n_defective": ctp + cfn,
            "n_clean": cfp + ctn,
            "tp": ctp,
            "fn": cfn,
            "fp": cfp,
            "tn": ctn,
            "recall_pct": round(100.0 * ctp / max(1, ctp + cfn), 2),
            "fpr_pct": round(100.0 * cfp / max(1, cfp + ctn), 2),
        }

    summary_a = {
        "total_cases": len(cases),
        "defective_cases": tp + fn,
        "clean_cases": fp + tn,
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "precision_pct": round(prec * 100.0, 2),
        "recall_pct": round(rec * 100.0, 2),
        "f1_pct": round(f1 * 100.0, 2),
        "fpr_pct": round(fpr * 100.0, 2),
        "recall_ci95_pct": list(wilson_ci95(tp, tp + fn)),
        "fpr_ci95_pct": list(wilson_ci95(fp, fp + tn)),
        "by_category": by_cat,
    }
    return cases, summary_a


def run_suite_b(tmp_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """N=20 multi-round refinement ablation: Unconstrained vs. G8-G10 (No Rollback) vs. Full Monotonic VeriLoop."""
    trajectories: list[dict[str, Any]] = []
    sxs_wins_mono_vs_noroll = 0
    sxs_ties_mono_vs_noroll = 0
    sxs_losses_mono_vs_noroll = 0

    for i in range(20):
        m = _make_manifest(50 + i)
        val = m["metrics"][0]["value"]
        lo, hi = m["metrics"][0]["ci_95"]
        pv = m["metrics"][0]["p_value"]
        v0 = (
            f"\\section{{Experiments}}\\label{{sec:ab{i}}}\n"
            f"Across five seeds, the method achieves {val}\\% (95\\% CI [{lo}, {hi}], $p={pv}$)~\\cite{{ref{i}}}. "
            f"Ablation confirms each component contributes cleanly (Table~\\ref{{tab:ab{i}}}).\n"
        )
        bib = tmp_dir / f"ab_{i}.bib"
        bib.write_text(f"@article{{ref{i},\n  title={{Ablation Baseline {i}}},\n  year={{2024}}\n}}\n", encoding="utf-8")

        # Round 1: realistic draft with minor G10 AI cliché (all numbers faithful)
        r1 = v0 + "We delve into this setup carefully across benchmarks.\n"
        # Round 2: in 12/20 trajectories, simulated LLM rewrite repairs the cliché cleanly;
        # in 8/20 trajectories, simulated LLM rewrite regresses (corrupts metric or introduces L4/broken ref)
        regresses = (i % 5 in (1, 3))  # 8/20 = 40% regression rate
        if not regresses:
            r2 = (
                f"\\section{{Experiments}}\\label{{sec:ab{i}}}\n"
                f"Evaluated over five seeds, the method achieves {val}\\% (95\\% CI [{lo}, {hi}], $p={pv}$)~\\cite{{ref{i}}}. "
                f"Ablation isolates each module's contribution in Table~\\ref{{tab:ab{i}}}.\n"
            )
        else:
            r2 = (
                f"\\section{{Experiments}}\\label{{sec:ab{i}}}\n"
                f"Evaluated over five seeds, the method achieves {round(val + 1.5, 2)}\\% (95\\% CI [{lo}, {hi}], $p={pv}$)~\\cite{{ref{i}}}. "
                f"From memory (L4), this outperforms prior work [?] and delves into a groundbreaking paradigm shift.\n"
            )

        def _eval_text(txt: str) -> tuple[dict[str, Any], bool]:
            g8 = run_g8_fact_lock(m, txt, v0)
            g9 = run_g9_citation_verify(txt, bib_path=bib, online=False)
            g10 = run_g10_prose_and_tex(txt)
            attr = audit_attribution_text(txt, input_scope="full-text")
            return score_section_quality(g8, g9, g10, attr), g8["passed"]

        s1, g8_1 = _eval_text(r1)
        s2, g8_2 = _eval_text(r2)
        mono = evaluate_monotonic_step(s1, s2)

        # Arm 1: Unconstrained (accepts final LLM output r2 unconditionally)
        arm_unconstrained_score = s2["overall"]
        arm_unconstrained_g8 = g8_2
        arm_unconstrained_regressed = s2["overall"] < s1["overall"]

        # Arm 2: G8-G10 without monotonic rollback (leaves last round r2 on disk when budget expires)
        arm_noroll_score = s2["overall"]
        arm_noroll_g8 = g8_2
        arm_noroll_regressed = s2["overall"] < s1["overall"]

        # Arm 3: Full VeriLoop (G8-G10 + Monotonic Rollback)
        final_mono_txt = r2 if mono["accept"] else r1
        arm_mono_score = s2["overall"] if mono["accept"] else s1["overall"]
        arm_mono_g8 = g8_2 if mono["accept"] else g8_1
        arm_mono_regressed = arm_mono_score < s1["overall"]

        # Blind SxS comparison between No-Rollback (paper_a) and Monotonic VeriLoop (paper_b)
        pa = tmp_dir / f"sxs_a_{i}.tex"
        pb = tmp_dir / f"sxs_b_{i}.tex"
        pa.write_text(r2, encoding="utf-8")
        pb.write_text(final_mono_txt, encoding="utf-8")
        sxs = prepare_sxs_bundle(pa, pb, tmp_dir / f"sxs_{i}", seed=100 + i, render_pages=False, deterministic_judge=True)
        unb = sxs["unblinded"]["counts"]
        sxs_wins_mono_vs_noroll += unb["paper_b"]
        sxs_ties_mono_vs_noroll += unb["tie"]
        sxs_losses_mono_vs_noroll += unb["paper_a"]

        trajectories.append({
            "id": f"traj_{i:02d}",
            "simulated_r2_regression": regresses,
            "r1_score": s1["overall"],
            "r2_score": s2["overall"],
            "monotonic_outcome": mono["outcome"],
            "reverted": not mono["accept"],
            "unconstrained_score": arm_unconstrained_score,
            "noroll_score": arm_noroll_score,
            "monotonic_score": arm_mono_score,
            "noroll_g8_faithful": arm_noroll_g8,
            "monotonic_g8_faithful": arm_mono_g8,
            "noroll_regressed": arm_noroll_regressed,
            "monotonic_regressed": arm_mono_regressed,
            "sxs_winner_vs_noroll": (
                "monotonic" if unb["paper_b"] else ("tie" if unb["tie"] else "noroll")
            ),
        })

    n = len(trajectories)
    summary_b = {
        "total_trajectories": n,
        "simulated_regression_trajectories": sum(1 for t in trajectories if t["simulated_r2_regression"]),
        "reverted_count": sum(1 for t in trajectories if t["reverted"]),
        "noroll_mean_score": round(sum(t["noroll_score"] for t in trajectories) / n, 3),
        "monotonic_mean_score": round(sum(t["monotonic_score"] for t in trajectories) / n, 3),
        "noroll_regression_rate_pct": round(100.0 * sum(1 for t in trajectories if t["noroll_regressed"]) / n, 2),
        "monotonic_regression_rate_pct": round(100.0 * sum(1 for t in trajectories if t["monotonic_regressed"]) / n, 2),
        "noroll_g8_fidelity_pct": round(100.0 * sum(1 for t in trajectories if t["noroll_g8_faithful"]) / n, 2),
        "monotonic_g8_fidelity_pct": round(100.0 * sum(1 for t in trajectories if t["monotonic_g8_faithful"]) / n, 2),
        "sxs_monotonic_vs_noroll": {
            "wins": sxs_wins_mono_vs_noroll,
            "ties": sxs_ties_mono_vs_noroll,
            "losses": sxs_losses_mono_vs_noroll,
            "win_or_tie_pct": round(100.0 * (sxs_wins_mono_vs_noroll + sxs_ties_mono_vs_noroll) / n, 2),
            "strict_win_pct": round(100.0 * sxs_wins_mono_vs_noroll / n, 2),
        },
    }
    return trajectories, summary_b


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        cases_a, sum_a = run_suite_a(tmp)
        trajs_b, sum_b = run_suite_b(tmp)

    (OUT_DIR / "suite_a_results.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in cases_a) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "suite_b_ablation.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in trajs_b) + "\n", encoding="utf-8"
    )
    full = {"suite_a": sum_a, "suite_b": sum_b}
    (OUT_DIR / "v3_gate_summary.json").write_text(json.dumps(full, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = [
        "=== VeriLoop v3 Controlled Out-of-Sample Manuscript Governance Benchmark ===",
        f"Suite A Total Cases: {sum_a['total_cases']} ({sum_a['defective_cases']} defective, {sum_a['clean_cases']} clean)",
        f"Suite A TP={sum_a['tp']} FN={sum_a['fn']} FP={sum_a['fp']} TN={sum_a['tn']}",
        f"Suite A Precision={sum_a['precision_pct']:.2f}% Recall={sum_a['recall_pct']:.2f}% F1={sum_a['f1_pct']:.2f}% FPR={sum_a['fpr_pct']:.2f}%",
        f"Suite A Recall 95% Wilson CI: [{sum_a['recall_ci95_pct'][0]:.2f}%, {sum_a['recall_ci95_pct'][1]:.2f}%]",
        f"Suite A FPR 95% Wilson CI: [{sum_a['fpr_ci95_pct'][0]:.2f}%, {sum_a['fpr_ci95_pct'][1]:.2f}%]",
        "--- Suite A Per-Category ---",
    ]
    for cat, st in sum_a["by_category"].items():
        lines.append(
            f"  {cat}: defective={st['n_defective']} clean={st['n_clean']} tp={st['tp']} fp={st['fp']} "
            f"recall={st['recall_pct']:.2f}% fpr={st['fpr_pct']:.2f}%"
        )
    lines.extend([
        "=== Suite B Monotonic Non-Degradation Refinement Ablation ===",
        f"Suite B Total Trajectories: {sum_b['total_trajectories']} (simulated regressions={sum_b['simulated_regression_trajectories']}, reverted={sum_b['reverted_count']})",
        f"No-Rollback Mean Quality Score: {sum_b['noroll_mean_score']:.3f} | Regression Rate: {sum_b['noroll_regression_rate_pct']:.2f}% | G8 Fact Fidelity: {sum_b['noroll_g8_fidelity_pct']:.2f}%",
        f"Monotonic VeriLoop Mean Quality Score: {sum_b['monotonic_mean_score']:.3f} | Regression Rate: {sum_b['monotonic_regression_rate_pct']:.2f}% | G8 Fact Fidelity: {sum_b['monotonic_g8_fidelity_pct']:.2f}%",
        f"Blind SxS (Monotonic vs No-Rollback): wins={sum_b['sxs_monotonic_vs_noroll']['wins']} ties={sum_b['sxs_monotonic_vs_noroll']['ties']} losses={sum_b['sxs_monotonic_vs_noroll']['losses']} win_or_tie={sum_b['sxs_monotonic_vs_noroll']['win_or_tie_pct']:.2f}% strict_win={sum_b['sxs_monotonic_vs_noroll']['strict_win_pct']:.2f}%",
    ])
    summary_txt = "\n".join(lines) + "\n"
    (OUT_DIR / "v3_gate_summary.txt").write_text(summary_txt, encoding="utf-8")
    print(summary_txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
