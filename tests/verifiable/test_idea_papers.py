"""Exercise table extraction, comparison and evidence preservation."""

from pathlib import Path
import shutil
import sys

import pytest

from tools import idea_papers, ideate

STUDY = Path(__file__).resolve().parents[2] / "studies/evidence-distance"
PDF = STUDY / "main.pdf"
MAP = STUDY / "coverage.pdf-map.json"


@pytest.mark.skipif(
    not shutil.which("pdftotext") or not PDF.exists(),
    reason="needs local manuscript and Poppler",
)
def test_archive(tmp_path, monkeypatch):
    out = tmp_path / "review"
    monkeypatch.setattr(
        sys,
        "argv",
        ["ideate", "papers", "--pdf", str(PDF), "--mapping", str(MAP), "-w", str(out)],
    )
    report = ideate.main()
    assert report == ideate.read(out / "screen.json")
    assert report["pairs_checked"] == 6
    assert [lead["relation"] for lead in report["leads"]] == ["metric_change"] * 2
    assert len(set(lead["question"] for lead in report["leads"])) == 2
    assert any(
        mark["kind"] == "scope_cue" and mark["page"] == 6
        for mark in report["papers"][0]["marks"]
    )
    data = ideate.read(STUDY / "transitions.json")
    for row in report["rows"]:
        split = row["population"].split()[-1].lower()
        totals = data[split]["totals"]
        suffix = "_any" if row["metric"] == "Any evidence" else ""
        assert float(row["base"]) == totals["six" + suffix]
        assert float(row["alternative"]) == totals["context" + suffix]
    lead = ideate.read(out / "lead-1.json")
    finding = lead["discovery"]["findings"][0]
    assert finding["sha256"] == ideate.digest(PDF)
    assert finding["page"] == 4 and "136.0" in finding["quote"]
    assert lead["mechanism"] == ""


@pytest.mark.parametrize(
    "lines",
    [
        ["Test 1 2", "Header"],
        ["Header", "Test 1 2", "Test 2 3"],
        ["Header", "Test 1% 2"],
        ["Header", "Test missing 2 3"],
        ["Header", "Table 2: other", "Test 1 2"],
        ["Other", "Test 1 2"],
    ],
)
def test_refuse_ambiguous_rows(lines):
    with pytest.raises(ValueError):
        idea_papers.cell_pair([lines], dict(page=1, label="Test", header="Header"))


def test_signed_percentage():
    cell = idea_papers.cell_pair(
        [["Results", "Case A   −2.1%   −1.5%"]],
        dict(page=1, label="Case A", header="Results"),
    )
    assert cell["direction"] == "up"


def test_cross_paper_routing(monkeypatch):
    def fake(name):
        line = "Test 3 5" if name == "A" else "Test 4 1"
        return dict(path=name, sha256=name), [["Header", line]]

    monkeypatch.setattr(idea_papers, "extract", fake)
    row = dict(
        header="Header",
        label="Test",
        page=1,
        contrast="new vs old",
        population="test",
        conditions="fixed",
        budget="6",
        metric="hits",
        unit="question",
    )
    mapping = [dict(row, sha256=k) for k in ["A", "B"]]
    assert (
        idea_papers.screen(["A", "B"], mapping)["leads"][0]["relation"]
        == "check_apparent_conflict"
    )
    mapping[1].update(budget="7", conditions="changed")
    assert idea_papers.screen(["A", "B"], mapping)["leads"] == []
    with pytest.raises(ValueError, match="duplicate PDF bytes"):
        idea_papers.screen(["A", "A"])
    with pytest.raises(ValueError, match="duplicate PDF row"):
        idea_papers.screen(["A"], mapping[:1] * 2)
    with pytest.raises(ValueError, match="digest mismatch"):
        idea_papers.screen(["A", "C"], mapping)


@pytest.fixture
def synthesis(monkeypatch):
    review = ideate.read(STUDY.parent / "agent-failure-memory/screening/synthesis.json")
    docs = {}
    for row in review["studies"]:
        pages = [[] for _ in range(8)]
        for anchor in row["anchors"]:
            pages[anchor["page"] - 1].append(anchor["excerpt"])
        docs[row["work"]] = (dict(sha256=row["sha256"]), pages)
    monkeypatch.setattr(idea_papers, "extract", docs.__getitem__)
    return list(docs), review


def test_shared_topic_does_not_imply_shared_assumption(synthesis):
    paths, review = synthesis
    result = idea_papers.synthesize(paths, review)
    assert result["jointly_direct"] == []
    assert not result["shared_as_recorded"]
    assert result["targets"]["recovery"]["unknown"] == paths
    assert result["targets"]["check"]["next_step"] == "compare_protocols"
    for row in review["studies"][:2]:
        row["position"] = "explicit_assumption"
    review["studies"][0]["coverage"].update(recovery="direct", access="direct")
    result = idea_papers.synthesize(paths, review)
    assert result["shared_as_recorded"]
    assert result["jointly_direct"] == paths[:1]
    assert result["targets"]["access"]["next_step"] == "check_independent_replication"


@pytest.mark.parametrize(
    "change",
    [
        "source",
        "work",
        "missing",
        "extra",
        "invalid",
        "stale",
        "page",
        "excerpt",
        "rival",
    ],
)
def test_synthesis_invalid(synthesis, change):
    paths, review = synthesis
    a, b, _ = review["studies"]
    if change in ("source", "work"):
        a[change] = b[change]
    elif change == "missing":
        del a["coverage"]["access"]
    elif change == "extra":
        review["studies"].pop()
    elif change == "invalid":
        a["coverage"]["check"] = "absent"
    elif change == "stale":
        a["sha256"] = "0" * 64
    elif change == "rival":
        review["rival_prediction"] = review["prediction"]
    else:
        a["anchors"][0][change] = 1 if change == "page" else "new excerpt"
    with pytest.raises(ValueError):
        idea_papers.synthesize(paths, review)
