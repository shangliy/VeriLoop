"""Replay archived evidence without a model server or network."""

import json
from pathlib import Path
import tempfile
import unittest

from eval.phase8 import natural, recheck

HERE = Path(__file__).resolve().parents[2] / "eval/phase8"


class NaturalReplay(unittest.TestCase):
    def test_arithmetic_and_sensitivity(self):
        data = recheck.audit()
        self.assertEqual(data, json.loads((HERE / "recheck.json").read_text()))
        self.assertTrue(data["H05"]["segment_denominator"]["consistent"])
        self.assertFalse(data["H05"]["global_denominator"]["consistent"])
        self.assertEqual(data["C05"]["expected_millions"], "720.587")
        scores = data["majority_path_only"]["excluding_H05"]
        self.assertEqual((scores["l1"]["tp"], scores["l1"]["fn"]), (5, 1))

    def test_receipts(self):
        path = HERE / "natural.jsonl"
        self.assertEqual(
            natural.summarize(path), json.loads((HERE / "summary.json").read_text())
        )
        rows = path.read_text().splitlines()
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "copy"
            for altered in (rows[:-1], rows + [rows[0]], [rows[1]] + rows[1:]):
                p.write_text("\n".join(altered))
                with self.assertRaises(ValueError):
                    natural.summarize(p)
