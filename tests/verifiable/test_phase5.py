"""Portable checks for the fixed replay. Real isolation requires Linux Bubblewrap."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from eval.phase5 import replay, worker


class TestPhase5(unittest.TestCase):
    def test_projection(self):
        csv = b"id,sequence,label\nx,a b,1\n"
        self.assertEqual(replay.prepare(csv, True), [["a", "1"]])
        self.assertEqual(replay.prepare(csv, False), [["x", "a"]])
        self.assertEqual(replay.prepare(csv.replace(b",1", b",0"), False), [["x", "a"]])

    def test_tie_and_fallback(self):
        model = worker.fit([["x", "0"], ["x", "1"], ["z", "1"]])
        self.assertEqual(model["tokens"]["x"], ["0", "0.500000000000"])
        self.assertEqual(
            worker.predict(model, [["1", "new"]]),
            b"id,prediction,score_1\r\n1,1,0.666666666667\r\n",
        )

    def test_changed_file(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "train.csv"
            p.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                replay.pinned(p, replay.sha(b"original"))

    def test_sandbox_failure_does_not_retry_locally(self):
        with patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 1, b"", b"no namespace"),
        ) as launch:
            with self.assertRaisesRegex(ValueError, "no namespace"):
                replay.run("pass", "fit", [])
            launch.assert_called_once()
            self.assertIn("--unshare-all", launch.call_args.args[0])
            self.assertEqual(launch.call_args.kwargs["env"], {})

    def test_prediction_mismatch(self):
        read = replay.pinned

        def fake_input(path, digest):
            if "external" in path.parts:
                return b"token_0,label\n" + b"a,0\n" * 200
            return read(path, digest)

        with (
            patch.object(replay, "pinned", side_effect=fake_input),
            patch.object(replay, "run", side_effect=[(b"{}", {}), (b"wrong", {})]),
        ):
            with self.assertRaisesRegex(ValueError, "prediction mismatch"):
                replay.replay()

    def test_receipts_match_reference(self):
        receipt = json.loads((replay.HERE / "receipts.json").read_bytes())
        config = replay.pinned(
            replay.HERE / "protocol.json", receipt["protocol_sha256"]
        )
        pins = json.loads(config)["sha256"]
        replay.pinned(replay.HERE / "worker.py", pins["worker"])
        replay.pinned(replay.HERE / "replay.py", pins["runner"])
        targets = json.loads(
            replay.pinned(
                replay.ROOT / "eval/phase4/classification.json", pins["reference"]
            )
        )
        expected = {
            (k, r["id"]): r["predictions_sha256"]
            for k, rows in targets.items()
            for r in rows
        }
        rows = receipt["receipts"]
        self.assertEqual(len(rows), 40)
        self.assertEqual(sum(r["test_rows"] for r in rows), 24000)
        self.assertEqual(
            {(r["suite"], r["id"]): r["predict"]["output_sha256"] for r in rows},
            expected,
        )
