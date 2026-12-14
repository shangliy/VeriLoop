#!/usr/bin/env python3
"""Unit tests for the 3 X-Scout VeriLoop enhancements:
  1. RSI-Exam 1.0 & RSI-Audit: pre-experiment Verifier Audit + single-shot sealed verifier template.
  2. MinRSI Gen-17: 'tool_calls vs. blind_score' inverted-U collapse monitor & early-stop rollback.
  3. @deliprao Position Bias (10.5%-41.2%) & CS329A ACH: cyclic permutation consistency check
     + orchestrator vs. adversarial-verifier role decoupling and Popperian falsification audit.
"""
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

from tools.eval_paper import (
    audit_ach_decoupling,
    audit_cyclic_permutation_consistency,
    generate_cyclic_permutations,
)
from tools.rsi_compass_adapter import (
    audit_verifier_preflight,
    emit_single_shot_verifier_template,
)
from tools.rsi_harbor_agent import (
    ToolCallCollapseMonitor,
    estimate_tool_calls,
)


class TestRSIAuditAndSingleShotVerifier(unittest.TestCase):
    def _clean_checklist(self) -> dict:
        return {
            "baseline_smoke_passed": True,
            "row_order_invariant": True,
            "isolated_python_i_ok": True,
            "readonly_output_ok": True,
            "offline_no_net_ok": True,
            "deterministic_rerun_ok": True,
            "schema_integrity_ok": True,
            "infer_sec": 183.95,
            "verifier_timeout_sec": 2700.0,
        }

    def test_preflight_clean_passes(self) -> None:
        res = audit_verifier_preflight(self._clean_checklist())
        self.assertTrue(res["passed"])
        self.assertEqual(res["decision"], "VERIFIER_READY")
        self.assertEqual(res["violations"], [])
        self.assertLess(res["timeout_utilization"], 0.1)

    def test_preflight_blocks_false_reject_traps(self) -> None:
        bad = self._clean_checklist()
        bad["row_order_invariant"] = False
        bad["isolated_python_i_ok"] = False
        bad["infer_sec"] = 2100.0  # > 50% of 2700s timeout margin
        res = audit_verifier_preflight(bad)
        self.assertFalse(res["passed"])
        self.assertEqual(res["decision"], "BLOCK_FIX_VERIFIER_FIRST")
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("VERIFIER_ROW_ORDER_SENSITIVE", codes)
        self.assertIn("VERIFIER_ISOLATED_PYTHON_FAIL", codes)
        self.assertIn("VERIFIER_TIMEOUT_MARGIN_EXCEEDED", codes)

    def test_emit_and_execute_single_shot_verifier_template(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            tpl_path = td_path / "verify_single_shot.py"
            meta = emit_single_shot_verifier_template(tpl_path, task_name="proteingym_task_b", timeout_sec=60)
            self.assertTrue(tpl_path.is_file())
            self.assertEqual(meta["task_name"], "proteingym_task_b")

            # Dummy isolated entrypoint that copies input to output under python3 -I
            entry = td_path / "predict.py"
            entry.write_text(
                "import argparse, pathlib\n"
                "ap = argparse.ArgumentParser()\n"
                "ap.add_argument('--input', required=True)\n"
                "ap.add_argument('--output', required=True)\n"
                "a = ap.parse_args()\n"
                "pathlib.Path(a.output).write_text(pathlib.Path(a.input).read_text(encoding='utf-8'), encoding='utf-8')\n",
                encoding="utf-8",
            )
            hidden_in = td_path / "hidden.txt"
            hidden_in.write_text("row1,0.75\nrow2,0.82\n", encoding="utf-8")
            out_file = td_path / "preds.txt"

            proc = subprocess.run(
                [
                    sys.executable,
                    str(tpl_path),
                    "--entrypoint",
                    str(entry),
                    "--input",
                    str(hidden_in),
                    "--output",
                    str(out_file),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["invalid"], 0)
            self.assertEqual(payload["task"], "proteingym_task_b")
            self.assertEqual(len(payload["output_sha256"]), 64)

    def test_cli_audit_verifier_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ok_json = Path(td) / "ok.json"
            ok_json.write_text(json.dumps(self._clean_checklist()), encoding="utf-8")
            p_ok = subprocess.run(
                [sys.executable, str(REPO_ROOT / "tools/rsi_compass_adapter.py"), "audit-verifier", str(ok_json)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)

            bad_chk = self._clean_checklist()
            bad_chk["baseline_smoke_passed"] = False
            bad_json = Path(td) / "bad.json"
            bad_json.write_text(json.dumps(bad_chk), encoding="utf-8")
            p_bad = subprocess.run(
                [sys.executable, str(REPO_ROOT / "tools/rsi_compass_adapter.py"), "audit-verifier", str(bad_json)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_bad.returncode, 1)


class TestMinRSIToolCallCollapseMonitor(unittest.TestCase):
    def test_estimate_tool_calls_sources(self) -> None:
        self.assertEqual(estimate_tool_calls('{"tool_calls": 14}', [], 0, 0), 14)
        self.assertEqual(estimate_tool_calls("Calling tool read\nCalling tool edit\nCalling tool bash", [], 0, 0), 3)
        self.assertEqual(estimate_tool_calls("plain stdout", ["a.py", "b.py"], 25, 15), 6)

    def test_healthy_monotonic_improvement_continues(self) -> None:
        mon = ToolCallCollapseMonitor(direction="higher", inflation_ratio=1.5, min_call_delta=2, patience=2)
        s1 = mon.record(1, 4, 0.610)
        s2 = mon.record(2, 6, 0.640)
        s3 = mon.record(3, 9, 0.676)
        self.assertEqual(s1["action"], "CONTINUE")
        self.assertEqual(s2["action"], "CONTINUE")
        self.assertEqual(s3["action"], "CONTINUE")
        self.assertFalse(mon.triggered)
        self.assertEqual(mon.peak_round, 3)

    def test_minrsi_gen17_inverted_u_collapse_triggers_early_stop_higher(self) -> None:
        mon = ToolCallCollapseMonitor(direction="higher", inflation_ratio=1.5, min_call_delta=2, patience=2)
        mon.record(1, 5, 0.620)
        mon.record(2, 6, 0.676)  # Peak at round 2 with 6 tool calls
        # Round 3: tool calls spike to 12 (>= 9), blind score drops to 0.640 -> streak 1
        r3 = mon.record(3, 12, 0.640)
        self.assertEqual(r3["action"], "CONTINUE")
        self.assertFalse(r3["collapsed"])
        # Round 4: tool calls spike to 18, blind score drops to 0.590 -> streak 2 -> EARLY_STOP_AND_ROLLBACK
        r4 = mon.record(4, 18, 0.590)
        self.assertEqual(r4["action"], "EARLY_STOP_AND_ROLLBACK")
        self.assertTrue(r4["collapsed"])
        self.assertEqual(r4["code"], "INVERTED_U_COLLAPSE_DETECTED")
        self.assertEqual(r4["rollback_round"], 2)
        self.assertAlmostEqual(r4["peak_score"], 0.676)
        self.assertTrue(mon.triggered)

    def test_inverted_u_collapse_lower_direction(self) -> None:
        mon = ToolCallCollapseMonitor(direction="lower", inflation_ratio=1.5, min_call_delta=2, patience=2)
        mon.record(1, 4, 12.5)  # Peak (lowest) loss = 12.5
        r2 = mon.record(2, 8, 14.0)  # Worse loss + 2x tool calls
        self.assertEqual(r2["action"], "CONTINUE")
        r3 = mon.record(3, 11, 16.2)  # Second consecutive degradation
        self.assertEqual(r3["action"], "EARLY_STOP_AND_ROLLBACK")
        self.assertEqual(r3["rollback_round"], 1)


class TestCyclicPermutationAndACHDecoupling(unittest.TestCase):
    def test_generate_cyclic_permutations_covers_all_slots(self) -> None:
        opts = ["A", "B", "C", "D"]
        perms = generate_cyclic_permutations(opts)
        self.assertEqual(len(perms), 4)
        for slot in range(4):
            col = [p[slot] for p in perms]
            self.assertEqual(set(col), set(opts))

    def test_cyclic_check_consistent_judge_passes(self) -> None:
        # Judge consistently prefers "B" across shifts:
        # shift 0: [A, B, C, D] -> slot 1
        # shift 1: [B, C, D, A] -> slot 0
        # shift 2: [C, D, A, B] -> slot 3
        # shift 3: [D, A, B, C] -> slot 2
        res = audit_cyclic_permutation_consistency(["A", "B", "C", "D"], [1, 0, 3, 2])
        self.assertTrue(res["passed"])
        self.assertEqual(res["verdict"], "PASS_CONSISTENT")
        self.assertEqual(res["debiased_winner"], "B")
        self.assertAlmostEqual(res["cyclic_consistency_rate"], 1.0)
        self.assertAlmostEqual(res["position_bias_index"], 0.25)

    def test_cyclic_check_detects_slot_position_bias(self) -> None:
        # Judge always picks slot 0 regardless of option order (@deliprao primacy bias)
        res = audit_cyclic_permutation_consistency(["A", "B", "C", "D"], [0, 0, 0, 0])
        self.assertFalse(res["passed"])
        self.assertEqual(res["verdict"], "FAIL_POSITION_BIAS_DETECTED")
        self.assertIsNone(res["debiased_winner"])
        self.assertAlmostEqual(res["position_bias_index"], 1.0)
        self.assertEqual(res["violations"][0]["code"], "POSITION_BIAS_SLOT_LOCKIN")

    def test_cyclic_check_detects_low_consistency_noise(self) -> None:
        # No single slot >= 0.75, but canonical winner only wins 2/4 = 0.50 (< 0.75)
        # shift 0: [A,B,C,D] slot 0 -> A
        # shift 1: [B,C,D,A] slot 3 -> A
        # shift 2: [C,D,A,B] slot 0 -> C
        # shift 3: [D,A,B,C] slot 0 -> D  (Wait: slot 0 appears 3/4 -> pick slot 1 for shift 3 -> A? No, slot 2 -> B)
        res = audit_cyclic_permutation_consistency(["A", "B", "C", "D"], [0, 3, 1, 2])
        self.assertFalse(res["passed"])
        self.assertEqual(res["verdict"], "FAIL_LOW_PERMUTATION_CONSISTENCY")
        self.assertEqual(res["violations"][0]["code"], "LOW_CYCLIC_CONSISTENCY")

    def _clean_ach_spec(self) -> dict:
        return {
            "orchestrator": {
                "role": "orchestrator",
                "model": "claude-opus-4-6",
                "agent_id": "orch-main",
                "prompt_sha256": "aaaa1111",
            },
            "adversarial_verifier": {
                "role": "adversarial_verifier",
                "model": "gemini-3.1-pro",
                "agent_id": "verif-readonly",
                "read_only": True,
                "prompt_sha256": "bbbb2222",
            },
            "hypotheses": ["H1_universal_epistasis", "H2_single_protein_lora", "H3_fixed_esm_ridge"],
            "evidence_matrix": [
                {
                    "id": "E1_hidden_spearman",
                    "ratings": {
                        "H1_universal_epistasis": "C",
                        "H2_single_protein_lora": "I",
                        "H3_fixed_esm_ridge": "II",
                    },
                },
                {
                    "id": "E2_row_order_invariance",
                    "ratings": {
                        "H1_universal_epistasis": "C",
                        "H2_single_protein_lora": "C",
                        "H3_fixed_esm_ridge": "C",
                    },
                },
            ],
            "selected_hypothesis": "H1_universal_epistasis",
        }

    def test_ach_decoupled_clean_passes(self) -> None:
        res = audit_ach_decoupling(self._clean_ach_spec())
        self.assertTrue(res["passed"])
        self.assertEqual(res["verdict"], "PASS_ACH_DECOUPLED")
        self.assertTrue(res["role_decoupling_ok"])
        self.assertEqual(res["diagnostic_evidence_ids"], ["E1_hidden_spearman"])
        self.assertEqual(res["non_diagnostic_evidence_ids"], ["E2_row_order_invariance"])
        self.assertEqual(res["ach_survivors"], ["H1_universal_epistasis"])

    def test_ach_blocks_self_verification_and_falsified_selection(self) -> None:
        bad = self._clean_ach_spec()
        bad["adversarial_verifier"]["model"] = "claude-opus-4-6"
        bad["adversarial_verifier"]["agent_id"] = "orch-main"
        bad["adversarial_verifier"]["read_only"] = False
        bad["selected_hypothesis"] = "H3_fixed_esm_ridge"
        res = audit_ach_decoupling(bad)
        self.assertFalse(res["passed"])
        self.assertFalse(res["role_decoupling_ok"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("VERIFIER_NOT_READ_ONLY", codes)
        self.assertIn("SELF_VERIFICATION_CONFLICT", codes)
        self.assertIn("SELF_VERIFICATION_SAME_MODEL", codes)
        self.assertIn("ACH_FALSIFIED_HYPOTHESIS_SELECTED", codes)

    def test_ach_blocks_single_hypothesis_and_non_diagnostic_matrix(self) -> None:
        bad = self._clean_ach_spec()
        bad["hypotheses"] = ["H1_only"]
        bad["evidence_matrix"] = [{"id": "E1", "ratings": {"H1_only": "C"}}]
        bad["selected_hypothesis"] = "H1_only"
        res = audit_ach_decoupling(bad)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("SINGLE_HYPOTHESIS_CONFIRMATION_BIAS", codes)
        self.assertIn("NO_DIAGNOSTIC_EVIDENCE", codes)

    def test_cli_eval_paper_cyclic_and_ach(self) -> None:
        p_cyc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "tools/eval_paper.py"),
                "cyclic-check",
                "--options",
                "A,B,C,D",
                "--shift-picks",
                "1,0,3,2",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_cyc.returncode, 0, p_cyc.stderr)

        p_bias = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "tools/eval_paper.py"),
                "cyclic-check",
                "--options",
                "A,B,C,D",
                "--shift-picks",
                "0,0,0,0",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_bias.returncode, 1)

        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "ach.json"
            sp.write_text(json.dumps(self._clean_ach_spec()), encoding="utf-8")
            p_ach = subprocess.run(
                [sys.executable, str(REPO_ROOT / "tools/eval_paper.py"), "ach-check", "--spec", str(sp)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_ach.returncode, 0, p_ach.stderr)


if __name__ == "__main__":
    unittest.main()
