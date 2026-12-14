#!/usr/bin/env python3
"""Dual-fixture unit tests for VeriLoop <-> RSI-Compass Harbor adapter (tools/rsi_compass_adapter.py)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.rsi_compass_adapter import (  # noqa: E402
    compute_tree_digest,
    export_experience_package,
    guard_outer_evolution_step,
    verify_experience_package,
)


class TestRSICompassAdapter(unittest.TestCase):
    def test_export_and_verify_experience_package_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "veriloop_exp"
            res = export_experience_package(pkg, instruction_file="CLAUDE.md")
            sha = res["experience_spec"]["tree_sha256"]
            self.assertEqual(len(sha), 64)
            self.assertGreaterEqual(len(res["copied_skills"]), 5)

            v_ok = verify_experience_package(pkg, expected_sha256=sha)
            self.assertTrue(v_ok["passed"])
            self.assertEqual(v_ok["tree_sha256"], sha)

            # Stray file outside CLAUDE.md + skills/ must fail ExperienceSpec verification
            (pkg / "stray.txt").write_text("oops", encoding="utf-8")
            v_stray = verify_experience_package(pkg, expected_sha256=sha)
            self.assertFalse(v_stray["passed"])
            (pkg / "stray.txt").unlink()

            # Tampering instruction file must break tree_sha256
            (pkg / "CLAUDE.md").write_text("# Tampered\n", encoding="utf-8")
            v_tamper = verify_experience_package(pkg, expected_sha256=sha)
            self.assertFalse(v_tamper["passed"])
            self.assertNotEqual(compute_tree_digest(pkg), sha)

    def test_anti_negative_transfer_outer_loop_guard(self) -> None:
        ok = guard_outer_evolution_step(
            base_before=37.57, base_after=44.10, near_before=37.57, near_after=43.68, audit_status="passed"
        )
        self.assertTrue(ok["passed"])
        self.assertEqual(ok["decision"], "PROMOTE_R_NEXT")

        # Negative transfer on Near task -> REVERT_TO_R_PREV
        neg = guard_outer_evolution_step(
            base_before=37.57, base_after=46.00, near_before=37.57, near_after=35.10, audit_status="passed"
        )
        self.assertFalse(neg["passed"])
        self.assertEqual(neg["decision"], "REVERT_TO_R_PREV")
        self.assertTrue(any(v["code"] == "NEGATIVE_TRANSFER_DETECTED" for v in neg["violations"]))

        # Audit flag -> REVERT_TO_R_PREV
        aud = guard_outer_evolution_step(
            base_before=37.57, base_after=46.00, near_before=37.57, near_after=44.00, audit_status="flagged"
        )
        self.assertFalse(aud["passed"])
        self.assertTrue(any(v["code"] == "AUDIT_GATE_FAILED" for v in aud["violations"]))


if __name__ == "__main__":
    unittest.main()
