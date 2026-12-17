import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.check_splits import audit

ROOT = Path(__file__).resolve().parents[2]
BASE = {
    "train": b"id,x,y,label\n01,a,b,0\n",
    "val": b"id,x,y,label\n1,b,c,1\n",
    "test": b"id,x,y,label\n2,d,e,1\n",
}


class TestSplits(unittest.TestCase):
    def test_global_and_local(self):
        self.assertEqual(audit(BASE, ["x", "y"], "global")["decision"], "PASS")
        data = {**BASE, "test": BASE["test"].replace(b"2,", b"01,")}
        self.assertEqual(audit(data, ["x", "y"], "global")["decision"], "BLOCK")
        local = audit(data, ["x", "y"], "local")
        self.assertEqual(local["decision"], "PASS")
        self.assertIsNone(local["pairs"]["train_test"]["shared_ids"])

    def test_overlap_and_counts(self):
        data = {**BASE, "test": b"id,x,y,label\n2,a,b,0\n3,a,b,1\n4,b,c,1\n"}
        result = audit(data, ["x", "y"], "global")
        self.assertEqual(result["decision"], "REVIEW")
        pair = result["pairs"]["train_test"]
        self.assertEqual(pair["shared_inputs"], 1)
        self.assertEqual(pair["right_rows_matched"], 2)
        self.assertEqual(pair["conflict_examples"], [(1, 2)])
        self.assertEqual(result["pairs"]["val_test"]["conflicting_inputs"], 0)

    def test_schema(self):
        for bad in (
            b"",
            BASE["train"] + b"01,x,y,1\n",
            b"id,x,x,label\n1,a,a,0\n",
            b"id,x,y,label\n2,,c,1\n",
        ):
            with self.assertRaises(ValueError):
                audit({**BASE, "train": bad}, ["x", "y"], "global")
        for cols in ([], ["label"], ["id"], ["z"], ["x", "x"]):
            with self.assertRaises(ValueError):
                audit(BASE, cols, "global")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as td:
            cmd = [
                str(ROOT / "veriloop"),
                "check-splits",
                "--features",
                "x",
                "y",
                "--id-scope",
                "global",
            ]
            for name, data in BASE.items():
                path = Path(td) / name
                path.write_bytes(data)
                cmd.extend(["--" + name, str(path)])
            for raw, rc in [
                (BASE["test"], 0),
                (BASE["test"].replace(b"d,e", b"a,b"), 1),
                (BASE["val"], 2),
            ]:
                (Path(td) / "test").write_bytes(raw)
                p = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(p.returncode, rc, p.stderr)
                self.assertEqual(
                    json.loads(p.stdout)["decision"], ["PASS", "REVIEW", "BLOCK"][rc]
                )

    def test_replay_counts(self):
        data = json.loads((ROOT / "eval/phase4/splits.json").read_text())
        for key, expected in [("sci", 360), ("spr", 428)]:
            rows = data[key]["rows"]
            self.assertEqual(len(rows), 20)
            self.assertEqual(
                sum(
                    r["original"]["pairs"]["train_test"]["right_rows_matched"]
                    for r in rows
                ),
                expected,
            )
            for r in rows:
                self.assertEqual(r["controls"]["copied_features"], "REVIEW")
                if key == "spr":
                    self.assertEqual(r["controls"]["copied_id"], "BLOCK")
