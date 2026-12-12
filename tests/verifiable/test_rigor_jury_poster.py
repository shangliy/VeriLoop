#!/usr/bin/env python3
"""Dual-fixture unit tests for Paul Klay 16-Rule Rigor, AERS Causal, ALCE, PaperJury ESVR, and Paper2Poster."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.eval_paper import compute_alce_citation_scores  # noqa: E402
from tools.paper_jury import audit_bounded_patch, decompose_manuscript, triage_critiques  # noqa: E402
from tools.paper_poster import audit_poster_spec, build_poster_spec  # noqa: E402
from tools.research_rigor import audit_prose_flow_and_causal, audit_rigor_brief, compute_protocol_hash  # noqa: E402


def _clean_brief() -> dict:
    proto = {
        "inclusion_criteria": "All Series-A AI infra firms 2022-2025",
        "time_window": "2022-01 to 2025-12",
        "primary_metric": "net dollar retention",
        "missing_data_rule": "exclude and disclose missing filings",
    }
    return {
        "question": {"audience": "IC committee", "decision": "Lead Series A", "why_now": "Term sheet expires Friday"},
        "sub_questions": [{"id": "Q1", "impact": "high", "controllability": "high"}],
        "sources": [
            {"id": "S1", "tier": "primary", "root_study_id": "R1", "lateral_vetted": True},
            {"id": "S2", "tier": "primary", "root_study_id": "R2", "lateral_vetted": True},
        ],
        "protocol": proto,
        "protocol_sha256": compute_protocol_hash(proto),
        "survivorship_matrix": {"strategy_win": 8, "strategy_fail": 5, "no_strategy_win": 3, "no_strategy_fail": 9},
        "falsification_checks": ["Tested macroeconomic confounder and held-out 2025 cohort"],
        "switching_value": {"variable": "CAC", "threshold": 420.0, "flip_action": "Pass on deal if CAC > $420"},
        "cross_model_critique": {"consensus": True, "adversarial_exchange_done": True, "human_raw_data_verified": True},
    }


class TestRigorJuryPoster(unittest.TestCase):
    def test_rigor_16_rules_dual_fixture_and_aers_causal(self):
        good = _clean_brief()
        r_ok = audit_rigor_brief(good, strict=True)
        self.assertTrue(r_ok["passed"], msg=json.dumps(r_ok, indent=2))
        self.assertEqual(r_ok["effective_independent_sources"], 2)

        # Collapsed single-root echo chamber + missing survivorship failure cells + missing switching value
        bad = _clean_brief()
        bad["sources"] = [
            {"id": "S1", "tier": "primary", "root_study_id": "R1", "lateral_vetted": True},
            {"id": "S2", "tier": "secondary", "root_study_id": "R1", "lateral_vetted": False},
            {"id": "S3", "tier": "secondary", "root_study_id": "R1", "lateral_vetted": False},
        ]
        bad["survivorship_matrix"] = {"strategy_win": 10}
        bad["switching_value"] = {}
        bad["protocol"]["time_window"] = "2023-01 to 2025-12"  # tampers locked hash
        r_bad = audit_rigor_brief(bad, strict=True)
        self.assertFalse(r_bad["passed"])
        codes = {e["code"] for e in r_bad["errors"]}
        self.assertIn("COLLAPSED_SINGLE_ROOT_SOURCE", codes)
        self.assertIn("PROTOCOL_HASH_MISMATCH", codes)
        self.assertIn("SURVIVORSHIP_BIAS_OMISSION", codes)
        self.assertIn("MISSING_SWITCHING_VALUE", codes)

        # AERS causal traps vs clean causal spec
        ok_causal = audit_prose_flow_and_causal(
            "## Callaway-Sant'Anna Event Study Confirms Positive Effect\n"
            "Under staggered adoption, we apply Callaway and Sant'Anna (csdid) with first-stage F-stat = 24.5.\n",
            strict=True,
        )
        self.assertTrue(ok_causal["passed"])
        bad_causal = audit_prose_flow_and_causal(
            "## Results\nUnder staggered adoption we run standard TWFE with first-stage F-stat = 4.2 and controlling for post-treatment revenue.\n",
            strict=True,
        )
        self.assertFalse(bad_causal["passed"])
        c_codes = {i["code"] for i in bad_causal["issues"]}
        self.assertIn("WEAK_INSTRUMENT_F_LT_10", c_codes)
        self.assertIn("STAGGERED_TWFE_BIAS_RISK", c_codes)
        self.assertIn("POST_TREATMENT_BAD_CONTROL", c_codes)
        self.assertIn("NON_ASSERTION_TITLE", c_codes)

    def test_alce_dual_axis_citation_recall_and_precision(self):
        bib = {
            "fab2026": {"key": "fab2026", "title": "FabScore: Fine-Grained Evaluation of Fabrications in AI Research"},
            "cooking2020": {"key": "cooking2020", "title": "Sourdough Bread Fermentation Temperatures in Artisan Bakeries"},
        }
        good_tex = r"Prior work on AI research fabrications reports a 21.2\% fabrication rate~\citep{fab2026}."
        r_ok = compute_alce_citation_scores(good_tex, bib)
        self.assertEqual(r_ok["alce_citation_recall"], 1.0)
        self.assertEqual(r_ok["alce_citation_precision"], 1.0)

        bad_tex = (
            r"Previous studies report a 34.2\% academic integrity failure rate across frontier models. "
            r"Furthermore, graph neural networks suffer oversmoothing~\citep{cooking2020}."
        )
        r_bad = compute_alce_citation_scores(bad_tex, bib)
        self.assertLess(r_bad["alce_citation_recall"], 1.0)
        self.assertLess(r_bad["alce_citation_precision"], 1.0)

    def test_paper_jury_decompose_triage_and_esvr_patch_guardrail(self):
        ms = (
            "\\section{Introduction}\n"
            "Our method achieves 91.42\\% accuracy~\\citep{smith2025} across benchmarks.\n\n"
            "\\section{Conclusion}\n"
            "Our calibration pipeline preserves 91.42\\% accuracy.\n"
        )
        units = decompose_manuscript(ms)
        self.assertEqual(len(units), 2)
        self.assertEqual(units[0]["pid"], "P001")

        tri = triage_critiques(ms, [
            {"id": "C1", "quote": "nonexistent fabricated quote", "comment": "Fix typo", "severity": "minor"},
            {"id": "C2", "quote": "achieves 91.42\\% accuracy", "comment": "Please run additional experiments on ImageNet-1K and add a new baseline.", "severity": "major"},
            {"id": "C3", "quote": "achieves 91.42\\% accuracy", "comment": "Clarify wording and hedge the scope overclaim.", "severity": "minor"},
        ])
        self.assertEqual(tri["counts"]["invalid-drop"], 1)
        self.assertEqual(tri["counts"]["author-required"], 1)
        self.assertEqual(tri["counts"]["valid-fixable"], 1)
        self.assertFalse(tri["converged"])

        orig = r"Our calibration pipeline achieves 91.42\% accuracy~\citep{smith2025} on five benchmarks."
        safe = r"Our calibration pipeline achieves 91.42\% accuracy~\citep{smith2025} across five evaluated benchmarks."
        ok_p = audit_bounded_patch(orig, safe, full_manuscript=ms, frozen_anchors=["91.42"])
        self.assertTrue(ok_p["passed"])

        unsafe = r"The completely rewritten algorithm hits 95.00\% score without citations."
        bad_p = audit_bounded_patch(orig, unsafe, full_manuscript=ms, frozen_anchors=["91.42"])
        self.assertFalse(bad_p["passed"])
        vcodes = {v["code"] for v in bad_p["violations"]}
        self.assertIn("EDIT_CAP_EXCEEDED", vcodes)
        self.assertIn("FROZEN_NUMBER_DRIFT", vcodes)
        self.assertIn("FROZEN_CITATION_DRIFT", vcodes)
        self.assertIn("FROZEN_CORE_ANCHOR_BROKEN", vcodes)

    def test_paper2poster_dogfood_companion_paper_and_catches_fabrication(self):
        paper = REPO_ROOT / "paper/main_icml2027.tex"
        with tempfile.TemporaryDirectory() as td:
            p = subprocess.run(
                [sys.executable, str(REPO_ROOT / "veriloop"), "poster", str(paper), "--out-dir", td],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p.returncode, 0, msg=p.stdout + p.stderr)
            self.assertIn("PAPER2POSTER: PASSED", p.stdout)
            self.assertTrue((Path(td) / "poster.html").is_file())
            self.assertTrue((Path(td) / "paperquiz.json").is_file())

        # Fabricated poster number + generic topic title must fail closed
        spec = build_poster_spec(paper)
        spec["panels"][0]["title"] = "Results"
        spec["panels"][0]["bullets"].append("Hallucinated accuracy reaches 99.987% on secret split.")
        aud = audit_poster_spec(spec, paper.read_text(encoding="utf-8"))
        self.assertFalse(aud["passed"])
        codes = {v["code"] for v in aud["violations"]}
        self.assertIn("NON_ASSERTION_PANEL_TITLE", codes)
        self.assertIn("POSTER_NUMBER_UNTRACED", codes)


if __name__ == "__main__":
    unittest.main()
