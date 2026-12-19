"""Bind two candidate sets to the same inputs, then decode blinded judgments."""

import csv
import hashlib
import json
import random
import sys
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARMS = ("plain", "guided")
NUMBERS = list(range(1, 51))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_tsv(path, fields):
    with path.open(encoding="utf8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames != fields.split():
            raise ValueError(f"header {path}")
        rows = list(reader)
    if [r["case"] for r in rows] != list(map(str, NUMBERS)) or any(
        None in r or not all(x and x.strip() for x in r.values()) for r in rows
    ):
        raise ValueError(f"case or content mismatch {path}")
    return rows


def drafts():
    return {arm: read_tsv(ROOT / f"{arm}.tsv", "case method control") for arm in ARMS}


def order(seed):
    rng = random.Random(seed)
    sides = ["L"] * 25 + ["R"] * 25
    rng.shuffle(sides)
    return sides


def packet(work):
    if (
        sha(work / "questions.jsonl")
        != "2a64da90e68023b5d365bef71a476f6ecbe7bf7db6cccc237ed4f9100895fcb5"
    ):
        raise ValueError("background changed")
    q = list(map(json.loads, (work / "questions.jsonl").read_text().splitlines()))
    paper = json.loads((work / "key.json").read_text())
    arms = drafts()
    for i, arm in enumerate(ARMS, 1):
        if sha(work / f"answer-{i}.tsv") != sha(ROOT / f"{arm}.tsv"):
            raise ValueError("copy mismatch")
    for task, seed in (("value", 78129), ("match", 10987)):
        out = []
        for n, side, bg, p in zip(NUMBERS, order(seed), q, paper, strict=True):
            if bg["case"] != n:
                raise ValueError("unaligned")
            info = {"case": n, "background": bg["background"]}
            if task == "match":
                info["reference"] = p["abstract"]
            for k, arm in zip((side, "R" if side == "L" else "L"), ARMS, strict=True):
                d = arms[arm][n - 1]
                info[k] = dict(method=d["method"], control=d["control"])
            out.append(json.dumps(info, ensure_ascii=False, sort_keys=True))
        (work / f"{task}.jsonl").write_text("\n".join(out) + "\n")


def scoring():
    arms = drafts()
    match = read_tsv(ROOT / "match.tsv", "case left right hint target reason")
    value = read_tsv(ROOT / "value.tsv", "case better reason")
    results = []
    for i, ma, va, ms, vs in zip(
        NUMBERS, match, value, order(10987), order(78129), strict=True
    ):
        grades = [ma["left"], ma["right"]]
        if (
            not set(grades) <= {"A", "B", "C", "U"}
            or ma["hint"] not in ("yes", "no", "unclear")
            or va["better"] not in ("L", "R", "tie", "U")
        ):
            raise ValueError("unknown grade")
        better = va["better"]
        if better in ("L", "R"):
            better = ARMS[int(better != vs)]
        results.append(
            dict(
                case=i,
                plain=grades[ms == "R"],
                guided=grades[ms == "L"],
                better=better,
                hint=ma["hint"],
            )
        )

    def summarize(rows):
        return dict(
            n=len(rows),
            grades={k: dict(Counter(r[k] for r in rows)) for k in ARMS},
            matched=dict(
                Counter(
                    "both"
                    if r["guided"] == r["plain"] == "A"
                    else "plain"
                    if r["plain"] == "A"
                    else "guided"
                    if r["guided"] == "A"
                    else "neither"
                    for r in rows
                )
            ),
            preference=dict(Counter(r["better"] for r in rows)),
        )

    lengths = {}
    for arm, ds in arms.items():
        lengths[arm] = {}
        for k, low, high in (("method", 40, 85), ("control", 20, 60)):
            values = [len(d[k]) for d in ds]
            lengths[arm][k] = dict(
                mean=statistics.mean(values),
                outside=sum(not low <= n <= high for n in values),
            )
    return dict(
        all=summarize(results),
        no_explicit_hint=summarize([r for r in results if r["hint"] == "no"]),
        hint=dict(Counter(r["hint"] for r in results)),
        lengths=lengths,
        left_right=dict(Counter(r["better"] for r in value)),
        cases=results,
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        packet(Path(sys.argv[1]))
    else:
        print(json.dumps(scoring(), ensure_ascii=False, indent=2))
