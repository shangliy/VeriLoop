#!/usr/bin/env python3
"""End-to-end tests for tools/theory_exp_loop.py and 8-stage research_orchestrator refinement loop."""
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

from tools.theory_exp_loop import run_theory_exp_loop


class TestTheoryExpLoop(unittest.TestCase):
    def test_l1_to_l2_probe_to_l3_theory_revision_recovers_and_beats_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "code").mkdir()
            (ws / "out").mkdir()

            # Register claim in claims.json so automatic G4b + diagnose sync is tested end-to-end
            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "skills/research-loop/scripts/claims.py"),
                    "-w",
                    str(ws),
                    "add",
                    "C1_Primary",
                    "--text",
                    "Revised spectral routing beats baseline on val_acc",
                    "--metric",
                    "val_acc",
                    "--direction",
                    "higher",
                    "--seeds",
                    "3",
                    "--baselines",
                    "baseline",
                    "--kill",
                    "fails after L1-L3 revision",
                ],
                check=True,
                capture_output=True,
            )

            # Baseline script = 0.80; initial method = 0.72 (misses baseline!)
            (ws / "code/baseline.py").write_text('print(\'{"val_acc": 0.80}\')\n', encoding="utf-8")
            (ws / "code/method.py").write_text('print(\'{"val_acc": 0.72, "grad_var": 4.2}\')\n', encoding="utf-8")
            (ws / "code/probe.py").write_text('print(\'{"grad_var": 4.1, "expected_drop": false}\')\n', encoding="utf-8")

            seen_phases: list[str] = []
            seen_probes: list[str] = []

            def hook(ctx: dict) -> dict:
                r = ctx["round"]
                code_dir = ctx["code_dir"]
                seen_phases.append(ctx["phase"])
                seen_probes.append(ctx["probe_output"])
                if r == 1:
                    # L1 impl_bug fix: improves 0.72 -> 0.76 (still below baseline 0.80)
                    (code_dir / "method.py").write_text('print(\'{"val_acc": 0.76, "grad_var": 3.9}\')\n', encoding="utf-8")
                    return {"returncode": 0, "finding": "Fixed detached gradient bug", "next_action": "Tune LR schedule"}
                if r == 2:
                    # L1 hyperparam attempt crashes -> must rollback to Round 1 (0.76)!
                    (code_dir / "method.py").write_text("raise RuntimeError('diverged')\n", encoding="utf-8")
                    return {"returncode": 0, "finding": "High LR diverged", "next_action": "Run L2 mechanism probe"}
                if r == 3:
                    # L2 mechanism probe ran! Still below baseline (0.78) -> triggers L3 theory revision
                    self.assertIn("expected_drop", ctx["probe_output"])
                    (code_dir / "method.py").write_text('print(\'{"val_acc": 0.78, "grad_var": 3.5}\')\n', encoding="utf-8")
                    return {
                        "returncode": 0,
                        "finding": "L2 probe showed variance stayed high (4.1); unnormalized penalty flawed",
                        "next_action": "Revise theory to scale-invariant spectral normalization",
                    }
                if r == 4:
                    # L3 theory revision beats baseline cleanly: 0.87 > 0.80!
                    (code_dir / "method.py").write_text('print(\'{"val_acc": 0.87, "grad_var": 0.6}\')\n', encoding="utf-8")
                    return {
                        "returncode": 0,
                        "finding": "Revised theoretical objective to scale-invariant spectral norm",
                        "next_action": "Proceed to bind/draft",
                        "theory_revised": True,
                    }
                return {"returncode": 0}

            rep = run_theory_exp_loop(
                ws,
                method_cmd=f"{sys.executable} code/method.py",
                baseline_cmd=f"{sys.executable} code/baseline.py",
                probe_cmd=f"{sys.executable} code/probe.py",
                metric_name="val_acc",
                direction="higher",
                max_rounds=6,
                executor_hook=hook,
            )

            self.assertEqual(rep["status"], "BEAT_BASELINE")
            self.assertAlmostEqual(rep["baseline_score"], 0.80)
            self.assertAlmostEqual(rep["best_method_score"], 0.87)
            self.assertEqual(rep["best_round"], 4)
            self.assertEqual(rep["theory_revisions"], 1)
            self.assertEqual(
                seen_phases,
                ["L1_IMPL_AUDIT", "L1_HYPERPARAM_PROTOCOL", "L2_MECHANISM_PROBE", "L3_THEORY_REVISION"],
            )
            self.assertTrue((ws / "wiki/THEORY_EXP_DIAGNOSIS.md").is_file())
            self.assertIn("0.87", (ws / "code/method.py").read_text(encoding="utf-8"))

            # Verify claims.json recorded diagnoses and G4b passes cleanly
            chk = subprocess.run(
                [sys.executable, str(REPO_ROOT / "skills/research-loop/scripts/claims.py"), "-w", str(ws), "check", "--json"],
                capture_output=True,
                text=True,
                check=True,
            )
            c1 = json.loads(chk.stdout)["C1_Primary"]
            self.assertFalse(any(f["gate"].startswith("G4b") for f in c1["failures"]))
            claims_db = json.loads((ws / "claims.json").read_text(encoding="utf-8"))
            self.assertEqual(len(claims_db["claims"]["C1_Primary"]["diagnoses"]), 4)

    def test_exhausted_l1_l3_returns_falsified_and_blocks_orchestrator_drafting(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "code").mkdir()
            (ws / "out").mkdir()
            (ws / "code/method.py").write_text('print(\'{"val_acc": 0.65}\')\n', encoding="utf-8")

            def bad_hook(ctx: dict) -> dict:
                return {"returncode": 0, "finding": f"Attempt {ctx['round']} stayed at 0.65", "next_action": "Escalate"}

            rep = run_theory_exp_loop(
                ws,
                method_cmd=f"{sys.executable} code/method.py",
                baseline_value=0.80,
                metric_name="val_acc",
                direction="higher",
                max_rounds=4,
                executor_hook=bad_hook,
            )
            self.assertEqual(rep["status"], "THEORY_FALSIFIED_AFTER_L1_L3")
            self.assertEqual(rep["theory_revisions"], 1)

            # Orchestrator with sub-baseline method MUST block before Stage 6 (draft) with rc=2!
            ws2 = Path(td) / "orch_ws"
            (ws2 / "code").mkdir(parents=True)
            (ws2 / "code/train.py").write_text('print(\'{"val_acc": 0.65}\')\n', encoding="utf-8")
            from tests.question_fixture import reviewed
            reviewed(ws2)
            p_block = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools/research_orchestrator.py"),
                    "-w",
                    str(ws2),
                    "--level",
                    "1",
                    "--idea",
                    "Test hypothesis",
                    "--train-cmd",
                    f"{sys.executable} code/train.py",
                    "--baseline-value",
                    "0.80",
                    "--metric-name",
                    "val_acc",
                    "--direction",
                    "higher",
                    "--refine-rounds",
                    "2",
                    "--provider",
                    "offline",
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_block.returncode, 2, msg=p_block.stdout + p_block.stderr)
            out_j = json.loads(p_block.stdout)
            self.assertEqual(out_j["status"], "needs_theory_revision")
            state = json.loads((ws2 / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["stages"]["refine_until_beats_baseline"]["status"], "blocked")
            self.assertEqual(state["stages"]["draft"]["status"], "pending")

            # CLI ./veriloop refine exits 0 when method beats baseline
            ws3 = Path(td) / "cli_win"
            (ws3 / "code").mkdir(parents=True)
            (ws3 / "code/win.py").write_text('print(\'{"val_acc": 0.91}\')\n', encoding="utf-8")
            p_win = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "veriloop"),
                    "refine",
                    "-w",
                    str(ws3),
                    "--method-cmd",
                    f"{sys.executable} code/win.py",
                    "--baseline-value",
                    "0.80",
                    "--metric-name",
                    "val_acc",
                    "--direction",
                    "higher",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_win.returncode, 0, msg=p_win.stdout + p_win.stderr)
            self.assertIn("THEORY_EXP_LOOP: BEAT_BASELINE", p_win.stdout)


if __name__ == "__main__":
    unittest.main()
