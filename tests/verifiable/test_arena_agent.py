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
            (ws / "final_report.md").write_text("# Report\n\nExperiment results.\n", encoding="utf-8")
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


if __name__ == "__main__":
    unittest.main()
