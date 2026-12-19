"""Review changed proposals against the same nearest neighbor, retaining ties."""

from collections import Counter
import json
from pathlib import Path
import random
import sys
from display import table, lock
from materials import ROOT
from changes import build


def decisions():
    original = table("derive", 4)
    new = table("refine", 4)
    changed = {}
    for i, ((old, _, _), (op, current, test)) in enumerate(
        zip(original, new, strict=True), 1
    ):
        if not (55 <= len(current) <= 85 and 20 <= len(test) <= 55) or op != (
            "keep" if current == old else "edit"
        ):
            raise ValueError(("edit", i))
        if op == "edit":
            changed[i] = (old, current)
    return changed


def order():
    changed = decisions()
    sides = (["L", "R"] * 25)[: len(changed)]
    random.Random(7135).shuffle(sides)
    return dict(zip(changed, sides, strict=True))


def packets(w):
    lock("edit-input.sha256", w)
    bg = list(map(json.loads, (w / "refine.jsonl").read_text().splitlines()))
    if build(w) != (w / "refine.jsonl").read_text():
        raise ValueError("input changed")
    choices = decisions()
    out = {}
    for k in ("one", "two"):
        items = []
        for i, side in order().items():
            lft, rgt = choices[i]
            if (side == "R") != (k == "two"):
                lft, rgt = rgt, lft
            p = bg[i - 1]
            items.append(dict(case=i, task=p["task"], prior=p["prior"], L=lft, R=rgt))
        out[k] = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in items)
    return out


def assess():
    ballot = {}
    for k in ("one", "two"):
        rows = (ROOT / (k + ".tsv")).read_text().splitlines()
        ballot[k] = {}
        for (n, side), line in zip(order().items(), rows, strict=True):
            i, v, reason = line.split("\t")
            if i != str(n) or v not in ("L", "R", "T", "U") or not reason.strip():
                raise ValueError(("vote", i))
            old = side if k == "one" else ("R" if side == "L" else "L")
            ballot[k][n] = (
                ("original" if v == old else "revision") if v in ("L", "R") else v
            )
    results = []
    for i in range(1, 51):
        a, b = [b.get(i, "keep") for b in ballot.values()]
        results.append(dict(case=i, one=a, two=b, joint=a if a == b else "split"))
    return dict(all=Counter(r["joint"] for r in results), cases=results)


if __name__ == "__main__":
    lock("change-plan.sha256")
    lock("revised.sha256")
    if sys.argv[1:2] == ["--display"]:
        folder = Path(sys.argv[2])
        for name, text in packets(folder).items():
            (folder / (name + ".jsonl")).write_text(text)
        print(len(order()))
    else:
        lock("ballots.sha256")
        data = json.dumps(assess(), indent=2) + "\n"
        if sys.argv[1:] == ["--render"]:
            (ROOT / "edits.json").write_text(data)
        elif data != (ROOT / "edits.json").read_text():
            raise ValueError("check edits")
        elif len(sys.argv) > 1:
            folder = Path(sys.argv[1])
            for name, text in packets(folder).items():
                if (folder / (name + ".jsonl")).read_text() != text:
                    raise ValueError("changed review materials")
        print("Revision checked.")
