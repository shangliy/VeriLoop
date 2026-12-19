#!/usr/bin/env python3
"""Unit tests for recursive LaTeX expansion, SIGIR/IR blind-leak fixes, CLI fatal-flaw caps, and submit-gate."""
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

from tools.accept_cal import VENUES, audit_blind_leakage, sanitize_for_blind_review  # noqa: E402
from tools.submit_gate import (  # noqa: E402
    evaluate_blind_readiness,
    evaluate_hidden_and_cross_domain_eval,
)
from tools.tex_utils import expand_latex_file, read_manuscript_text  # noqa: E402


class TestSubmitGateAndTexUtils(unittest.TestCase):
    def test_recursive_latex_expansion_inline_and_nested(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "sec").mkdir()
            (root / "sec" / "abs.tex").write_text("Accuracy is 91.25\\%.\n", encoding="utf-8")
            (root / "sec" / "sub.tex").write_text("Nested claim SIGIR 2027.\n", encoding="utf-8")
            (root / "sec" / "intro.tex").write_text(
                "Intro line.\n%\\input{sec/nonexistent}\n\\input{sec/sub}\n",
                encoding="utf-8",
            )
            main_tex = root / "main.tex"
            main_tex.write_text(
                "\\begin{document}\n"
                "\\begin{abstract}\\input{sec/abs}\\end{abstract}\n"
                "\\include{sec/intro}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            expanded, line_map, includes = expand_latex_file(main_tex)
            self.assertIn("91.25\\%", expanded)
            self.assertIn("Nested claim SIGIR 2027.", expanded)
            self.assertIn("sec/abs.tex", includes)
            self.assertIn("sec/intro.tex", includes)
            self.assertIn("sec/sub.tex", includes)
            self.assertTrue(any(f == "sec/sub.tex" for f, _, _ in line_map))
            self.assertEqual(expanded, read_manuscript_text(main_tex))

    def test_sigir_and_ir_venues_registered_and_blinded(self) -> None:
        for v in ("SIGIR", "WSDM", "RECSYS", "WWW", "KDD", "EMNLP"):
            self.assertIn(v, VENUES)
        leaky = "Submitted to ACM SIGIR 2027 and compared with RecSys and WSDM baselines."
        raw = audit_blind_leakage(leaky)
        self.assertFalse(raw["passed"])
        self.assertGreaterEqual(raw["leak_count"], 3)
        san = sanitize_for_blind_review(leaky)
        self.assertTrue(san["leakage_audit"]["passed"])
        self.assertEqual(san["leakage_audit"]["leak_count"], 0)
        self.assertEqual(len(san["source_sha256"]), 16)

    def test_cli_calibrate_honors_fatal_flaw_severity_from_features_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            feats = {
                "r_overall": 0.95,
                "r_novelty": 0.92,
                "r_methodology": 0.90,
                "r_experiments": 0.94,
                "r_clarity": 0.88,
                "r_veto_resistance": 0.95,
                "pl_margin": 1.6,
                "pw_margin_mean": 1.5,
                "fatal_flaw_severity": "critical",
                "champion_strength": "strong",
                "stage2_accepted_score": 0.85,
                "source_sha256": "deadbeef12345678",
            }
            fp = Path(td) / "feats.json"
            fp.write_text(json.dumps(feats), encoding="utf-8")
            p = subprocess.run(
                [sys.executable, str(REPO_ROOT / "tools/accept_cal.py"), "calibrate", "--features-json", str(fp), "--venue", "SIGIR"],
                capture_output=True,
                text=True,
                check=True,
            )
            out = json.loads(p.stdout)
            self.assertTrue(out["veto_capped"])
            self.assertEqual(out["tier_key"], "borderline_accept")
            self.assertEqual(out["fatal_flaw_severity"], "critical")
            self.assertEqual(out["source_sha256"], "deadbeef12345678")

    def test_submit_gate_blocks_premature_stop_and_passes_clean_blind_accept(self) -> None:
        # 1. Missing blind review must block when require_blind_accept=True
        r_missing = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=None,
            jury_ledger=None,
            require_blind_accept=True,
        )
        self.assertFalse(r_missing["passed"])
        codes = {b["code"] for b in r_missing["blockers"]}
        self.assertIn("MISSING_COLD_BLIND_CALIBRATION", codes)
        self.assertIn("MISSING_PAPER_JURY_LEDGER", codes)

        # 2. Stale SHA-256 + low P(Accept) + open critical jury item must block
        bad_cal = {
            "venue": "SIGIR",
            "p_accept_single_shot": 0.0459,
            "p_accept_oracle": 0.0098,
            "tier_key": "reject",
            "fatal_flaw_severity": "major",
            "source_sha256": "stale0000stale00",
        }
        bad_jury = {
            "items": [
                {"id": "J001", "severity": "critical", "verdict": "author-required", "status": "open"},
                {"id": "J009", "severity": "minor", "verdict": "valid-fixable", "status": "open"},
            ]
        }
        r_bad = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=bad_cal,
            jury_ledger=bad_jury,
            require_blind_accept=True,
            min_p_accept=0.50,
        )
        self.assertFalse(r_bad["passed"])
        codes = {b["code"] for b in r_bad["blockers"]}
        self.assertIn("STALE_BLIND_CALIBRATION_HASH_MISMATCH", codes)
        self.assertIn("P_ACCEPT_BELOW_THRESHOLD", codes)
        self.assertIn("UNRESOLVED_FATAL_OR_MAJOR_FLAW", codes)
        self.assertIn("JURY_OPEN_CRITICAL_BLOCKERS", codes)
        self.assertIn("JURY_OPEN_VALID_FIXABLE", codes)

        # 3. Hash-matched strong blind accept + zero open blockers passes
        good_cal = {
            "venue": "SIGIR",
            "p_accept_single_shot": 0.72,
            "p_accept_oracle": 0.88,
            "tier_key": "accept",
            "fatal_flaw_severity": "none",
            "source_sha256": "aaaa1111bbbb2222",
        }
        good_jury = {
            "items": [
                {"id": "J001", "severity": "minor", "verdict": "invalid-drop", "status": "open"},
                {"id": "J002", "severity": "minor", "verdict": "valid-fixable", "status": "closed"},
            ]
        }
        r_good = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=good_cal,
            jury_ledger=good_jury,
            require_blind_accept=True,
            min_p_accept=0.50,
        )
        self.assertTrue(r_good["passed"])
        self.assertEqual(r_good["blockers"], [])

    def test_rsi_audit_fairness_low_prior_venue_and_waived_minor(self) -> None:
        """RSI-Audit: Clear Accept at selective 17-20% venues must not be falsely rejected by fixed 0.50."""
        sigir_accept_cal = {
            "venue": "SIGIR",
            "venue_accept_rate": 0.20,
            "p_accept_single_shot": 0.42,  # >= max(1.5 * 0.20, 0.30) = 0.30, < fixed 0.50
            "p_accept_oracle": 0.64,
            "tier_key": "accept",
            "fatal_flaw_severity": "none",
            "champion_strength": "strong",
            "source_sha256": "aaaa1111bbbb2222",
            "cyclic_consistency": 0.94,
        }
        waived_minor_jury = {
            "items": [
                {"id": "J010", "severity": "minor", "verdict": "valid-fixable", "status": "waived"},
                {"id": "J011", "severity": "minor", "verdict": "valid-fixable", "status": "addressed"},
            ]
        }
        r_fair = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=sigir_accept_cal,
            jury_ledger=waived_minor_jury,
            require_blind_accept=True,
            min_p_accept=None,  # venue-prior-calibrated bar
        )
        self.assertTrue(r_fair["passed"], f"Unexpected false-reject blockers: {r_fair['blockers']}")

        # Borderline Accept must still fail venue-calibrated Accept bar
        borderline_cal = dict(sigir_accept_cal, tier_key="borderline_accept", p_accept_single_shot=0.24, p_accept_oracle=0.45)
        r_borderline = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=borderline_cal,
            jury_ledger=waived_minor_jury,
            require_blind_accept=True,
            min_p_accept=None,
        )
        self.assertFalse(r_borderline["passed"])
        self.assertIn("P_ACCEPT_BELOW_VENUE_CALIBRATED_BAR", {b["code"] for b in r_borderline["blockers"]})

        # Critical item marked 'waived' must NEVER bypass gate (only minor allows waived)
        waived_critical_jury = {
            "items": [
                {"id": "J999", "severity": "critical", "verdict": "author-required", "status": "waived"},
            ]
        }
        r_crit = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=sigir_accept_cal,
            jury_ledger=waived_critical_jury,
            require_blind_accept=True,
            min_p_accept=None,
        )
        self.assertFalse(r_crit["passed"])
        self.assertIn("JURY_OPEN_CRITICAL_BLOCKERS", {b["code"] for b in r_crit["blockers"]})

        # Explicit max_open_major_jury=1 with strong champion allows 1 major flaw without false reject
        one_major_cal = dict(sigir_accept_cal, fatal_flaw_severity="major", champion_strength="strong")
        one_major_jury = {
            "items": [
                {"id": "J020", "severity": "major", "verdict": "author-required", "status": "open"},
            ]
        }
        r_allow_major = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=one_major_cal,
            jury_ledger=one_major_jury,
            require_blind_accept=True,
            min_p_accept=None,
            max_open_major_jury=1,
        )
        self.assertTrue(r_allow_major["passed"], f"Unexpected blockers: {r_allow_major['blockers']}")

    def test_missing_source_sha256_and_position_bias_fail_closed(self) -> None:
        """Missing source_sha256 and Rao & Callison-Burch position-biased judge must fail closed."""
        unhashed_biased_cal = {
            "venue": "SIGIR",
            "venue_accept_rate": 0.20,
            "p_accept_single_shot": 0.65,
            "p_accept_oracle": 0.80,
            "tier_key": "accept",
            "fatal_flaw_severity": "none",
            "cyclic_consistency": 0.588,  # 41.2% cyclic flip rate (Rao & Callison-Burch arXiv:2612.17970)
        }
        r = evaluate_blind_readiness(
            current_source_sha256="aaaa1111bbbb2222",
            calibration=unhashed_biased_cal,
            jury_ledger={"items": []},
            require_blind_accept=True,
            min_p_accept=None,
        )
        self.assertFalse(r["passed"])
        codes = {b["code"] for b in r["blockers"]}
        self.assertIn("MISSING_BLIND_SOURCE_SHA256", codes)
        self.assertIn("JUDGE_POSITION_BIAS_VIOLATION", codes)

    def test_rsi_exam_hidden_input_and_cross_domain_eval(self) -> None:
        """RSI-Exam 1.0 hidden-input verifier + cross-domain + RSI-Audit preflight assertions."""
        # 1. Required hidden eval missing -> fail closed
        r_missing = evaluate_hidden_and_cross_domain_eval(hidden_eval=None, require_hidden_eval=True)
        self.assertFalse(r_missing["passed"])
        self.assertIn("MISSING_HIDDEN_INPUT_VERIFIER_RECEIPT", {b["code"] for b in r_missing["blockers"]})

        # 2. Visible Goodharting + insufficient cross-domain + verifier preflight failure + position bias
        bad_hidden = {
            "verifier_audit_passed": False,
            "hidden_input_passed": False,
            "invalid": 2,
            "domains": ["electronics"],
            "visible_score": 0.88,
            "hidden_score": 0.29,  # ratio 0.33 < 0.70
            "cyclic_consistency": 0.745,  # 25.5% flip rate
        }
        r_bad = evaluate_hidden_and_cross_domain_eval(
            hidden_eval=bad_hidden,
            require_hidden_eval=True,
            min_domains=3,
            min_hidden_ratio=0.70,
            min_cyclic_consistency=0.85,
        )
        self.assertFalse(r_bad["passed"])
        codes = {b["code"] for b in r_bad["blockers"]}
        self.assertIn("VERIFIER_PREFLIGHT_FAILED", codes)
        self.assertIn("HIDDEN_INPUT_VERIFICATION_FAILED", codes)
        self.assertIn("INSUFFICIENT_CROSS_DOMAIN_COVERAGE", codes)
        self.assertIn("HIDDEN_INPUT_GENERALIZATION_COLLAPSE", codes)
        self.assertIn("JUDGE_POSITION_BIAS_VIOLATION", codes)

        # 3. Per-domain dict failure hidden under macro-average must still block
        per_domain_fail = {
            "verifier_audit_passed": True,
            "hidden_input_passed": True,
            "invalid": 0,
            "domains": {
                "electronics": {"passed": True},
                "home_kitchen": {"passed": True},
                "books": {"passed": False},
            },
            "visible_score": 0.80,
            "hidden_score": 0.74,
            "cyclic_consistency": 0.96,
        }
        r_dom = evaluate_hidden_and_cross_domain_eval(
            hidden_eval=per_domain_fail,
            require_hidden_eval=True,
            min_domains=3,
        )
        self.assertFalse(r_dom["passed"])
        self.assertIn("HIDDEN_DOMAIN_VERIFICATION_FAILED", {b["code"] for b in r_dom["blockers"]})

        # 4. Clean 3-domain receipt (also testing numeric n_domains fallback without domains list) passes
        clean_hidden = {
            "verifier_audit_passed": True,
            "hidden_input_passed": True,
            "invalid": 0,
            "n_domains": 3,
            "visible_score": 0.82,
            "hidden_score": 0.76,
            "cyclic_consistency": 0.96,
        }
        r_clean = evaluate_hidden_and_cross_domain_eval(
            hidden_eval=clean_hidden,
            require_hidden_eval=True,
            min_domains=3,
            min_hidden_ratio=0.70,
            min_cyclic_consistency=0.85,
        )
        self.assertTrue(r_clean["passed"], f"Unexpected blockers: {r_clean['blockers']}")
        self.assertEqual(r_clean["summary"]["n_domains"], 3)
        self.assertAlmostEqual(r_clean["summary"]["hidden_to_visible_ratio"], 0.76 / 0.82, places=3)

    def test_version_locked_blind_packet_dual_model_merge_and_drift_blocks(self) -> None:
        """Version-locked prompt, visual PDF audit, dual-model merge, and prompt-drift fail-closed locks."""
        from tools.accept_cal import (
            BLIND_REVIEW_PROMPT_VERSION,
            CANONICAL_BLIND_PROMPT_SHA256,
            build_blind_review_packet,
            merge_blind_panel_reviews,
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tex = root / "paper.tex"
            tex.write_text("\\section{Intro}\nClean anonymous submission without leaks.\n", encoding="utf-8")
            peers = root / "peers"
            peers.mkdir()
            (peers / "p1.txt").write_text("Peer paper 1", encoding="utf-8")
            (peers / "p2.txt").write_text("Peer paper 2", encoding="utf-8")

            # Missing PDF without allow_no_pdf must fail closed
            with self.assertRaises(ValueError):
                build_blind_review_packet(tex_path=tex, out_dir=root / "pkt_fail", venue="SIGIR")

            manifest = build_blind_review_packet(
                tex_path=tex,
                out_dir=root / "pkt_ok",
                venue="SIGIR",
                peer_pool_dir=peers,
                allow_no_pdf=True,
            )
            self.assertEqual(manifest["prompt_version"], BLIND_REVIEW_PROMPT_VERSION)
            self.assertEqual(manifest["prompt_sha256"], CANONICAL_BLIND_PROMPT_SHA256)
            self.assertEqual(manifest["peer_pool_size"], 2)
            self.assertTrue((root / "pkt_ok" / "locked_prompt.txt").is_file())
            self.assertTrue((root / "pkt_ok" / "packet_manifest.json").is_file())

            src_sha = manifest["source_sha256"]
            base_rev_a = {
                "evaluator_model": "claude-opus-4",
                "prompt_version": BLIND_REVIEW_PROMPT_VERSION,
                "prompt_sha256": CANONICAL_BLIND_PROMPT_SHA256,
                "source_sha256": src_sha,
                "blind_content_sha256": manifest["blind_content_sha256"],
                "pdf_pages_sha256": "deadbeef12345678",
                "visual_pages_inspected": True,
                "visual_pages_count": 10,
                "cyclic_shift_picks": [3, 2, 1, 0],  # consistent option D (Accept)
                "features": {
                    "r_overall": 0.68,
                    "r_novelty": 0.66,
                    "r_methodology": 0.67,
                    "r_experiments": 0.68,
                    "r_clarity": 0.65,
                    "r_veto_resistance": 0.68,
                    "pl_margin": 0.60,
                    "pw_margin_mean": 0.55,
                    "fatal_flaw_severity": "minor",
                    "champion_strength": "moderate",
                    "stage2_accepted_score": 0.60,
                },
                "critiques": [{"id": "C1", "severity": "minor", "status": "addressed", "comment": "Minor wording"}],
            }
            base_rev_b = {
                "evaluator_model": "gemini-4-neon-high",
                "prompt_version": BLIND_REVIEW_PROMPT_VERSION,
                "prompt_sha256": CANONICAL_BLIND_PROMPT_SHA256,
                "source_sha256": src_sha,
                "blind_content_sha256": manifest["blind_content_sha256"],
                "pdf_pages_sha256": "deadbeef12345678",
                "visual_pages_inspected": True,
                "visual_pages_count": 10,
                "cyclic_shift_picks": [3, 2, 1, 0],
                "features": {
                    "r_overall": 0.64,
                    "r_novelty": 0.62,
                    "r_methodology": 0.65,
                    "r_experiments": 0.66,
                    "r_clarity": 0.63,
                    "r_veto_resistance": 0.66,
                    "pl_margin": 0.54,
                    "pw_margin_mean": 0.50,
                    "fatal_flaw_severity": "minor",
                    "champion_strength": "moderate",
                    "stage2_accepted_score": 0.56,
                },
                "critiques": [],
            }

            # 1. Clean dual-model merge passes all consistency locks in submit_gate
            merged = merge_blind_panel_reviews([base_rev_a, base_rev_b], venue="SIGIR", forward_year=False)
            cal = merged["calibration"]
            self.assertEqual(cal["n_evaluators"], 2)
            self.assertEqual(cal["n_distinct_models"], 2)
            self.assertEqual(cal["prompt_sha256"], CANONICAL_BLIND_PROMPT_SHA256)
            self.assertTrue(cal["visual_pages_inspected"])
            self.assertAlmostEqual(cal["inter_panel_spread"]["r_overall_spread"], 0.04, places=4)
            self.assertEqual(cal["cyclic_consistency"], 1.0)

            r_ok = evaluate_blind_readiness(
                current_source_sha256=src_sha,
                calibration=cal,
                jury_ledger=merged["jury_ledger"],
                require_blind_accept=True,
                min_p_accept=None,
                require_locked_prompt=True,
                require_visual_audit=True,
                min_evaluators=2,
                min_distinct_models=2,
                max_evaluator_spread=0.15,
            )
            self.assertTrue(r_ok["passed"], f"Unexpected blockers: {r_ok['blockers']}")

            # 2. Ad-hoc drifted prompt or skipped visual audit must raise in merge_blind_panel_reviews
            drifted = dict(base_rev_b, prompt_sha256="0000000000000000")
            with self.assertRaises(ValueError):
                merge_blind_panel_reviews([base_rev_a, drifted], venue="SIGIR")
            no_vis = dict(base_rev_b, visual_pages_inspected=False)
            with self.assertRaises(ValueError):
                merge_blind_panel_reviews([base_rev_a, no_vis], venue="SIGIR")

            # 3. Direct submit_gate checks catch prompt drift, missing visual audit, single model & high spread
            bad_cal = dict(
                cal,
                prompt_sha256="1111222233334444",
                visual_pages_inspected=False,
                n_evaluators=1,
                n_distinct_models=1,
                inter_panel_spread={"r_overall_spread": 0.22},
            )
            r_bad = evaluate_blind_readiness(
                current_source_sha256=src_sha,
                calibration=bad_cal,
                jury_ledger={"items": []},
                require_blind_accept=True,
                min_p_accept=None,
                require_locked_prompt=True,
                require_visual_audit=True,
                min_evaluators=2,
                min_distinct_models=2,
                max_evaluator_spread=0.15,
            )
            self.assertFalse(r_bad["passed"])
            codes = {b["code"] for b in r_bad["blockers"]}
            self.assertIn("BLIND_PROMPT_DRIFT", codes)
            self.assertIn("MISSING_VISUAL_PAGE_AUDIT", codes)
            self.assertIn("INSUFFICIENT_BLIND_EVALUATORS", codes)
            self.assertIn("INSUFFICIENT_DISTINCT_EVALUATOR_MODELS", codes)
            self.assertIn("HIGH_INTER_EVALUATOR_VARIANCE", codes)


if __name__ == "__main__":
    unittest.main()
