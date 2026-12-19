"""Paired paper-cluster bootstrap. Keep all observations for a sampled paper together."""

import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def intervals(rows, fields):
    ids, ix = np.unique([r["paper"] for r in rows], return_inverse=True)
    counts = np.bincount(ix)
    total = np.array([np.bincount(ix, weights=[f(r) for r in rows]) for f in fields]).T
    rng = np.random.default_rng(1729)
    draws = []
    for _ in range(100):
        sample = rng.integers(len(ids), size=(100, len(ids)))
        draws.append(total[sample].sum(1) / counts[sample].sum(1)[:, None])
    bounds = np.percentile(np.vstack(draws), [2.5, 97.5], axis=0)
    return np.vstack([total.sum(0) / len(rows), bounds]).T.round(6).tolist()


def summarize(data):
    rows = data["rows"]
    out = {k: v for k, v in data.items() if k != "rows"}
    for group, rs in [("all", rows), ("multi", [r for r in rows if r["multi"]])]:
        vals = out[group] = dict(n=len(rs), papers=len({r["paper"] for r in rs}))
        for name in ["three", "six", "plain", "context"]:
            vals[name] = {key: sum(r[name][key] for r in rs) for key in rs[0][name]}
        for key in ["hit", "cap"]:
            d = [r["context"][key] - r["six"][key] for r in rs]
            vals[key] = dict(
                win=d.count(1),
                loss=d.count(-1),
                delta=intervals(rs, [lambda r: r["context"][key] - r["six"][key]])[0],
            )
    rs = [
        dict(paper=r["paper"], **r["experiment"]) for r in rows if r.get("experiment")
    ]
    ex = out["controlled"] = dict(
        n=len(rs),
        papers=len({r["paper"] for r in rs}),
        starts=sum(r["starts"] for r in rs),
        three=sum(r["removed"] == 3 for r in rs),
    )

    def diff(r, name):
        return (r[name]["near"] - r[name]["far"]) / r["starts"]

    for name in ["full", "reduced"]:
        ex[name] = dict(base=np.mean([r[name]["base"] for r in rs]).round(6), strata=[])
        for n in range(3):
            subset = [r for r in rs if r[name]["anchors"] == n]
            ex[name]["strata"].append(
                [len(subset), round(sum(diff(r, name) for r in subset), 6)]
            )
        ex[name].update(
            zip(
                ["near", "far", "effect"],
                intervals(
                    rs,
                    [
                        lambda r: r[name]["near"] / r["starts"],
                        lambda r: r[name]["far"] / r["starts"],
                        lambda r: diff(r, name),
                    ],
                ),
            )
        )
    ex["interaction"] = intervals(rs, [lambda r: diff(r, "full") - diff(r, "reduced")])[
        0
    ]
    return out


if __name__ == "__main__":
    out = {
        k: summarize(json.loads((HERE / (k + ".json")).read_text()))
        for k in ["test", "train"]
    }
    (HERE / "results.json").write_text(json.dumps(out, indent=2) + "\n")
