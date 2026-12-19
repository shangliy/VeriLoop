"""Regression tests for the transition from question selection to experiments."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from tests.question_fixture import reviewed
from tools.research_question import DIMENSIONS, check
from eval.question_review.replay import replay

ROOT = Path(__file__).resolve().parents[2]
CASE = ROOT / "eval/question_review"


def run(ws, *args):
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "veriloop"),
            "research",
            "-w",
            str(ws),
            "--json",
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )


def save(ws, record):
    (ws / "question.json").write_text(json.dumps(record))


def test_retrospective_replay():
    assert replay() == json.loads((CASE / "pilot.json").read_text())
    for ws, decision in [(CASE, "revise"), (CASE / "retired", "drop")]:
        result = run(ws, "--check-question")
        assert result.returncode == 2
        assert json.loads(result.stdout)["decision"] == decision


def test_init_never_overwrites(tmp_path):
    assert run(tmp_path, "--init-question", "--idea", "Test hypothesis").returncode == 0
    path = tmp_path / "question.json"
    original = path.read_bytes()
    assert run(tmp_path, "--init-question").returncode == 2
    assert path.read_bytes() == original
    assert check(tmp_path)["decision"] == "blocked"


@pytest.mark.parametrize("dimension", DIMENSIONS)
def test_missing_dimension(tmp_path, dimension):
    record = reviewed(tmp_path)
    record["assessment"][dimension] = "TODO"
    save(tmp_path, record)
    assert check(tmp_path)["decision"] == "blocked"


def test_review_integrity(tmp_path):
    record = reviewed(tmp_path)
    assert check(tmp_path, "different hypothesis")["decision"] == "blocked"
    digest = check(tmp_path)["sha256"]
    record["reason"] = "Changed after registration"
    save(tmp_path, record)
    assert check(tmp_path, locked=digest)["decision"] == "blocked"
    (tmp_path / "pilot.txt").write_text("Changed pilot result")
    assert check(tmp_path)["decision"] == "blocked"
    (tmp_path / "question.json").write_text('{"decision":"drop","decision":"go"}')
    assert "duplicate" in check(tmp_path)["reason"]


@pytest.mark.parametrize(
    "mode", ["missing", "drop", "revise", "pilot", "resume", "claim"]
)
def test_never_launch_before_approval(tmp_path, mode):
    (tmp_path / "code").mkdir()
    (tmp_path / "code/train.py").write_text(
        "from pathlib import Path; Path('started').touch()"
    )
    if mode != "missing":
        record = reviewed(tmp_path)
        if mode in ("drop", "revise"):
            record["decision"] = mode
        if mode == "pilot":
            record["pilot"]["outcome"] = "inconclusive"
        if mode == "resume":
            (tmp_path / "state.json").write_text(
                json.dumps(
                    dict(
                        stages={"execute": {"status": "completed"}},
                        question_sha256=check(tmp_path)["sha256"],
                    )
                )
            )
            (tmp_path / "pilot.txt").unlink()
        if mode == "claim":
            (tmp_path / "claims.json").write_text('{"claims":{}}')
        save(tmp_path, record)
    result = run(tmp_path, "--resume", "--baseline-value", "0.50")
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["status"].startswith("question_")
    assert not (tmp_path / "started").exists()
    assert not (tmp_path / "wiki/RESEARCH_PLAN.md").exists()
    assert not (tmp_path / "out/sandbox_runs.jsonl").exists()


def test_explicit_training_requires_review_even_with_report(tmp_path):
    report = tmp_path / "report.md"
    report.write_text("Prior report")
    result = run(tmp_path, "--report", str(report), "--train-cmd", "echo training")
    assert result.returncode == 2
    assert json.loads(result.stdout)["status"] == "question_blocked"
    assert not (tmp_path / "out/sandbox_runs.jsonl").exists()


def test_cannot_promote_an_inconclusive_pilot_by_editing_decision(tmp_path):
    record = json.loads((CASE / "question.json").read_text())
    record["decision"] = "go"
    save(tmp_path, record)
    assert check(tmp_path)["reason"] == "pilot has not passed"
