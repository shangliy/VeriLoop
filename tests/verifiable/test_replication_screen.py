import json
from pathlib import Path
import pytest
from tools import ideate

SOURCE = (
    Path(__file__).resolve().parents[2] / "examples/ideation/react.replication.json"
)


@pytest.fixture
def review(tmp_path):
    obj = ideate.read(SOURCE)
    name = obj["snapshot"]
    (tmp_path / name).write_bytes((SOURCE.parent / name).read_bytes())
    return obj


def screen(tmp_path, obj):
    path = tmp_path / "review.json"
    path.write_text(json.dumps(obj))
    return ideate.replication_screen(path, 1000)


def test_coverage_independent_of_floor():
    a, b = (ideate.replication_screen(SOURCE, t) for t in [1, 1000000])
    assert a["impact"]["meets_floor"] and not b["impact"]["meets_floor"]
    assert a["direct_teams"] == b["direct_teams"] == 0
    assert a["next_step"] == b["next_step"] == "complete_evidence_review"


def test_distinct_teams(tmp_path, review):
    for r in review["records"][:2]:
        r.update(
            team="same",
            independence="independent",
            protocol_match=dict.fromkeys(review["target"], "same"),
        )
    assert screen(tmp_path, review)["direct_teams"] == 1
    review["records"][0]["team"] = "different"
    assert screen(tmp_path, review)["direct_teams"] == 2
    review["records"][0]["protocol_match"]["metric"] = "unknown"
    assert screen(tmp_path, review)["direct_teams"] == 1


@pytest.mark.parametrize("bad", ["snapshot", "duplicate", "protocol", "doi"])
def test_invalid(tmp_path, review, bad):
    if bad == "snapshot":
        (tmp_path / review["snapshot"]).write_text("{}")
    elif bad == "duplicate":
        review["records"].append(review["records"][0])
    elif bad == "protocol":
        del review["records"][0]["protocol_match"]["task"]
    else:
        review["doi"] = "another DOI"
    with pytest.raises(ValueError):
        screen(tmp_path, review)
