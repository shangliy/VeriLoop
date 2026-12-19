"""Exploratory section-matched replacement for actual neighbors."""

import hashlib
import json
import random
import sys
import tarfile
from collections import Counter
from pathlib import Path

from run import (
    ARCHIVE,
    HERE,
    TEST,
    body,
    clean,
    expanded,
    locate,
    match,
    plain,
)

DRAWS = 256


def matched(rank, sec, rng):
    anchors = rank[:3]
    neighbors = plain(anchors, sec)[len(anchors) :]
    quota = Counter(sec[i] for i in neighbors)
    pools = {
        k: [i for i, s in enumerate(sec) if s == k and i not in anchors] for k in quota
    }
    for _ in range(DRAWS):
        ids = anchors.copy()
        for k, n in quota.items():
            ids.extend(rng.sample(pools[k], n))
        for i in rank[3:]:
            if len(ids) == 6:
                break
            if i not in ids:
                ids.append(i)
        yield ids


def evaluate(path, split):
    if hashlib.sha256(path.read_bytes()).hexdigest() != (
        TEST if split == "test" else ARCHIVE
    ):
        raise ValueError("Unexpected archive")
    with tarfile.open(path) as f:
        data = json.load(f.extractfile(f"qasper-{split}-v0.3.json"))
    reference = {
        r["id"]: r for r in json.loads((HERE / (split + ".json")).read_text())["rows"]
    }
    rows = []
    for paper in data.values():
        sec, texts = body(paper)
        for q, (qid, sets, _) in zip(paper["qas"], match(paper), strict=True):
            if not sets:
                continue
            r = reference[qid]
            rank = locate(texts, clean(q["question"]), None)
            proofs = [set(x) for x in sets]
            gold = set.union(*proofs)
            row = dict(id=qid)
            for key, ids in [
                ("six", rank[:6]),
                ("plain", plain(rank, sec)),
                ("context", expanded(texts, sec, rank)),
            ]:
                assert int(any(p.issubset(ids) for p in proofs)) == r[key]["hit"]
                row[key] = int(not gold.isdisjoint(ids))
            row["matched"] = sum(
                any(p.issubset(ids) for p in proofs)
                for ids in matched(rank, sec, random.Random(qid))
            )
            rows.append(row)
    assert len(rows) == len(reference)
    return rows


if __name__ == "__main__":
    for name, path in zip(("test", "train"), sys.argv[1:], strict=True):
        rows = evaluate(Path(path), name)
        (HERE / (name + "-control.json")).write_text(
            json.dumps(dict(draws=DRAWS, rows=rows), separators=(",", ":")) + "\n"
        )
