"""Advisory screening invariants and pinned SciFact predictions."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from eval.phase11 import score
from tools import source_audit
from tools.research_passport import with_triage
from tools.source_triage import wording, interpret

ROOT = Path(__file__).resolve().parents[2]


class SourceTriage(unittest.TestCase):
    def test_local_polarity(self):
        src = "The drug reduced fatigue. Sleep did not improve."
        self.assertEqual(wording(src, "The drug reduced fatigue.")["flags"], [])
        self.assertIn(
            "negation", wording(src, "The drug did not reduce fatigue.")["flags"]
        )
        self.assertFalse(
            wording(
                "Drug reduced fatigue. Drug reduced fatigue.", "Drug reduced fatigue."
            )["localized"]
        )

    def test_metadata(self):
        for cite in (
            "(Smith, 2020)",
            "Smith et al. (2020)",
            "Refs. [5, 6]",
            r"\cite{paper2020}",
            "Previous studies [12]",
        ):
            with self.subTest(cite=cite):
                self.assertFalse(
                    wording("Regression improved.", cite + " regression improved.")[
                        "flags"
                    ]
                )
        for claim in (
            "Accuracy was 0.9.",
            "In 2020 accuracy increased.",
            "95% CI [2, 4].",
            "The score was [42].",
            "Data (2021).",
        ):
            self.assertIn("number", wording("Regression improved.", claim)["flags"])
        self.assertIn(
            "number",
            wording("Smith et al. (2020) found gains.", "The total was 2020.")["flags"],
        )

    def test_signals(self):
        self.assertEqual(interpret([1.0, 0.0, 0.0], 512), "CONTRADICTION")
        self.assertEqual(interpret([1.0, 1.0, 0.0], 512), "NEUTRAL")
        self.assertEqual(interpret([], 513), "TRUNCATED")
        with self.assertRaises(ValueError):
            interpret([float("nan"), 0.0, 0.0], 1)

    def test_advisory_only_and_recheck(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td).resolve() / "ws"
            shutil.copytree(ROOT / "examples/research-handoff", ws)
            result = source_audit.audit(ws)
            with (
                patch("tools.source_triage.verify_files", return_value="hash"),
                patch(
                    "tools.source_triage.classify",
                    return_value=[dict(signal="CONTRADICTION")],
                ),
            ):
                r = with_triage(ws, result, ws)
                self.assertEqual(
                    r.pop("triage")["entries"]["C1"]["nli"]["signal"], "CONTRADICTION"
                )
                self.assertEqual(r, result)
                (ws / "source.txt").write_text("stale")
                with self.assertRaises(ValueError):
                    with_triage(ws, result, ws)
            blocked = source_audit.verify(ws)
            self.assertEqual(with_triage(ws, blocked, ws)["decision"], "BLOCK")

    def test_local_silence_keeps_original_review(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td).resolve() / "ws"
            shutil.copytree(ROOT / "examples/research-handoff", ws)
            path = ws / source_audit.SPEC
            spec = json.loads(path.read_text())
            spec["claims"][0]["relation"] = "uncertain"
            path.write_text(json.dumps(spec))
            result = with_triage(ws, source_audit.verify(ws))
            self.assertEqual(result["decision"], "REVIEW")
            self.assertIn("notice", result["triage"]["entries"]["C1"])

    def test_replay(self):
        rows = score.read(score.HERE / "predictions.jsonl")
        truth = json.loads((score.HERE / "labels.json").read_text())
        report = json.loads((score.HERE / "summary.json").read_text())
        self.assertEqual(score.summarize(rows, truth), report["results"])
        for changed in (rows[:-1], rows + [rows[0]]):
            with self.assertRaises(ValueError):
                score.summarize(changed, truth)
