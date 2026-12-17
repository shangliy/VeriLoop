import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import ci_replay, source_audit
from tools.evidence_binding import digest
from eval.workflow_comparison.compare import summarize, NAMES
from veriloop_write.core import export_manifest_from_workspace

ROOT = Path(__file__).resolve().parents[2]


class TestHandoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)
        shutil.copytree(ROOT / "examples/research-handoff", self.ws, dirs_exist_ok=True)
        self.spec = self.ws / source_audit.SPEC
        self.source = self.ws / "source.txt"
        self.report = self.ws / "report.md"
        self.data = json.loads(self.spec.read_text())
        self.claim = self.data["claims"][0]

    def cli(self, *args, rc=0):
        p = subprocess.run(
            [str(ROOT / "veriloop"), *args, "-w", str(self.ws)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        return p.stdout

    def test_handoff_patch(self):
        record = [
            "passport",
            "record",
            "--material",
            "report.md",
            "--question",
            "q",
            "--decision",
            "d",
            "--unknown",
            "u",
            "--next",
            "n",
            "--stop",
            "s",
        ]
        head = json.loads(self.cli(*record))["head"]
        patch = [
            "revision-patch",
            "--file",
            "report.md",
            "--sha256",
            self.data["report_sha256"],
            "--old",
            "Example study",
            "--new",
            "Short report",
            "--reason",
            "title",
        ]
        before = self.report.read_bytes()
        self.cli(*patch)
        self.assertEqual(before, self.report.read_bytes())
        applied = json.loads(self.cli(*patch, "--apply"))
        self.assertTrue((self.ws / applied["receipt"]).is_file())
        self.assertEqual(
            self.report.read_bytes(), before.replace(b"Example study", b"Short report")
        )
        self.cli(*patch, "--apply", rc=2)
        self.cli("source-audit", rc=2)
        status = json.loads(self.cli("passport", "status", rc=2))
        self.assertTrue(status["stale"])
        self.assertEqual(status["head"], head)
        self.cli(*record, rc=2)
        self.data["report_sha256"] = digest(self.report.read_bytes())
        self.spec.write_text(json.dumps(self.data))
        self.assertEqual(
            json.loads(self.cli(*record, "--previous", head))["revisions"], 2
        )
        book = self.ws / "passport.json"
        book.write_text(
            book.read_text().replace('"question": "q"', '"question": "other"')
        )
        self.cli("passport", "status", rc=2)

    def test_review_and_contradiction(self):
        self.claim.update(
            relation="supports", reviewer="test", rationale="same observation"
        )
        for replacement, decision in [
            ("increased", "PASS"),
            ("decreased", "REVIEW"),
            ("did not increase", "REVIEW"),
            ("always increased", "REVIEW"),
            ("increased by 0.900", "REVIEW"),
        ]:
            text = self.claim["quote"].replace("increased", replacement)
            self.report.write_text("# Example\n\n" + text + "\n")
            self.data["report_sha256"] = digest(self.report.read_bytes())
            self.claim["text"] = text
            self.spec.write_text(json.dumps(self.data))
            self.assertEqual(source_audit.verify(self.ws)["decision"], decision)
        self.claim["relation"] = "contradicts"
        self.spec.write_text(json.dumps(self.data))
        self.cli("source-audit", rc=2)

    def test_reject_self_source_and_unknowns(self):
        for changes in (
            dict(source="report.md"),
            dict(source="../file"),
            dict(source_line=1),
            dict(relation="invented"),
        ):
            item = dict(self.claim, **changes)
            self.spec.write_text(json.dumps(dict(self.data, claims=[item])))
            self.assertEqual(source_audit.verify(self.ws)["decision"], "BLOCK")
        self.spec.write_text(
            json.dumps(dict(self.data, claims=[self.claim, self.claim]))
        )
        self.cli("source-audit", rc=2)

    def test_real_gate_and_stale_export(self):
        cmd = [str(ROOT / "veriloop"), "claims", "-w", str(self.ws)]
        for args in [
            [
                "add",
                "C1",
                "--text",
                self.claim["text"],
                "--metric",
                "score",
                "--seeds",
                "3",
                "--no-require-ci",
                "--kill",
                "missing",
            ],
            [
                "evidence",
                "C1",
                "--log",
                "source.txt",
                "--selected-on",
                "valid",
                "--seeds",
                "3",
                "--changes",
                "1",
            ],
            ["status", "C1", "supported", "--by", "reviewer"],
        ]:
            subprocess.run(cmd + args, capture_output=True, text=True, check=True)
        gate = [
            "gate",
            "--report",
            "report.md",
            "--logs",
            "source.txt",
            "--out-json",
            "audits/veriloop_gate.json",
        ]
        self.cli(*gate)
        self.assertEqual(
            export_manifest_from_workspace(self.ws)["source_audit_sha256"],
            digest(self.spec.read_bytes()),
        )
        self.source.write_text(self.source.read_text() + "changed\n")
        self.assertEqual(
            export_manifest_from_workspace(self.ws)["veriloop_gate"], "UNVERIFIED"
        )
        self.cli(*gate, rc=2)
        self.source.write_text(self.source.read_text().removesuffix("changed\n"))
        self.claim["relation"] = "uncertain"
        self.spec.write_text(json.dumps(self.data))
        self.cli(*gate, rc=1)
        self.spec.unlink()
        self.cli(*gate, "--require-source-audit", rc=2)


class TestWorkflowResults(unittest.TestCase):
    def test_match(self):
        data = json.loads((ROOT / "eval/workflow_comparison/results.json").read_text())
        self.assertEqual(len(data["tasks"]), 20)
        for name in NAMES:
            rows = [task[name] for task in data["tasks"].values()]
            self.assertEqual(summarize(rows), data["summary"][name])

    def test_independent_replay(self):
        actual = json.loads((ROOT / "eval/independent/local-replay.json").read_text())[
            "replay"
        ]
        original = json.loads((ROOT / "eval/phase5/receipts.json").read_text())
        ci_replay.compare(actual, original)
        changed = copy.deepcopy(actual)
        changed["receipts"][0]["test_rows"] += 1
        with self.assertRaises(ValueError):
            ci_replay.compare(changed, original)
