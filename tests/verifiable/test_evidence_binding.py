"""Regression tests for Phase 2 evidence contracts. No network or model calls."""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval.compare_evidence_binding import compare  # noqa: E402
from tools import evidence_binding as eb  # noqa: E402
from veriloop_write.core import export_manifest_from_workspace  # noqa: E402


class TestBinding(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)
        shutil.copytree(ROOT / "examples/evidence-binding", self.ws, dirs_exist_ok=True)
        self.report = self.ws / "report.md"
        self.spec = self.ws / eb.SPEC
        self.lock = self.ws / eb.LOCK
        self.source = self.ws / "results.csv"

    def cli(self, *args, rc=0):
        command = [sys.executable, str(ROOT / "veriloop"), *args, "-w", str(self.ws)]
        proc = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(proc.returncode, rc, proc.stdout + proc.stderr)
        return proc.stdout

    def test_lock_and_preview(self):
        original = self.lock.read_bytes()
        self.lock.unlink()
        result = json.loads(self.cli("evidence", "derive", "--json"))
        self.assertFalse(self.lock.exists())
        self.assertEqual(result["lines"], self.report.read_text().splitlines())
        self.assertEqual(
            [
                result["metrics"][k]["rendered"]
                for k in ("test", "low", "high", "gain", "relative")
            ],
            ["84.00%", "81.52%", "86.48%", "4.00 pp", "5.00%"],
        )
        self.cli("evidence", "bind")
        self.assertEqual(self.lock.read_bytes(), original)
        self.cli("evidence", "bind", rc=2)
        self.assertEqual(self.lock.read_bytes(), original)
        self.assertEqual(eb.verify(self.ws, self.report)[0]["decision"], "PASS")

    def test_mismatch_and_coverage(self):
        original = self.report.read_text()
        for text in [
            original.replace("Test", "Train"),
            original.replace("4.00 pp", "4.00%"),
            original.replace("84.00%", "84.0%"),
            original + original,
            "",
        ]:
            self.report.write_text(text)
            self.assertEqual(eb.verify(self.ws, self.report)[0]["decision"], "BLOCK")
        self.report.write_text(original + "Additional score 0.8300, change 17%.\n")
        data = json.loads(
            self.cli("evidence", "coverage", "--report", "report.md", "--json", rc=1)
        )
        self.assertEqual(data["coverage"], {"declared": 6, "verified": 6, "unbound": 2})
        self.assertEqual(data["decision"], "REVIEW")

    def test_exact_training_step(self):
        from tools.paper_bind import write_tfevents_scalars

        path = self.ws / "events.out.tfevents.test"
        tag = "veriloop/candidate/toy/test/accuracy/fraction/1"
        write_tfevents_scalars(path, [(i, tag, i / 2000) for i in range(1, 2001)])
        rule = json.loads(self.spec.read_text())["metrics"]["test"]
        rule.update(source=path.name, seeds=[1], op="value")
        spec = {"version": 1, "metrics": {"test": rule}, "lines": ["Score {{test}}"]}
        self.spec.write_text(json.dumps(spec))
        self.lock.unlink()
        self.cli("evidence", "bind", rc=2)
        rule["step"] = 2000
        self.spec.write_text(json.dumps(spec))
        self.cli("evidence", "bind")
        self.report.write_text("Score 100.00%")
        self.cli("evidence", "verify", "--report", "report.md")
        self.report.write_text("Score 50.00%")
        self.cli("evidence", "verify", "--report", "report.md", rc=2)

    def test_latex_expansion(self):
        (self.ws / "paper.tex").write_text(r"\input{scores}")
        scores = self.ws / "scores.tex"
        scores.write_text(self.report.read_text().replace("%", r"\%"))
        self.cli("evidence", "verify", "--report", "paper.tex")
        scores.write_text(scores.read_text().replace("84.00", "94.12"))
        self.cli("evidence", "verify", "--report", "paper.tex", rc=2)

    def test_hash_drift(self):
        for path in [self.spec, self.source, self.lock]:
            orig = path.read_bytes()
            path.write_bytes(
                orig + b" " if path != self.lock else orig.replace(b"84.00%", b"87.00%")
            )
            self.assertEqual(eb.verify(self.ws, self.report)[0]["decision"], "BLOCK")
            path.write_bytes(orig)

    def test_invalid_selectors_and_rows(self):
        spec = json.loads(self.spec.read_text())
        for updates in [
            {"source": "../outside.csv"},
            {"source": "/outside.csv"},
            {"split": "missing"},
            {"seeds": [1, 1]},
            {"seeds": []},
            {"seeds": [99]},
            {"op": "eval"},
            {"decimals": -2},
            {"dataset": "other"},
            {"display": "pp"},
        ]:
            obj = json.loads(self.spec.read_text())
            obj["metrics"]["test"].update(updates)
            self.spec.write_text(json.dumps(obj))
            with (
                self.subTest(updates=updates),
                self.assertRaises((KeyError, ValueError)),
            ):
                eb.build(self.ws)
            self.spec.write_text(json.dumps(spec))
        raw = self.source.read_bytes()
        for data in (
            raw + raw.splitlines(True)[1],
            raw.replace(b"0.8300", b"NaN"),
            raw.replace(b",value", b",metric"),
        ):
            self.source.write_bytes(data)
            with self.assertRaises(ValueError):
                eb.build(self.ws)
        self.spec.write_text('{"version":1,"version":1}')
        self.cli("evidence", "derive", rc=2)

    def test_json_and_jsonl(self):
        with self.source.open() as fh:
            rows = list(csv.DictReader(fh))
        for row in rows:
            row["seed"] = int(row["seed"])
            row["value"] = float(row["value"])
        for path, data in [
            ("runs.json", json.dumps(rows)),
            ("runs.jsonl", "\n".join(map(json.dumps, rows))),
        ]:
            (self.ws / path).write_text(data)
            spec = json.loads(self.spec.read_text())
            for rule in spec["metrics"].values():
                if "source" in rule:
                    rule["source"] = path
            self.spec.write_text(json.dumps(spec))
            self.assertEqual(
                eb.render(eb.build(self.ws)), self.report.read_text().splitlines()
            )

    def test_stats(self):
        values = list(map(Decimal, ["1", "2", "3"]))
        for op, want in [("mean", 2), ("median", 2), ("std", 1)]:
            self.assertEqual(eb.statistic(op, values), want)
        self.assertAlmostEqual(float(eb.statistic("se", values)), 1 / (3**0.5))
        self.assertEqual(eb.compare("speedup", Decimal(2), Decimal(4), "s"), (2, "x"))
        self.assertEqual(
            eb.compare("cost_reduction", Decimal(2), Decimal(4), "USD"), (50, "percent")
        )
        with self.assertRaises(ValueError):
            eb.statistic("ci_low", values[:1])
        with self.assertRaises(ValueError):
            eb.compare("relative_change", Decimal(1), Decimal(0), "fraction")

    def create_claims(self, seeds="3"):
        claims = [
            sys.executable,
            str(ROOT / "skills/research-loop/scripts/claims.py"),
            "-w",
            str(self.ws),
        ]
        for args in [
            [
                "add",
                "C1",
                "--text",
                "Test accuracy",
                "--metric",
                "accuracy",
                "--seeds",
                seeds,
                "--no-require-ci",
                "--kill",
                "missing",
            ],
            [
                "evidence",
                "C1",
                "--log",
                "results.csv",
                "--selected-on",
                "valid",
                "--seeds",
                seeds,
                "--changes",
                "1",
            ],
            ["status", "C1", "supported", "--by", "reviewer"],
        ]:
            subprocess.run(claims + args, check=True)

    def test_gate_export_and_removal(self):
        self.create_claims()
        gate = [
            "gate",
            "--logs",
            "results.csv",
            "--report",
            "report.md",
            "--out-json",
            "audits/veriloop_gate.json",
        ]
        self.cli(*gate)
        data = export_manifest_from_workspace(self.ws)
        self.assertEqual(data["veriloop_gate"], "PASSED")
        self.assertEqual(
            data["evidence_lock_sha256"], eb.digest(self.lock.read_bytes())
        )
        self.assertEqual({m["id"]: m["value"] for m in data["metrics"]}["gain"], 4)
        original = self.spec.read_bytes()
        self.spec.write_bytes(original + b" ")
        self.assertEqual(
            export_manifest_from_workspace(self.ws)["veriloop_gate"], "UNVERIFIED"
        )
        self.spec.write_bytes(original)
        original = self.report.read_text()
        self.report.write_text(original + "Unbound score 0.8300\n")
        self.assertIn("REVIEW", self.cli(*gate, rc=1))
        self.assertEqual(
            export_manifest_from_workspace(self.ws)["veriloop_gate"], "UNVERIFIED"
        )
        self.report.write_text(original.replace("84.00", "94.12"))
        self.cli(*gate, rc=2)
        self.report.write_text(original)
        self.lock.unlink()
        self.cli(*gate, rc=2)
        self.spec.unlink()
        self.report.write_text("0.8300")
        self.cli(*gate, "--require-bindings", rc=2)

    def test_independent_gate(self):
        shutil.copytree(
            ROOT / "examples/classification-gate", self.ws, dirs_exist_ok=True
        )
        self.create_claims("2")
        dest = "audits/veriloop_gate.json"
        gate = [
            "gate",
            "--logs",
            "results.csv",
            "--report",
            "report.md",
            "--out-json",
            dest,
        ]
        config = self.ws / "recompute.json"
        original = config.read_bytes()

        def result():
            return json.loads((self.ws / dest).read_text())["checks"]["recompute"]

        def exported():
            return export_manifest_from_workspace(self.ws)

        self.cli(*gate, "--require-recompute")
        self.assertEqual(result()["decision"], "PASS")
        self.assertEqual(result()["runs"][0]["checked"]["accuracy"], "0.750000000000")
        self.assertEqual(exported()["recompute_sha256"], eb.digest(original))
        preds = self.ws / "pred-1.csv"
        saved = preds.read_bytes()
        preds.write_bytes(saved + b"\n")
        self.assertEqual(exported()["veriloop_gate"], "UNVERIFIED")
        self.cli(*gate, rc=2)
        preds.write_bytes(saved)
        spec = json.loads(original)
        for run in spec["runs"]:
            run["predictions"] = f"pred-{3 - run['seed']}.csv"
        config.write_text(json.dumps(spec))
        self.assertIn("recomputed", self.cli(*gate, rc=2))
        spec = json.loads(original)
        spec["runs"].pop()
        config.write_text(json.dumps(spec))
        self.assertIn("missing prediction runs", self.cli(*gate, rc=2))
        config.write_bytes(original)
        self.cli(*gate)
        config.unlink()
        self.assertEqual(exported()["veriloop_gate"], "UNVERIFIED")
        self.cli(*gate, "--require-recompute", rc=2)
        train = self.ws / "train.csv"
        for row, rc in [("t1,A,1", 1), ("a,H,1", 2)]:
            train.write_text("id,token,label\n" + row + "\n")
            spec = json.loads(original)
            spec["sha256"]["train.csv"] = eb.digest(train.read_bytes())
            config.write_text(json.dumps(spec))
            self.cli(*gate, rc=rc)
            self.assertEqual(result()["decision"], "REVIEW" if rc == 1 else "BLOCK")
            self.assertEqual(exported()["veriloop_gate"], "UNVERIFIED")

    def test_controlled_comparison(self):
        rows = compare()
        self.assertTrue(all(row["expected"] == row["binding"] for row in rows))
        self.assertEqual(
            [r["case"] for r in rows if r["trace"] != r["expected"]],
            [
                "wrong_split",
                "wrong_metric",
                "wrong_dataset",
                "wrong_seed",
                "wrong_experiment",
            ],
        )
