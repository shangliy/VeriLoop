"""Audit source association, arm direction, judge packets and controls."""

from pathlib import Path
import json
import sys
from compare import ROOT, order, read_tsv, scoring, sha, drafts, packet
from report import render, lock, verify_sources
from diagnose import summarize
from method_only import score, make
from revision import stats as alternative, package, SEED
from limited import stats as concise, packet as shorter, SEEDS


def check():
    for name in (
        "alternative",
        "revision",
        "method",
        "answer3",
        "answer4",
        "concise",
        "limits",
        "followup",
    ):
        lock(name + ".sha256")
    if render() != (ROOT / "cases.md").read_text():
        raise ValueError("stale paired report")
    for func, name in (
        (score, "method"),
        (summarize, "diagnostics"),
        (scoring, "results"),
        (alternative, "alt-results"),
        (concise, "short-results"),
    ):
        if func() != json.loads((ROOT / (name + ".json")).read_text()):
            raise ValueError("stale summary " + name)
    for base, fn, ms, vs, key in [
        ("", scoring, 10987, 78129, "guided"),
        ("alt-", alternative, SEED["match"], SEED["value"], "alternative"),
        ("short-", concise, SEEDS["match"], SEEDS["value"], "concise"),
    ]:
        values = read_tsv(ROOT / (base + "value.tsv"), "case better reason")
        grades = read_tsv(
            ROOT / (base + "match.tsv"), "case left right hint target reason"
        )
        for m, v, ma, va, row in zip(
            order(ms), order(vs), grades, values, fn()["cases"], strict=True
        ):
            assert ma["left"] == row["plain" if m == "L" else key]
            assert ma["right"] == row["plain" if m == "R" else key]
            if va["better"] in ("L", "R"):
                assert row["better"] == ("plain" if va["better"] == v else key)
            else:
                assert row["better"] == va["better"]
    for arm in drafts().values():
        assert all(
            40 <= len(r["method"]) <= 85 and 20 <= len(r["control"]) <= 60 for r in arm
        )


def check_archive(work):
    key = json.loads((work / "key.json").read_text())
    from publish import sources

    if sources(key) != verify_sources():
        raise ValueError("source key changed")
    packet(work)
    make(work)
    package(work)
    shorter(work)
    for line in (ROOT / "packets.sha256").read_text().splitlines():
        digest, name = line.split()
        if sha(work / name) != digest:
            raise ValueError(name)
        if name.endswith(".jsonl") and ("value" in name or name == "method.jsonl"):
            for row in map(json.loads, (work / name).read_text().splitlines()):
                assert set(row) == {"L", "R", "background", "case"}
                assert list(row).index("L") < list(row).index("R")
                if name == "method.jsonl":
                    assert all(isinstance(row[k], str) for k in ("L", "R"))
                else:
                    assert list(row)[:2] == ["L", "R"]


if __name__ == "__main__":
    check()
    if len(sys.argv) > 1:
        check_archive(Path(sys.argv[1]))
    print("Paired checks passed.")
