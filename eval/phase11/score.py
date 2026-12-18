"""Replay receipt decisions and join document-level SciFact judgments."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase10.predict import pair, read_table  # noqa: E402
from eval.phase11.predict import cases, inputs  # noqa: E402
from tools.source_triage import interpret  # noqa: E402
from tools.evidence_ledger import _unique_json_pairs  # noqa: E402


def read(path):
    rows = [
        json.loads(line, object_pairs_hook=_unique_json_pairs)
        for line in path.read_text().splitlines()
    ]
    ids = {tuple(r["ids"]) for r in rows}
    if len(ids) != 209 or len(rows) != 209 or len({a for a, b in ids}) != 188:
        raise ValueError("unexpected pair coverage")
    for r in rows:
        nli = r["nli"]
        if nli["signal"] != interpret(nli["logits"], nli["length"]) or (
            nli["length"] > 512 and nli["logits"]
        ):
            raise ValueError("invalid classification")
    return rows


def labels(path, rows):
    for (expected, _), r in zip(inputs(path), rows, strict=True):
        if json.loads(json.dumps(expected)) != {
            k: v for k, v in r.items() if k != "nli"
        }:
            raise ValueError("input or wording decision changed")
    out = {}
    for ids, _, _, _, groups in cases(path):
        votes = {g["label"] for g in groups}
        if len(votes) != 1 or not votes <= {"SUPPORT", "CONTRADICT"}:
            raise ValueError("ambiguous judgment")
        out["/".join(map(str, ids))] = votes.pop()
    return out


def summarize(rows, truth):
    grouped = {"SUPPORT": [], "CONTRADICT": []}
    used = set()
    for r in rows:
        k = "/".join(map(str, r["ids"]))
        if k in used or k not in truth:
            raise ValueError("duplicate or missing pair")
        used.add(k)
        grouped[truth[k]].append(r)
    if used != truth.keys():
        raise ValueError("extra labels")

    def stats(group):
        new = [bool(r["candidate"]["flags"]) for r in group]
        changes = Counter((r["baseline"], v) for r, v in zip(group, new, strict=True))
        signals = Counter(r["nli"]["signal"] for r in group)
        return dict(
            n=len(group),
            baseline=sum(r["baseline"] for r in group),
            candidate=sum(new),
            added=changes[False, True],
            removed=changes[True, False],
            localized=sum(r["candidate"]["localized"] for r in group),
            metadata_removed=sum(r["candidate"]["metadata_removed"] for r in group),
            nli={
                k: signals[k]
                for k in ("ENTAILMENT", "NEUTRAL", "CONTRADICTION", "TRUNCATED")
            },
        )

    return {k: stats(v) for k, v in grouped.items()}


def overlap(path, previous):
    before = {t.casefold() for row in read_table(previous) for t in pair(row)}
    after = {
        text.casefold()
        for _, claim, abstract, rationale, _ in cases(path)
        for text in (claim, abstract, rationale)
    }
    return dict(
        prior_fields=len(before),
        current_fields=len(after),
        exact_matches=len(before & after),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("previous", type=Path)
    p.add_argument("--labels", type=Path)
    a = p.parse_args()
    rows = read(HERE / "predictions.jsonl")
    truth = labels(a.archive, rows)
    if a.labels:
        with a.labels.open("x") as f:
            print(json.dumps(truth, indent=2, sort_keys=True), file=f)
    print(
        json.dumps(
            dict(
                overlap=overlap(a.archive, a.previous), results=summarize(rows, truth)
            ),
            indent=2,
        )
    )
