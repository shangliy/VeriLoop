import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from eval.phase3 import replay


class Phase3(unittest.TestCase):
    def test_rates(self):
        self.assertIsNone(replay.rate(0, 0))
        self.assertAlmostEqual(replay.rate(0, 2)["wilson95"][1], 0.65762, 4)
        self.assertIsNone(
            replay.score([{"defect": True, "flag": False}], "flag")["precision"]
        )

    def test_distinguishable_pairs(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            for name, labels in {
                "a_train": "10",
                "a_val": "0001",
                "a_test": "0111",
                "b_train": "00",
                "b_val": "01",
                "b_test": "10",
            }.items():
                (ws / (name + ".csv")).write_text("label\n" + "\n".join(labels) + "\n")
            data = replay.external_pairs(
                replay.files_for(
                    ws, dict(train="_train.csv", val="_val.csv", test="_test.csv")
                )
            )
            self.assertEqual(data["eligible"], 1)
            self.assertEqual(data["rows"][0]["prediction"], "0")
            self.assertEqual(data["scores"]["report_swap"]["bind"]["tp"], 1)
            self.assertEqual(data["scores"]["source_swap"]["bind"]["fn"], 1)

    def test_published_denominators(self):
        locked = replay.HERE / "inputs.json"
        data = json.loads((replay.HERE / "results.json").read_text())
        self.assertEqual(
            data["manifest_sha256"], hashlib.sha256(locked.read_bytes()).hexdigest()
        )
        for group in data["external"].values():
            eligible = [r for r in group["rows"] if "excluded" not in r]
            self.assertEqual(len(eligible), group["eligible"])
            for case, scores in group["scores"].items():
                rows = [r[k] for r in eligible for k in ("clean", case)]
                for key, metrics in scores.items():
                    self.assertEqual(metrics, replay.score(rows, key))
        leakage = data["leakage"]
        self.assertEqual(len(leakage["rows"]), 10)
        for key, val in leakage["scores"].items():
            self.assertEqual(val, replay.score(leakage["rows"], key))
        historical = data["historical"]
        self.assertEqual(len(historical["ablation"]), 5)
        for track, metrics in historical["by_track"].items():
            rows = [
                r for r in historical["rows"] if track == "all" or r["track"] == track
            ]
            for key, val in metrics.items():
                self.assertEqual(val, replay.score(rows, key))
