"""Offline checks on the public Phase 6 receipts. No model or network required."""

import json
import tempfile
from pathlib import Path

import unittest

from eval.phase6 import pilot
from eval.workflow_comparison.compare import summarize

HERE = Path(pilot.__file__).parent


def read(name):
    return json.loads((HERE / name).read_text())


def test_pilot_receipts():
    path = HERE / "pilot.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len({r["task"] for r in rows}) == 10
    assert pilot.summarize(path) == read("summary.json")
    for row in rows:
        assert set(row["responses"]) == set(pilot.ARMS)
        for response in row["responses"].values():
            assert 0 < response["eval_count"] <= pilot.OPTIONS["num_predict"]
        with tempfile.TemporaryDirectory() as td:
            result = pilot.evaluate(Path(td), row["values"], row["value"])
            assert row["binding"] == ("BLOCK" if result["bind"] else "PASS")


def test_incomplete_and_invalid(tmp_path):
    path = tmp_path / "missing.jsonl"
    path.write_text("")
    with unittest.TestCase().assertRaises(ValueError):
        pilot.summarize(path)
    assert (
        pilot.verdict(dict(done_reason="length", response='{"verdict":"PASS"}'))
        == "UNRESOLVED"
    )
    assert pilot.verdict(dict(done_reason="stop", response="invalid")) == "UNRESOLVED"


def test_archive_coverage():
    corpus = read("inventory.json")
    results = read("archive.json")
    tasks = results["tasks"]
    rows = corpus["records"]
    assert len(rows) == len({r["pdf_sha256"] for r in rows}) == 80
    excluded = {
        r["pair"]
        for r in rows
        if r["overlaps_any_version"] or r["overlaps_pitfall_log"]
    }
    assert sorted(excluded) == results["excluded"]
    assert len(excluded) == 7 and len(tasks) == 33
    assert set(tasks) == {r["pair"] for r in rows} - excluded
    for r in rows:
        if r["pair"] in excluded:
            continue
        item = tasks[r["pair"]][r["workflow"]]
        assert item["pdf_sha256"] == r["pdf_sha256"]
        assert item["compile_sha256"] == r["compile_sha256"]
        assert item["log_files"] == r["logs"]
    for name, counts in results["summary"].items():
        assert summarize([p[name] for p in tasks.values()]) == counts
    for digits in ("1", "2", "3"):
        pairs = [
            {w: v if digits == "3" else v["sensitivity"][digits] for w, v in p.items()}
            for p in tasks.values()
        ]
        shared = [p for p in pairs if all(x["checked"] for x in p.values())]
        assert results["shared"][digits]["pairs"] == len(shared)
        flags = (
            {w: sum(p[w]["flagged"] for p in shared) for w in results["summary"]}
            if shared
            else None
        )
        assert results["shared"][digits]["flagged"] == flags
