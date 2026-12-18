import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools import source_opinion as so
from eval.phase7 import compare

ROOT = Path(__file__).resolve().parents[2]


class TestOpinion(unittest.TestCase):
    def test_unresolved(self):
        valid = dict(
            prompt_eval_count=50, done_reason="stop", response='{"verdict":"PASS"}'
        )
        self.assertEqual(so.advice(valid), "NO_OBJECTION")
        for overrides in (
            dict(response='{"verdict":"PASS","verdict":"BLOCK"}'),
            dict(done_reason="length"),
            dict(prompt_eval_count=2048),
            dict(response=""),
        ):
            self.assertEqual(so.advice({**valid, **overrides}), "UNRESOLVED")

    def test_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            # Match the CLI when the temporary root is a symlink (macOS /var).
            ws = Path(td).resolve() / "ws"
            shutil.copytree(ROOT / "examples/research-handoff", ws)
            old = {p.name: p.read_bytes() for p in ws.iterdir()}
            answer = dict(
                prompt_eval_count=55, done_reason="stop", response='{"verdict":"BLOCK"}'
            )
            with (
                patch.object(
                    so,
                    "local",
                    return_value={"models": [{"name": "fixture", "digest": "abc"}]},
                ),
                patch.object(so, "infer", return_value=answer),
            ):
                result = so.opinions(ws, "fixture")
                self.assertEqual(result["entries"]["C1"]["opinion"], "REVIEW")
                self.assertEqual(so.audit(ws)["decision"], "PASS")
                self.assertEqual(old, {p.name: p.read_bytes() for p in ws.iterdir()})
                (ws / "source.txt").write_text("changed")
                with self.assertRaises(ValueError):
                    so.opinions(ws, "fixture")

    def test_receipts(self):
        base = ROOT / "eval/phase7"
        self.assertEqual(
            compare.summarize(base / "opinions.jsonl"),
            json.loads((base / "summary.json").read_text()),
        )

    def test_incomplete_receipts(self):
        for row in (
            None,
            {},
            {"done_reason": "stop"},
            {"done_reason": "stop", "prompt_eval_count": 1},
        ):
            self.assertEqual(so.advice(row), "UNRESOLVED")

    def test_wrong_model_and_incomplete_inference(self):
        for reply in (
            {"model": "other", "done": True},
            {"model": "fixture", "done": False},
        ):
            with patch.object(so, "local", return_value=reply):
                with self.assertRaises(ValueError):
                    so.infer("fixture", "source", "claim")

    def test_model_drift(self):
        tags = [
            {"models": [{"name": "fixture", "digest": d}]} for d in ("first", "second")
        ]
        with (
            patch.object(so, "local", side_effect=tags),
            patch.object(so, "infer", return_value={}),
        ):
            with self.assertRaisesRegex(ValueError, "model digest changed"):
                so.opinions(ROOT / "examples/research-handoff", "fixture")
