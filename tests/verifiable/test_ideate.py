"""Offline checks for the ideation workspace CLI."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[2] / "veriloop"


class TestIdeate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Path(tmp.name)
        self.cmd("init", "--question", "Which target?")
        self.path = self.w / "idea.json"
        self.card = json.loads(self.path.read_text())
        for key in (
            "comparison",
            "abstract_problem",
            "borrowed_mechanism",
            "transfer_limit",
            "strongest_objection",
            "kill_criterion",
            "baseline",
            "probe",
            "budget",
            "prior_lesson",
            "data_origin",
        ):
            self.card[key] = "test fixture " + key
        for i, paper in enumerate(self.card["papers"]):
            paper.update(dict.fromkeys(paper, "fixture"))
            paper["url"] = "https://example.org/" + str(i)
        self.card.update(
            scope="prospective",
            minimum_units=1,
            pass_probability=0.75,
            rival_predictions=["increases", "stays flat"],
            assessment=dict.fromkeys(self.card["assessment"], "fixture"),
            alternatives=[dict(question="Other target?", tradeoff="slower")],
        )
        self.data = self.w / "support.csv"
        self.data.write_text("unit,condition\na,x\na,y\nb,x\n")
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.card))

    def cmd(self, action, *args, rc=0):
        extra = [self.w] if action == "history" else ["-w", self.w]
        r = subprocess.run(
            [CLI, "ideate", action, *extra, *args], capture_output=True, text=True
        )
        self.assertEqual(r.returncode, rc, r.stderr + r.stdout)
        return json.loads(r.stdout or r.stderr)

    def observe(self):
        (self.w / "result").write_text("pilot failed")
        self.cmd(
            "record",
            "--outcome",
            "fail",
            "--evidence",
            "result",
            "--lesson",
            "weak signal",
        )

    def test_handoff_is_never_approval(self):
        self.cmd("init", rc=2)
        self.cmd("handoff", rc=2)
        self.cmd("freeze")
        self.cmd("freeze", rc=2)
        self.assertEqual(self.cmd("handoff")["decision"], "revise")
        self.cmd("handoff", rc=2)
        r = subprocess.run(
            [CLI, "research", "-w", self.w, "--check-question", "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("revise", r.stdout)
        self.assertIsNone(self.cmd("history")["brier"])
        self.observe()
        self.assertAlmostEqual(self.cmd("history")["brier"], 0.5625)
        self.cmd("history", self.w, rc=2)
        (self.w / "result").write_text("changed")
        self.cmd("history", rc=2)

    def test_replay_excluded(self):
        self.card["scope"] = "replay"
        self.save()
        self.cmd("freeze")
        self.cmd("handoff", rc=2)
        self.observe()
        self.assertEqual(self.cmd("history")["scored"], 0)

    def test_support_and_tampering(self):
        self.assertEqual(self.cmd("check")["support"]["eligible"], 1)
        self.card["minimum_units"] = 2
        self.save()
        self.cmd("freeze", rc=2)
        self.card["design"] = "single"
        self.save()
        self.cmd("freeze")
        self.data.write_text("unit,condition\na,x\nb,y\n")
        self.cmd("handoff", rc=2)

    def test_switch_bound(self):
        self.data.write_text("unit,condition,base,alternative\na,x,1,0\nb,y,0,1\n")
        self.card.update(design="switch", minimum_gain=0.6)
        self.save()
        result = self.cmd("check", rc=2)["support"]
        self.assertEqual(result["oracle_gain"], 0.5)
        self.assertEqual(result["always_gain"], 0)
        self.assertEqual(result["status"], "insufficient_headroom")
        self.cmd("freeze", rc=2)

    def test_bad_card(self):
        for k, v in [
            ("rival_predictions", ["same", "Same "]),
            ("pass_probability", True),
            ("papers", self.card["papers"][:1]),
            ("minimum_units", 0),
            ("scope", ""),
            ("support", "../bad.csv"),
            ("design", []),
        ]:
            old = self.card[k]
            self.card[k] = v
            self.save()
            self.cmd("check", rc=2)
            self.card[k] = old
        self.save()
        self.data.write_text("unit,condition\na,x\na,x\n")
        self.cmd("check", rc=2)
