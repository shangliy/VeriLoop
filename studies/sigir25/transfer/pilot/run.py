"""Query setup costs for certifying a finite-pool DCG comparison."""

import json
import math
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEIGHTS = [round(1_000_000 / math.log2(1 + r)) for r in range(1, 6)]


def tokens(text):
    return set(re.findall(r"\w+", text.casefold()))


def pool(row):
    if "paragraphs" in row:
        return [
            (p["title"] + " " + p["paragraph_text"], int(p["is_supporting"]))
            for p in row["paragraphs"]
        ]
    truth = {title for title, _ in row["supporting_facts"]}
    return [
        (title + " " + " ".join(lines), int(title in truth))
        for title, lines in row["context"]
    ]


def differences(row):
    q = tokens(row["question"])
    docs = pool(row)
    overlap = []
    similarity = []
    for text, _ in docs:
        d = tokens(text)
        hit = len(q & d)
        overlap.append(hit)
        similarity.append(hit / max(1, len(q | d)))
    delta = [0] * len(docs)
    for scores, sign in ((overlap, 1), (similarity, -1)):
        ranked = sorted(range(len(docs)), key=lambda j: -scores[j])
        for j, w in zip(ranked, WEIGHTS):
            delta[j] += sign * w
    return [(d, docs[j][1]) for j, d in enumerate(delta)]


def schedule(groups, cost, batch):
    blocks = []
    for i, items in enumerate(groups):
        ids = sorted(
            (j for j, (d, _) in enumerate(items) if d), key=lambda j: -abs(items[j][0])
        )
        if batch == "whole" and ids:
            mass = sum(abs(items[j][0]) for j in ids)
            blocks.append((-mass / (cost + len(ids)), i, 0, ids))
            continue
        best = 0
        total = 0
        cut = 0
        if batch and cost:
            for size, j in enumerate(ids, 1):
                total += abs(items[j][0])
                if total / (cost + size) > best:
                    best = total / (cost + size)
                    cut = size
            if cut:
                blocks.append((-best, i, 0, ids[:cut]))
        for rank, j in enumerate(ids[cut:], cut):
            blocks.append((-abs(items[j][0]), i, rank, [j]))
    for _, i, _, ids in sorted(blocks):
        for j in ids:
            yield i, j


def replay(groups, cost, batch, track=False):
    last = None
    revisits = 0
    lo = sum(min(0, d) for items in groups for d, _ in items)
    hi = sum(max(0, d) for items in groups for d, _ in items)
    opened = set()
    labels = 0
    for i, j in schedule(groups, cost, batch):
        if lo > 0 or hi < 0 or lo == hi:
            break
        d, y = groups[i][j]
        revisits += int(i in opened and i != last)
        last = i
        opened.add(i)
        labels += 1
        lo += d * y - min(0, d)
        hi += d * y - max(0, d)
    truth = sum(d * y for items in groups for d, y in items)
    if not lo <= truth <= hi or not (lo > 0 or hi < 0 or lo == hi):
        raise ValueError("uncertified result")
    return dict(
        labels=labels,
        opened=len(opened),
        cost=labels + cost * len(opened),
        interval=[lo, hi],
        **({"revisits": revisits} if track else {}),
    )


def run(folder):
    result = {}
    for line in (ROOT / "data.sha256").read_text().splitlines():
        expected, f = line.split()
        raw = (folder / f).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("changed " + f)
        groups = [differences(r) for r in json.loads(raw)]
        total = sum(d * y for items in groups for d, y in items)
        result[f] = dict(
            queries=len(groups),
            total=total,
            informative=sum(d != 0 for items in groups for d, y in items),
            costs={
                str(c): {
                    "single": replay(groups, c, False),
                    "batch": replay(groups, c, True),
                }
                for c in (0, 1, 4, 16)
            },
        )
    return result


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
