"""Controlled replay with global BM25 scores restricted to the supplied pool."""

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run  # noqa: E402


def hot(path):
    for row in json.loads(path.read_bytes()):
        docs = [(t, " ".join(parts)) for t, parts in row["context"]]
        names = dict(row["context"])
        labels = row["supporting_facts"]
        titles = {t for t, _ in labels}
        ok = (
            row["type"] == "bridge"
            and len(names) == len(docs)
            and len(titles) == 2
            and all(t in names and 0 <= i < len(names[t]) for t, i in labels)
        )
        yield (
            row["_id"],
            row["question"],
            docs,
            [d for d in docs if d[0] in titles] if ok else [],
        )


def cohort(site, folder):
    if site == "hot":
        path = folder / "d04hot.json"
        sha = "e3da074df24e8369009918aa5cdbdd254dadcde4c63f7569d36afd6f2268caa8"
        prefix = "vl04/"
    else:
        path = folder / ("d05" + site)
        sha = next(
            r["sha"]
            for r in json.loads((run.ROOT / "raw.json").read_text())
            if r["key"] == site
        )
        prefix = "d05/"
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError("Input mismatch")
    data = list(hot(path) if site == "hot" else run.load(site, path))
    eligible = sorted(
        (hashlib.sha256((prefix + uid).encode()).hexdigest(), q, d, set(g))
        for uid, q, d, g in data
        if len(g) == 2
    )
    if site == "hot":
        sample = [r for r in eligible if int(r[0], 16) % 10 < 5][:600]
    else:
        sample = eligible[600:1200]
        with (run.ROOT / "pilot/support.csv").open() as f:
            if [r["unit"] for r in csv.DictReader(f) if r["condition"] == site] != [
                r[0] for r in sample
            ]:
                raise ValueError("Changed cohort")
    if len({r[0] for r in sample}) != 600:
        raise ValueError("Sample size")
    return sample, {doc for _, _, docs, _ in data for doc in docs}


def compare(site, folder):
    sample, docs = cohort(site, folder)
    engine = run.BM25(docs, {w for _, q, _, _ in sample for w in run.tokens(q)})
    lookup = {d: i for i, d in enumerate(engine.docs)}
    totals = {k: Counter() for k in "LGDP"}
    transitions = {k: Counter() for k in ("LG", "GD", "DP", "LP")}
    for _, q, local, gold in sample:
        if len(gold) != 2 or not gold <= set(local):
            raise ValueError("Invalid nesting")
        scores = np.zeros(len(docs))
        for word in sorted(set(run.tokens(q))):
            if word in engine.index:
                ids, values = engine.index[word]
                scores[ids] += values
        order = np.argsort(-scores, kind="stable")
        pos = np.empty_like(order)
        pos[order] = np.arange(len(order))
        ranks = {
            "L": run.BM25(local, set(run.tokens(q))).rank(q),
            "G": sorted(local, key=lambda d: pos[lookup[d]])[:20],
            "D": sorted(set(local), key=lambda d: pos[lookup[d]])[:20],
            "P": [engine.docs[i] for i in order[:20]],
        }
        outcomes = {k: run.evaluate(r, gold) for k, r in ranks.items()}
        for k, t in outcomes.items():
            totals[k].update({m: t[m] for m in ("first", "reachable", "base", "exact")})
        for k, t in transitions.items():
            a, b = k
            old, new = outcomes[a], outcomes[b]
            for m in totals[a]:
                t[m + "_gain"] += int(new[m] and not old[m])
                t[m + "_loss"] += int(old[m] and not new[m])
            t["changed_correct_seed"] += int(
                old["first"] and new["first"] and ranks[a][0] != ranks[b][0]
            )
            t["first_gain_pair_loss"] += int(
                not old["first"] and new["first"] and old["exact"] and not new["exact"]
            )
            t["lost_access_same_seed"] += int(
                old["reachable"] and not new["reachable"] and ranks[a][0] == ranks[b][0]
            )
            t["same_seed_pair_loss"] += int(
                old["exact"] and not new["exact"] and ranks[a][0] == ranks[b][0]
            )
    if (
        transitions["DP"]["first_gain"]
        or transitions["DP"]["changed_correct_seed"]
        or any(t["first_gain_pair_loss"] for t in transitions.values())
    ):
        raise ValueError("Invariant violation")
    if site != "hot":
        saved = json.loads((run.ROOT / "pilot/result.json").read_text())[site]
        for k, label in [("L", "provided"), ("P", "pooled")]:
            if any(saved[label][m] != v for m, v in totals[k].items()):
                raise ValueError("Endpoint mismatch")
    return dict(
        n=len(sample),
        documents=len(docs),
        totals=totals,
        transitions=transitions,
        pattern=totals["P"]["first"] > totals["L"]["first"]
        and totals["P"]["reachable"] < totals["L"]["reachable"],
    )


if __name__ == "__main__":
    print(
        json.dumps(
            {k: compare(k, Path(sys.argv[1])) for k in ("mu", "wi", "hot")}, indent=2
        )
    )
