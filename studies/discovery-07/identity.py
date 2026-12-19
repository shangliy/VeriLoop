"""Post-hoc diagnostic preserving all historical rank positions of missing ties."""

import gzip
import hashlib
import json
import random
import sys
from pathlib import Path
from statistics import mean
from pilot import ROOT, curve, snapshot


def simulate(path):
    with gzip.open(path) as f:
        events = [tuple(map(int, line.split())) for line in f if line.strip()]
    events = [r for r in events if r[0] != r[1]]
    lo = min(t for u, v, t in events)
    hi = max(t for u, v, t in events)
    early = snapshot(e for e in events if e[2] * 2 < lo + hi)
    late = set(snapshot(e for e in events if e[2] * 2 >= lo + hi))
    common = sorted(late.intersection(early))
    orders = []
    for seed in range(701, 721):
        ties = sorted(early)
        random.Random(seed).shuffle(ties)
        orders.append(
            [sorted(ties, key=early.get, reverse=rev) for rev in (False, True)]
        )

    def trial(seed):
        targets = common.copy()
        if seed:
            random.Random(4000 + seed).shuffle(targets)
        perm = dict(zip(common, targets))
        gaps = []
        for order in orders:
            weak, strong = [
                curve(late, [perm.get(e, e) for e in policy]) for policy in order
            ]
            gaps.append((mean(strong[1:-1]) - mean(weak[1:-1])) / weak[0])
        return mean(gaps)

    observed = trial(0)
    expected = json.loads((ROOT / "result.json").read_text())[path.name]["primary"][
        "history"
    ]["delta"]
    if abs(observed - expected) > 1e-12:
        raise ValueError("primary mismatch")
    return dict(observed=observed, permuted=[trial(i) for i in range(1, 31)])


if __name__ == "__main__":
    result = {}
    for line in (ROOT / "inputs.sha256").read_text().splitlines():
        h, name = line.split()
        path = Path(sys.argv[1]) / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != h:
            raise ValueError(name)
        result[name] = simulate(path)
    print(json.dumps(result, indent=2))
