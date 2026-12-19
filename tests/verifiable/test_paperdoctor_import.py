import json
import pytest
from tools.paper_doctor import run_paper_doctor


def dump(folder, name, rows, **kw):
    (folder / f"check_{name}.json").write_text(json.dumps(dict(results=rows, **kw)))


@pytest.fixture()
def pair(tmp_path):
    paper = tmp_path / "draft.md"
    paper.write_text("A simple\nresult.")
    folder = tmp_path / "reports"
    folder.mkdir()
    claim = dict(
        id=7,
        source="intro",
        quote="simple result.",
        claim="Our finding",
        evidence_type=["experiment", "related_work"],
    )
    dump(folder, "claim", [claim])
    dump(folder, "prior", [dict(id=7, status="pass", reference="source A")])
    dump(folder, "exp", [dict(id=7, status="pass")])
    return paper, folder


def review(pair, **kw):
    return run_paper_doctor(pair[0], paperdoctor_reports=pair[1], **kw)


def test_merge(pair, tmp_path):
    assert not run_paper_doctor(pair[0])["passed"]
    dump(pair[1], "txt", [dict(status="warning", reason="<tag>", page=1)])
    out = tmp_path / "out"
    r = review(pair, out_dir=out)
    assert r["passed"] and not review(pair, strict=True)["passed"]
    assert r["paperdoctor"]["id_map"] == {"7": 1}
    assert r["claims"][0]["where"] == "extracted text:1"
    html = (out / "paper_doctor.html").read_text()
    assert "source A" in html and "&lt;tag&gt;" in html
    pair[0].write_text("New version")
    assert not review(pair)["passed"]


def test_plan_never_supplies_verdict(pair, tmp_path):
    dump(pair[1], "prior", [dict(id=7, status="warning", reason="needs source")])
    dump(pair[1], "exp", [], plan=[dict(id=7, command="<test>")])
    r = review(pair, out_dir=tmp_path / "out")
    assert not r["passed"] and r["claims"][0]["overall"] == "blocked"
    assert r["plan"][0]["paperdoctor_id"] == 7
    assert "&lt;test&gt;" in (tmp_path / "out/paper_doctor.html").read_text()


@pytest.mark.parametrize(
    "bad",
    [
        [dict(id=7, status="ok")],
        [dict(id=9, status="pass")],
        [dict(id=7, status="pass")] * 2,
        [dict(id=7, status="pass", claim="other")],
    ],
)
def test_invalid(pair, bad):
    dump(pair[1], "exp", bad)
    with pytest.raises(ValueError):
        review(pair)


def test_preserve_inputs(pair):
    with pytest.raises(ValueError):
        review(pair, out_dir=pair[1])
    (pair[1] / "check_prior.json").unlink()
    assert not review(pair)["passed"]


def test_local_claims_are_separate(pair):
    pair[0].write_text(
        "simple result.\n# Method\nWe train with AdamW, learning rate 0.0003 and batch size 64."
    )
    r = review(pair)
    assert r["paperdoctor"]["id_map"]["7"] > 1
    assert "paperdoctor/prior" not in r["claims"][0]["verdicts"]
