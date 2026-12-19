"""Verify offline materials or additionally rejoin both official snapshots."""

import argparse
import hashlib
import json
from pathlib import Path

from publish import ROOT, batch, render, sources, tsv, verify


def check():
    verify()
    for second, name in [(False, "cases.md"), (True, "second-cases.md")]:
        if render(second) != (ROOT / name).read_text():
            raise ValueError("stale report")
        refs, packets, drafts, reviews = batch(second)
        for s, p, d, r in zip(refs, packets, drafts, reviews, strict=True):
            if (
                not all(d.values())
                or not all(r.values())
                or s["title"] in json.dumps(p, ensure_ascii=False)
            ):
                raise ValueError("incomplete record or exact title in background")
    if [int(r["case"]) for r in tsv("exercises.tsv")] != list(range(1, 51)):
        raise ValueError("exercise order")


def official(html, program):
    from prepare import select
    from round2 import choose, prefix

    for second, method in enumerate([select, choose]):
        selected = method(html, program)
        refs, packets, _, _ = batch(bool(second))
        if sources(selected) != refs:
            raise ValueError("official paper, order, or abstract changed")
        if second:
            for row, p in zip(selected, packets, strict=True):
                if (
                    hashlib.sha256(prefix(row["abstract"]).encode()).hexdigest()
                    != p["prefix_sha256"]
                ):
                    raise ValueError("context changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official", type=Path, nargs=2, metavar=("HTML", "PROGRAM"))
    args = parser.parse_args()
    check()
    if args.official:
        official(*(path.read_bytes() for path in args.official))
    print("100 distinct full-paper records and both reports verified.")
