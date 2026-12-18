"""Replay classifier output without requiring an ML runtime or external text."""

import json
import tempfile
import unittest
from pathlib import Path

from eval.phase10 import overlap, predict, score

HERE = Path(__file__).resolve().parents[2] / "eval/phase10"


class CitationReplay(unittest.TestCase):
    def test_receipts(self):
        predictions = score.read_receipt(HERE / "predictions.jsonl")
        index = list(map(json.loads, (HERE / "labels.jsonl").read_text().splitlines()))
        report = score.summarize(index, predictions)
        self.assertEqual(len(index), 1034)
        self.assertEqual(report, json.loads((HERE / "summary.json").read_text()))
        with self.assertRaises(ValueError):
            score.summarize(index, dict(list(predictions.items())[:-1]))

    def test_diagnostics_reconcile(self):
        details = json.loads((HERE / "diagnostics.json").read_text())
        classes = json.loads((HERE / "summary.json").read_text())["classes"]
        for label, item in classes.items():
            reasons = details[label]["reasons"]
            nli = details[label]["nli"]
            self.assertEqual(sum(reasons.values()), item["rows"])
            self.assertEqual(
                item["rows"] - reasons["recorded reviewer judgment"],
                item["methods"]["wording"]["referred"],
            )
            self.assertEqual(
                nli["contradiction"] + nli["neutral"],
                item["methods"]["nli"]["referred"],
            )
            self.assertEqual(
                sum(details[label]["truncated_nli"].values()), item["truncated"]
            )

    def test_rule(self):
        self.assertFalse(predict.screen("The total was 25.", "The total was 25."))
        self.assertTrue(predict.screen("The total was 25.", "The total was 52."))

    def test_blind_keys(self):
        row = dict(
            Cited_content="Results   vary.",
            Citation_context="Results vary.",
            Label="Correct",
        )
        changed = dict(row, Label="Incorrect", Twist_category="different")
        self.assertEqual(predict.pair(row), predict.pair(changed))
        k = predict.key(predict.pair(row))
        self.assertEqual(
            score.join([row], {k: dict(rule=False)})[0]["label"], "correct"
        )
        with self.assertRaises(ValueError):
            score.join([row], {k: dict(rule=True)})
        with self.assertRaises(ValueError):
            score.join([row], {})
        self.assertEqual(
            len(overlap.compare([row], [("doc", "In fact RESULTS\nvary.")])["hits"]), 2
        )

    def test_sources_are_weighted_within_class(self):
        good = dict(length=512, rule=False, logits=[0.0, 1.0, 0.0])
        review = dict(length=513, rule=False, logits=[0.0, 0.0, 1.0])
        rows = [dict(label="correct", source="a", key="one")] * 3 + [
            dict(label="correct", source="b", key="two"),
            dict(label="incorrect", source="a", key="three"),
            dict(label="unrelated", source="a", key="four"),
        ]
        results = score.summarize(
            rows, dict(one=good, two=review, three=review, four=review)
        )
        group = results["classes"]["correct"]
        self.assertEqual(group["truncated"], 1)
        self.assertEqual(
            group["methods"]["nli"], dict(referred=1, row_rate=0.25, source_rate=0.5)
        )

    def test_unambiguous_passages(self):
        votes = {
            "a": dict(rule=False, logits=[0.0, 1.0, 0.0]),
            "b": dict(rule=True, logits=[0.0, 0.0, 1.0]),
        }
        rows = [
            dict(label="incorrect", source="one", key="b"),
            dict(label="correct", source="one", key="a"),
        ]
        self.assertEqual(
            score.paired(rows, votes)["methods"]["union"]["distorted_only"], 1
        )
        self.assertEqual(score.paired(rows + rows[:1], votes)["pairs"], 0)

    def test_invalid_receipt(self):
        head = dict(model=predict.MODEL, data=predict.DATA)
        row = dict(key="0" * 64, rule=True, length=10, logits=[1.0, 0.0, 0.0])
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "predictions.jsonl"
            for rows in (
                [row, row],
                [dict(row, rule=1)],
                [dict(row, length=0)],
                [dict(row, logits=[float("nan"), 1.0, 2.0])],
            ):
                path.write_text("\n".join(json.dumps(v) for v in [head, *rows]))
                with self.assertRaises(ValueError):
                    score.read_receipt(path)
