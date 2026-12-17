import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.recompute_accuracy import verify

LABELS = b"id,label\n01,A\n1,B\n"
GUESSES = b"id,prediction\n1,B\n01,A\n"


class AccuracyTest(unittest.TestCase):
    def test_join_and_pin(self):
        result = verify(LABELS, GUESSES, "1.000", hashlib.sha256(LABELS).hexdigest())
        self.assertEqual(result["decision"], "PASS")
        self.assertEqual(result["correct"], 2)
        with self.assertRaises(ValueError):
            verify(LABELS, GUESSES, "1.000", "0" * 64)

    def test_reject_bad_rows(self):
        for data in [
            GUESSES + b"1,B\n",
            GUESSES.replace(b"01", b"2"),
            GUESSES.replace(b"01,A", b"01,"),
            GUESSES.replace(b"1,B\n", b""),
            b"id,prediction\n",
            GUESSES.replace(b"id,", b"id,id,"),
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                verify(LABELS, data, "1.00")

    def test_display_precision(self):
        labels = b"id,label\n" + b"".join(f"{i},A\n".encode() for i in range(8))
        preds = labels.replace(b"label", b"prediction").replace(b"7,A", b"7,B")
        self.assertEqual(verify(labels, preds, "0.88")["decision"], "PASS")
        self.assertEqual(verify(labels, preds, "0.880")["decision"], "BLOCK")
        for value in ("88%", "0.88e0", "NaN", "1.01", "0"):
            with self.assertRaises(ValueError):
                verify(labels, preds, value)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as td:
            labels = Path(td) / "labels.csv"
            preds = Path(td) / "pred.csv"
            labels.write_bytes(LABELS)
            preds.write_bytes(GUESSES)
            for claim, code in [("1.00", 0), ("0.50", 2)]:
                p = subprocess.run(
                    [
                        str(Path(__file__).resolve().parents[2] / "veriloop"),
                        "recompute-accuracy",
                        "--labels",
                        str(labels),
                        "--predictions",
                        str(preds),
                        "--claimed",
                        claim,
                    ],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(p.returncode, code, p.stderr)
                self.assertEqual(json.loads(p.stdout)["total"], 2)
