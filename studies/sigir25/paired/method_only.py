"""Post hoc ablation. Hide control text and redraw proposal positions."""

from compare import ROOT, drafts, read_tsv, order, NUMBERS
import json
import sys
from collections import Counter
from pathlib import Path


def make(work):
    arms = drafts()
    data = []
    for i, bg, side in zip(
        NUMBERS,
        map(json.loads, (work / "questions.jsonl").read_text().splitlines()),
        order(70027),
        strict=True,
    ):
        methods = [a[i - 1]["method"] for a in arms.values()]
        if side == "R":
            methods.reverse()
        data.append(
            dict(case=i, background=bg["background"], L=methods[0], R=methods[1])
        )
    (work / "method.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in data)
    )


def score():
    original = read_tsv(ROOT / "value.tsv", "case better reason")
    rows = read_tsv(ROOT / "method.tsv", "case better reason")

    def label(r, s):
        v = r["better"]
        if v not in ("L", "R", "tie", "U"):
            raise ValueError("unknown vote")
        return ("plain" if s == v else "guided") if v in ("L", "R") else v

    full = [label(r, s) for r, s in zip(original, order(78129), strict=True)]
    methods = [label(r, s) for r, s in zip(rows, order(70027), strict=True)]
    return dict(
        full=Counter(full),
        method=Counter(methods),
        joint=Counter(a + " -> " + b for a, b in zip(full, methods, strict=True)),
        by_case=methods,
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        make(Path(sys.argv[1]))
    else:
        print(json.dumps(score(), indent=2))
