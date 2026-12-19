"""Post-draft search for mechanism neighbors, with initial inputs removed."""

from retrieve import ROOT, index, words
import json
import sys
from pathlib import Path


def candidates(folder):
    queries = (ROOT / "operations.txt").read_text().splitlines()
    priors = json.loads((ROOT / "neighbors.json").read_text())
    for i, top in enumerate(index([set(words(t)) for t in queries], folder), 1):
        skip = {r["id"] for r in priors if r["case"] == i}
        yield [r for r in top if r[0] not in skip][:3]


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    groups = list(candidates(folder))
    assert len(groups) == 50
    (folder / "follow.json").write_text(json.dumps(groups))
