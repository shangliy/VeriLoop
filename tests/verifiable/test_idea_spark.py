import json
import sys
from pathlib import Path

import pytest

from tools import idea_spark, ideate

ROOT = Path(__file__).resolve().parents[2] / "studies"
ALLOC = ROOT / "link-transfer/allocation"
PROFILE = ROOT / "idea-origins/taste.csv"


def test_corpus():
    report = idea_spark.taste(PROFILE)
    assert report == ideate.read(PROFILE.with_suffix(".json"))
    assert report["n"] == 50
    for axis in ("opportunity", "approach", "joint"):
        assert sum(report[axis].values()) == 50
    assert idea_spark.taste(PROFILE, PROFILE)["total_variation"] == dict(
        opportunity=0, approach=0, joint=0
    )


def test_same_margins_different_joint(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    header = "id,opportunity,approach,why,how\n"
    a.write_text(header + "1,puzzle,map,a,b\n2,risk,derive,c,d\n")
    b.write_text(header + "1,puzzle,derive,a,b\n2,risk,map,c,d\n")
    assert idea_spark.taste(a, b)["total_variation"] == dict(
        opportunity=0, approach=0, joint=1
    )
    for rows in (
        "",
        "1,puzzle,map,a,b\n1,risk,map,c,d\n",
        "1,map,map,a,b\n",
        "1,risk,map,,b\n",
    ):
        a.write_text(header + rows)
        with pytest.raises(ValueError):
            idea_spark.taste(a)


@pytest.mark.parametrize("site", ["mu", "wi", "hot"])
def test_archived_gate(site):
    seed = dict(ideate.read(ALLOC / "spark.json"), group=site)
    result = idea_spark.spark(seed, (ALLOC / "rows.jsonl").read_bytes())
    r = ideate.read(ALLOC / "result.json")[site]
    c = result["counts"]
    assert (c["gain"], c["loss"], c["oracle_extra"]) == (
        r["only_B"],
        r["only_A"],
        r["headroom"],
    )
    assert c["neither"] == 600 - r["oracle"]
    if site == "wi":
        assert c["blocked"] == 78 and c["neither_after_prerequisite"] == 55
        assert result["pattern"] == "prerequisite"
        assert seed["downstream_metric"] in result["discovery"]["outcome"]
        seed["downstream_metric"] = seed["metric"]
        with pytest.raises(ValueError, match="downstream metric"):
            idea_spark.spark(seed, (ALLOC / "rows.jsonl").read_bytes())


def test_draft_to_discovery(tmp_path, monkeypatch):
    output = tmp_path / "draft.json"
    args = [
        "ideate",
        "spark",
        "--seed",
        str(ROOT / "evidence-distance/spark.json"),
        "--output",
        str(output),
    ]
    monkeypatch.setattr(sys, "argv", args)
    result = ideate.main()
    assert result["counts"]["gain"] == 17 and result["counts"]["loss"] == 6
    with pytest.raises(FileExistsError):
        ideate.main()
    draft = ideate.read(output)
    assert draft["pattern"] == "hidden_losses"
    assert "mechanism" not in draft["seed"]
    with pytest.raises(ValueError, match="stakeholder"):
        ideate.generation.discover(draft)
    draft["discovery"].update(
        stakeholder="readers", consequence="switch", if_reversed="retain"
    )
    draft["depth"].update(
        nearest_result="archive",
        remaining_gap="selection",
        contrary_evidence="not predictable",
        stop_if_known="existing switch",
    )
    assert ideate.generation.discover(draft)["depth"]["opportunity"] == "risk"


def test_conditional_routing():
    seed = ideate.read(ROOT / "evidence-distance/spark.json")
    seed.update(success_from=1, minimum_extra=1)
    raw = b'{"test":{"n":4,"matrix":[[1,1],[1,1]]}}'
    assert idea_spark.spark(seed, raw)["pattern"] == "cancellation"
    seed.update(minimum_extra=2)
    assert idea_spark.spark(seed, raw)["pattern"] == "reachability"
    seed.update(candidate_pool=False)
    assert idea_spark.spark(seed, raw)["status"] == "inspect"
    with pytest.raises(ValueError):
        idea_spark.spark(seed, raw.replace(b'"n":4', b'"n":5'))


def test_missing_gate_duplicate_and_hash(tmp_path, monkeypatch):
    seed = ideate.read(ALLOC / "spark.json")
    row = b'{"site":"wi","unit":"1","pairs":[1,0]}\n'
    seed["minimum_extra"] = 1
    with pytest.raises(ValueError, match="prerequisite"):
        idea_spark.spark(seed, row)
    seed["prerequisite"] = None
    with pytest.raises(ValueError, match="duplicate"):
        idea_spark.spark(seed, row + row)
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(seed))
    (tmp_path / seed["source"]).write_bytes(row)
    monkeypatch.setattr(
        sys,
        "argv",
        ["ideate", "spark", "--seed", str(path), "--output", str(tmp_path / "output")],
    )
    with pytest.raises(ValueError, match="evidence changed"):
        ideate.main()
    assert not (tmp_path / "output").exists()
