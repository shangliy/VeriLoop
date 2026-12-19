"""Post hoc controls for opening-cost sensitivity and dependence on tie order."""

import sys
import json
import random
from pathlib import Path
from run import differences, replay, run, ROOT


def check(folder):
    frozen = json.loads((ROOT / "results.json").read_text())
    if frozen != run(folder):
        raise ValueError("changed primary trial")
    out = {}
    for f in frozen:
        groups = [differences(r) for r in json.loads((folder / f).read_text())]

        def compare(rows):
            single = replay(rows, 4, False, True)
            batch = replay(rows, 4, True, True)
            whole = replay(rows, 4, "whole")
            return dict(
                single=single["cost"],
                batch=batch["cost"],
                whole=whole["cost"],
                revisits=batch["revisits"],
                single_revisits=single["revisits"],
            )

        trials = []
        for i in range(20):
            rng = random.Random(i)
            rows = list(groups)
            rng.shuffle(rows)
            trials.append(compare(rows))
        out[f] = dict(original=compare(groups), shuffled=trials)
    return out


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1])), indent=2))
