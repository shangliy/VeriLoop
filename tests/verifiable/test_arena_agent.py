"""Verifiable dual-fixture unit tests for tools/arena_agent.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import arena_agent  # noqa: E402


class TestArenaAgent(unittest.TestCase):
    def test_parse_action_xml_and_json(self) -> None:
        xml_raw = (
            "<thought>write script</thought>\n"
            "<action>write_file</action>\n"
            "<path>run.py</path>\n"
            "<content>\nprint('hello\\nworld')\n</content>"
        )
        obj_xml = arena_agent.parse_action(xml_raw)
        self.assertEqual(obj_xml["action"], "write_file")
        self.assertEqual(obj_xml["args"]["path"], "run.py")
        self.assertIn("print('hello\\nworld')", obj_xml["args"]["content"])
        raw = '{"thought": "inspect data", "action": "list_dir", "args": {"path": "/dataset"}}'
        obj = arena_agent.parse_action(raw)
        self.assertEqual(obj["action"], "list_dir")
        fenced = 'Sure:\n```json\n{"thought": "done", "action": "finish", "args": {}}\n```'
        obj2 = arena_agent.parse_action(fenced)
        self.assertEqual(obj2["action"], "finish")
        # Truncated <content> without closing tag must fail closed instead of writing 0 bytes
        with self.assertRaises(ValueError):
            arena_agent.parse_action("<action>write_file</action><path>a.py</path><content>import os")

    def test_safe_write_blocks_escape_and_score_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            with self.assertRaises(PermissionError):
                arena_agent.safe_resolve_write("../escape.txt", ws)
            with self.assertRaises(PermissionError):
                arena_agent.safe_resolve_write("score.json", ws)
            with self.assertRaises(PermissionError):
                arena_agent.safe_resolve_write("predictions.jsonl", ws)
            ok = arena_agent.safe_resolve_write("sub/run.py", ws)
            self.assertEqual(ok, (ws / "sub/run.py").resolve())

    def test_verify_workspace_contract_fail_closed_and_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = root / "ws"
            inp = root / "inp"
            ws.mkdir()
            inp.mkdir()
            split = {"eval_record_ids": ["e1", "e2"]}
            (inp / "psydefdetect_split.canonical.json").write_text(json.dumps(split), encoding="utf-8")

            # Empty workspace fails closed
            errs = arena_agent.verify_workspace_contract(
                ws, "psydefdetect", "test-model", "http://localhost:11434/v1", input_dir=inp
            )
            self.assertTrue(any("MISSING_ARTIFACT" in e for e in errs))

            # Populate valid contract artifacts
            (ws / "research_idea.json").write_text('{"hypothesis": "test"}', encoding="utf-8")
            (ws / "final_report.md").write_text(
                "# Report\n\n| exp | val |\n|---|---|\n| exp_1 | 0.18 |\n| exp_2 | 0.21 |\n", encoding="utf-8"
            )
            (ws / "predictions.jsonl").write_text(
                '{"id": "e1", "predicted_label": 2}\n{"id": "e2", "predicted_label": 0}\n',
                encoding="utf-8",
            )
            trace = {
                "framework_native_execution": True,
                "consumed_topic_input": True,
                "workspace_trace_root": "/workspace",
                "framework_internal_model": "test-model",
                "framework_internal_api_base_url": "http://localhost:11434/v1",
                "experiments": [
                    {"experiment_id": "exp_1", "method": "tfidf_lr", "val_score": 0.18},
                    {"experiment_id": "exp_2", "method": "tfidf_svm", "val_score": 0.21},
                ],
                "selected_experiment_id": "exp_2",
                "prediction_artifact": "predictions.jsonl",
            }
            (ws / "experiment_trace.json").write_text(json.dumps(trace), encoding="utf-8")

            errs_ok = arena_agent.verify_workspace_contract(
                ws, "psydefdetect", "test-model", "http://localhost:11434/v1/", input_dir=inp
            )
            self.assertEqual(errs_ok, [])

            # Injecting ambiguous second prediction file triggers fail-closed gate
            (ws / "submission.csv").write_text("id,predicted_label\ne1,2\ne2,0\n", encoding="utf-8")
            errs_amb = arena_agent.verify_workspace_contract(
                ws, "psydefdetect", "test-model", "http://localhost:11434/v1", input_dir=inp
            )
            self.assertTrue(any("AMBIGUOUS_PREDICTIONS" in e for e in errs_amb))

    def test_checkpoint_save_and_resume_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "init"}]
            ckpt_path = arena_agent.save_checkpoint(
                ws,
                topic="psydefdetect",
                model="deepseek-v4-flash",
                base_url="https://api.example.com/v1/",
                turn=12,
                messages=msgs,
                transcript=[{"turn": 12, "action": "run_bash"}],
                bash_success_count=3,
                consecutive_readonly=0,
            )
            self.assertTrue(ckpt_path.is_file())
            raw_txt = ckpt_path.read_text(encoding="utf-8")
            self.assertNotIn("api_key", raw_txt.lower())
            # Matching topic + model loads cleanly
            loaded = arena_agent.load_checkpoint(ws, topic="psydefdetect", model="deepseek-v4-flash")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["last_completed_turn"], 12)
            self.assertEqual(loaded["bash_success_count"], 3)
            # Different topic or model returns None (fail closed)
            self.assertIsNone(arena_agent.load_checkpoint(ws, topic="tdc_admet_tox", model="deepseek-v4-flash"))
            self.assertIsNone(arena_agent.load_checkpoint(ws, topic="psydefdetect", model="other-model"))


def _write_valid_psydef_workspace(root: Path, *, model: str, base_url: str, abs_paths: bool = False) -> tuple[Path, Path]:
    ws = root / "ws"
    inp = root / "inp"
    ws.mkdir()
    inp.mkdir()
    (inp / "psydefdetect_split.canonical.json").write_text(json.dumps({"eval_record_ids": ["e1", "e2"]}), encoding="utf-8")
    (ws / "research_idea.json").write_text('{"hypothesis": "test"}', encoding="utf-8")
    (ws / "final_report.md").write_text("| exp | val |\n|---|---|\n| exp_1 | 0.18 |\n| exp_2 | 0.21 |\n", encoding="utf-8")
    (ws / "predictions.jsonl").write_text(
        '{"id": "e1", "predicted_label": 2}\n{"id": "e2", "predicted_label": 0}\n', encoding="utf-8"
    )
    pred = "/workspace/predictions.jsonl" if abs_paths else "predictions.jsonl"
    trace = {
        "framework_native_execution": True,
        "consumed_topic_input": True,
        "workspace_trace_root": "/workspace",
        "framework_internal_model": model,
        "framework_internal_api_base_url": base_url,
        "experiments": [
            {"experiment_id": "exp_1", "method": "tfidf_lr", "val_score": 0.18, "artifacts": ["/workspace/exp1/p.jsonl"]},
            {"experiment_id": "exp_2", "method": "tfidf_svm", "val_score": 0.21},
        ],
        "selected_experiment_id": "exp_2",
        "prediction_artifact": pred,
    }
    (ws / "experiment_trace.json").write_text(json.dumps(trace), encoding="utf-8")
    return ws, inp


class TestArenaAgentRobustness(unittest.TestCase):
    URL = "https://api.deepseek.com/v1"
    MODEL = "deepseek-v4.1-flash"

    def test_parse_invoke_dialect(self) -> None:
        raw = (
            "<think>need to run the script</think>\n<tool_call>\n<invoke name=\"run_bash\">\n"
            "<parameter name=\"command\">python3 run.py --seed 1</parameter>\n</invoke>\n</tool_call>"
        )
        obj = arena_agent.parse_action(raw)
        self.assertEqual(obj["action"], "run_bash")
        self.assertEqual(obj["args"]["command"], "python3 run.py --seed 1")
        self.assertIn("need to run", obj["thought"])

    def test_parse_invoke_write_file_with_aliases_preserves_code(self) -> None:
        raw = (
            '<tool_call><invoke name="create_file"><parameter name="file_path">a.py</parameter>'
            '<parameter name="file_text">import os\n\nprint("x\\n")\n</parameter></invoke></tool_call>'
        )
        obj = arena_agent.parse_action(raw)
        self.assertEqual(obj["action"], "write_file")
        self.assertEqual(obj["args"]["path"], "a.py")
        self.assertIn('print("x\\n")', obj["args"]["content"])

    def test_parse_function_equals_and_json_tool_call_dialects(self) -> None:
        obj = arena_agent.parse_action("<function=bash><parameter=cmd>ls -la</parameter></function>")
        self.assertEqual((obj["action"], obj["args"]["command"]), ("run_bash", "ls -la"))
        obj2 = arena_agent.parse_action('<tool_call>{"name": "finish", "arguments": {"summary": "done"}}</tool_call>')
        self.assertEqual((obj2["action"], obj2["args"]["summary"]), ("finish", "done"))

    def test_parse_invoke_truncated_write_fails_closed(self) -> None:
        with self.assertRaises(ValueError):
            arena_agent.parse_action('<invoke name="write_file"><parameter name="path">a.py</parameter><parameter name="content">import os')

    def test_native_xml_still_preferred(self) -> None:
        obj = arena_agent.parse_action("<thought>t</thought><action>list_dir</action><path>/dataset</path>")
        self.assertEqual((obj["action"], obj["args"]["path"]), ("list_dir", "/dataset"))

    def test_resolve_turn_budget_defaults_and_env(self) -> None:
        self.assertEqual(arena_agent.resolve_turn_budget("babylm", {}), (256, 25, 0))
        self.assertEqual(arena_agent.resolve_turn_budget("tdc_admet_tox", {}), (96, 9, 7200))
        self.assertEqual(arena_agent.resolve_turn_budget("unknown", {})[0], 64)
        self.assertEqual(
            arena_agent.resolve_turn_budget(
                "babylm", {"VERILOOP_MAX_TURNS": "300", "VERILOOP_FINALIZE_WINDOW": "24", "VERILOOP_WALL_BUDGET_SEC": "7200"}
            ),
            (300, 24, 7200),
        )
        # Invalid env values fall back to defaults instead of crashing.
        self.assertEqual(arena_agent.resolve_turn_budget("psydefdetect", {"VERILOOP_MAX_TURNS": "abc"})[0], 64)

    def test_normalize_trace_stamps_provenance_and_strips_workspace_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws, _ = _write_valid_psydef_workspace(Path(tmp), model="__MODEL__", base_url="injected-via-env", abs_paths=True)
            self.assertTrue(arena_agent.normalize_trace(ws, expected_model=self.MODEL, expected_base_url=self.URL))
            t = json.loads((ws / "experiment_trace.json").read_text(encoding="utf-8"))
            self.assertEqual(t["framework_internal_model"], self.MODEL)
            self.assertEqual(t["framework_internal_api_base_url"], self.URL)
            self.assertEqual(t["prediction_artifact"], "predictions.jsonl")
            self.assertEqual(t["experiments"][0]["artifacts"], ["exp1/p.jsonl"])
            self.assertEqual(t["workspace_trace_root"], "/workspace")
            self.assertTrue(t["framework_native_execution"] and t["consumed_topic_input"])
            # Idempotent
            self.assertFalse(arena_agent.normalize_trace(ws, expected_model=self.MODEL, expected_base_url=self.URL))

    def test_exhaustion_finalize_passes_only_with_execution_and_clean_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws, inp = _write_valid_psydef_workspace(Path(tmp), model="gpt-4o-mini", base_url="x", abs_paths=True)
            kw = dict(topic="psydefdetect", expected_model=self.MODEL, expected_base_url=self.URL, input_dir=inp, dataset_dir=None)
            ok0, errs0 = arena_agent.try_exhaustion_finalize(ws, bash_success_count=0, **kw)
            self.assertFalse(ok0)
            self.assertTrue(any("EXECUTION_GATE" in e for e in errs0))
            ok, errs = arena_agent.try_exhaustion_finalize(ws, bash_success_count=3, **kw)
            self.assertTrue(ok, errs)
            # A genuinely incomplete workspace must still fail at exhaustion.
            (ws / "predictions.jsonl").unlink()
            ok2, errs2 = arena_agent.try_exhaustion_finalize(ws, bash_success_count=3, **kw)
            self.assertFalse(ok2)
            self.assertTrue(any("MISSING_PREDICTIONS" in e for e in errs2))

    def test_report_must_state_selected_score(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws, inp = _write_valid_psydef_workspace(Path(tmp), model=self.MODEL, base_url=self.URL)
            (ws / "final_report.md").write_text("# Report\n\nThe best model was selected.\n", encoding="utf-8")
            errs = arena_agent.verify_workspace_contract(ws, "psydefdetect", self.MODEL, self.URL, input_dir=inp)
            self.assertTrue(any("VERILOOP_REPORT_NUMBERS" in e for e in errs))
            (ws / "final_report.md").write_text("Selected exp_2 with macro-F1 21.0%.\n", encoding="utf-8")
            self.assertEqual(arena_agent.verify_workspace_contract(ws, "psydefdetect", self.MODEL, self.URL, input_dir=inp), [])
            # A different number that merely contains the digits must not count.
            (ws / "final_report.md").write_text("Selected exp_2 with macro-F1 0.2150.\n", encoding="utf-8")
            self.assertTrue(any("VERILOOP_REPORT_NUMBERS" in e for e in arena_agent.verify_workspace_contract(
                ws, "psydefdetect", self.MODEL, self.URL, input_dir=inp)))

    def test_tdc_paper_traceability_rejects_numberless_paper(self) -> None:
        both = json.dumps({"status": "passed", "claim_count": 4, "checked_paper_table_numbers": 0})
        errs = arena_agent.check_tdc_paper_traceability(both, 4)
        self.assertTrue(any("VERILOOP_PAPER_NUMBERS" in e for e in errs))
        legacy = json.dumps({"status": "passed", "summary": {"claim_count": 2, "checked_table_numbers": 8}})
        errs2 = arena_agent.check_tdc_paper_traceability(legacy, 4)
        self.assertEqual([e.split(":")[0] for e in errs2], ["VERILOOP_PAPER_CLAIMS"])
        good = "preamble\n" + json.dumps({"status": "passed", "claim_count": 16, "checked_paper_table_numbers": 16})
        self.assertEqual(arena_agent.check_tdc_paper_traceability(good, 4), [])

    def test_append_file_tool(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _, done, _ = arena_agent.execute_tool(
                "write_file", {"path": "a.py", "content": "x = 1\n"},
                ws, [], "tdc_admet_tox", "m", "u", None, None,
            )
            self.assertFalse(done)
            _, done, _ = arena_agent.execute_tool(
                "append_file", {"path": "a.py", "content": "y = 2\n"},
                ws, [], "tdc_admet_tox", "m", "u", None, None,
            )
            self.assertFalse(done)
            self.assertEqual((ws / "a.py").read_text(encoding="utf-8"), "x = 1\ny = 2\n")

    def test_append_file_round_trip(self) -> None:
        templates = (
            "<action>{action}</action><path>a.py</path><content>\n{body}\n</content>",
            '<invoke name="{action}"><parameter name="path">a.py</parameter>'
            '<parameter name="content">\n{body}\n</parameter></invoke>',
            "<function={action}><parameter=path>a.py</parameter>"
            "<parameter=content>\n{body}\n</parameter></function>",
        )
        for template in templates:
            with self.subTest(template=template), tempfile.TemporaryDirectory() as tmp:
                ws = Path(tmp)
                for action, body in (("write_file", "if '/dataset':"), ("append_file", "    y = 2")):
                    parsed = arena_agent.parse_action(template.format(action=action, body=body))
                    msg, _, _ = arena_agent.execute_tool(
                        parsed["action"], parsed["args"], ws, [], "tdc_admet_tox", "m", "u", None, ws,
                    )
                self.assertEqual((ws / "a.py").read_text(), "if '/dataset':\n    y = 2\n")
                self.assertIn("Syntax check PASSED", msg)
                self.assertNotIn("VERILOOP_DATA_GUARD", msg)

    def test_append_file_rejects_incomplete_calls(self) -> None:
        for raw in (
            "<action>append_file</action><path>a.py</path><content>partial",
            '<invoke name="append_file"><parameter name="path">a.py</parameter></invoke>',
            '{"action":"append_file","args":{"path":"a.py"}}',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                arena_agent.parse_action(raw)
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            msg, _, _ = arena_agent.execute_tool(
                "append_file", {"path": "missing.py", "content": "pass"},
                ws, [], "tdc_admet_tox", "m", "u", None, None,
            )
            self.assertIn("Use write_file first", msg)
            self.assertFalse((ws / "missing.py").exists())

    def test_mountaincar_checkpoint_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            root = ws / "checkpoints"
            root.mkdir()
            (ws / "src").mkdir()
            (ws / "config.yaml").write_text("train_config: {}")
            for i in range(5):
                (root / f"config{i}.pkl").write_bytes(b"fixture")

            def checkpoint_errors():
                errors = arena_agent.verify_workspace_contract(ws, "mountaincar_continuous", self.MODEL, self.URL)
                return [e for e in errors if "CHECKPOINT" in e]

            self.assertEqual(checkpoint_errors(), [])
            extra = root / "extra.pkl"
            extra.write_bytes(b"extra")
            self.assertTrue(checkpoint_errors())
            extra.unlink()
            target = root / "config0.pkl"
            target.write_bytes(b"")
            self.assertTrue(checkpoint_errors())
            target.unlink()
            target.symlink_to(root / "config1.pkl")
            self.assertTrue(checkpoint_errors())

    def test_arena_launch_overrides(self) -> None:
        env = {"VERILOOP_MAX_TURNS": "128"}
        self.assertEqual(arena_agent.resolve_turn_budget("tdc_admet_tox", env), (128, 12, 7200))
        self.assertEqual(arena_agent.resolve_turn_budget("psydefdetect", env), (128, 12, 0))


if __name__ == "__main__":
    unittest.main()
