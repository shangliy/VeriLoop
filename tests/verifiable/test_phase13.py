"""Coverage accounting and source navigation without model or archive dependencies."""

from pathlib import Path
import json
import unittest

from eval.phase13 import score
from tools.evidence_sentences import navigation, source_units
from tools.research_passport import with_triage
from tools.source_audit import audit

ROOT = Path(__file__).resolve().parents[2]


class Context(unittest.TestCase):
    def test_cues_do_not_replace_matches(self):
        text = "Drug benefit. However, only adults participated. Drug benefit. Drug benefit. Drug benefit. Drug benefit. Drug benefit."
        result, excerpt = navigation(text, "Drug benefit.", 1, "sentence")
        self.assertEqual(len(result["matches"]), 6)
        self.assertEqual(excerpt, " ".join(["Drug benefit."] * 6))
        (note,) = result["adjacent_cues"]
        self.assertEqual(note["near_ranks"], [1, 2])
        self.assertEqual(note["cues"], ["contrast", "scope"])
        self.assertEqual(note["sentence"], 2)

    def test_paragraphs(self):
        text = "# Methods\nTrial enrolled\nadults only.\n\nHowever, results may vary.\n\n# Later\nHowever, other findings."
        units = source_units(text, "paragraph")
        self.assertEqual([u["line"] for u in units], [2, 5, 8])
        result, excerpt = navigation(text, "Trial", 3, "paragraph")
        (hit,) = result["matches"]
        self.assertEqual(
            (hit["line"], hit["end_line"], hit["registered_line"]), (2, 3, True)
        )
        self.assertEqual(excerpt, "Trial enrolled adults only.")
        self.assertEqual(
            result["adjacent_cues"][0]["cues"], ["contrast", "uncertainty"]
        )
        self.assertEqual(
            navigation(text, "unmatched", 3, "paragraph")[0]["status"], "NO_MATCH"
        )
        self.assertFalse(
            navigation("Trial.\n# Section\nHowever, no.", "Trial", 1, "paragraph")[0][
                "adjacent_cues"
            ]
        )

    def test_gate_unchanged(self):
        ws = ROOT / "examples/research-handoff"
        expected = audit(ws)
        for mode in ("sentence", "paragraph"):
            result = with_triage(ws, expected, unit=mode)
            self.assertEqual(
                result.pop("triage")["entries"]["C1"]["retrieval"]["unit"], mode
            )
            self.assertEqual(result, expected)

    def test_whole_annotation_exclusion(self):
        q = {
            "question_id": "q",
            "answers": [
                {"answer": {"unanswerable": False, "evidence": s}}
                for s in [["One", "missing"], ["Two"], ["One"], []]
            ],
        }
        paper = dict(qas=[q], full_text=[dict(paragraphs=["One", "Two", "Two"])])
        _, sets, status = next(score.match(paper))
        self.assertEqual(sets, [[0]])
        self.assertEqual(status, {"unmapped_or_ambiguous": 2, "usable": 1, "empty": 1})

    def test_position_intervention(self):
        from eval.phase13.distance import placements

        sections = [0, 1, 1, 1, 1, 1, 2]
        rows = list(placements(sections, 1, 5))
        self.assertEqual([gap for gap, _, _ in rows], [1, 3, 1, 3])
        for gap, order, targets in rows:
            self.assertEqual([order[i] for i in sorted(targets)], [1, 5])
            self.assertEqual(max(targets) - min(targets), gap)
            self.assertEqual([v for v in order if v not in (1, 5)], [0, 2, 3, 4, 6])

    def test_replay(self):
        labels = json.loads((score.HERE / "labels.json").read_text())
        rows = score.read(score.HERE / "predictions.jsonl")
        expected = json.loads((score.HERE / "summary.json").read_text())
        self.assertEqual(score.summarize(rows, labels["sets"]), expected["qasper"])
        self.assertEqual(labels["answers"], expected["answers"])
        with self.assertRaises(ValueError):
            score.summarize(rows[:-1], labels["sets"])
        rows[0]["expanded"] = [0, 0]
        with self.assertRaises(ValueError):
            score.summarize(rows, labels["sets"])
