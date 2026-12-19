"""Exact distinct endpoints with additive scores and lazy adjacency access."""

from pathlib import Path
import json
import sys

import numpy as np


def expand(order, scores, neighbors, mode, width=10):
    seeds = order[:width]
    seen = set(seeds)
    best = {}
    cursor = width
    visits = edges = 0
    for a in seeds:
        if mode != "full" and len(best) >= width:
            if mode == "unseen":
                while cursor < len(order) and order[cursor] in seen:
                    cursor += 1
            if (
                cursor == len(order)
                or scores[a] + scores[order[cursor]]
                < sorted(best.values(), reverse=True)[width - 1]
            ):
                break
        visits += 1
        for b in neighbors(a):
            if b in seeds:
                continue
            edges += 1
            if b not in seen:
                seen.add(b)
                best[b] = scores[a] + scores[b]
    # Stable order of equal BM25 scores is document id.
    chosen = sorted(best, key=lambda b: (-best[b], -scores[b], b))[:width]
    for b in order[width : 2 * width]:
        if len(chosen) < width and b not in chosen:
            chosen.append(b)
    return chosen, visits, edges


def measure(site, folder, archive):
    from pilot import cohort, linked, run

    sample, docs = cohort(site, folder)
    engine = run.BM25(docs, {w for _, q, _, _ in sample for w in run.tokens(q)})
    ids = {doc: i for i, doc in enumerate(engine.docs)}
    trie = {}
    for i, (title, _) in enumerate(engine.docs):
        node = trie
        words = run.tokens(title)
        for w in words:
            node = node.setdefault(w, {})
        if words:
            node.setdefault(None, []).append(i)
    cache = {}

    def neighbors(a):
        if a not in cache:
            cache[a] = linked(run.tokens(engine.docs[a][1]), trie)
        return cache[a]

    short = empty = 0
    totals = {m: dict(seeds=0, edges=0, early=0) for m in ("full", "loose", "unseen")}
    for uid, q, _, gold in sample:
        scores = np.zeros(len(docs))
        for word in sorted(set(run.tokens(q))):
            if word in engine.index:
                idx, v = engine.index[word]
                scores[idx] += v
        order = np.argsort(-scores, kind="stable")
        ref = archive[site, uid]
        seeds = order[:10]
        empty += sum(not neighbors(i) for i in seeds)
        endpoints = set().union(*(neighbors(i) for i in seeds)).difference(seeds)
        short += int(len(endpoints) < 10)
        for mode, t in totals.items():
            selected, n, e = expand(order, scores, neighbors, mode)
            if mode == "full":
                expected = selected
                hit = {ids[d] for d in gold} <= set(order[:10]) | set(selected)
                if hit != ref["sum"] or e != ref["all_edges"]:
                    raise ValueError("pilot mismatch")
            if selected != expected or len(set(selected)) != 10:
                raise ValueError("different endpoints")
            t["seeds"] += n
            t["edges"] += e
            t["early"] += int(n < 10)
    return dict(totals, too_few_endpoints=short, empty_lists=empty)


if __name__ == "__main__":
    archive = {
        (r["site"], r["unit"]): r
        for r in map(
            json.loads, Path(__file__).with_name("rows.jsonl").read_text().splitlines()
        )
    }
    print(
        json.dumps(
            {s: measure(s, Path(sys.argv[1]), archive) for s in ["mu", "wi", "hot"]},
            indent=2,
        )
    )
