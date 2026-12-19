"""Constraints and fresh ballots for the post hoc limited-length proposals."""

import sys
import json
from pathlib import Path
from compare import drafts, read_tsv, ROOT, NUMBERS, order
from collections import Counter

SEEDS = {"match": 63726, "value": 17250}


def check():
    base = drafts()["plain"]
    new = read_tsv(ROOT / "concise.tsv", "case method control")
    for a, b in zip(base, new, strict=True):
        for field in ("method", "control"):
            if len(b[field]) > len(a[field]):
                raise ValueError(f"over limit in {b['case']} {field}")
    return base, new


def packet(work):
    base, new = check()
    cues = list(map(json.loads, (work / "limited.jsonl").read_text().splitlines()))
    keys = json.loads((work / "key.json").read_text())
    for kind, seed in SEEDS.items():
        data = []
        for i, slot, a, b, cue, source in zip(
            NUMBERS, order(seed), base, new, cues, keys, strict=True
        ):
            if cue["case"] != i or any(
                len(a[k]) != cue[k + "_max"] for k in ("method", "control")
            ):
                raise ValueError("bad cue")
            item = dict(case=i, background=cue["background"])
            if kind == "match":
                item["reference"] = source["abstract"]
            for label, proposal in zip(
                "LR", [a, b] if slot == "L" else [b, a], strict=True
            ):
                item[label] = {
                    field: proposal[field] for field in ("method", "control")
                }
            data.append(json.dumps(item, sort_keys=True, ensure_ascii=False))
        (work / f"short-{kind}.jsonl").write_text("\n".join(data) + "\n")


def stats():
    base, new = check()
    grades = read_tsv(ROOT / "short-match.tsv", "case left right hint target reason")
    choices = read_tsv(ROOT / "short-value.tsv", "case better reason")
    outcomes = []
    for i, ma, va, m, v in zip(
        NUMBERS,
        grades,
        choices,
        order(SEEDS["match"]),
        order(SEEDS["value"]),
        strict=True,
    ):
        if not {ma["left"], ma["right"]} <= {"A", "B", "C", "U"} or va[
            "better"
        ] not in ("L", "R", "tie", "U"):
            raise ValueError("invalid judge result")
        winner = va["better"]
        outcomes.append(
            dict(
                case=i,
                plain=ma["left" if m == "L" else "right"],
                concise=ma["right" if m == "L" else "left"],
                better=("plain" if winner == v else "concise")
                if winner in ("L", "R")
                else winner,
            )
        )
    return dict(
        n=len(outcomes),
        summary={
            k: Counter(o[k] for o in outcomes) for k in ("plain", "concise", "better")
        },
        mean_length=[
            sum(len(r["method"]) + len(r["control"]) for r in arm) / len(arm)
            for arm in (base, new)
        ],
        cases=outcomes,
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        packet(Path(sys.argv[1]))
    else:
        print(json.dumps(stats(), indent=2))
