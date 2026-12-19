"""Reconcile the original baseline per question before comparing new policies."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return list(map(json.loads, path.read_text().splitlines()))


def compare(rows):
    def pair(base):
        return dict(
            gain=sum(r["union"] > r[base] for r in rows),
            loss=sum(r["union"] < r[base] for r in rows),
        )

    return dict(
        n=len(rows),
        hits={k: sum(r[k] for r in rows) for k in ("single", "pool", "sum", "union")},
        union_vs={k: pair(k) for k in ("single", "pool", "sum")},
        edges=[sum(r[k] for r in rows) for k in ("single_edges", "all_edges")],
    )


def report():
    old = read(HERE.parent / "allocation/rows.jsonl")
    rows = read(HERE / "rows.jsonl")
    if len(rows) != 1800 or len({(r["site"], r["unit"]) for r in rows}) != len(rows):
        raise ValueError("cohort mismatch")
    for a, b in zip(old, rows, strict=True):
        if (
            any(a[k] != b[k] for k in ("site", "unit", "first"))
            or a["pairs"][1] != b["single"]
        ):
            raise ValueError("baseline mismatch")
        if any(
            type(b[k]) is not int or b[k] not in (0, 1)
            for k in ("single", "pool", "sum", "union")
        ):
            raise ValueError("invalid outcome")
    result = {}
    for site in ("mu", "wi", "hot"):
        group = [r for r in rows if r["site"] == site]
        result[site] = dict(
            all=compare(group),
            first_wrong=compare([r for r in group if not r["first"]]),
            first_right=compare([r for r in group if r["first"]]),
        )
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
