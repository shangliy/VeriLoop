import json
import subprocess
import sys
from pathlib import Path
from collections import Counter
import csv

ROOT = Path(__file__).resolve().parents[2] / "studies/sigir25"


def invoke(name, *args):
    return subprocess.check_output([sys.executable, str(ROOT / name), *args], text=True)


def test_frozen_reports():
    assert "100 distinct" in invoke("verify.py")
    for name, expected in [
        ("dev_review", (0, 8, 2)),
        ("review", (4, 24, 12)),
        ("second-review", (13, 29, 8)),
    ]:
        with (ROOT / (name + ".tsv")).open() as f:
            counts = Counter(r["grade"] for r in csv.DictReader(f, delimiter="\t"))
        assert tuple(counts[k] for k in "ABC") == expected


def test_exercise():
    hidden = json.loads(invoke("drill.py", "timing"))
    shown = json.loads(invoke("drill.py", "timing", "--reveal"))
    assert len(hidden) == len(shown) > 0
    for a, b in zip(hidden, shown, strict=True):
        assert a == dict(question=b["question"])
        assert b["source"] and b["gap"]


def test_jury(tmp_path):
    folder = tmp_path / "packet"
    invoke("jury.py", folder, "--seed", "4")
    packet = json.loads((folder / "questions.json").read_text())
    lengths = json.loads((folder / "private-lengths.json").read_text())
    assert lengths["length_identifies_source"] and lengths["longer"] == 50
    assert [r["case"] for r in lengths["cases"]] == list(range(1, 51))
    assert len(packet["cases"]) == 50
    assert all(
        set(r) == {"id", "task", "background", "left", "right"} for r in packet["cases"]
    )
    paths = []
    for name in ["test-a", "test-b"]:
        ballot = json.loads((folder / "ballot.json").read_text())
        ballot["reviewer"] = name
        for row in ballot["ratings"].values():
            for k in row:
                row[k] = "test" if k == "reason" else "insufficient"
        paths.append(tmp_path / (name + ".json"))
        paths[-1].write_text(json.dumps(ballot))
    assert (
        json.loads(invoke("jury.py", folder, "--ratings", *paths))["test-a"][
            "importance"
        ]["insufficient"]
        == 50
    )
    import pytest

    with pytest.raises(subprocess.CalledProcessError):
        invoke("jury.py", folder, "--ratings", paths[0], paths[0])


def test_paired_archive():
    assert "Paired checks passed" in invoke("paired/validate.py")
    assert invoke("paired/report.py") == (ROOT / "paired/cases.md").read_text()


def test_challenges():
    def example(topic):
        hidden = json.loads(invoke("challenge.py", topic))
        assert set(hidden) == {"question", "task"}
        shown = json.loads(invoke("challenge.py", topic, "--reveal"))
        assert hidden.items() <= shown.items()
        return shown["example"]

    scenarios = example("setup")
    assert [min(r["costs"], key=r["costs"].get) for r in scenarios] == [
        "single",
        "prefix",
        "whole",
    ]
    coord = example("coordinates")
    assert coord["local"][0] == coord["local"][1] != coord["pooled"]
    assert coord["relations_equal"]
    a = example("assignment")
    assert a["early"]["all_assigned"] == a["late"]["all_assigned"]
    assert a["early"]["selected"] != a["late"]["selected"]
    rows = example("margin")
    assert all(0 <= r["loss"] <= r["bound"] for r in rows)
    assert rows[0]["loss"] == 0 and rows[-1]["loss"] == 1
    cheap, expensive = example("cost")
    assert cheap["exposure_transferred"] == expensive["exposure_transferred"]
    assert cheap["utility_loss"] < expensive["utility_loss"]


def test_reversed_jury_and_followups():
    study = ROOT / "jury-study"
    result = json.loads(invoke("jury_analysis.py"))
    assert result == json.loads((study / "results.json").read_text())
    with (study / "revisions.tsv").open() as f:
        actions = list(csv.DictReader(f, delimiter="\t"))
    assert all(all(row.values()) for row in actions)
    assert [r["case"] for r in actions] == [
        k for k, r in result["cases"].items() if r["feasibility"] == "reference"
    ]


def test_short_protocol():
    assert "50 short papers verified" in invoke("transfer/evaluate.py")
    study = ROOT / "transfer"
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
from evaluate import decode
from packets import ARMS, orders
import itertools
for arms in itertools.permutations(ARMS):
    for votes in itertools.product("XYTU","XZTU","YZTU"):
        flipped = ''.join(votes[::-1]).translate(str.maketrans('XZ','ZX'))
        assert decode(votes,arms)==decode(flipped,arms[::-1])
assert decode('XXY',ARMS)==dict(plain_guided='plain',plain_reference='plain',guided_reference='guided')
assert len(orders())==50
for bad in ('ZTT','T','YXYX','TYU'):
    try:
        decode(bad,ARMS)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
""",
        ],
        cwd=study,
        check=True,
    )


def test_certificate_all_completions():
    pilot = ROOT / "transfer/pilot"
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import itertools
from run import replay, schedule
ds=(10,-10,8,8,-8,-8)
for ys in itertools.product((0,1),repeat=6):
    terms=list(zip(ds,ys))
    groups=[terms[:2], terms[2:]]
    for strategy in (True,False,'whole'):
        order=list(schedule(groups,4,strategy))
        assert len(set(order))==len(order)==6
        if strategy is True:
            assert order[0]==(1,0)
        elif strategy is False:
            assert order[0]==(0,0)
        result=replay(groups,4,strategy)
        seen=order[:result['labels']]
        rest=order[len(seen):]
        totals=[sum(groups[i][j][0]*groups[i][j][1] for i,j in seen)
                +sum(groups[i][j][0]*y for (i,j),y in zip(rest,tail))
                for tail in itertools.product((0,1),repeat=len(rest))]
        assert [min(totals),max(totals)]==result['interval']
        assert len({(t>0)-(t<0) for t in totals})==1
        assert result['cost']==len(seen)+4*len({i for i,j in seen})
assert replay([[(0,1)]],4,True)['cost']==0
""",
        ],
        cwd=pilot,
        check=True,
    )


def test_prompt_revision_and_sensitivity():
    assert "Revision verified" in invoke("transfer/repeat.py")
    assert "Standalone check passed" in invoke("transfer/standalone_check.py")
    pilot = ROOT / "transfer/pilot"
    result = json.loads(invoke("transfer/pilot/crossover.py"))
    assert result == json.loads((pilot / "crossover.json").read_text())
    for name, row in json.loads((pilot / "results.json").read_text()).items():
        assert row["queries"] == 1000
        assert row["costs"]["0"]["batch"] == row["costs"]["0"]["single"]
        for c, policies in row["costs"].items():
            for p in policies.values():
                low, high = p["interval"]
                assert low <= row["total"] <= high
                assert low > 0 or high < 0 or low == high
                assert p["cost"] == int(c) * p["opened"] + p["labels"]


def test_history_and_post_draft_revision():
    assert "50 distinct full papers" in invoke("history/verify.py")
    assert "Revision checked." in invoke("history/edits.py")
    shift = json.loads(invoke("history/policy_shift.py"))
    assert shift == json.loads((ROOT / "history/policy_shift.json").read_text())
    edits = json.loads((ROOT / "history/edits.json").read_text())
    assert sum(edits["all"].values()) == 50
    assert len(edits["cases"]) == 50
