import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from eval.phase4.generalization import summarize
from tools.recompute_accuracy import by_overlap, stratify

ROOT = Path(__file__).resolve().parents[2]
TRAIN = b"x,y\na,b\na,b\n"
TEST = b"id,x,y,label\n01,a,b,0\n2,a,b,1\n3,a,c,0\n"
PRED = b"id,prediction\n3,1\n2,1\n01,0\n"


class TestGeneralization(unittest.TestCase):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as td:
            cmd = [
                str(ROOT / "veriloop"),
                "recompute-accuracy",
                "--features",
                "x",
                "y",
                "--claimed",
                "0.666667",
            ]
            for name, raw in [
                ("labels", TEST),
                ("predictions", PRED),
                ("train", TRAIN),
            ]:
                path = Path(td) / name
                path.write_bytes(raw)
                cmd.extend(["--" + name, str(path)])
            result = json.loads(subprocess.check_output(cmd))
            self.assertEqual(result["decision"], "PASS")
            data = result["overlap"]
            self.assertEqual(data["seen"]["correct"], 2)
            self.assertEqual(data["unseen"]["total"], 1)
            self.assertAlmostEqual(data["all_minus_unseen_pp"], 200 / 3)

    def test_empty_groups(self):
        seen = stratify([(True, False)])
        unseen = stratify([(False, True)])
        self.assertIsNone(seen["all_minus_unseen_pp"])
        self.assertIsNone(unseen["seen"]["accuracy"])
        self.assertEqual(unseen["all_minus_unseen_pp"], 0)
        group = summarize([seen, unseen])
        self.assertEqual(group["paired_tasks"], 0)
        self.assertIsNone(group["paired_macro"]["all"])

    def test_invalid_features(self):
        for cols in (["id"], ["label"], ["x", "x"], ["missing"]):
            with self.assertRaises(ValueError):
                by_overlap(TRAIN, TEST, PRED, cols)
        with self.assertRaises(ValueError):
            by_overlap(TRAIN, TEST, PRED.replace(b"01,", b"1,"), ["x"])

    def test_counts_and_weighting(self):
        groups = json.loads((ROOT / "eval/phase4/generalization.json").read_text())
        for suite, expected in [("sci", 360), ("spr", 428)]:
            for predictor in ("token", "global"):
                data = groups[suite][predictor]
                self.assertEqual(data, summarize(data["rows"]))
                self.assertEqual(data["paired_tasks"], 6)
                self.assertEqual(
                    sum(r["seen"]["total"] for r in data["rows"]), expected
                )
                for row in data["rows"]:
                    for k in ("correct", "total"):
                        self.assertEqual(
                            row["all"][k], row["seen"][k] + row["unseen"][k]
                        )
