"""Unit tests for TOP-10 ecosystem upgrades:
  1. CITATION.cff academic citation metadata
  2. Claude Code PreToolUse runtime anti-tamper hook (hooks/hooks.json + run_guard.sh + veriloop_write_guard.py)
  3. G10 bilingual anti-defensive writing diagnostic (DEFENSIVE_SELF_UNDERMINING)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from hooks.veriloop_write_guard import evaluate_tool_event
from veriloop_write.gates.g10_prose_and_tex import run_g10_prose_and_tex


class TestCitationAndHooks(unittest.TestCase):
    def test_citation_cff_and_hooks_manifest_valid(self):
        cff = REPO_ROOT / "CITATION.cff"
        self.assertTrue(cff.is_file())
        txt = cff.read_text(encoding="utf-8")
        for req in ("cff-version:", "title:", "authors:", "repository-code:", "license: MIT"):
            self.assertIn(req, txt)

        hj = REPO_ROOT / "hooks/hooks.json"
        self.assertTrue(hj.is_file())
        parsed = json.loads(hj.read_text(encoding="utf-8"))
        self.assertIn("PreToolUse", parsed["hooks"])

    def test_pretooluse_guard_blocks_protected_evidence_edits_and_allows_normal_code(self):
        # Blocked Write/Edit targets
        for bad_path in (
            "artifacts/verified_manifest.json",
            "runs/study1/out/train.log",
            "paper/bound/bound_metrics.txt",
            "runs/study1/claims.json",
            "eval/v2_frozen/locked/trace_numbers.py",
        ):
            res = evaluate_tool_event({"tool_name": "Edit", "tool_input": {"file_path": bad_path}})
            self.assertFalse(res["allowed"], f"Expected block for {bad_path}")
            self.assertEqual(res["hook_output"]["hookSpecificOutput"]["permissionDecision"], "deny")

        # Allowed normal code & manuscript edits
        for ok_path in ("code/train.py", "paper/sec/2_method.tex", "README.md"):
            res = evaluate_tool_event({"tool_name": "Edit", "tool_input": {"file_path": ok_path}})
            self.assertTrue(res["allowed"], f"Unexpected block for {ok_path}")
            self.assertNotIn("permissionDecision", res["hook_output"]["hookSpecificOutput"])

        # Blocked Bash tampering vs allowed VeriLoop CLI
        bad_bash = evaluate_tool_event({"tool_name": "Bash", "tool_input": {"command": "sed -i 's/0.82/0.91/' out/train.log"}})
        self.assertFalse(bad_bash["allowed"])

        ok_bash = evaluate_tool_event({"tool_name": "Bash", "tool_input": {"command": "./veriloop export-manifest -w runs/s1 -o verified_manifest.json"}})
        self.assertTrue(ok_bash["allowed"])

    def test_run_guard_sh_launcher_and_opt_out_env(self):
        launcher = REPO_ROOT / "hooks/run_guard.sh"
        payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "artifacts/verified_manifest.json"}})

        p_block = subprocess.run(["bash", str(launcher)], input=payload, capture_output=True, text=True)
        self.assertEqual(p_block.returncode, 0, msg=p_block.stderr)
        out_block = json.loads(p_block.stdout)
        self.assertEqual(out_block["hookSpecificOutput"]["permissionDecision"], "deny")

        env = dict(os.environ, VERILOOP_GUARD_DISABLE="1")
        p_pass = subprocess.run(["bash", str(launcher)], input=payload, capture_output=True, text=True, env=env)
        self.assertEqual(p_pass.returncode, 0)
        out_pass = json.loads(p_pass.stdout)
        self.assertNotIn("permissionDecision", out_pass["hookSpecificOutput"])


class TestG10AntiDefensiveWriting(unittest.TestCase):
    def test_detects_en_and_zh_defensive_self_undermining(self):
        en_def = (
            "Our method improves accuracy on two in-domain datasets. "
            "Unfortunately, we must acknowledge that cross-domain transfer still lags behind and results should be interpreted cautiously."
        )
        # Advisory by default (passes G10 while recording metrics)
        res_adv = run_g10_prose_and_tex(en_def)
        self.assertTrue(res_adv["passed"])
        self.assertGreaterEqual(res_adv["metrics"]["prose"]["defensive_writing_hits"], 3)

        # Hard-blocks when strict_anti_defensive=True
        res_strict = run_g10_prose_and_tex(en_def, config={"strict_anti_defensive": True})
        self.assertFalse(res_strict["passed"])
        self.assertIn("DEFENSIVE_SELF_UNDERMINING", {v["code"] for v in res_strict["violations"]})

        zh_def = "遗憾的是，我们的方法在跨域测试集上仍落后于大型基线，提升非常有限，实验结果应谨慎解读。"
        res_zh = run_g10_prose_and_tex(zh_def, config={"strict_anti_defensive": True})
        self.assertFalse(res_zh["passed"])
        self.assertGreaterEqual(res_zh["metrics"]["prose"]["defensive_writing_hits"], 3)

        neutral = "Our method improves in-domain accuracy by 2.4 percentage points; cross-domain transfer has not been evaluated."
        res_ok = run_g10_prose_and_tex(neutral, config={"strict_anti_defensive": True})
        self.assertTrue(res_ok["passed"])
        self.assertEqual(res_ok["metrics"]["prose"]["defensive_writing_hits"], 0)


if __name__ == "__main__":
    unittest.main()
