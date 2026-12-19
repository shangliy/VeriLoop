"""Cross-check ranking and evaluation using sparse scalar scores and token slices."""

import math
import heapq
import json
from collections import defaultdict, Counter
from pathlib import Path
import sys
import run


class Scalar:
    def __init__(self, docs, terms):
        self.docs = sorted(docs)
        self.post = defaultdict(dict)
        self.length = []
        for i, (t, b) in enumerate(self.docs):
            words = run.tokens(t) + run.tokens(b)
            self.length.append(len(words))
            for word, freq in Counter(words).items():
                if word in terms:
                    self.post[word][i] = freq
        self.avg = sum(self.length) / len(self.docs)

    def rank(self, q):
        scores = Counter()
        for word in sorted(set(run.tokens(q))):
            index = self.post[word]
            for i, n in index.items():
                scores[i] += (
                    math.log((len(self.docs) + 1) / (len(index) + 0.5))
                    * n
                    * 2.2
                    / (n + 1.2 * (0.25 + 0.75 * self.length[i] / self.avg))
                )
        ids = heapq.nsmallest(20, scores, key=lambda i: (-scores[i], i))
        if len(ids) < 20:
            ids.extend(i for i in range(min(20, len(self.docs))) if i not in scores)
        return [self.docs[i] for i in ids[:20]]


def check(ranked, gold):
    body = run.tokens(ranked[0][1])
    exact = loose = 1
    for j in reversed(range(1, len(ranked))):
        name = run.tokens(ranked[j][0])
        if name and all(w in body for w in name):
            loose = j
            if any(body[i : i + len(name)] == name for i in range(len(body))):
                exact = j

    def hit(j):
        return sorted([ranked[0], ranked[j]]) == sorted(gold)

    first = ranked[0] in gold
    alt = dict(
        first=first,
        reachable=first and all(d in ranked for d in gold),
        base=hit(1),
        simple=hit(loose),
        exact=hit(exact),
        disagree=ranked[loose] != ranked[exact],
        wins=hit(exact) and not hit(loose),
        losses=hit(loose) and not hit(exact),
    )
    if alt != original(ranked, gold):
        raise ValueError("Selector mismatch")
    return alt


if __name__ == "__main__":
    original = run.evaluate
    run.evaluate = check
    run.BM25 = Scalar
    result = json.loads((run.ROOT / "pilot/result.json").read_text())
    for s in json.loads((run.ROOT / "raw.json").read_text()):
        k = s["key"]
        actual = run.run(s, Path(sys.argv[1]) / ("d05" + k))
        if actual != result[k]:
            raise ValueError((actual, result[k]))
        print(k, "verified")
