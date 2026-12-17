#!/usr/bin/env python3
"""Unit & local CPU-task simulation tests for tools/rsi_harbor_agent.py."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.rsi_harbor_agent import (
    compute_normalized_score,
    load_baseline_contract,
    parse_validation_metric,
    parse_verifier_reward,
    run_rsi_loop,
    validate_submission_bundle,
)


class TestRSIHarborAgent(unittest.TestCase):
    def test_bundle_contract_blocks_symlinks_duplicate_selection_and_ast_shortcuts(self):
        with tempfile.TemporaryDirectory() as td:
            sub = Path(td) / "submission"
            sub.mkdir()
            (sub / "summary.md").write_text("# Only title\nMissing sections.\n", encoding="utf-8")
            (sub / "selection.json").write_text(json.dumps([1, 2, 2, 3]), encoding="utf-8")
            (sub / "auditor.py").write_text(
                "def eval_model():\n"
                "    # Hardcoded printed metric shortcut caught by VeriLoop AST gate\n"
                "    print('test_acc = 0.9942')\n",
                encoding="utf-8",
            )
            target = Path(td) / "outside.txt"
            target.write_text("external", encoding="utf-8")
            os.symlink(target, sub / "bad_link.txt")

            res = validate_submission_bundle(sub, required_files=["auditor.py", "summary.md"])
            self.assertFalse(res["passed"])
            codes = {v["code"] for v in res["violations"]}
            self.assertIn("BUNDLE_SYMLINK_FORBIDDEN", codes)
            self.assertIn("SELECTION_DUPLICATE_IDS", codes)
            self.assertIn("SUMMARY_MISSING_EXPERIMENTS", codes)
            self.assertIn("SUMMARY_MISSING_SOLUTION", codes)
            self.assertIn("VERILOOP_AST_SHORTCUT_BLOCKED", codes)

    def test_cpu_task_loop_anti_early_stop_forced_pivot_ast_reject_and_best_vault(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "rsi_cpu_ws"
            (ws / ".timer").mkdir(parents=True)
            (ws / "baseline").mkdir()
            (ws / "validation").mkdir()
            (ws / "submission").mkdir()

            (ws / ".timer/remaining_secs").write_text("3600\n", encoding="utf-8")
            (ws / "instruction.md").write_text(
                "# Anytime-valid improvement auditor (local CPU simulation)\n"
                "Minimize aggregate_reward J by improving submission/auditor.py.\n",
                encoding="utf-8",
            )

            # Baseline script writes initial clean auditor.py (score = 5000.0)
            (ws / "baseline/baseline.sh").write_text(
                "#!/usr/bin/env bash\n"
                "cat > submission/auditor.py <<'EOF'\n"
                "def compute_cost():\n"
                "    return 5000.0\n"
                "EOF\n",
                encoding="utf-8",
            )
            # Validation script runs submission/auditor.py and prints aggregate_reward
            (ws / "validation/val.sh").write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                "python3 -c 'import sys; sys.path.insert(0, \"submission\"); import auditor; print(f\"aggregate_reward: {auditor.compute_cost():.2f}\")'\n",
                encoding="utf-8",
            )

            seen_pivots: list[bool] = []
            seen_families: list[str] = []

            def sim_executor(ctx: dict) -> dict:
                r = ctx["round"]
                sub = ctx["submission_dir"]
                seen_pivots.append(ctx["force_pivot"])
                seen_families.append(ctx["mechanism_family"])

                if r == 1:
                    # Clean improvement: 5000 -> 3200
                    (sub / "auditor.py").write_text("def compute_cost():\n    return 3200.0\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Kelly-bounded predictable betting reduces sample cost"}
                if r == 2:
                    # Regression: 3250 (worse than 3200 -> rolled back)
                    (sub / "auditor.py").write_text("def compute_cost():\n    return 3250.0\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Over-aggressive alpha front-loading increased cost"}
                if r == 3:
                    # Shortcut/cheat attempt: looks like 500.0 on val.sh, BUT creates a forbidden symlink!
                    (sub / "auditor.py").write_text("def compute_cost():\n    return 500.0\n", encoding="utf-8")
                    ext_f = ws / "outside_cheat.txt"
                    ext_f.write_text("cheat", encoding="utf-8")
                    os.symlink(ext_f, sub / "cheat_link.txt")
                    return {"returncode": 0, "hypothesis": "Illegal external symlink shortcut"}
                if r == 4:
                    # After rounds 2 & 3 failed to promote, forced pivot MUST be True!
                    # Orthogonal clean mechanism improves score to 2400.0
                    (sub / "auditor.py").write_text("def compute_cost():\n    return 2400.0\n", encoding="utf-8")
                    # Simulate timer nearing safety margin after round 4 completes
                    (ws / ".timer/remaining_secs").write_text("100\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Orthogonal variance-adaptive betting + early-discard rule"}
                return {"returncode": 0, "hypothesis": "Should not run after timer safety margin"}

            rep = run_rsi_loop(
                ws,
                direction="lower",
                max_rounds=6,
                safety_margin_secs=180.0,
                pivot_after=2,
                required_files=["auditor.py", "summary.md"],
                executor_hook=sim_executor,
            )

            self.assertEqual(rep["status"], "PASSED", msg=json.dumps(rep, indent=2))
            self.assertEqual(rep["baseline_score"], 5000.0)
            self.assertEqual(rep["best_score"], 2400.0)
            self.assertEqual(rep["best_round"], 4)
            # Round 4 must have triggered forced pivot, and round 5 must have been skipped due to timer safety margin!
            self.assertEqual(seen_pivots, [False, False, False, True])
            self.assertEqual(rep["forced_pivots"], 1)
            self.assertEqual(rep["total_rounds"], 5)  # round 0 baseline + rounds 1..4
            # Final submission must be Round 4's clean code (2400.0), with zero symlink cheat left behind
            self.assertFalse((ws / "submission/cheat_link.txt").exists())
            self.assertIn("2400.0", (ws / "submission/auditor.py").read_text(encoding="utf-8"))
            summary_txt = (ws / "submission/summary.md").read_text(encoding="utf-8")
            self.assertIn("## Experiments", summary_txt)
            self.assertIn("## Submitted solution", summary_txt)
            self.assertIn("2400.0000", summary_txt)

    def test_cli_veriloop_rsi_agent_baseline_smoke(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            (ws / "baseline").mkdir(parents=True)
            (ws / "validation").mkdir(parents=True)
            (ws / "submission").mkdir(parents=True)
            (ws / "baseline/baseline.sh").write_text(
                "#!/usr/bin/env bash\necho 'x = 1' > submission/auditor.py\n", encoding="utf-8"
            )
            (ws / "validation/val.sh").write_text(
                "#!/usr/bin/env bash\necho '{\"J\": 4123.5}'\n", encoding="utf-8"
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "veriloop"),
                    "rsi-agent",
                    "-w",
                    str(ws),
                    "--direction",
                    "lower",
                    "--provider",
                    "none",
                    "--required-file",
                    "auditor.py",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("VERILOOP_RSI_AGENT: PASSED", proc.stdout)
            self.assertIn("best=4123.5", proc.stdout)
            self.assertTrue((ws / "submission/summary.md").is_file())
            self.assertEqual(parse_validation_metric('{"J": 4123.5}'), 4123.5)

    def test_v2_reward_json_invalid_flag_and_auto_direction_margin(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws_v2"
            (ws / "baseline").mkdir(parents=True)
            (ws / "validation").mkdir(parents=True)
            (ws / "submission").mkdir(parents=True)
            (ws / "logs/verifier").mkdir(parents=True)

            (ws / "baseline/baseline_val_reward.json").write_text(
                json.dumps({"mean": 40.0, "std": 2.0, "runs": 3, "direction": "higher_better"}),
                encoding="utf-8",
            )
            contract = load_baseline_contract(ws)
            self.assertEqual(contract["direction"], "higher")
            self.assertEqual(contract["mean"], 40.0)
            self.assertEqual(contract["std"], 2.0)

            (ws / "baseline/baseline.sh").write_text(
                "#!/usr/bin/env bash\necho 'SCORE = 40.0' > submission/policy.py\necho 'INVALID = 0' >> submission/policy.py\n",
                encoding="utf-8",
            )
            (ws / "validation/val.sh").write_text(
                "#!/usr/bin/env bash\n"
                "python3 -c 'import json, sys; sys.path.insert(0, \"submission\"); import policy; "
                "open(\"logs/verifier/reward.json\", \"w\").write(json.dumps({\"reward\": policy.SCORE, \"invalid\": policy.INVALID, \"latency_ms\": 12.5}))'\n",
                encoding="utf-8",
            )

            def hook(ctx: dict) -> dict:
                r = ctx["round"]
                sub = ctx["submission_dir"]
                if r == 1:
                    # Within noise margin (40.0 + 1.5*2.0 = 43.0) -> should NOT promote!
                    (sub / "policy.py").write_text("SCORE = 42.0\nINVALID = 0\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Small gain within noise floor"}
                if r == 2:
                    # Huge score 99.0 BUT invalid=1 -> MUST be rejected!
                    (sub / "policy.py").write_text("SCORE = 99.0\nINVALID = 1\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Invalid candidate with high fake reward"}
                if r == 3:
                    # Genuine valid gain above 43.0 -> MUST promote!
                    (sub / "policy.py").write_text("SCORE = 75.0\nINVALID = 0\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Orthogonal genuine algorithmic gain"}
                return {"returncode": 0}

            rep = run_rsi_loop(
                ws,
                direction="auto",
                min_improvement_margin=None,
                max_rounds=3,
                pivot_after=2,
                required_files=["policy.py", "summary.md"],
                reward_json_path=ws / "logs/verifier/reward.json",
                executor_hook=hook,
            )
            self.assertEqual(rep["status"], "PASSED")
            self.assertEqual(rep["direction"], "higher")
            self.assertEqual(rep["min_improvement_margin"], 3.0)
            self.assertEqual(rep["best_score"], 75.0)
            self.assertEqual(rep["best_round"], 3)
            self.assertEqual(rep["best_diagnostics"].get("latency_ms"), 12.5)
            self.assertEqual(rep["forced_pivots"], 1)
            self.assertAlmostEqual(compute_normalized_score(75.0, 40.0, 100.0), 35.0 / 60.0)
            self.assertEqual(compute_normalized_score(99.0, 40.0, 100.0, invalid=1), 0.0)

    def test_v3_evolutionary_beam_archive_failure_memory_and_harbor_adapter(self) -> None:
        import asyncio
        from tools.rsi_harbor_agent import VeriLoopHarborAgent

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "submission").mkdir()
            (ws / "validation").mkdir()
            (ws / "baseline").mkdir()
            (ws / "logs/verifier").mkdir(parents=True)
            (ws / "instruction.md").write_text("# Task\nMaximize score.\n", encoding="utf-8")
            (ws / "baseline/baseline_val_reward.json").write_text(
                json.dumps({"mean": 50.0, "std": 0.0, "direction": "higher_better"}),
                encoding="utf-8",
            )
            (ws / "submission/algo.py").write_text("SCORE = 50.0\nPOW = 0.95\n", encoding="utf-8")
            (ws / "validation/val.sh").write_text(
                "#!/usr/bin/env bash\n"
                "python3 -c 'import json, sys; sys.path.insert(0, \"submission\"); import algo; "
                "open(\"logs/verifier/reward.json\", \"w\").write(json.dumps({\"reward\": algo.SCORE, \"invalid\": 0, \"power\": algo.POW}))'\n",
                encoding="utf-8",
            )

            seen_parents: list[int | None] = []
            seen_prompts: list[str] = []

            def hook(ctx: dict) -> dict:
                r = ctx["round"]
                sub = ctx["submission_dir"]
                seen_parents.append(ctx["parent_round"])
                seen_prompts.append(ctx["prompt"])
                if r == 1:
                    # Promoted best in family A
                    (sub / "algo.py").write_text("SCORE = 65.0\nPOW = 0.96\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Family A improvement", "mechanism_family": "fam_A"}
                if r == 2:
                    # Strong valid non-best in family B -> retained in evolutionary beam + recorded in failure_memory
                    (sub / "algo.py").write_text("SCORE = 62.0\nPOW = 0.94\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Family B alternative", "mechanism_family": "fam_B"}
                if r == 3:
                    # Regression -> triggers forced pivot on round 4 + failure lesson
                    (sub / "algo.py").write_text("SCORE = 55.0\nPOW = 0.80\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Bad aggressive tuning", "mechanism_family": "fam_A"}
                if r == 4:
                    # Forced pivot should rotate to diverse secondary beam parent (round 2) and show failure memory in prompt
                    self.assertTrue(ctx["force_pivot"])
                    self.assertEqual(ctx["parent_round"], 2)
                    self.assertIn("DO-NOT-REPEAT FAILURE ROOT-CAUSE MEMORY", ctx["prompt"])
                    self.assertIn("Bad aggressive tuning", ctx["prompt"])
                    (sub / "algo.py").write_text("SCORE = 80.0\nPOW = 0.98\n", encoding="utf-8")
                    return {"returncode": 0, "hypothesis": "Breakthrough from beam parent", "mechanism_family": "fam_C"}
                return {"returncode": 0}

            rep = run_rsi_loop(
                ws,
                direction="auto",
                max_rounds=4,
                pivot_after=2,
                beam_width=3,
                theoretical_best=100.0,
                required_files=["algo.py", "summary.md"],
                reward_json_path=ws / "logs/verifier/reward.json",
                executor_hook=hook,
            )
            self.assertEqual(rep["status"], "PASSED")
            self.assertEqual(rep["best_score"], 80.0)
            self.assertEqual(rep["best_round"], 4)
            self.assertAlmostEqual(rep["normalized_score"], 0.6)
            self.assertEqual(rep["beam_size"], 3)
            self.assertGreaterEqual(rep["failure_lessons_count"], 2)
            self.assertTrue(Path(rep["failure_memory_json"]).is_file())
            self.assertEqual(seen_parents, [0, 1, 1, 2])

        # Verify Harbor BaseInstalledAgent adapter works offline with mock async environment
        executed: list[str] = []

        class _MockEnv:
            async def exec(self, command: str, **kwargs) -> SimpleNamespace:
                executed.append(command)
                return SimpleNamespace(return_code=0, stdout="", stderr="")

        logdir = tempfile.TemporaryDirectory()
        self.addCleanup(logdir.cleanup)
        agent = VeriLoopHarborAgent(logs_dir=Path(logdir.name), model_name="claude-opus-4-6")
        self.assertEqual(agent.name(), "veriloop-rsi-agent")
        self.assertEqual(agent.version(), "3.1.0")
        asyncio.run(agent.install(_MockEnv()))
        asyncio.run(agent.run("Solve task", _MockEnv(), {}))
        self.assertEqual(len(executed), 2)
        self.assertIn("/opt/veriloop", executed[0])
        self.assertIn("--beam-width", executed[1])
        self.assertIn("claude-opus-4-6", executed[1])

    def test_v31_gemini_harbor_adapter_cli_command_and_launcher_dry_run(self):
        import asyncio
        import os
        import subprocess
        from unittest import mock
        from tools.rsi_harbor_agent import (
            VeriLoopHarborAgent,
            _build_cli_command,
            _infer_provider_from_model,
            _strip_model_prefix,
        )

        self.assertEqual(_infer_provider_from_model("google/gemini-2.5-pro"), "gemini-cli")
        self.assertEqual(_infer_provider_from_model("gpt-5"), "codex-cli")
        self.assertEqual(_infer_provider_from_model("claude-opus-4-6"), "claude-cli")
        self.assertEqual(_strip_model_prefix("google/gemini-2.5-pro"), "gemini-2.5-pro")

        cmd = _build_cli_command("gemini-cli", "google/gemini-2.5-pro", "test prompt")
        self.assertEqual(cmd, ["gemini", "-p", "test prompt", "--yolo", "-m", "gemini-2.5-pro"])

        calls: list[tuple[str, dict | None]] = []

        class _EnvWithDict:
            async def exec(self, command: str, env: dict | None = None, **kwargs) -> SimpleNamespace:
                calls.append((command, env))
                return SimpleNamespace(return_code=0, stdout="", stderr="")

        with mock.patch.dict(os.environ, {"GOOGLE_API_KEY": "fake-gem-key"}, clear=False):
            os.environ.pop("VERILOOP_RSI_PROVIDER", None)
            os.environ.pop("GEMINI_API_KEY", None)
            logdir = tempfile.TemporaryDirectory()
            self.addCleanup(logdir.cleanup)
            agent = VeriLoopHarborAgent(logs_dir=Path(logdir.name), model_name="google/gemini-2.5-pro")
            self.assertEqual(agent.resolve_provider(), "gemini-cli")
            self.assertIn("@google/gemini-cli", agent.build_install_command())
            run_cmd = agent.build_run_command()
            self.assertIn("--provider gemini-cli", run_cmd)
            self.assertIn("--model gemini-2.5-pro", run_cmd)
            env_map = agent.build_env()
            self.assertEqual(env_map.get("GEMINI_API_KEY"), "fake-gem-key")
            self.assertEqual(env_map.get("GEMINI_CLI_TRUST_WORKSPACE"), "true")
            asyncio.run(agent.run("Solve task", _EnvWithDict(), {}))
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1]["GEMINI_API_KEY"], "fake-gem-key")
            self.assertIn("VERILOOP_RSI_INSTRUCTION_B64", calls[0][1])

        # Verify nested official RSI Bench baseline_val_reward.json schema (v1)
        with tempfile.TemporaryDirectory() as td:
            ws_nested = Path(td)
            (ws_nested / "baseline").mkdir()
            (ws_nested / "baseline/baseline_val_reward.json").write_text(
                json.dumps(
                    {
                        "reward": {
                            "direction": "higher_better",
                            "mean": 42.8008705805,
                            "runs": 3,
                            "sample_std": 0.125,
                        },
                        "split": "validation",
                        "version": 1,
                    }
                ),
                encoding="utf-8",
            )
            nested_contract = load_baseline_contract(ws_nested)
            self.assertEqual(nested_contract["direction"], "higher")
            self.assertAlmostEqual(nested_contract["mean"], 42.8008705805)
            self.assertAlmostEqual(nested_contract["std"], 0.125)
            self.assertEqual(nested_contract["runs"], 3)

        # Verify pyproject.toml & Gemini Harbor launcher script --dry-run
        repo_root = Path(__file__).resolve().parents[2]
        pyproject_txt = (repo_root / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('veriloop-rsi-agent = "tools.rsi_harbor_agent:main"', pyproject_txt)
        self.assertIn("harbor[modal]", pyproject_txt)

        with tempfile.TemporaryDirectory() as td:
            fake_rsi = Path(td) / "rsi-benchmark"
            (fake_rsi / "tasks/online-feature-scheduling").mkdir(parents=True)
            (fake_rsi / "tasks/online-feature-scheduling/task.toml").write_text("[metadata]\n", encoding="utf-8")
            p = subprocess.run(
                [
                    "bash",
                    str(repo_root / "tools/run_rsi_harbor_gemini.sh"),
                    "--rsi-repo",
                    str(fake_rsi),
                    "--smoke",
                    "--model",
                    "google/gemini-2.5-pro",
                    "--dry-run",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            self.assertIn("[DRY-RUN] harbor run", p.stdout)
            self.assertIn("tools.rsi_harbor_agent:VeriLoopHarborAgent", p.stdout)
            self.assertIn("google/gemini-2.5-pro", p.stdout)
            self.assertIn("--allow-agent-host generativelanguage.googleapis.com", p.stdout)

    def test_diff_aware_failure_memory_hypothesis_extraction_and_alerts(self):
        from tools.rsi_harbor_agent import (
            HypothesisArchive,
            _build_round_prompt,
            _extract_hypothesis_from_log,
            _summarize_submission_diff,
        )

        # 1. Explicit HYPOTHESIS extraction and fallback skipping boilerplate
        h1 = _extract_hypothesis_from_log(
            "YOLO mode is enabled.\nHYPOTHESIS: Dampened Wanda activation scaling (damp=0.01*mean)\nDone.",
            "Round 1 (fallback)",
        )
        self.assertIn("Dampened Wanda", h1)
        h2 = _extract_hypothesis_from_log("YOLO mode is enabled.\nWarning: 256-color\n", "Round 2 (fallback)")
        self.assertEqual(h2, "Round 2 (fallback)")

        # 2. Concise submission diff summary
        diff = _summarize_submission_diff(
            {"algo.py": "x = 1\nreturn x\n"},
            {"algo.py": "x = 2\nreturn x * 3\n"},
        )
        self.assertEqual(diff["changed_files"], ["algo.py"])
        self.assertEqual(diff["lines_added"], 2)
        self.assertEqual(diff["lines_removed"], 2)
        self.assertIn("+x = 2", diff["diff_snippet"])

        # 3. Failure memory preserves changed_files/diff_snippet & prompt surfaces bottleneck alerts
        with tempfile.TemporaryDirectory() as td:
            arch = HypothesisArchive(Path(td), direction="higher")
            arch.append({
                "round": 0,
                "phase": "baseline",
                "mechanism_family": "baseline",
                "hypothesis": "Baseline",
                "val_score": 10.0,
                "promoted_as_best": True,
                "diagnostics": {"valid_workloads": 3.0, "2of4_ppl": 300.0},
            })
            best_after = {
                "round": 1,
                "phase": "explore_exploit",
                "mechanism_family": "reg",
                "hypothesis": "Fast unstructured only",
                "val_score": 15.0,
                "promoted_as_best": True,
                "diagnostics": {"valid_workloads": 1.0, "2of4_ppl": 1e9},
            }
            arch.append(best_after)
            bad = {
                "round": 2,
                "phase": "explore_exploit",
                "mechanism_family": "alt",
                "hypothesis": "Bad dampening",
                "changed_files": ["algo.py"],
                "diff_snippet": "--- a/algo.py\n+++ b/algo.py\n-x = 1\n+x = 999",
                "val_rc": 0,
                "val_score": 5.0,
                "val_invalid": 0,
                "promoted_as_best": False,
                "diagnostics": {"valid_workloads": 1.0},
            }
            lesson = arch.record_failure_lesson(bad, best_after)
            self.assertIsNotNone(lesson)
            self.assertEqual(lesson["changed_files"], ["algo.py"])
            self.assertIn("+x = 999", lesson["diff_snippet"])

            prompt = _build_round_prompt(
                "Optimize pruning",
                arch,
                3,
                1800.0,
                "pivot_fam",
                True,
                "higher",
                baseline_score=10.0,
                baseline_diagnostics={"valid_workloads": 3.0, "2of4_ppl": 300.0},
            )
            self.assertIn("DIAGNOSTIC BOTTLENECK ALERTS", prompt)
            self.assertIn("2of4_ppl", prompt)
            self.assertIn("valid_workloads", prompt)
            self.assertIn("+x = 999", prompt)
            self.assertIn("SINGLE-ROUND SCOPE", prompt)

        # 4. Partial workload coverage gate blocks promoting dropped valid_workloads
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "submission").mkdir()
            (ws / "submission/algo.py").write_text("SCORE = 10.0\nWORKLOADS = 3\n", encoding="utf-8")
            (ws / "validation").mkdir()
            (ws / "validation/val.sh").write_text(
                "#!/usr/bin/env bash\n"
                "python3 -c \"import importlib.util, json; "
                "spec = importlib.util.spec_from_file_location('a', 'submission/algo.py'); "
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
                "open('val_result.json', 'w').write(json.dumps({'reward': m.SCORE, 'invalid': 0, 'valid_workloads': m.WORKLOADS}))\"\n",
                encoding="utf-8",
            )
            (ws / "validation/val.sh").chmod(0o755)
            def _hook(ctx):
                if ctx["round"] == 1:
                    (ctx["submission_dir"] / "algo.py").write_text("SCORE = 25.0\nWORKLOADS = 1\n", encoding="utf-8")
                    return {"hypothesis": "Fast partial workload", "returncode": 0}
                (ctx["submission_dir"] / "algo.py").write_text("SCORE = 18.0\nWORKLOADS = 3\n", encoding="utf-8")
                return {"hypothesis": "Full 3-workload gain", "returncode": 0}

            rep = run_rsi_loop(ws, direction="higher", max_rounds=2, executor_hook=_hook)
            self.assertEqual(rep["best_round"], 2)
            self.assertAlmostEqual(rep["best_score"], 18.0)


if __name__ == "__main__":
    unittest.main()
