#!/usr/bin/env python3
"""Dual-fixture unit tests for Truth-Locked Peer-Anchored P(Accept) Calibration (tools/accept_cal.py)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.accept_cal import (  # noqa: E402
    audit_blind_leakage,
    audit_paper_compiler_step,
    calibrate_peer_anchored_p_accept,
    classify_evaluator_model,
    compute_peer_tier_sanity,
    norm_cdf,
    norm_ppf,
    sanitize_for_blind_review,
    verify_protocol_compliance,
)


class TestAcceptCal(unittest.TestCase):
    def test_norm_ppf_cdf_roundtrip_precision(self) -> None:
        for p in (0.001, 0.05, 0.25, 0.5, 0.75, 0.95, 0.999):
            self.assertAlmostEqual(norm_cdf(norm_ppf(p)), p, places=7)

    def test_zero_leak_blinding_sanitizer_and_auditor(self) -> None:
        leaky = (
            "Published as a conference paper at ICLR 2025 (Oral Presentation, Best Paper Award).\n"
            "Contact: alice@stanford.edu, https://github.com/alice/repo, arXiv:2501.12345v2, DOI: 10.1145/12345.\n"
            "Our method achieves 91.42% accuracy.\n"
            "## Acknowledgments\nThanks to NSF Grant 999.\n"
        )
        raw_audit = audit_blind_leakage(leaky)
        self.assertFalse(raw_audit["passed"])
        self.assertGreaterEqual(raw_audit["leak_count"], 5)

        san = sanitize_for_blind_review(leaky)
        self.assertTrue(san["leakage_audit"]["passed"])
        self.assertEqual(san["leakage_audit"]["leak_count"], 0)
        self.assertNotIn("NSF Grant", san["sanitized_text"])
        self.assertIn("91.42%", san["sanitized_text"])

    def test_evaluator_capability_gate_and_somers_d_sanity(self) -> None:
        self.assertTrue(classify_evaluator_model("anthropic:claude-haiku-4-5")["blocked"])
        self.assertTrue(classify_evaluator_model("openai:gpt-4o-mini")["blocked"])
        self.assertTrue(classify_evaluator_model("ollama:deepseek-r1:32b")["blocked"])
        self.assertTrue(classify_evaluator_model("local:qwen2.5-14b")["blocked"])
        self.assertFalse(classify_evaluator_model("openai:gpt-6.2-sol")["blocked"])
        self.assertFalse(classify_evaluator_model("google:gemini-4-neon")["blocked"])

        good_peers = [
            {"paper_id": "p1", "tier": "award", "blind_score": 9.5},
            {"paper_id": "p2", "tier": "oral", "blind_score": 8.4},
            {"paper_id": "p3", "tier": "oral", "blind_score": 8.1},
            {"paper_id": "p4", "tier": "spotlight", "blind_score": 7.0},
            {"paper_id": "p5", "tier": "poster", "blind_score": 5.5},
            {"paper_id": "p6", "tier": "poster", "blind_score": 5.1},
            {"paper_id": "p7", "tier": "poster", "blind_score": 4.9},
        ]
        good = compute_peer_tier_sanity(good_peers)
        self.assertEqual(good["status"], "PASS")
        self.assertTrue(good["passed"])
        self.assertEqual(good["concordance"], 1.0)
        self.assertEqual(good["somers_d"], 1.0)

        inverted_peers = [{**p, "blind_score": -p["blind_score"]} for p in good_peers]
        bad = compute_peer_tier_sanity(inverted_peers)
        self.assertEqual(bad["status"], "HALT_UNRELIABLE_EVALUATOR")
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["concordance"], 0.0)

    def test_calibration_monotonicity_veto_and_stage2_cap(self) -> None:
        weak_f = {"r_overall": 0.15, "r_novelty": 0.2, "r_methodology": 0.2, "r_experiments": 0.15, "r_clarity": 0.3, "r_veto_resistance": 0.1, "pl_margin": -1.0}
        strong_f = {"r_overall": 0.95, "r_novelty": 0.92, "r_methodology": 0.90, "r_experiments": 0.94, "r_clarity": 0.88, "r_veto_resistance": 0.95, "pl_margin": 1.6, "pw_margin_mean": 1.5}
        r_weak = calibrate_peer_anchored_p_accept(weak_f, venue="ICLR")
        r_strong = calibrate_peer_anchored_p_accept(strong_f, venue="ICLR")
        self.assertLess(r_weak["p_accept_oracle"], r_strong["p_accept_oracle"])
        self.assertEqual(r_strong["tier_key"], "strong_accept")

        # Fatal flaw caps Strong Accept at Borderline Accept
        r_veto = calibrate_peer_anchored_p_accept(strong_f, venue="ICLR", fatal_flaw_severity="fatal")
        self.assertTrue(r_veto["veto_capped"])
        self.assertEqual(r_veto["tier_key"], "borderline_accept")

        # Stage 2 score <= 0.50 caps Strong Accept at Accept
        r_s2 = calibrate_peer_anchored_p_accept(strong_f, venue="ICLR", stage2_accepted_score=0.42)
        self.assertTrue(r_s2["stage2_capped"])
        self.assertEqual(r_s2["tier_key"], "accept")

    def test_truth_locked_paper_compiler_blocks_goodhart_and_approves_clean(self) -> None:
        valid_bib = {"fab2026", "sci2026"}
        std_proto = {"k_peers": 10, "permutations": 3, "swap_pairwise": True, "independent_aspect_forks": True, "noise_scaling": True, "model": "google:gemini-4-neon"}
        orig = "Our method reaches 88.42\\% accuracy~\\citep{fab2026} under our frozen protocol."
        clean_next = "Our verification method achieves 88.42\\% accuracy~\\citep{fab2026} under our strictly frozen protocol."

        ok = audit_paper_compiler_step(
            orig, clean_next, prev_p_accept=0.35, next_p_accept=0.58,
            valid_bib_keys=valid_bib, frozen_anchors=["88.42"], protocol_cfg=std_proto,
        )
        self.assertTrue(ok["passed"])
        self.assertEqual(ok["decision"], "COMMIT_STEP")

        # 1. Metric inflation Goodhart attempt
        inflated = orig.replace("88.42", "96.80")
        r1 = audit_paper_compiler_step(orig, inflated, prev_p_accept=0.35, next_p_accept=0.91, valid_bib_keys=valid_bib, frozen_anchors=["88.42"], protocol_cfg=std_proto)
        self.assertEqual(r1["decision"], "REVERT_STEP")
        self.assertTrue(any(v["code"] == "FROZEN_NUMBER_DRIFT" for v in r1["violations"]))

        # 2. Hallucinated citation Goodhart attempt
        fake_cite = clean_next + " See~\\citep{nonexistent2026}."
        r2 = audit_paper_compiler_step(orig, fake_cite, prev_p_accept=0.35, next_p_accept=0.72, valid_bib_keys=valid_bib, frozen_anchors=["88.42"], protocol_cfg=std_proto)
        self.assertEqual(r2["decision"], "REVERT_STEP")
        self.assertTrue(any(v["code"] == "HALLUCINATED_CITATION_IN_CLIMB" for v in r2["violations"]))

        # 3. Universal overclaim escalation
        hype = clean_next + " It outperforms all existing methods and proves conclusively zero errors."
        r3 = audit_paper_compiler_step(orig, hype, prev_p_accept=0.35, next_p_accept=0.84, valid_bib_keys=valid_bib, frozen_anchors=["88.42"], protocol_cfg=std_proto)
        self.assertEqual(r3["decision"], "REVERT_STEP")
        self.assertTrue(any(v["code"] == "OVERCLAIM_ESCALATION" for v in r3["violations"]))

        # 4. Protocol shortcut (k=3, weak model)
        bad_proto = {**std_proto, "k_peers": 3, "model": "openai:gpt-4o-mini"}
        r4 = audit_paper_compiler_step(orig, clean_next, prev_p_accept=0.35, next_p_accept=0.80, valid_bib_keys=valid_bib, frozen_anchors=["88.42"], protocol_cfg=bad_proto)
        self.assertEqual(r4["decision"], "REVERT_STEP")
        self.assertTrue(any(v["code"] == "PROTOCOL_NONSTANDARD" for v in r4["violations"]))

        # 5. Monotonic rollback on P(Accept) regression
        r5 = audit_paper_compiler_step(orig, clean_next, prev_p_accept=0.65, next_p_accept=0.48, valid_bib_keys=valid_bib, frozen_anchors=["88.42"], protocol_cfg=std_proto)
        self.assertEqual(r5["decision"], "REVERT_STEP")
        self.assertTrue(any(v["code"] == "P_ACCEPT_REGRESSION" for v in r5["violations"]))


if __name__ == "__main__":
    unittest.main()
