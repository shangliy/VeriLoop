import csv
import io
import json
import subprocess
from pathlib import Path

import pytest

from tools import asreview_bridge as bridge

ROOT = Path(__file__).resolve().parents[2]
SEARCH = json.dumps(
    {
        "results": [
            {"title": "One", "authors": ["A", "B"]},
            {"title": "Two"},
            {"title": "Three"},
        ]
    }
).encode()


def lab():
    pool, _ = bridge.records(SEARCH)
    a, b, c = pool.keys()
    return f"vl_id,title,asreview_label,asreview_note\n{b},Two,0.0,excluded\n{a},One,1,read\n{c},Three,,\n".encode()


def test_order_and_omissions():
    pool, _ = bridge.records(SEARCH)
    assert (
        list(csv.DictReader(io.StringIO(bridge.prepare(pool).decode())))[0]["authors"]
        == "A; B"
    )
    for data in (lab(), lab().rsplit(b"\n", 2)[0]):
        r = bridge.reconcile(SEARCH, data, b"rules", "ai")
        assert r["counts"] == dict(total=3, relevant=1, irrelevant=1, pending=1)
        assert r["queue"][0]["title"] == "Three"
        assert r["asreview"] is None


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x + x.splitlines(True)[1],
        lambda x: x.replace(b"Two", b"Other"),
        lambda x: x.replace(b"0.0", b"2"),
        lambda x: x.replace(b"vl-", b"bad-", 1),
        lambda x: x.replace(b"asreview_label", b"prediction"),
    ],
)
def test_labels_rejected(change):
    with pytest.raises(ValueError):
        bridge.reconcile(SEARCH, change(lab()), b"rules", "unknown")


def test_no_rank_without_both_classes():
    with pytest.raises(ValueError, match="positive and negative"):
        bridge.reconcile(SEARCH, lab().replace(b"0.0", b"1"), b"rules", "human", True)


def test_duplicate_pool():
    with pytest.raises(ValueError, match="duplicate title"):
        bridge.records(SEARCH.replace(b"Two", b"ONE"))


def invoke(ws, *args, code=0):
    p = subprocess.run(
        [str(ROOT / "veriloop"), "passport", *args, "-w", str(ws)],
        capture_output=True,
        text=True,
    )
    assert p.returncode == code, p.stdout + p.stderr
    return json.loads(p.stdout)


def test_export_workflow(tmp_path):
    ws = tmp_path
    (ws / "data").write_bytes(SEARCH)
    (ws / "rules").write_bytes(b"criteria")
    (ws / "votes").write_bytes(lab())
    screen = bridge.reconcile(SEARCH, lab(), b"criteria", "ai")
    (ws / "round.json").write_text(json.dumps(screen))
    rec = [
        "record",
        "--material",
        "data",
        "--material",
        "rules",
        "--screen",
        "round.json",
        "--question",
        "q",
        "--decision",
        "d",
        "--unknown",
        "u",
        "--next",
        "n",
        "--stop",
        "s",
    ]
    invoke(ws, *rec, code=2)
    assert not (ws / "passport.json").exists()
    rec.extend(["--material", "votes"])
    screen["queue"].clear()
    (ws / "round.json").write_text(json.dumps(screen))
    invoke(ws, *rec, code=2)
    (ws / "round.json").write_text(
        json.dumps(bridge.reconcile(SEARCH, lab(), b"criteria", "ai"))
    )
    head = invoke(ws, *rec)["head"]
    args = [
        "export-rw",
        "--project-id",
        "p",
        "--title",
        "Study",
        "--stage",
        "review",
        "--to-stage",
        "design",
    ]
    invoke(ws, *args, "--out", "../bad.json", code=2)
    assert invoke(ws, *args)["release_approved"] is False
    f = ws / "rw-passport.json"
    snapshot = json.loads(f.read_text())
    assert len(snapshot["unknowns"]) == 2
    assert snapshot["veriloop"]["head"] == head
    assert snapshot["decisions"][0]["status"] == "proposed"
    assert not snapshot["credentials"]
    invoke(ws, *args, code=2)
    invoke(ws, *args, "--check")
    original = f.read_bytes()
    f.write_text(f.read_text().replace("proposed", "confirmed"))
    invoke(ws, *args, "--check", code=2)
    f.write_bytes(original)
    (ws / "rules").write_bytes(b"changed")
    invoke(ws, *args, "--check", code=2)
    assert invoke(ws, "status", code=2)["stale"]


def test_doctor_review_requires_originals(tmp_path):
    ws = tmp_path
    paper = b"The observed effect."
    claim = json.dumps(
        {
            "results": [
                dict(
                    id=1,
                    claim="effect",
                    quote=paper.decode(),
                    source="intro",
                    evidence_type=["experiment"],
                )
            ]
        }
    )
    (ws / "draft.md").write_bytes(paper)
    (ws / "check_claim.json").write_text(claim)
    from tools.paper_doctor import run_paper_doctor

    run_paper_doctor(ws / "draft.md", paperdoctor_reports=ws, out_dir=ws / "od")
    args = [
        "record",
        "--material",
        "draft.md",
        "--doctor",
        "od/review.json",
        "--question",
        "q",
        "--decision",
        "d",
        "--unknown",
        "u",
        "--next",
        "n",
        "--stop",
        "s",
    ]
    invoke(ws, *args, code=2)
    invoke(ws, *args, "--material", "check_claim.json")
    invoke(
        ws,
        "export-rw",
        "--project-id",
        "p",
        "--title",
        "Study",
        "--stage",
        "review",
        "--to-stage",
        "design",
    )
    snap = json.loads((ws / "rw-passport.json").read_text())
    assert any("blocked" in x["question"] for x in snap["unknowns"])
