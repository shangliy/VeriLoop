"""End-to-end generation, matched challenges and formal handoff integrity."""

import json
import sys
from pathlib import Path

import pytest

from tools import ideate, research_question
from tools.idea_generation import challenge

ROOT = Path(__file__).resolve().parents[2]
BRIEF = ROOT / "examples/ideation/brief.json"
HEADER = "unit,condition,base,simple,alternative\n"
DATA = "1,a,0,0,1\n2,a,0,1,1\n2,b,0,0,1\n1,b,0,1,1\n"


def command(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["ideate", *map(str, args)])
    return ideate.main()


def prepared(root):
    root.mkdir()
    card = ideate.template("Is there a mechanism?")
    for key, v in card.items():
        if v == "":
            card[key] = "fixture " + key
    card.update(
        scope="prospective",
        minimum_units=2,
        pass_probability=0.4,
        alternatives=[dict(question="Does this transfer?", tradeoff="cost")],
        assessment={k: "check " + k for k in card["assessment"]},
        rival_predictions=["unchanged", "decrease"],
        challenge=dict(
            file="contrast.csv", settings=["a", "b"], minimum_units=2, minimum_gain=0.5
        ),
    )
    for i, paper in enumerate(card["papers"]):
        paper.update({k: "source " + k for k in paper})
        paper["url"] = f"https://example.org/{i}"
    ideate.put(root / "idea.json", card)
    (root / "support.csv").write_text("unit,condition\n1,a\n1,b\n2,a\n2,b\n")
    (root / "contrast.csv").write_text(HEADER + DATA)


def test_brief(tmp_path, monkeypatch):
    root = tmp_path / "batch"
    result = command(monkeypatch, "generate", "-w", root, "--brief", BRIEF)
    assert len(set(result["questions"].values())) == 4
    assert (root / "CANDIDATES.md").is_file()
    for key in result["questions"]:
        card = ideate.read(root / key / "idea.json")
        assert len(card["alternatives"]) == 3
        assert card["pass_probability"] is None
        assert not (root / key / "forecast.json").exists()
    assert ideate.compare([root / k for k in result["questions"]])["counts"] == {
        "incomplete": 4
    }
    with pytest.raises(ValueError):
        ideate.generate_batch(root, BRIEF, [])
    brief = ideate.read(BRIEF)
    brief["rival"] = brief["mechanism"]
    ideate.put(tmp_path / "same.json", brief)
    with pytest.raises(ValueError):
        ideate.generate_batch(tmp_path / "other", tmp_path / "same.json", [])
    assert not (tmp_path / "other").exists()


@pytest.mark.parametrize(
    "bad",
    [
        DATA + DATA,
        DATA.replace("2,b", "3,b"),
        DATA.replace("1,a", "1,c"),
        DATA.replace("1,b,0", "1,b,nan"),
        DATA.replace("1,b,0", "1,b,2"),
    ],
)
def test_bad_contrasts(tmp_path, bad):
    p = tmp_path / "in.csv"
    p.write_text(HEADER + bad)
    with pytest.raises(ValueError):
        challenge(p, ["a", "b"], 1, 0.01)


def test_stronger_control(tmp_path, monkeypatch):
    prepared(tmp_path / "q")
    root = tmp_path / "q"
    p = root / "contrast.csv"
    assert challenge(p, ["a", "b"], 3, 0.5)["status"] == "insufficient_units"
    p.write_text(HEADER + DATA.replace("2,b,0,0", "2,b,0,1"))
    assert ideate.inspect(root)["support"]["status"] == "revise"
    with pytest.raises(ValueError):
        command(monkeypatch, "freeze", "-w", root)
    assert not (root / "forecast.json").exists()


