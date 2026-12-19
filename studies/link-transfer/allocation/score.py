"""Produce anonymous paired rows, with no training or parameter selection."""

import json
from collections import defaultdict
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from decomposition.screen import cohort, run  # noqa: E402


def linked(body, trie):
    hits = set()
    for i in range(len(body)):
        node = trie
        for j in range(i, len(body)):
            node = node.get(body[j])
            if node is None:
                break
            hits.update(node.get(None, ()))
    return hits


def allocate(order, links, keep, positions):
    chosen = list(map(int, order[:keep]))
    todo = links.difference(chosen)
    chosen.extend(sorted(todo, key=positions.__getitem__)[: 20 - keep])
    chosen.extend(
        int(j) for j in order[keep:20] if j not in chosen and len(chosen) < 20
    )
    if len(set(chosen)) != 20:
        raise ValueError("slot count")
    return set(chosen), min(20 - keep, len(todo))


def rows(site, folder):
    sample, docs = cohort(site, folder)
    index = run.BM25(docs, {w for _, q, _, _ in sample for w in run.tokens(q)})
    ids = {doc: i for i, doc in enumerate(index.docs)}
    trie = {}
    titles = []
    by_title = defaultdict(set)
    lengths = set()
    for i, (title, _) in enumerate(index.docs):
        words = run.tokens(title)
        titles.append(tuple(words))
        node = trie
        for w in words:
            node = node.setdefault(w, {})
        if words:
            node.setdefault(None, []).append(i)
            by_title[tuple(words)].add(i)
            lengths.add(len(words))
    for uid, q, _, gold in sample:
        words = set(run.tokens(q))
        scores = np.zeros(len(docs))
        for w in sorted(words):
            if w in index.index:
                idx, v = index.index[w]
                scores[idx] += v
        order = np.argsort(-scores, kind="stable")
        positions = np.empty_like(order)
        positions[order] = np.arange(len(order))
        first = order[0]
        body = run.tokens(index.docs[first][1])
        links = linked(body, trie)
        if links != set().union(
            *(
                by_title.get(tuple(body[i : i + n]), ())
                for n in lengths
                for i in range(len(body) - n + 1)
            )
        ):
            raise ValueError("title index mismatch")
        a = set(order[:20])
        b, nb = allocate(order, links, 10, positions)
        m, nm = allocate(order, links, 15, positions)
        s = scores[first]
        x = [
            len(words),
            float(s),
            float((s - scores[order[1]]) / s) if s else 0,
            float(scores[order[9]] / s) if s else 0,
            len(body),
            len(words.intersection(body)) / max(1, len(words)),
            len({titles[j] for j in order[1:10] if j in links}),
        ]
        target = {ids[d] for d in gold}
        yield dict(
            site=site,
            unit=uid,
            x=x,
            first=int(first in target),
            pairs=[int(target <= z) for z in (a, b, m)],
            available=len(links.difference(order[:10])),
            selected=[nb, nm],
            new=[len(b - a), len(m - a)],
        )


if __name__ == "__main__":
    for site in ["mu", "wi", "hot"]:
        for row in rows(site, Path(sys.argv[1])):
            print(json.dumps(row, separators=(",", ":")))
