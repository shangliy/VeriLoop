"""Score complete alternative rationales, preserving input and extraction coverage."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase13.predict import body, papers, predict, clean  # noqa: E402
from eval.phase12.predict import load  # noqa: E402
from eval.phase12.score import HERE as OLD  # noqa: E402
from tools.evidence_sentences import context, locate  # noqa: E402
from tools.evidence_ledger import _unique_json_pairs  # noqa: E402


def record(qid, texts, ranked, expanded):
    return dict(
        id=qid,
        size=len(texts),
        ranked=ranked,
        expanded=expanded,
        words={str(i): len(texts[i].split()) for i in set(ranked + expanded)},
    )


def development(path):
    previous = json.loads((OLD / "labels.json").read_text())
    rows = []
    truth = {}
    for ids, claim, texts in load(path):
        qid = "/".join(map(str, ids))
        ranked = locate(texts, claim, limit=6)
        expanded = [m["index"] for m in context(texts, claim, [0] * len(texts))]
        rows.append(record(qid, texts, ranked, expanded))
        truth[qid] = previous[qid]["sets"]
    return rows, truth


def match(paper):
    _, texts = body(paper)
    positions = defaultdict(list)
    for i, p in enumerate(texts):
        positions[p].append(i)
    for q in paper["qas"]:
        sets = []
        status = Counter()
        for annotation in q["answers"]:
            a = annotation["answer"]
            if a["unanswerable"]:
                status["unanswerable"] += 1
                continue
            evidence = [positions.get(clean(v), []) for v in a["evidence"]]
            if not evidence:
                status["empty"] += 1
            elif any(len(hit) != 1 for hit in evidence):
                status["unmapped_or_ambiguous"] += 1
            else:
                status["usable"] += 1
                sets.append(sorted({hit[0] for hit in evidence}))
        yield q["question_id"], sets, status


def annotated(data):
    truth = {}
    counts = Counter()
    for paper in data.values():
        for qid, sets, status in match(paper):
            counts.update(status)
            truth[qid] = sets
    return dict(answers=dict(counts), sets=truth)


def read(path):
    rows = [
        json.loads(s, object_pairs_hook=_unique_json_pairs)
        for s in path.read_text().splitlines()
    ]
    if len(rows) != 1005 or len({r["paper"] for r in rows}) != 281:
        raise ValueError("unexpected corpus size")
    return rows


def summarize(rows, truth):
    if len(rows) != len(truth) or {r["id"] for r in rows} != truth.keys():
        raise ValueError("missing or duplicate questions")
    counts = defaultdict(lambda: defaultdict(Counter))
    for r in rows:
        sets = truth[r["id"]]
        arms = {"three": r["ranked"][:3], "six": r["ranked"], "context": r["expanded"]}
        if r["expanded"][: len(arms["three"])] != arms["three"]:
            raise ValueError("lost original hits")
        for ids in [*sets, *arms.values()]:
            if len(set(ids)) != len(ids) or any(
                type(i) is not int or not 0 <= i < r["size"] for i in ids
            ):
                raise ValueError("invalid paragraph IDs")
        if any(not s for s in sets) or any(len(s) > 6 for s in arms.values()):
            raise ValueError("invalid evidence or budget")
        if not sets:
            continue
        complete = {
            name: any(set(ids).issuperset(s) for s in sets)
            for name, ids in arms.items()
        }
        for name, ids in arms.items():
            for subset in ["all", "multi"] if min(map(len, sets)) > 1 else ["all"]:
                counts[subset][name].update(
                    dict(
                        n=1,
                        complete=int(complete[name]),
                        any=int(any(set(ids).intersection(s) for s in sets)),
                        units=len(ids),
                        words=sum(r["words"][str(i)] for i in ids),
                        gained=int(complete[name] and not complete["six"]),
                        lost=int(not complete[name] and complete["six"]),
                    )
                )
    return dict(total=len(rows), excluded=sum(not s for s in truth.values()), **counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("qasper", type=Path)
    p.add_argument("scifact", type=Path)
    p.add_argument("--save", type=Path)
    a = p.parse_args()
    data = papers(a.qasper)
    frozen = read(HERE / "predictions.jsonl")
    if list(predict(data)) != frozen:
        raise ValueError("retrieval changed")
    labels = annotated(data)
    result = dict(
        qasper=summarize(frozen, labels["sets"]),
        answers=labels["answers"],
        development=summarize(*development(a.scifact)),
    )
    if a.save:
        with a.save.open("x") as stream:
            print(json.dumps(labels, sort_keys=True), file=stream)
    print(json.dumps(result, indent=2))
