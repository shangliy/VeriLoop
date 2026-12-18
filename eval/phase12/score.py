"""Evaluate a frozen retrieval receipt and reconstruct the gold joins."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase12.predict import inputs, SAMPLE  # noqa: E402
from tools.source_triage import interpret  # noqa: E402
from tools.evidence_ledger import _unique_json_pairs  # noqa: E402

ARMS = ("single", "three")


def identifier(row):
    return "/".join(map(str, row["ids"]))


def read(path):
    rows = [
        json.loads(line, object_pairs_hook=_unique_json_pairs)
        for line in path.read_text().splitlines()
    ]
    if (
        len(rows) != 367
        or len(set(map(identifier, rows))) != 367
        or sum(r["selected"] for r in rows) != SAMPLE
    ):
        raise ValueError("invalid coverage")
    for row in rows:
        ranked = row["ranked"]
        if (
            len(ranked) > 3
            or len(set(ranked)) != len(ranked)
            or any(type(i) is not int or not 0 <= i < row["sentences"] for i in ranked)
        ):
            raise ValueError("invalid retrieval")
        for name in ARMS:
            arm = row["arms"][name]
            if ("nli" in arm) != bool(row["selected"] and ranked):
                raise ValueError("missing or extra NLI vote")
            if "nli" in arm:
                v = arm["nli"]
                if interpret(v["logits"], v["length"]) != v["signal"] or (
                    v["length"] > 512 and v["logits"]
                ):
                    raise ValueError("inconsistent NLI prediction")
    return rows


def gold(archive, rows):
    expected, requests = inputs(archive)
    for linked in requests.values():
        vote = rows[linked[0][0]]["arms"][linked[0][1]]["nli"]
        for i, name in linked:
            expected[i]["arms"][name]["nli"] = vote
    if rows != expected:
        raise ValueError("input, retrieval or repeated vote differs")
    with tarfile.open(archive) as f:
        annotations = {
            r["id"]: r["evidence"]
            for r in map(json.loads, f.extractfile("data/claims_train.jsonl"))
        }
    out = {}
    for row in rows:
        claim, doc = row["ids"]
        groups = annotations[claim][str(doc)]
        labels = {g["label"] for g in groups}
        if len(labels) != 1 or not labels <= {"SUPPORT", "CONTRADICT"}:
            raise ValueError("ambiguous annotation")
        out[identifier(row)] = dict(
            label=labels.pop(), sets=[g["sentences"] for g in groups]
        )
    return out


def coverage(group, truth):
    result = {}
    for name in ("lead", *ARMS):
        any_hit = complete = cost = 0
        for row in group:
            chosen = (
                set(range(min(3, row["sentences"])))
                if name == "lead"
                else set(row["ranked"][: 1 if name == "single" else 3])
            )
            sets = truth[identifier(row)]["sets"]
            any_hit += any(chosen.intersection(s) for s in sets)
            complete += any(chosen.issuperset(s) for s in sets)
            cost += len(chosen)
        result[name] = dict(any=any_hit, complete=complete, sentences=cost)
    return dict(pairs=len(group), **result)


def decisions(group):
    sample = [r for r in group if r["selected"]]
    result = dict(
        pairs=len(group), full=sum(r["full"] for r in group), model_pairs=len(sample)
    )
    for name in ARMS:
        votes = [r["arms"][name]["review"] for r in group]
        model = [
            r["arms"][name].get("nli", dict(signal="NO_MATCH", length=0))
            for r in sample
        ]
        counts = Counter(v["signal"] for v in model)
        result[name] = dict(
            referred=sum(votes),
            added=sum(v and not r["full"] for v, r in zip(votes, group, strict=True)),
            removed=sum(not v and r["full"] for v, r in zip(votes, group, strict=True)),
            tokens=sum(v["length"] for v in model),
            priority=counts["CONTRADICTION"],
            neutral=counts["NEUTRAL"],
            entailment=counts["ENTAILMENT"],
            unresolved=counts["NO_MATCH"] + counts["TRUNCATED"],
            broad=len(model) - counts["ENTAILMENT"],
        )
    return result


def summarize(rows, truth):
    if len(rows) != len(truth) or set(map(identifier, rows)) != truth.keys():
        raise ValueError("missing or duplicate row")
    multi = []
    for r in rows:
        item = truth[identifier(r)]
        if (
            item["label"] not in {"SUPPORT", "CONTRADICT"}
            or not item["sets"]
            or any(
                not s
                or any(type(i) is not int or not 0 <= i < r["sentences"] for i in s)
                for s in item["sets"]
            )
        ):
            raise ValueError("invalid rationale")
        if all(len(set(s)) > 1 for s in item["sets"]):
            multi.append(r)
    return dict(
        all=coverage(rows, truth),
        multi=coverage(multi, truth),
        no_match=sum(not r["ranked"] for r in rows),
        by_label={
            label: decisions(
                [r for r in rows if truth[identifier(r)]["label"] == label]
            )
            for label in ("SUPPORT", "CONTRADICT")
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--save", type=Path)
    a = p.parse_args()
    rows = read(HERE / "predictions.jsonl")
    truth = gold(a.archive, rows)
    report = summarize(rows, truth)
    if a.save:
        with a.save.open("x") as f:
            print(json.dumps(truth, sort_keys=True), file=f)
    print(json.dumps(report, indent=2))
