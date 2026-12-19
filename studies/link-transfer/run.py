"""Recompute the fixed screen. Writes only to stdout."""

from collections import Counter, defaultdict
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent


def tokens(text):
    return re.findall(r"[^\W_]+", text.lower())


def load(site, path):
    with path.open() as f:
        if site == "mu":
            for row in map(json.loads, f):
                docs = [(p["title"], p["paragraph_text"]) for p in row["paragraphs"]]
                gold = [
                    d for d, p in zip(docs, row["paragraphs"]) if p["is_supporting"]
                ]
                yield row["id"], row["question"], docs, gold
        else:
            for row in json.load(f):
                docs = [(t, " ".join(ss)) for t, ss in row["context"]]
                titles = {t for t, _ in row["supporting_facts"]}
                gold = (
                    [d for d in docs if d[0] in titles]
                    if row["type"] == "compositional" and len(titles) == 2
                    else []
                )
                yield row["_id"], row["question"], docs, gold


class BM25:
    def __init__(self, docs, terms):
        self.docs = sorted(docs)
        postings = defaultdict(list)
        lengths = []
        for i, d in enumerate(self.docs):
            bag = Counter(tokens(" ".join(d)))
            lengths.append(bag.total())
            for w in terms.intersection(bag):
                postings[w].append((i, bag[w]))
        z = 1.2 * (0.25 + 0.75 * np.array(lengths) / np.mean(lengths))
        self.index = {}
        for w, rows in postings.items():
            ids, tf = np.array(rows).T
            self.index[w] = (
                ids,
                np.log((len(docs) + 1) / (len(ids) + 0.5)) * tf * 2.2 / (tf + z[ids]),
            )

    def rank(self, q):
        score = np.zeros(len(self.docs))
        for w in sorted(set(tokens(q))):
            if w in self.index:
                ids, values = self.index[w]
                score[ids] += values
        return [self.docs[i] for i in np.argsort(-score, kind="stable")[:20]]


def evaluate(ranked, gold):
    first = ranked[0]
    body = tokens(first[1])
    bag = set(body)
    phrase = " " + " ".join(body) + " "
    exact = loose = None
    for doc in ranked[1:]:
        title = tokens(doc[0])
        if title and set(title) <= bag:
            loose = loose or doc
            if " " + " ".join(title) + " " in phrase:
                exact = doc
                break
    exact = exact or ranked[1]
    loose = loose or ranked[1]
    base, simple, link = [{first, d} == gold for d in (ranked[1], loose, exact)]
    return dict(
        first=first in gold,
        reachable=first in gold and gold <= set(ranked),
        base=base,
        simple=simple,
        exact=link,
        disagree=exact != loose,
        wins=link and not simple,
        losses=simple and not link,
    )


def run(spec, path):
    site = spec["key"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha"]:
        raise ValueError("Wrong input version")
    data = list(load(site, path))
    eligible = sorted(
        (hashlib.sha256(("d05/" + uid).encode()).hexdigest(), q, d, g)
        for uid, q, d, g in data
        if len(g) == 2
    )
    sample = eligible[600:1200]
    with (ROOT / "pilot/support.csv").open() as f:
        expected = [r["unit"] for r in csv.DictReader(f) if r["condition"] == site]
    if len(sample) != 600 or [r[0] for r in sample] != expected:
        raise ValueError("Cohort mismatch")
    index = BM25(
        {doc for _, _, docs, _ in data for doc in docs},
        {w for _, q, _, _ in sample for w in tokens(q)},
    )
    totals = {"provided": Counter(), "pooled": Counter()}
    for _, q, docs, gold in sample:
        if len(set(gold)) != 2:
            raise ValueError("Indistinguishable supporting passages")
        for mode, engine in [
            ("provided", BM25(docs, set(tokens(q)))),
            ("pooled", index),
        ]:
            totals[mode].update(evaluate(engine.rank(q), set(gold)))
    for t in totals.values():
        t.update(
            dict(vs_base=t["exact"] - t["base"], vs_simple=t["exact"] - t["simple"])
        )
    t = totals["pooled"]
    return dict(
        documents=len(index.docs),
        n=len(sample),
        **totals,
        change_vs_base=t["vs_base"] - totals["provided"]["vs_base"],
        change_vs_simple=t["vs_simple"] - totals["provided"]["vs_simple"],
        passed=t["vs_base"] >= 30 and t["vs_simple"] >= 6,
    )


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    result = {
        s["key"]: run(s, folder / ("d05" + s["key"]))
        for s in json.loads((ROOT / "raw.json").read_text())
    }
    result["outcome"] = "pass" if all(r["passed"] for r in result.values()) else "fail"
    print(json.dumps(result, indent=2))
