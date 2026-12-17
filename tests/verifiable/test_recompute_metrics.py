import json
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from tools.recompute_metrics import compute, verify

ROOT = Path(__file__).resolve().parents[2]
LABELS = b"id,label\na,0\nb,0\nc,0\nd,1\n"
PREDS = b"id,prediction,score_1\nd,1,0.6\nc,1,0.6\nb,0,0.3\na,0,0.1\n"


class TestMetrics(unittest.TestCase):
    def test_tied_ranks_and_prf(self):
        m, r = compute(LABELS, PREDS, ["0", "1"], "1")
        self.assertEqual(r["confusion_matrix"], [[2, 1], [0, 1]])
        self.assertEqual(m["auroc"], Fraction(5, 6))
        self.assertEqual(m["precision_binary"], Fraction(1, 2))
        self.assertEqual(m["recall_binary"], 1)
        self.assertEqual(m["f1_binary"], Fraction(2, 3))
        self.assertEqual(m["f1_micro"], Fraction(3, 4))
        self.assertEqual(m["f1_macro"], Fraction(11, 15))

    def test_positive_and_claims(self):
        result = verify(LABELS, PREDS, ["1", "0"], "0", ["f1_binary=0.667"])
        self.assertEqual(result["decision"], "BLOCK")
        self.assertEqual(result["checks"]["f1_binary"]["actual"], "0.800")
        self.assertNotIn("auroc", result["metrics"])
        for claims in [["auroc=0.833"], ["f1=0.700"], ["accuracy=0.75"] * 2]:
            with self.assertRaises(ValueError):
                verify(LABELS, PREDS, ["0", "1"], "0", claims)

    def test_undefined(self):
        r = verify(
            LABELS.replace(b"d,1", b"d,0"), PREDS, ["0", "1"], "1", ["auroc=0.5"]
        )
        self.assertIsNone(r["metrics"]["auroc"])
        self.assertEqual(r["decision"], "BLOCK")
        m, _ = compute(LABELS, PREDS.replace(b",1,", b",0,"), ["0", "1"], "1")
        self.assertIsNone(m["precision_macro"])
        self.assertEqual(m["f1_binary"], 0)

    def test_multiclass(self):
        r = verify(LABELS.replace(b"a,0", b"a,2"), PREDS, ["0", "1", "2"], None, [])
        self.assertEqual(r["confusion_matrix"], [[1, 1, 0], [0, 1, 0], [1, 0, 0]])
        self.assertEqual(r["decision"], "COMPUTED")
        self.assertNotIn("f1_binary", r["metrics"])

    def test_bad_data(self):
        for raw in [
            PREDS.replace(b"0.1", b"NaN"),
            PREDS.replace(b"d,1", b"d,3"),
            PREDS.replace(b"a,0", b"b,0"),
            PREDS.replace(b"d,", b"e,"),
        ]:
            with self.assertRaises(ValueError):
                compute(LABELS, raw, ["0", "1"], "1")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as td:
            y = Path(td) / "labels.csv"
            p = Path(td) / "preds.csv"
            y.write_bytes(LABELS)
            p.write_bytes(PREDS)
            cmd = [
                str(ROOT / "veriloop"),
                "recompute-metrics",
                "--labels",
                str(y),
                "--predictions",
                str(p),
                "--classes",
                "0",
                "1",
                "--positive",
                "1",
                "--claim",
                "auroc=0.833",
            ]
            for f1, rc in [("0.733", 0), ("0.750", 2)]:
                proc = subprocess.run(
                    cmd + ["--claim", "f1_macro=" + f1], capture_output=True, text=True
                )
                self.assertEqual(proc.returncode, rc, proc.stderr)
                self.assertTrue(json.loads(proc.stdout)["checks"]["auroc"]["matched"])
