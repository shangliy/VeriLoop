import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
MDA_SCRIPT = ROOT / "skills/milestone-dual-audit/scripts/milestone_dual_audit.py"
VERILOOP_CLI = ROOT / "veriloop"
sys.path.insert(0, str(ROOT / "skills/research-loop/scripts"))
sys.path.insert(0, str(MDA_SCRIPT.parent))
import budget  # noqa: E402
import milestone_dual_audit as mda  # noqa: E402


class TestMilestoneDualAudit(unittest.TestCase):
    def _make_workspace(self, td: Path) -> tuple[Path, Path]:
        ws = td / "ws"
        ws.mkdir()
        (ws / "metrics.py").write_text("def score(): return 0.912\n", encoding="utf-8")
        (ws / "report.md").write_text("# Results\nScore is 0.912.\n", encoding="utf-8")
        return ws, ws / "out_audits"

    def test_dry_run_freezes_sha256_manifest_via_cli(self):
        with tempfile.TemporaryDirectory() as td:
            ws, out_dir = self._make_workspace(Path(td))
            r = subprocess.run(
                [
                    sys.executable, str(VERILOOP_CLI), "milestone-audit",
                    "--milestone", "M2-experiments",
                    "--workspace", str(ws),
                    "--artifacts", "metrics.py", "report.md",
                    "--out-dir", str(out_dir),
                    "--dry-run",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, f"dry-run failed: {r.stdout}\n{r.stderr}")
            self.assertIn("MILESTONE_DUAL_AUDIT DRY_RUN OK", r.stdout)
            manifests = list(out_dir.glob("*_manifest.json"))
            self.assertEqual(len(manifests), 1)
            data = json.loads(manifests[0].read_text(encoding="utf-8"))
            self.assertEqual(len(data["artifact_manifest"]), 2)
            for entry in data["artifact_manifest"]:
                self.assertEqual(len(entry["sha256"]), 64)

    def test_dual_mock_consensus_unique_and_conservative_block(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ws, out_dir = self._make_workspace(td_p)

            claude_mock = td_p / "claude.json"
            claude_mock.write_text(json.dumps({
                "overall_decision": "REVISE",
                "confidence": "high",
                "summary": "Headline metric is circular.",
                "claim_verdicts": [{"claim": "Zero leakage", "verdict": "unsupported", "reason": "tautology"}],
                "findings": [
                    {
                        "severity": "BLOCKER",
                        "category": "TAUTOLOGY",
                        "title": "Circular leakage metric",
                        "file_line": "metrics.py:1",
                        "evidence": "Tests config switch rather than detection",
                        "smallest_fix": "Replace with precision/recall against independent ground truth",
                    },
                    {
                        "severity": "MAJOR",
                        "category": "SELECTIVE_REPORTING",
                        "title": "Omitted bare baseline in prose",
                        "file_line": "report.md:2",
                        "evidence": "B0 omitted",
                        "smallest_fix": "Report B0 alongside B1 and B2",
                    },
                ],
                "next_actions": [{"priority": "P0", "action": "Freeze artifacts and re-evaluate", "done_criteria": "SHA-256 manifest committed"}],
                "checked_and_sound": ["metrics.py syntax"],
            }), encoding="utf-8")

            gemini_mock = td_p / "gemini.json"
            gemini_mock.write_text(json.dumps({
                "overall_decision": "BLOCK",
                "confidence": "high",
                "summary": "Tautological metric plus reproducibility gap.",
                "claim_verdicts": [{"claim": "Zero leakage", "verdict": "refuted", "reason": "always-block gets 0"}],
                "findings": [
                    {
                        "severity": "BLOCKER",
                        "category": "TAUTOLOGY",
                        "title": "Headline metric is true by construction",
                        "file_line": "metrics.py:1",
                        "evidence": "Always-block achieves 0%",
                        "smallest_fix": "Report clean yield and independent F1",
                    },
                    {
                        "severity": "MINOR",
                        "category": "REPRODUCIBILITY",
                        "title": "Missing raw run directory",
                        "file_line": "report.md:1",
                        "evidence": "eval_runs gitignored",
                        "smallest_fix": "Publish sanitized JSONLs",
                    },
                ],
                "next_actions": [],
                "checked_and_sound": ["report.md formatting"],
            }), encoding="utf-8")

            r = subprocess.run(
                [
                    sys.executable, str(MDA_SCRIPT),
                    "--milestone", "M3-draft",
                    "--workspace", str(ws),
                    "--artifacts", "metrics.py", "report.md",
                    "--claude-backend", "mock", "--mock-claude", str(claude_mock),
                    "--gemini-backend", "mock", "--mock-gemini", str(gemini_mock),
                    "--out-dir", str(out_dir),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 2, f"Expected hard block rc=2: {r.stdout}\n{r.stderr}")
            plans = list(out_dir.glob("*_action_plan.json"))
            self.assertEqual(len(plans), 1)
            plan = json.loads(plans[0].read_text(encoding="utf-8"))
            self.assertEqual(plan["merged_decision"], "BLOCK")
            self.assertEqual(plan["counts"]["consensus"], 1)
            self.assertEqual(plan["counts"]["claude_only"], 1)
            self.assertEqual(plan["counts"]["gemini_only"], 1)
            self.assertTrue(plan["reviewer_disagreement"])
            self.assertTrue(len(plan["revised_next_actions"]) >= 3)

    def test_sycophancy_override_blocks_approve_with_blocker(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ws, out_dir = self._make_workspace(td_p)

            syco_claude = td_p / "syco.json"
            syco_claude.write_text(json.dumps({
                "overall_decision": "APPROVE",
                "confidence": "medium",
                "summary": "Looks good overall despite one blocker.",
                "findings": [{
                    "severity": "BLOCKER",
                    "category": "FP_AS_RESULT",
                    "title": "Unit artifact reported as catch",
                    "file_line": "report.md:2",
                    "evidence": "Decimal vs percentage mismatch",
                    "smallest_fix": "Remove false catch claim",
                }],
            }), encoding="utf-8")

            clean_gemini = td_p / "clean.json"
            clean_gemini.write_text(json.dumps({
                "overall_decision": "APPROVE",
                "confidence": "high",
                "summary": "No issues found.",
                "findings": [],
            }), encoding="utf-8")

            r = subprocess.run(
                [
                    sys.executable, str(MDA_SCRIPT),
                    "--milestone", "M4-submission",
                    "--workspace", str(ws),
                    "--artifacts", "report.md",
                    "--claude-backend", "mock", "--mock-claude", str(syco_claude),
                    "--gemini-backend", "mock", "--mock-gemini", str(clean_gemini),
                    "--out-dir", str(out_dir),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 2)
            plan = json.loads(list(out_dir.glob("*_action_plan.json"))[0].read_text(encoding="utf-8"))
            self.assertTrue(plan["reviewers"]["claude"]["sycophancy_override"])
            self.assertEqual(plan["reviewers"]["claude"]["decision"], "BLOCK")
            self.assertEqual(plan["merged_decision"], "BLOCK")

    def test_both_approve_clean_returns_zero(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ws, out_dir = self._make_workspace(td_p)
            ok_json = td_p / "ok.json"
            ok_json.write_text(json.dumps({
                "overall_decision": "APPROVE",
                "confidence": "high",
                "summary": "All claims verified against frozen artifacts.",
                "findings": [],
                "checked_and_sound": ["metrics.py", "report.md"],
            }), encoding="utf-8")

            r = subprocess.run(
                [
                    sys.executable, str(MDA_SCRIPT),
                    "--milestone", "M1-plan",
                    "--workspace", str(ws),
                    "--artifacts", "metrics.py", "report.md",
                    "--claude-backend", "mock", "--mock-claude", str(ok_json),
                    "--gemini-backend", "mock", "--mock-gemini", str(ok_json),
                    "--out-dir", str(out_dir),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, f"Expected APPROVE rc=0: {r.stdout}\n{r.stderr}")
            plan = json.loads(list(out_dir.glob("*_action_plan.json"))[0].read_text(encoding="utf-8"))
            self.assertEqual(plan["merged_decision"], "APPROVE")
            self.assertTrue(plan["gate_passed"])

    def test_budget_circuit_breaker_and_claude_cli_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ws, out_dir = self._make_workspace(td_p)
            bf = td_p / "budget.json"
            budget.record_call(str(bf), "claude-cli", "opus", "milestone", "M1", 100, 50, default_limit=10.0, actual_cost_usd=10.0)
            ok_json = td_p / "ok.json"
            ok_json.write_text(json.dumps({"overall_decision": "APPROVE", "findings": []}), encoding="utf-8")
            r = subprocess.run(
                [
                    sys.executable, str(MDA_SCRIPT),
                    "--milestone", "M2-check",
                    "--workspace", str(ws),
                    "--artifacts", "report.md",
                    "--claude-backend", "mock", "--mock-claude", str(ok_json),
                    "--gemini-backend", "skip",
                    "--budget-file", str(bf),
                    "--budget-limit", "10.0",
                    "--out-dir", str(out_dir),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 1)
            self.assertIn("BUDGET_EXCEEDED", r.stderr)

            # invoke_claude_cli must use model-aware $5.00 cap for opus and fail closed on error_max_budget_usd
            err_proc = subprocess.CompletedProcess(
                args=["claude"], returncode=0,
                stdout=json.dumps({"subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 2.52}),
                stderr="",
            )
            with mock.patch.object(mda.subprocess, "run", return_value=err_proc) as mocked_run:
                with self.assertRaises(RuntimeError) as ctx:
                    mda.invoke_claude_cli("prompt", "opus", ws, 60)
            self.assertIn("error_max_budget_usd", str(ctx.exception))
            cmd = mocked_run.call_args[0][0]
            self.assertEqual(cmd[cmd.index("--max-budget-usd") + 1], "5.00")

            ok_proc = subprocess.CompletedProcess(
                args=["claude"], returncode=0,
                stdout=json.dumps({
                    "subtype": "success", "is_error": False, "result": '{"overall_decision": "APPROVE"}',
                    "total_cost_usd": 1.45, "usage": {"input_tokens": 500, "output_tokens": 120},
                }),
                stderr="",
            )
            with mock.patch.object(mda.subprocess, "run", return_value=ok_proc):
                raw, meta = mda.invoke_claude_cli("prompt", "opus", ws, 60, max_call_usd=4.5)
            self.assertIn("APPROVE", raw)
            self.assertAlmostEqual(meta["cost_usd"], 1.45, places=4)


class TestMilestoneLayer1AndSingleReviewer(unittest.TestCase):
    """Single-reviewer downgrade + deterministic Layer-1 checks (coverage, prereg chronology, degenerate outputs)."""

    APPROVE = {"overall_decision": "APPROVE", "summary": "ok", "findings": []}

    def _ws(self, td: Path) -> Path:
        ws = td / "ws"
        (ws / "out").mkdir(parents=True)
        (ws / "paper.tex").write_text("We report exp_a. Training had zero NaN/Inf.\n", encoding="utf-8")
        (ws / "out" / "exp_a.txt").write_text("EM=31.2 CI [+1.0%, +4.0%]\n", encoding="utf-8")
        (ws / "out" / "exp_a.json").write_text('{"em": 0.312}\n', encoding="utf-8")
        return ws

    def _run(self, ws: Path, out_dir: Path, artifacts: list[str], extra: list[str], mocks: dict) -> subprocess.CompletedProcess:
        cmd = [sys.executable, str(MDA_SCRIPT), "--milestone", "M4-t", "--workspace", str(ws),
               "--artifacts", *artifacts, "--out-dir", str(out_dir)]
        for kind in ("claude", "gemini"):
            if kind in mocks:
                cmd += [f"--{kind}-backend", "mock", f"--mock-{kind}", str(mocks[kind])]
            else:
                cmd += [f"--{kind}-backend", "skip"]
        return subprocess.run(cmd + extra, capture_output=True, text=True)

    def _mock(self, td: Path, name: str, obj: dict) -> Path:
        p = td / f"{name}.json"
        p.write_text(json.dumps(obj), encoding="utf-8")
        return p

    def test_single_reviewer_approve_is_downgraded(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ws = self._ws(td_p)
            ok = self._mock(td_p, "ok", self.APPROVE)
            r = self._run(ws, td_p / "o1", ["paper.tex"], [], {"claude": ok})
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("APPROVE_SINGLE", r.stdout)
            plan = json.loads(next((td_p / "o1").glob("*_action_plan.json")).read_text(encoding="utf-8"))
            self.assertTrue(plan["single_reviewer"])
            self.assertFalse(plan["gate_passed"])
            report = next((td_p / "o1").glob("*_report.md")).read_text(encoding="utf-8")
            self.assertIn("single reviewer", report)

            r2 = self._run(ws, td_p / "o2", ["paper.tex"], ["--allow-single-reviewer"], {"claude": ok})
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertIn("APPROVE_SINGLE", r2.stdout)

            r3 = self._run(ws, td_p / "o3", ["paper.tex"], [], {"claude": ok, "gemini": ok})
            self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
            self.assertIn("MILESTONE_DUAL_AUDIT: APPROVE (rc=0)", r3.stdout)

    def test_prompt_names_only_reviewers_that_run(self):
        with tempfile.TemporaryDirectory() as td:
            ws = self._ws(Path(td))
            man = mda.build_manifest(ws, [ws / "paper.tex"])
            single = mda.build_isolated_prompt("M", ws, man, "", "", 1000, 5000, reviewer_kinds=["claude"])
            self.assertIn("ONLY model auditor (Claude)", single)
            self.assertNotIn("Gemini) evaluating", single)
            dual = mda.build_isolated_prompt("M", ws, man, "", "", 1000, 5000, reviewer_kinds=["claude", "gemini"])
            self.assertIn("(Claude and Gemini)", dual)

    def test_degenerate_outputs_flagged_in_results_not_prose(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ws = self._ws(td_p)
            (ws / "out" / "bad.txt").write_text(
                "arm | P(c>=2)=  nan% | L/F%=  0.0% (0/0)\n"
                "ratio 95% boot CI [-698337.9%, 1305.2%]\n"
                "clean line [-5.0%, +7.5%] financial nanotech\n",
                encoding="utf-8",
            )
            man = mda.build_manifest(ws, [ws / "paper.tex", ws / "out" / "bad.txt", ws / "out" / "exp_a.txt"])
            f = mda.scan_degenerate_outputs(man)
            self.assertEqual(len(f), 1)
            self.assertEqual(f[0]["category"], "DEGENERATE_OUTPUT")
            self.assertEqual(f[0]["file_line"], "out/bad.txt:1")
            self.assertIn("(2 line(s))", f[0]["title"])
            self.assertIn("CI bound", f[0]["evidence"])

            ok = self._mock(td_p, "ok", self.APPROVE)
            r = self._run(ws, td_p / "o", ["paper.tex", "out/bad.txt"], [], {"claude": ok, "gemini": ok})
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("layer1=1", r.stdout)

    def test_result_coverage_groups_siblings_and_honors_ignore(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ws = self._ws(td_p)
            (ws / "out" / "exp_b").mkdir()
            (ws / "out" / "exp_b" / "s1.json").write_text("{}", encoding="utf-8")
            (ws / "out" / "exp_b.log").write_text("done\n", encoding="utf-8")
            (ws / "out" / "exp_c.txt").write_text("frozen\n", encoding="utf-8")
            man = mda.build_manifest(ws, [ws / "paper.tex", ws / "out" / "exp_c.txt"])
            f = mda.check_result_coverage(ws, man, ["out"], [])
            self.assertEqual(len(f), 1, f)  # exp_a named in paper, exp_c frozen, exp_b uncovered
            self.assertEqual(f[0]["category"], "UNREPORTED_RESULT")
            self.assertIn("`exp_b` (2 entries)", f[0]["title"])
            self.assertEqual(mda.check_result_coverage(ws, man, ["out"], ["exp_b*"]), [])

            ok = self._mock(td_p, "ok", self.APPROVE)
            r = self._run(ws, td_p / "o", ["paper.tex"], ["--coverage-dir", "out"], {"claude": ok, "gemini": ok})
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_prereg_chronology_against_git_first_commit(self):
        import os
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "repo"
            (ws / "out" / "late").mkdir(parents=True)
            (ws / "out" / "early").mkdir(parents=True)
            env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                       GIT_AUTHOR_DATE="2026-01-10T12:00:00Z", GIT_COMMITTER_DATE="2026-01-10T12:00:00Z")
            subprocess.run(["git", "init", "-q"], cwd=ws, check=True, env=env)
            (ws / "PREREG.md").write_text("locked\n", encoding="utf-8")
            subprocess.run(["git", "add", "PREREG.md"], cwd=ws, check=True, env=env)
            subprocess.run(["git", "commit", "-q", "-m", "prereg"], cwd=ws, check=True, env=env)
            commit_ts = 1768046400  # 2026-01-10T12:00:00Z
            late = ws / "out" / "late" / "r.json"
            late.write_text("{}", encoding="utf-8")
            os.utime(late, (commit_ts + 3600, commit_ts + 3600))
            early = ws / "out" / "early" / "r.json"
            early.write_text("{}", encoding="utf-8")
            os.utime(early, (commit_ts - 3600, commit_ts - 3600))
            (ws / "UNCOMMITTED.md").write_text("x\n", encoding="utf-8")

            f, notes = mda.check_prereg_chronology(ws, ["PREREG.md=out/late/*"])
            self.assertEqual(f, [])
            self.assertTrue(notes and notes[0].startswith("PREREG_OK PREREG.md"))

            f, _ = mda.check_prereg_chronology(ws, ["PREREG.md=out/early/*"])
            self.assertEqual(len(f), 1)
            self.assertEqual((f[0]["severity"], f[0]["category"]), ("BLOCKER", "PREREG_CHRONOLOGY"))
            self.assertIn("after outputs existed", f[0]["title"])

            f, _ = mda.check_prereg_chronology(ws, ["UNCOMMITTED.md=out/late/*"])
            self.assertEqual(len(f), 1)
            self.assertIn("not committed", f[0]["title"])

            with self.assertRaises(ValueError):
                mda.check_prereg_chronology(ws, ["PREREG.md"])
            with self.assertRaises(FileNotFoundError):
                mda.check_prereg_chronology(ws, ["PREREG.md=out/none/*"])


if __name__ == "__main__":
    unittest.main()
