"""Check rank interventions and the paper's paired effects without downloading QASPER."""

import json
from pathlib import Path
import unittest

from tools.evidence_sentences import context, expand_ranked, locate

STUDY = Path(__file__).resolve().parents[2] / "studies/evidence-distance"


class FixedRanking(unittest.TestCase):
    def test_replay_and_override(self):
        texts = ["query", "However, limited.", "query", "unrelated", "query"]
        sections = [0, 0, 0, 0, 1]
        rank = locate(texts, "query", None)
        self.assertEqual(
            expand_ranked(texts, sections, iter(rank)),
            context(texts, "query", sections),
        )
        self.assertEqual(
            [r["index"] for r in expand_ranked(texts, sections, (4,))], [4]
        )
        for bad in ([0, 0], [True], [-1], [5], [[0]]):
            with self.assertRaises(ValueError):
                expand_ranked(texts, sections, bad)

    def test_counts_and_paired_starts(self):
        report = json.loads((STUDY / "results.json").read_text())
        for split, summary in report.items():
            rows = json.loads((STUDY / (split + ".json")).read_text())["rows"]
            self.assertEqual(len(set(r["id"] for r in rows)), summary["all"]["n"])
            for name in ("all", "multi"):
                subset = [r for r in rows if name == "all" or r["multi"]]
                for key in ("hit", "cap"):
                    changes = [r["context"][key] - r["six"][key] for r in subset]
                    self.assertEqual(
                        [changes.count(i) for i in (1, -1)],
                        [summary[name][key][k] for k in ("win", "loss")],
                    )
            ex = [r["experiment"] for r in rows if r.get("experiment")]
            self.assertEqual(
                sum(e["starts"] for e in ex), summary["controlled"]["starts"]
            )
            for mode in ("full", "reduced"):
                differences = [
                    (e[mode]["near"] - e[mode]["far"]) / e["starts"] for e in ex
                ]
                self.assertAlmostEqual(
                    sum(differences) / len(ex),
                    summary["controlled"][mode]["effect"][0],
                    places=6,
                )
                for e in ex:
                    if e[mode]["anchors"] == 2:
                        self.assertEqual(e[mode]["near"], e["starts"])
                        self.assertEqual(e[mode]["far"], e["starts"])

    def test_paired_transitions(self):
        effects = json.loads((STUDY / "transitions.json").read_text())
        for name, expected in effects.items():
            source = json.loads((STUDY / (name + ".json")).read_text())
            control = json.loads((STUDY / (name + "-control.json")).read_text())
            matrix = [[0] * 3 for _ in range(3)]
            total = 0
            for r, c in zip(source["rows"], control["rows"], strict=True):
                self.assertEqual(r["id"], c["id"])
                for k in ("six", "plain", "context"):
                    self.assertLessEqual(r[k]["hit"], c[k])
                if r["multi"]:
                    matrix[c["six"] + r["six"]["hit"]][
                        c["context"] + r["context"]["hit"]
                    ] += 1
                    total += c["matched"]
            self.assertEqual(matrix, expected["matrix"])
            self.assertEqual(total / control["draws"], expected["totals"]["matched"])
            self.assertEqual(sum(map(sum, matrix)), expected["n"])
            self.assertAlmostEqual(
                (sum(matrix[0]) - sum(row[0] for row in matrix)) / expected["n"],
                expected["any"][0],
                places=6,
            )
            self.assertAlmostEqual(
                (sum(row[2] for row in matrix) - sum(matrix[2])) / expected["n"],
                expected["complete"][0],
                places=6,
            )
