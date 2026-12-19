"""Explore whether challenging a baseline creates additional, distinct mechanisms."""

import json
import sys
from collections import Counter
from pathlib import Path
from compare import ROOT, NUMBERS, read_tsv, order, sha, drafts

SEED = {"value": 67341, "match": 61030}


def revised():
    return read_tsv(ROOT / "alternative.tsv", "case method control")


def package(work):
    if (
        sha(work / "alternative.jsonl")
        != "b792d75d232c3307718b1979f4369a67a476f96846c5ec778c05366ea48a9567"
    ):
        raise ValueError("wrong second-pass packet")
    a = drafts()["plain"]
    b = revised()
    q = list(map(json.loads, (work / "alternative.jsonl").read_text().splitlines()))
    key = json.loads((work / "key.json").read_text())
    for task, seed in SEED.items():
        data = []
        for i, s, x, y, background, source in zip(
            NUMBERS, order(seed), a, b, q, key, strict=True
        ):
            if (background["existing_method"], background["existing_control"]) != (
                x["method"],
                x["control"],
            ):
                raise ValueError("wrong base")
            item = dict(case=i, background=background["background"])
            if task == "match":
                item["reference"] = source["abstract"]
            for side, proposal in zip(
                "LR", (x, y) if s == "L" else (y, x), strict=True
            ):
                item[side] = {k: proposal[k] for k in ("method", "control")}
            data.append(json.dumps(item, sort_keys=True, ensure_ascii=False))
        (work / ("alt-" + task + ".jsonl")).write_text("\n".join(data) + "\n")


def stats():
    values = read_tsv(ROOT / "alt-value.tsv", "case better reason")
    matches = read_tsv(ROOT / "alt-match.tsv", "case left right hint target reason")
    rows = []
    for i, value, match, v, m in zip(
        NUMBERS,
        values,
        matches,
        order(SEED["value"]),
        order(SEED["match"]),
        strict=True,
    ):
        verdict = value["better"]
        if verdict not in ("L", "R", "tie", "U") or not {
            match["left"],
            match["right"],
        } <= {"A", "B", "C", "U"}:
            raise ValueError("unexpected ballot")
        slots = dict(L=match["left"], R=match["right"])
        base, alt = slots[m], slots["R" if m == "L" else "L"]
        better = (
            ("plain" if verdict == v else "alternative")
            if verdict in ("L", "R")
            else verdict
        )
        rows.append(dict(case=i, plain=base, alternative=alt, better=better))
    return dict(
        n=len(rows),
        summary={
            k: dict(Counter(r[k] for r in rows))
            for k in ("plain", "alternative", "better")
        },
        new=sum(r["alternative"] == "A" and r["plain"] != "A" for r in rows),
        lost=sum(r["alternative"] != "A" and r["plain"] == "A" for r in rows),
        cases=rows,
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        package(Path(sys.argv[1]))
    else:
        print(json.dumps(stats(), indent=2))
