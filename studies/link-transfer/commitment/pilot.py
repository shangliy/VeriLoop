"""Test moving the first-anchor decision after evidence expansion."""

import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from allocation.score import linked  # noqa: E402
from decomposition.screen import cohort, run  # noqa: E402


def candidates(order, postings, contributions):
    seeds = list(map(int, order[:10]))
    edges = [(a, b) for a in seeds for b in sorted(postings[a].difference(seeds))]
    relevant = set(seeds) | {b for _, b in edges}
    vectors = {i: np.zeros(len(contributions)) for i in relevant}
    docs = np.array(sorted(relevant))
    for col, (idx, values) in enumerate(contributions):
        # Postings are sorted by document id.
        positions = np.searchsorted(idx, docs)
        for i, p in zip(docs, positions):
            if p < len(idx) and idx[p] == i:
                vectors[i][col] = values[p]
    pos = {int(i): j for j, i in enumerate(order)}
    scores = {key: {} for key in ("single", "pool", "sum", "union")}
    for a, b in edges:
        x, y = vectors[a], vectors[b]
        scores["pool"][b] = -pos[b]
        if a == seeds[0]:
            scores["single"][b] = -pos[b]
        for key, val in (
            ("sum", sum(x, 0.0) + sum(y, 0.0)),
            ("union", np.maximum(x, y).sum()),
        ):
            scores[key][b] = max(val, scores[key].get(b, -1))
    selected = {}
    for key, values in scores.items():
        extra = sorted(values, key=lambda b: (-values[b], pos[b]))[:10]
        chosen = seeds + extra
        for b in order[10:20]:
            if len(chosen) < 20 and b not in chosen:
                chosen.append(int(b))
        assert len(set(chosen)) == 20
        selected[key] = set(chosen)
    return selected, len(scores["single"]), len(edges)


def pilot(site, folder, *, include_overlap=False):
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
    for uid, q, _, gold in sample:
        weights = [
            engine.index[w] for w in sorted(set(run.tokens(q))) if w in engine.index
        ]
        scores = np.zeros(len(docs))
        for idx, v in weights:
            scores[idx] += v
        order = np.argsort(-scores, kind="stable")
        for i in order[:10]:
            if i not in cache:
                cache[i] = linked(run.tokens(engine.docs[i][1]), trie)
        selected, single_edges, all_edges = candidates(order, cache, weights)
        overlap = {}
        if include_overlap:
            retained = [selected["single"] & selected[k] for k in ("pool", "sum")]
            overlap = dict(
                pool_only=len(retained[0] - retained[1]),
                sum_only=len(retained[1] - retained[0]),
                changed=selected["pool"] != selected["sum"],
            )
        target = {ids[d] for d in gold}
        yield dict(
            **overlap,
            site=site,
            unit=uid,
            first=int(order[0] in target),
            single_edges=single_edges,
            all_edges=all_edges,
            **{k: int(target <= v) for k, v in selected.items()},
        )


if __name__ == "__main__":
    for site in ["mu", "wi", "hot"]:
        for row in pilot(site, Path(sys.argv[1])):
            print(json.dumps(row, separators=(",", ":")))
