"""Check each held-out decision via direct sums on all other tasks."""

import json
import sys
from collections import Counter
from pathlib import Path

from replay import load

HERE = Path(__file__).resolve().parent
_, grids = load(Path(sys.argv[1]))
receipts = json.loads((HERE / "decisions.json").read_text())
for budget, tasks in grids.items():
    misses = Counter()
    fixed = 0
    for r in receipts[budget]:
        p, t = r["primary"], r["task"]
        g = tasks[t]
        counts = {}
        for q in g.keys() - {p}:
            train = [grid for task, grid in tasks.items() if t != task]
            marginal = sum(len(x[q]) for x in train)
            joint = sum(len(x[p] & x[q]) for x in train)
            hard = sum(len(x[q] & x[k]) for x in train for k in x if k not in (q, p))
            counts[q] = (marginal, joint, hard)
        for j, key in enumerate(("base", "alt", "hard")):
            chosen = min(counts, key=lambda q: (counts[q][j], counts[q][0], q))
            if chosen != r[key] or len(g[p] & g[chosen]) != r[key + "_misses"]:
                raise ValueError((t, p, key))
        backup = "autosklearn" if p == "AutoGluon_benchmark" else "AutoGluon_benchmark"
        fixed += len(g[p] & g[backup])
        misses[t] += r["base_misses"]
    print(budget, dict(+misses), fixed)
