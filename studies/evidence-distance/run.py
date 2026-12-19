"""Replay natural and paired retrieval, leaving QASPER text in the input archives."""

import hashlib
import json
import sys
import tarfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase13.distance import placements  # noqa: E402
from eval.phase13.predict import ARCHIVE, body, clean  # noqa: E402
from eval.phase13.score import match  # noqa: E402
from tools.evidence_sentences import expand_ranked, locate  # noqa: E402

TEST = "72a52a41193e2838b8074f80ac074b94f956b84886c36a61c58a7df4171bdd72"


def plain(rank, sec):
    ids = rank[:3]
    for i in rank[:3]:
        for j in [i + 1, i - 1]:
            if 0 <= j < len(sec) and sec[i] == sec[j] and j not in ids:
                ids.append(j)
    return (ids + [i for i in rank if i not in ids])[:6]


def expanded(texts, sec, rank):
    return [r["index"] for r in expand_ranked(texts, sec, rank)]


def score(ids, proofs, texts):
    def hit(xs):
        return int(any(set(p).issubset(xs) for p in proofs))

    size = [len(texts[i].split()) for i in ids]
    n = sum(sum(size[: j + 1]) <= 500 for j in range(len(size)))
    return dict(
        hit=hit(ids),
        words=sum(size),
        cap=hit(ids[:n]),
        used=sum(size[:n]),
        count=len(ids),
    )


def intervention(sec, texts, rank, pair):
    cases = list(placements(sec, *pair))
    if not cases:
        return None
    out = {"starts": len(cases) // 2}
    rivals = [i for i in rank if i not in pair][:3]
    out["removed"] = len(rivals)
    for name, drop in [("full", []), ("reduced", rivals)]:
        r = [i for i in rank if i not in drop]
        val = dict(
            base=int(set(pair) <= set(r[:6])),
            anchors=len(set(pair) & set(r[:3])),
            near=0,
            far=0,
        )
        for gap, order, target in cases:
            inv = {i: j for j, i in enumerate(order)}
            picks = expanded([texts[i] for i in order], sec, [inv[i] for i in r])
            val["near" if gap == 1 else "far"] += int(target.issubset(picks))
        out[name] = val
    return out


def run(path, split):
    if hashlib.sha256(path.read_bytes()).hexdigest() != (
        TEST if split == "test" else ARCHIVE
    ):
        raise ValueError("unexpected QASPER archive")
    with tarfile.open(path) as tar:
        data = json.load(tar.extractfile(f"qasper-{split}-v0.3.json"))
    counts = Counter()
    rows = []
    for pid, p in data.items():
        sec, texts = body(p)
        for q, (qid, sets, status) in zip(p["qas"], match(p), strict=True):
            counts.update(status)
            if not sets:
                continue
            rank = locate(texts, clean(q["question"]), None)
            methods = dict(
                three=rank[:3],
                six=rank[:6],
                plain=plain(rank, sec),
                context=expanded(texts, sec, rank),
            )
            proofs = sorted(set(map(tuple, sets)))
            row = dict(
                paper=pid,
                id=qid,
                multi=min(map(len, proofs)) > 1,
                **{k: score(ids, proofs, texts) for k, ids in methods.items()},
            )
            # Exploratory robustness check after the primary analysis.
            row["first_multi"] = len(sets[0]) > 1
            row["first_delta"] = int(set(sets[0]) <= set(methods["context"])) - int(
                set(sets[0]) <= set(methods["six"])
            )
            if len(proofs) == 1 and len(proofs[0]) == 2:
                row["experiment"] = intervention(sec, texts, rank, proofs[0])
            rows.append(row)
    return dict(
        papers=len(data),
        questions=sum(len(p["qas"]) for p in data.values()),
        annotations=dict(counts),
        rows=rows,
    )


if __name__ == "__main__":
    for name, path in zip(("test", "train"), sys.argv[1:], strict=True):
        result = run(Path(path), name)
        (HERE / (name + ".json")).write_text(
            json.dumps(result, separators=(",", ":")) + "\n"
        )
