"""Test retrieval and replay independently of the model server or archive."""

from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from eval.phase12 import score
from tools.evidence_sentences import locate, split, excerpt
from tools.research_passport import locate_candidates, with_triage
from tools.source_audit import digest, audit

ROOT = Path(__file__).resolve().parents[2]


class EvidenceLocation(unittest.TestCase):
    def test_rank_and_source_order(self):
        rows = split(
            "Baseline was 0.5. New results rose. New results rose. Other trial."
        )
        self.assertEqual(len(rows), 4)
        self.assertEqual(locate(rows, "New results rose."), [1, 2])
        self.assertEqual(locate(rows, "unobserved"), [])
        self.assertEqual(excerpt(rows, [2, 0]), "Baseline was 0.5. New results rose.")

    def test_coordinates_and_hash(self):
        with TemporaryDirectory() as td:
            ws = Path(td).resolve()
            text = "One sentence.\n\nBaseline. Median increased.\n"
            (ws / "source.txt").write_text(text)
            item = dict(
                source="source.txt",
                text="Median increased.",
                source_line=1,
                source_sha256=digest(text.encode()),
            )
            result, selected = locate_candidates(ws, item)
            self.assertEqual(selected, "Median increased.")
            self.assertEqual(
                result["matches"],
                [
                    dict(
                        rank=1, line=3, sentence=2, text=selected, registered_line=False
                    )
                ],
            )
            item["text"] = "unobserved"
            self.assertEqual(locate_candidates(ws, item)[0]["status"], "NO_MATCH")
            (ws / "source.txt").write_text("changed")
            with self.assertRaises(ValueError):
                locate_candidates(ws, item)

    def test_dedup_and_no_override(self):
        ws = ROOT / "examples/research-handoff"
        result = audit(ws)
        with (
            patch(
                "tools.source_triage.classify",
                return_value=[dict(signal="CONTRADICTION")],
            ) as classify,
            patch("tools.source_triage.verify_files", return_value="hash"),
        ):
            updated = with_triage(ws, result, ws, locate=True)
        self.assertEqual(len(classify.call_args.args[1]), 1)
        entry = updated.pop("triage")["entries"]["C1"]
        self.assertEqual(entry["nli"], entry["retrieval"]["nli"])
        self.assertEqual(updated, result)

    def test_alternative_rationales(self):
        row = dict(ids=[1, 2], ranked=[3, 4, 5], sentences=6)
        truth = {"1/2": dict(sets=[[0, 4], [3, 5]])}
        c = score.coverage([row], truth)
        self.assertEqual(c["three"]["complete"], 1)
        self.assertEqual(c["single"]["complete"], 0)
        self.assertEqual(c["single"]["any"], 1)
        self.assertEqual(c["lead"]["complete"], 0)

    def test_replay(self):
        rows = score.read(score.HERE / "predictions.jsonl")
        truth = json.loads((score.HERE / "labels.json").read_text())
        summary = json.loads((score.HERE / "summary.json").read_text())
        self.assertEqual(score.summarize(rows, truth), summary)
        for changed in (rows[:-1], rows + [rows[0]]):
            with self.assertRaises(ValueError):
                score.summarize(changed, truth)
        truth[score.identifier(rows[0])]["sets"] = [[]]
        with self.assertRaises(ValueError):
            score.summarize(rows, truth)
