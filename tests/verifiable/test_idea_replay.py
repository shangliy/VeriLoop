from copy import deepcopy
from pathlib import Path
import sys

import pytest

from tools import idea_replay as replay, idea_structure, ideate

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "studies/idea-origins/replay"
PIPE = ROOT / "examples/ideation/structure"


def packet():
    return ideate.read(HERE / "early.json")


def test_replay():
    run = replay.build(packet())
    assert run == ideate.read(HERE / "run.json")
    assert len(run["cards"]) == 4
    form = replay.review_form(run)
    assert not any(k in str(form) for k in run["matches"])
    p = packet()
    p["sources"][0]["text"] = "Only masked items"
    assert len(replay.build(p)["cards"]) == 2
    p["sources"] = p["sources"][:1]
    assert replay.build(p)["status"] == "inspect"


def test_dates_and_metadata():
    for change in [
        dict(id="1904.06690v2"),
        dict(date="2019-05-01"),
        dict(answer="future"),
    ]:
        p = packet()
        p["sources"][0].update(change)
        with pytest.raises(ValueError):
            replay.build(p)
    with pytest.raises(ValueError):
        replay.build(dict(packet(), cutoff="2022-10-19"))
    with pytest.raises(ValueError):
        replay.build(dict(packet(), target="answer"))


def completed(run, name):
    form = deepcopy(replay.review_form(run))
    form["reviewer"] = name
    for item in form["items"].values():
        item.update(reason="synthetic fixture", scores=dict.fromkeys(replay.AXES, 3))
    return form


def test_review():
    run = replay.build(packet())
    a, b = completed(run, "A"), completed(run, "B")
    assert replay.assess(run, [a, b])["reviewers"] == 2
    for invalid in [[a], [a, a], [a, dict(b, batch="changed")], [a, dict(b, items={})]]:
        with pytest.raises(ValueError):
            replay.assess(run, invalid)
    for edit in [
        dict(scores=dict.fromkeys(replay.AXES, True)),
        dict(reason=""),
        dict(proposal={}),
    ]:
        c = deepcopy(b)
        next(iter(c["items"].values())).update(edit)
        with pytest.raises(ValueError):
            replay.assess(run, [a, c])


def test_pipeline(monkeypatch, tmp_path):
    dest = tmp_path / "output.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ideate",
            "spark",
            "--structure",
            str(PIPE / "pipeline.json"),
            "--pipeline",
            str(PIPE / "pipeline.py"),
            "--output",
            str(dest),
        ],
    )
    assert ideate.main()["facts"]["mandatory"] == ["query"]
    assert ideate.read(dest)["structure"]["locations"]["query"] == dict(
        line=5, call="rewrite"
    )


@pytest.mark.parametrize(
    "line",
    [
        "query = rewrite(question, unknown)",
        "if evidence: query = rewrite(question)",
        "question = rewrite(evidence)",
        "query = rewrite(question.text)",
    ],
)
def test_unsupported_pipeline(line):
    source = (
        (PIPE / "pipeline.py")
        .read_text()
        .replace("query = rewrite(question, evidence)", line)
    )
    with pytest.raises(ValueError):
        idea_structure.from_pipeline(ideate.read(PIPE / "pipeline.json"), source)


def test_development_audit():
    from eval.idea_replay import run as audit

    questions = audit.masked()
    assert len(questions) == 50
    assert all(set(q) == {"case", "problem"} for q in questions)
    assert audit.rank("zzz", [set(), set()], 0, [0, 1]) == 2
    assert audit.run() == ideate.read(audit.HERE / "results.json")


def test_missing_drafts(tmp_path):
    from eval.idea_replay import run as audit

    path = tmp_path / "short.tsv"
    path.write_text("case\tapproach\tprobe\tstop\n")
    with pytest.raises(ValueError):
        audit.load(path)
