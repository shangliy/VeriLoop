"""Recompute the leave-one-corpus-out screen from anonymous paired rows."""

import json
from pathlib import Path
import numpy as np
from sklearn.tree import DecisionTreeRegressor

ROOT = Path(__file__).resolve().parent


def analyze(rows):
    reference = json.loads((ROOT.parent / "decomposition/result.json").read_text())
    groups = np.array([r["site"] for r in rows])
    if (
        set(groups) != set(reference)
        or len({(r["site"], r["unit"]) for r in rows}) != 1800
    ):
        raise ValueError("cohort")
    features = np.array([r["x"] for r in rows])
    pairs = np.array([r["pairs"] for r in rows])
    hits = pairs * np.array([r["first"] for r in rows])[:, None]
    result = {}
    for site in reference:
        test = groups == site
        a, b, m = hits[test].T
        if test.sum() != 600 or a.sum() != reference[site]["totals"]["P"]["reachable"]:
            raise ValueError("endpoint mismatch")
        tree = DecisionTreeRegressor(max_depth=2, min_samples_leaf=60, random_state=17)
        tree.fit(features[~test], (hits[:, 1] - hits[:, 0])[~test])
        switch = tree.predict(features[test]) > 0
        pred = np.where(switch, b, a)
        best = max(a.sum(), b.sum(), m.sum())
        oracle = (a | b).sum()
        if not (pred.sum() <= oracle and oracle == a.sum() + ((1 - a) * b).sum()):
            raise ValueError("invalid binary oracle")
        subset = [r for r in rows if r["site"] == site]
        result[site] = dict(
            A=a.sum(),
            B=b.sum(),
            M=m.sum(),
            raw=pairs[test].sum(axis=0).tolist(),
            only_A=(a * (1 - b)).sum(),
            only_B=(b * (1 - a)).sum(),
            oracle=oracle,
            headroom=oracle - best,
            learned=pred.sum(),
            choose_B=switch.sum(),
            delta=pred.sum() - best,
            available=sum(r["available"] for r in subset),
            selected=np.sum([r["selected"] for r in subset], axis=0).tolist(),
            new=np.sum([r["new"] for r in subset], axis=0).tolist(),
            advance=bool(oracle - best >= 6 and pred.sum() - best >= 6),
        )
    return result


if __name__ == "__main__":
    rows = list(map(json.loads, (ROOT / "rows.jsonl").read_text().splitlines()))
    print(json.dumps(analyze(rows), default=int, indent=2))
