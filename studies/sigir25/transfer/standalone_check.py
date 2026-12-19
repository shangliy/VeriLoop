"""Sensitivity to removing problem context from the first three-arm display."""

import sys
import json
from pathlib import Path
from collections import Counter
from evaluate import decode, PAIRS, evaluate, verify
from packets import ROOT, load, orders, rows, lock

HERE = ROOT / "standalone"


def display(work, write):
    arms = load()
    for name, flip in (("first", False), ("reverse", True)):
        lines = []
        for i, (_, v) in enumerate(orders()):
            if flip:
                v = v[::-1]
            lines.append(
                json.dumps(
                    dict(
                        case=i + 1,
                        **{
                            letter: arms[k][i]
                            for letter, k in zip("XYZ", v, strict=True)
                        },
                    ),
                    ensure_ascii=False,
                )
            )
        text = "\n".join(lines) + "\n"
        path = work / f"solo-{name}.jsonl"
        if write:
            path.write_text(text)
        elif path.read_text() != text:
            raise ValueError("changed display")


def assess():
    cases = []
    for i, ((_, v), a, b, r) in enumerate(
        zip(
            orders(),
            rows(HERE / "first.tsv", 3),
            rows(HERE / "reverse.tsv", 3),
            evaluate()["cases"],
            strict=True,
        ),
        1,
    ):
        p = decode(a[0], v)
        q = decode(b[0], v[::-1])
        joint = {k: p[k] if p[k] == q[k] else "split" for k in PAIRS}
        cases.append(dict(case=i, first=p, reverse=q, joint=joint, before=r["joint"]))
    return dict(
        joint={k: Counter(r["joint"][k] for r in cases) for k in PAIRS},
        changes={
            k: Counter(r["before"][k] + " -> " + r["joint"][k] for r in cases)
            for k in PAIRS
        },
        cases=cases,
    )


if __name__ == "__main__":
    verify()
    lock("standalone/plan.sha256")
    if sys.argv[1:2] == ["--display"]:
        display(Path(sys.argv[2]), True)
    else:
        lock("standalone/reviews.sha256")
        text = json.dumps(assess(), indent=2) + "\n"
        if sys.argv[1:] == ["--render"]:
            (HERE / "results.json").write_text(text)
        elif (HERE / "results.json").read_text() != text:
            raise ValueError("results changed")
        elif len(sys.argv) > 1:
            display(Path(sys.argv[1]), False)
        print("Standalone check passed.")
