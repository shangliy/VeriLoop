"""Retrospective feasibility check. Hold queries and predictions fixed."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parents[1] / "studies/evidence-distance"


def compare(rows):
    pairs = [(r["first_delta"], r["context"]["hit"] - r["six"]["hit"]) for r in rows]
    return dict(
        n=len(rows),
        first_net=sum(a for a, _ in pairs),
        all_net=sum(b for _, b in pairs),
        changed=sum(a != b for a, b in pairs),
        winner_flips=sum(a * b < 0 for a, b in pairs),
    )


def replay():
    results = {}
    for split in ["test", "train"]:
        rows = json.loads((STUDY / (split + ".json")).read_text())["rows"]
        results[split] = dict(
            all=compare(rows),
            fixed_first_multi=compare([r for r in rows if r["first_multi"]]),
            fixed_all_multi=compare([r for r in rows if r["multi"]]),
            reclassified=sum(r["multi"] != r["first_multi"] for r in rows),
        )
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
