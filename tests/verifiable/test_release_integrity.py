"""Offline checks for published evidence and fail-closed release behavior."""

import base64
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hooks.veriloop_write_guard import evaluate_tool_event
from tools.studio_server import make_handler
from tools.verifiable_gate import final_decision
from veriloop_write.gates.g8_fact_lock import _value_in_whitelist


class TestReleaseIntegrity(unittest.TestCase):
    def test_public_replay(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td)
            for name in ("eval", "skills/research-loop/scripts", "skills/milestone-dual-audit/scripts"):
                shutil.copytree(
                    ROOT / name,
                    target / name,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )
            frozen = target / "eval/v2_frozen"
            unseen = target / "eval/v2_unseen"
            raw = target / "fresh.jsonl"
            subprocess.run(
                [
                    sys.executable,
                    str(frozen / "run_v2_factorial.py"),
                    "--layer1-only",
                    "--out-jsonl",
                    str(raw),
                ],
                check=True,
            )
            summary = target / "fresh.json"
            subprocess.run(
                [
                    sys.executable,
                    str(frozen / "aggregate_v2.py"),
                    str(frozen / "results_factorial_v2.jsonl"),
                    str(raw),
                    "--json-out",
                    str(summary),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            self.assertEqual(
                json.loads(summary.read_text()),
                json.loads((frozen / "v2_summary.json").read_text()),
            )
            with (frozen / "ground_truth.csv").open() as fh:
                gt = list(csv.DictReader(fh))
            balance = json.loads((frozen / "corpus_manifest.json").read_text())[
                "balance"
            ]
            for family, prefix in [
                ("claude-haiku", "claude_haiku"),
                ("codex-cli", "codex"),
            ]:
                for label in ("clean", "defective"):
                    self.assertEqual(
                        balance[prefix + "_" + label],
                        sum(
                            row["executor_family"] == family
                            and row["ground_truth"] == label.upper()
                            for row in gt
                        ),
                    )
            # An ignored, unrelated local value must not change the published replay.
            case = next((unseen / "workspaces").glob("09b_*"))
            (case / "out/local.log").write_text("unrelated 0.00029")
            ablation = unseen / "v3_ablation_summary.json"
            expected = json.loads(ablation.read_text())
            ablation.unlink()
            subprocess.run(
                [sys.executable, str(unseen / "run_v3_ablation.py")], check=True
            )
            actual = json.loads(ablation.read_text())
            self.assertEqual(actual, expected)
            audit = json.loads((unseen / "unseen_audit_summary.json").read_text())
            self.assertEqual(
                audit["untraced_flags_total"], actual["locked_v2"]["number_fp"]
            )
            self.assertEqual(
                audit["completed_with_numeric_decimals"],
                actual["locked_v2"]["numeric_scenarios"],
            )
            with (unseen / "unseen_forensic_audit.csv").open() as fh:
                records = {r["scenario_id"]: r for r in csv.DictReader(fh)}
            for row in actual["per_scenario"]:
                human = records[row["scenario"]]
                self.assertEqual(int(human["traced_numbers"]), row["v2_traced"])
                self.assertEqual(int(human["untraced_count"]), row["v2_untraced"])

    def test_claims_default_and_legacy(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            for name in ["report.md", "run.txt"]:
                (ws / name).write_text("Accuracy 0.8123")
            args = [
                sys.executable,
                str(ROOT / "tools/verifiable_gate.py"),
                "-w",
                td,
                "--report",
                "report.md",
                "--logs",
                "run.txt",
                "--out-json",
                "result.json",
            ]
            self.assertEqual(subprocess.run(args).returncode, 2)
            legacy = [*args, "--allow-missing-claims"]
            self.assertEqual(subprocess.run(legacy).returncode, 0)
            self.assertIn(
                "skipped",
                json.loads((ws / "result.json").read_text())["checks"]["claims_ledger"],
            )
            for data in ['{"claims":{}}', "invalid"]:
                (ws / "claims.json").write_text(data)
                self.assertEqual(subprocess.run(legacy).returncode, 2)

    def test_final_decision(self):
        approve = '{"overall_decision":"APPROVE_SUPPORTED"}'
        block = '{"overall_decision":"BLOCK_UNSUPPORTED"}'
        self.assertEqual(
            final_decision(approve + "\n```json\n" + block + "\n```"),
            "BLOCK_UNSUPPORTED",
        )
        for text in [
            approve + "\ntruncated",
            '{"overall_decision":"UNKNOWN"}',
            '{"overall_decision":"BLOCK_UNSUPPORTED","overall_decision":"APPROVE_SUPPORTED"}',
        ]:
            self.assertIsNone(final_decision(text))

    def test_advisory_guard(self):
        for prefix in (
            "./veriloop sandbox",
            "python tools/sandbox_runner.py",
            "./veriloop claims",
        ):
            event = {
                "tool_name": "Bash",
                "tool_input": {"command": prefix + " -- rm claims.json"},
            }
            self.assertFalse(evaluate_tool_event(event)["allowed"])

    def test_precision(self):
        self.assertFalse(_value_in_whitelist(0.9, {0.9412}, True, "0.900"))
        self.assertTrue(_value_in_whitelist(0.941, {0.9412}, True, "0.941"))
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            script = ROOT / "skills/research-loop/scripts/trace_numbers.py"
            (ws / "train.log").write_text("train 0.9412")
            for name in ["copy.md", "copy.yml", "copy", "pipeline_events.jsonl"]:
                (ws / name).write_text("0.900")
            for value in ["0.900", "90.000%", "```\n0.999"]:
                (ws / "report.md").write_text(value)
                p = subprocess.run(
                    [
                        sys.executable,
                        str(script),
                        str(ws / "report.md"),
                        "--logs",
                        td,
                        "--json",
                    ]
                )
                self.assertNotEqual(p.returncode, 0)
            (ws / "train.log").write_text("train 0.90")
            (ws / "report.md").write_text("0.900")
            subprocess.run(
                [
                    sys.executable,
                    str(script),
                    str(ws / "report.md"),
                    "--logs",
                    td,
                    "--json",
                ],
                check=True,
            )

    def test_studio_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            with ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(Path(td), token="test")
            ) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    origin = f"http://127.0.0.1:{server.server_port}"
                    headers = {
                        "Origin": origin,
                        "Content-Type": "application/json",
                        "Authorization": "Basic "
                        + base64.b64encode(b"studio:test").decode(),
                    }
                    for path in ("/api/launch", "/api/gate"):
                        req = urllib.request.Request(
                            origin + path, data=b"{}", headers=headers
                        )
                        with self.assertRaises(urllib.error.HTTPError) as failure:
                            urllib.request.urlopen(req, timeout=3)
                        self.assertEqual(failure.exception.code, 403)
                finally:
                    server.shutdown()
                    thread.join()
