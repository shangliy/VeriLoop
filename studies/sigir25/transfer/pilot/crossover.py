"""Sensitivity for the frozen schedules chosen at opening price 4."""

import json
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def threshold():
    raw = json.loads((ROOT / "results.json").read_text())
    stress = json.loads((ROOT / "stress.json").read_text())
    out = {}
    for f, r in raw.items():
        single = r["costs"]["4"]["single"]
        batch = r["costs"]["4"]["batch"]
        s = stress[f]["original"]
        if batch["cost"] != s["batch"] or single["cost"] != s["single"]:
            raise ValueError("schedule mismatch")
        open_price = Fraction(
            batch["labels"] - single["labels"], single["opened"] - batch["opened"]
        )
        revisit_price = Fraction(s["whole"] - s["batch"], s["revisits"])
        out[f] = dict(
            min_opening_vs_single_if_no_revisit_fee=str(open_price),
            max_revisit_vs_whole_if_opening_four=str(revisit_price),
            prefix_minus_whole_at_revisit_one=s["batch"] + s["revisits"] - s["whole"],
        )
    return out


if __name__ == "__main__":
    print(json.dumps(threshold(), indent=2))
