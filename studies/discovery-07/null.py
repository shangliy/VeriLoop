"""Post-hoc exchangeability check. Keep directed event totals and window sizes."""

import gzip
import json
import sys
import random
import hashlib
from pathlib import Path
from statistics import mean
from pilot import ROOT, snapshot, curve


def gap(late, weights, seed):
    order = sorted(weights)
    random.Random(seed).shuffle(order)
    weak = curve(late, sorted(order, key=weights.get))
    strong = curve(late, sorted(order, key=weights.get, reverse=True))
    return (mean(strong[1:-1]) - mean(weak[1:-1])) / weak[0]


def diagnostic(path):
    with gzip.open(path) as f:
        events = [tuple(map(int, line.split())) for line in f if line.strip()]
    events = [r for r in events if r[0] != r[1]]
    lo = min(t for u, v, t in events)
    hi = max(t for u, v, t in events)
    n = sum(2 * t < lo + hi for u, v, t in events)
    out = []
    for seed in range(31):
        rows = sorted(events, key=lambda e: e[2])
        if seed:
            random.Random(3000 + seed).shuffle(rows)
        early, late = snapshot(rows[:n]), snapshot(rows[n:])
        common = set(early) & set(late)
        out.append(
            dict(
                seed=seed,
                reference=gap(set(late), late, 701),
                history=gap(set(late), early, 701),
                persistent=len(common),
                surviving=gap(set(late), {k: early[k] for k in common}, 701),
            )
        )
    return out


if __name__ == "__main__":
    result = {}
    for line in (ROOT / "inputs.sha256").read_text().splitlines():
        h, name = line.split()
        path = Path(sys.argv[1]) / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != h:
            raise ValueError(name)
        result[name] = diagnostic(path)
    print(json.dumps(result, indent=2))