@pytest.mark.parametrize("outcome", ["pass", "fail", "inconclusive"])
def test_linked_review(tmp_path, monkeypatch, outcome):
    root = tmp_path / "q"
    prepared(root)
    command(monkeypatch, "freeze", "-w", root)
    command(monkeypatch, "handoff", "-w", root)
    assert research_question.check(root)["decision"] == "revise"
    with pytest.raises(ValueError):
        command(
            monkeypatch,
            "record",
            "-w",
            root,
            "--evidence",
            "contrast.csv",
            "--outcome",
            outcome,
            "--lesson",
            "test",
        )
    (root / "pilot.txt").write_text("measured")
    command(
        monkeypatch,
        "record",
        "-w",
        root,
        "--evidence",
        "pilot.txt",
        "--outcome",
        outcome,
        "--lesson",
        "test",
    )
    review = ideate.read(root / "question.json")
    review.update(
        decision="go",
        reason="test only",
        pilot=dict(
            path="pilot.txt",
            sha256=ideate.digest(root / "pilot.txt"),
            outcome="pass",
            interpretation="test",
        ),
    )
    (root / "question.json").write_text(json.dumps(review))
    assert research_question.check(root)["decision"] == (
        "go" if outcome == "pass" else "blocked"
    )
    assert ideate.compare([root])["records"][0]["outcome"] == outcome
    ideate.generate_batch(tmp_path / "new", BRIEF, [root])
    assert ideate.read(tmp_path / "new/prior.json")[0]["lesson"] == "test"
    (root / "contrast.csv").write_text(HEADER + DATA.replace("2,b,0,0", "2,b,0,1"))
    assert research_question.check(root)["decision"] == "blocked"
    with pytest.raises(ValueError):
        ideate.frozen(root)


def test_retrospective_is_not_a_forecast(tmp_path, monkeypatch):
    batch = tmp_path / "batch"
    case = ROOT / "studies/agent-failure-memory/recovery/recovery.case.json"
    other = ROOT / "studies/skill-portability/transfer.case.json"
    result = command(
        monkeypatch,
        "generate",
        "--brief",
        BRIEF,
        "-w",
        batch,
        "--case",
        case,
        "--case",
        other,
    )
    assert result["prior_records"] == 0
    assert result["retrospective_count"] == 2
    records = ideate.read(batch / "retrospectives.json")
    assert [r["route"] for r in records] == [
        "calibrate_measurement",
        "collect_missing_observation",
    ]
    for key in result["questions"]:
        draft = ideate.read(batch / key / "idea.json")
        assert draft["generation"]["history"] == []
        assert draft["generation"]["retrospectives"] == records
        assert draft["measurement"]["readiness"] == "unreviewed"
    root = tmp_path / "q"
    prepared(root)
    path = root / "idea.json"
    card = ideate.read(path)
    card["generation"] = draft["generation"]
    path.write_text(json.dumps(card))
    with pytest.raises(ValueError, match="observable"):
        command(monkeypatch, "freeze", "-w", root)
    card["measurement"] = dict(
        observable="actions",
        strongest_claim="observed delay",
        unanswered="why",
        control="explicit state",
        readiness="calibrate",
    )
    path.write_text(json.dumps(card))
    with pytest.raises(ValueError, match="measurement unresolved"):
        command(monkeypatch, "freeze", "-w", root)
    assert not (root / "forecast.json").exists()
    card["measurement"]["readiness"] = "ready"
    path.write_text(json.dumps(card))
    command(monkeypatch, "freeze", "-w", root)
    assert ideate.history([root])["scored"] == 0
    card["measurement"]["control"] = "different"
    path.write_text(json.dumps(card))
    with pytest.raises(ValueError, match="changed"):
        ideate.history([root])


def test_diagnosis_requires_evidence_and_archive_reason(tmp_path, monkeypatch):
    path = tmp_path / "archive.case.json"
    row = ideate.read(ROOT / "studies/decision-audit/backup.case.json")
    source = tmp_path / row["evidence"]
    source.write_text("historical evidence")
    row.update(sha256=ideate.digest(source), stop_level="question")
    ideate.put(path, row)
    with pytest.raises(ValueError, match="value_rationale"):
        command(monkeypatch, "diagnose", path)
    row["value_rationale"] = "The original product decision was retired."
    path.write_text(json.dumps(row))
    assert command(monkeypatch, "diagnose", path)["route"] == "archive_with_rationale"
    source.write_text("revised")
    with pytest.raises(ValueError, match="evidence changed"):
        ideate.generate_batch(tmp_path / "drafts", BRIEF, [], [path])
    assert not (tmp_path / "drafts").exists()
    row["stop_level"] = "undecided"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="stop_level"):
        ideate.diagnose(path)


