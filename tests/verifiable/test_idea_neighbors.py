"""Offline dated background retrieval and output boundaries."""

import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_dated_search(tmp_path):
    def paper(key, day="2024-06-01", title="Agent preference learning"):
        return dict(
            arxiv_id=key,
            title=title,
            publicationDate=day,
            abstract="Local preference learning for agents",
            citationCount=1000,
        )

    rows = [
        paper("2406.00001"),
        paper("2406.00001v1"),
        paper("2406.00002"),
        paper("2406.00003", "2024-06-29"),
        paper("2407.00004", "2024-05-12"),
        paper("2406.00005v2"),
        paper("2406.00006", None),
        paper("2405.00007", title="Unrelated results"),
        paper("2406.00008", "2024-05-31"),
        paper("2406.00009", "2024-02-30"),
        paper("2406.00010"),
    ]
    folder = tmp_path / "local.jsonl"
    folder.write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = tmp_path / "neighbors.json"

    def invoke(query, limit=5):
        return subprocess.run(
            [
                str(ROOT / "veriloop"),
                "ideate",
                "neighbors",
                "--corpus",
                str(folder),
                "--query",
                query,
                "--cutoff",
                "2024-06-20",
                "--exclude",
                "2406.00002v1",
                "--output",
                str(out),
                "--limit",
                str(limit),
            ],
            text=True,
            capture_output=True,
            check=True,
        )

    for query, limit in [("中文", 1), ("agent", 0)]:
        with pytest.raises(subprocess.CalledProcessError):
            invoke(query, limit)
    invoke("agent preference")
    data = json.loads(out.read_text())
    assert [s["arxiv_id"] for s in data["sources"]] == ["2406.00001", "2406.00010"]
    assert data["skipped"] == dict(
        invalid_or_late=6, duplicate=1, excluded=1, no_title_overlap=1
    )
    assert all("citationCount" not in s for s in data["sources"])
    assert data["status"] == "inspect"
    with pytest.raises(subprocess.CalledProcessError):
        invoke("nohits")
    assert json.loads(out.read_text()) == data


def test_empty(tmp_path):
    source = tmp_path / "empty.jsonl"
    source.write_text("")
    target = tmp_path / "out.json"
    subprocess.run(
        [
            str(ROOT / "veriloop"),
            "ideate",
            "neighbors",
            "--corpus",
            str(source),
            "--query",
            "retrieval",
            "--cutoff",
            "2024-06-30",
            "--output",
            str(target),
        ],
        check=True,
    )
    assert json.loads(target.read_text())["sources"] == []


def test_search_by_operation(tmp_path):
    corpus = tmp_path / "papers.jsonl"
    corpus.write_text(
        "".join(
            json.dumps(
                dict(
                    arxiv_id=f"2404.0000{i}",
                    title=t,
                    abstract=t,
                    publicationDate="2024-04-01",
                )
            )
            + "\n"
            for i, t in enumerate(
                ["Trajectory improvement", "Action preferences", "Action plan"]
            )
        )
    )
    first = tmp_path / "topic.json"
    next_file = tmp_path / "operation.json"
    base = [str(ROOT / "veriloop"), "ideate", "neighbors", "--corpus", str(corpus)]
    subprocess.run(
        [
            *base,
            "--query",
            "trajectory",
            "--cutoff",
            "2024-05-31",
            "--output",
            str(first),
        ],
        check=True,
    )
    after = [
        *base,
        "--after",
        str(first),
        "--query",
        "trajectory action",
        "--output",
        str(next_file),
        "--exclude",
        "2404.00002",
    ]
    with pytest.raises(subprocess.CalledProcessError):
        subprocess.run([*after, "--cutoff", "2024-06-30"], check=True)
    subprocess.run([*after, "--cutoff", "2024-05-31"], check=True)
    result = json.loads(next_file.read_text())
    assert result["phase"] == "mechanism"
    assert result["excluded_ids"] == ["2404.00000", "2404.00002"]
    assert [r["arxiv_id"] for r in result["sources"]] == ["2404.00001"]
