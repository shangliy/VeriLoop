import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __package__:
    from .release import expected, RULES
    from .replay import replay
else:
    sys.path.insert(0, str(HERE))
    from release import expected, RULES
    from replay import replay


class Screen(unittest.TestCase):
    def test_tie_at_cutoff(self):
        rows = [
            dict(r=3, failure=True),
            dict(r=2, failure=True),
            dict(r=2, failure=False),
            dict(r=2, failure=False),
        ]
        self.assertEqual(expected(rows, "r", 2), Fraction(4, 3))

    def test_no_leakage(self):
        data = {
            "train": {"p": {0}, "q": set(), "r": {1}},
            "test": {"p": {0}, "q": set(), "r": set()},
        }

        def choices():
            row = next(
                r
                for r in replay(data)[1]
                if r["task"] == "test" and r["primary"] == "p"
            )
            return [row[k] for k in ("base", "alt", "hard")]

        self.assertEqual(choices(), ["q"] * 3)
        data["test"]["q"] = set(range(10))
        self.assertEqual(choices(), ["q"] * 3)

    def test_retest(self):
        results = json.loads((HERE / "release.json").read_text())
        for f, rows in json.loads((HERE / "suites.json").read_text()).items():
            record = results["systems"][f]
            for k in (*RULES, "focal_combined", "augmented"):
                self.assertEqual(
                    round(float(expected(rows, k, record["quota"])), 6), record[k]
                )
        self.assertFalse(results["screen_pass"])

    def test_backup(self):
        summaries = json.loads((HERE / "pilot.json").read_text())
        for budget, rows in json.loads((HERE / "decisions.json").read_text()).items():
            for key in ("base_misses", "alt_misses", "wins", "losses", "hard_misses"):
                self.assertEqual(summaries[budget][key], sum(r[key] for r in rows))
            for r in rows:
                self.assertEqual(
                    r["base_misses"] - r["alt_misses"], r["wins"] - r["losses"]
                )
        self.assertFalse(summaries["screen_pass"])