COVERAGE = ROOT / "examples/ideation/coverage.json"


def test_discovery_before_choosing_a_method(monkeypatch, tmp_path):
    brief = ideate.read(COVERAGE)
    for key in ("action", "simple", "baseline", "budget", "signal", "transfer"):
        del brief[key]
    path = tmp_path / "question.json"
    ideate.put(path, brief)
    result = command(monkeypatch, "discover", "--brief", path)
    (pair,) = result["comparisons"]
    assert pair["relation"] == "metric_change"
    assert pair["differences"] == ["metric"]
    assert pair["opposite"] and pair["same_source"]
    root = tmp_path / "batch"
    generated = command(monkeypatch, "generate", "--brief", COVERAGE, "-w", root)
    assert ideate.read(root / "discovery.json") == result
    for name in generated["questions"]:
        card = ideate.read(root / name / "idea.json")
        assert card["generation"]["discovery"] == result
        assert card["measurement"]["readiness"] == "unreviewed"


@pytest.mark.parametrize(
    "change,relation",
    [
        ({}, "within_source_reversal"),
        ({"source": "paper B"}, "check_apparent_conflict"),
        ({"source": "paper B", "direction": "uncertain"}, "no_opposite_signs"),
        ({"source": "paper B", "direction": "flat"}, "no_opposite_signs"),
        ({"source": "paper B", "budget": "12 passages"}, "conditions_differ"),
        ({"source": "paper B", "unit": "document"}, "conditions_differ"),
    ],
)
def test_compare_findings(change, relation):
    brief = ideate.read(COVERAGE)
    first, second = brief["discovery"]["findings"]
    second["metric"] = first["metric"]
    second.update(change)
    assert ideate.generation.discover(brief)["comparisons"][0]["relation"] == relation


@pytest.mark.parametrize(
    "edit", ["prediction", "importance", "locator", "duplicate", "unavailable"]
)
def test_invalid_discovery_before_write(edit, tmp_path):
    brief = ideate.read(COVERAGE)
    spec = brief["discovery"]
    if edit == "prediction":
        spec["mechanism_direction"] = spec["rival_direction"]
    if edit == "importance":
        spec["if_reversed"] = spec["consequence"]
    if edit == "locator":
        spec["findings"][0].pop("locator")
    if edit == "duplicate":
        spec["findings"].append(spec["findings"][0])
    if edit == "unavailable":
        spec["findings"][0]["direction"] = "missing"
    path = tmp_path / "input.json"
    ideate.put(path, brief)
    with pytest.raises(ValueError):
        ideate.generate_batch(tmp_path / "batch", path, [])
    assert not (tmp_path / "batch").exists()


COVERAGE_TABLE = ROOT / "studies/evidence-distance/coverage.table.json"
RANKING_TABLE = ROOT / "studies/link-transfer/decomposition/ranking.table.json"


def test_mine_to_discovery(tmp_path, monkeypatch):
    out = tmp_path / "out"
    report = command(monkeypatch, "mine", "--table", COVERAGE_TABLE, "-w", out)
    assert report == ideate.read(out / "screen.json")
    assert report["pairs_checked"] == 6 and report["opposite_pairs"] == 4
    assert [r["axis"] for r in report["leads"]] == ["metric", "metric"]
    assert report["rows"][0]["delta_pp"] == pytest.approx(-100 * 19 / 211)
    drafts = sorted(out.glob("lead-*.json"))
    assert len(drafts) == 2
    brief = ideate.read(drafts[0])
    assert brief["source_sha256"] == ideate.digest(
        COVERAGE_TABLE.parent / "transitions.json"
    )
    with pytest.raises(ValueError, match="mechanism"):
        ideate.generation.discover(brief)
    filled = ideate.read(COVERAGE)
    filled["discovery"]["findings"] = brief["discovery"]["findings"]
    assert (
        ideate.generation.discover(filled)["comparisons"][0]["relation"]
        == "metric_change"
    )
    with pytest.raises(FileExistsError):
        ideate.mine_table(COVERAGE_TABLE, out)


def test_mine_population_and_condition():
    report = ideate.mine_table(RANKING_TABLE)
    assert report["pairs_checked"] == 15 and report["opposite_pairs"] == 8
    assert (
        sorted(x["axis"] for x in report["leads"])
        == ["conditions"] * 2 + ["population"] * 2
    )
    assert len({x["question"] for x in report["leads"]}) == 4


def local_table(tmp_path, value):
    spec = ideate.read(COVERAGE_TABLE)
    data = ideate.read(COVERAGE_TABLE.parent / spec["source"])
    data["test"]["totals"]["context_any"] = value
    source = tmp_path / spec["source"]
    ideate.put(source, data)
    spec["sha256"] = ideate.digest(source)
    return spec


@pytest.mark.parametrize("value", [-1, 212, True, "117", None, 117.5])
def test_mine_invalid_count(tmp_path, value):
    path = tmp_path / "spec.json"
    ideate.put(path, local_table(tmp_path, value))
    with pytest.raises(ValueError, match="count"):
        ideate.mine_table(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_mine_tie_and_stale_source(tmp_path):
    path = tmp_path / "spec.json"
    spec = local_table(tmp_path, 136)
    ideate.put(path, spec)
    report = ideate.mine_table(path)
    assert report["rows"][0]["direction"] == "uncertain"
    assert len(report["leads"]) == 1
    (tmp_path / spec["source"]).write_text("{}")
    with pytest.raises(ValueError, match="digest"):
        ideate.mine_table(path)


@pytest.mark.parametrize("change", ["duplicate", "omit", "missing"])
def test_mine_bad_mapping(tmp_path, change):
    spec = local_table(tmp_path, 117)
    if change == "duplicate":
        spec["measures"].append(spec["measures"][0])
    elif change == "omit":
        del spec["populations"]["train"]
    else:
        spec["measures"][0]["base"] = "not.here"
    path = tmp_path / "spec.json"
    ideate.put(path, spec)
    with pytest.raises(ValueError):
        ideate.mine_table(path)


def test_deepen_without_supplied_mechanism(tmp_path, monkeypatch):
    ideate.mine_table(COVERAGE_TABLE, tmp_path / "mine")
    lead = tmp_path / "mine/lead-1.json"
    output = tmp_path / "brief.json"
    args = (
        "deepen",
        "--lead",
        lead,
        "--decision",
        "Which policy?",
        "--outcome",
        "answer accuracy",
        "--output",
        output,
    )
    command(monkeypatch, *args)
    draft = ideate.read(output)
    assert not ideate.read(lead)["mechanism"]
    assert draft["mechanism"] and draft["rival"]
    s = draft["depth"]["sensitivity"]
    assert (s["gain"], s["loss"]) == (11, 19)
    assert s["break_even_weight_on_increasing_metric"] == pytest.approx(19 / 30)
    with pytest.raises(FileExistsError):
        command(monkeypatch, *args)
    draft["discovery"].update(
        stakeholder="readers", consequence="change policy", if_reversed="keep baseline"
    )
    with pytest.raises(ValueError, match="nearest_result"):
        ideate.generation.discover(draft)
    draft["depth"].update(
        nearest_result="retrieval only",
        remaining_gap="reader outcome",
        contrary_evidence="alternative support",
        stop_if_known="same reader study",
    )
    assert ideate.generation.discover(draft)["depth"]["sensitivity"] == s
    s["gain"] = 99
    with pytest.raises(ValueError, match="sensitivity changed"):
        ideate.generation.discover(draft)


@pytest.mark.parametrize("bad", ["population", "source", "n", "direction", "outcome"])
def test_deepen_unsupported(tmp_path, bad):
    ideate.mine_table(COVERAGE_TABLE, tmp_path / "mine")
    lead = ideate.read(tmp_path / "mine/lead-1.json")
    x = lead["discovery"]["findings"][0]
    if bad == "direction":
        x["alternative"] = x["n"]
    elif bad == "n":
        x["n"] += 1
    elif bad != "outcome":
        x[bad] = "other"
    with pytest.raises(ValueError):
        ideate.generation.deepen(
            lead, "compare", x["metric"] if bad == "outcome" else "answer quality"
        )
