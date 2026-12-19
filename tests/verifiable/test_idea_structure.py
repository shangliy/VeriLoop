import hashlib
import itertools
import json
import sys
from pathlib import Path

import pytest

from tools import idea_generation, idea_structure, ideate

ROOT = Path(__file__).resolve().parents[2] / "examples/ideation/structure"


def example(name):
    return json.loads((ROOT / f"{name}.json").read_text())


@pytest.mark.parametrize(
    "name, pattern",
    [
        ("feedback", "missing_path"),
        ("retrieval", "mediator"),
        ("cache", "relocate"),
        ("revival", "revival"),
    ],
)
def test_structure_cli(monkeypatch, tmp_path, name, pattern):
    source = ROOT / f"{name}.json"
    dest = tmp_path / "draft.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["ideate", "spark", "--structure", str(source), "--output", str(dest)],
    )
    summary = ideate.main()
    draft = json.loads(dest.read_text())
    assert summary["status"] == draft["status"] == "draft"
    assert summary["facts"] == draft["facts"]
    assert draft["pattern"] == pattern
    assert draft["structure"] == example(name)
    assert draft["structure_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert not draft["discovery"]["findings"]
    assert not draft["depth"]["nearest_result"]
    with pytest.raises(ValueError):
        idea_generation.discover(draft)
    with pytest.raises(FileExistsError):
        ideate.main()


def test_all_forward_edges_on_five_nodes():
    nodes = "sabct"
    edges = list(itertools.combinations(nodes, 2))
    spec = example("retrieval")
    spec.update(inputs={"s": "request", "constant": "stable"}, signal="s", target="t")
    for mask in range(1 << len(edges)):
        chosen = [edge for i, edge in enumerate(edges) if mask & (1 << i)]
        spec["operations"] = {
            v: [u for u, w in chosen if w == v] or ["constant"] for v in nodes[1:]
        }
        paths = []

        def visit(path):
            if path[-1] == "t":
                paths.append(set(path[1:-1]))
            for u, v in chosen:
                if u == path[-1]:
                    visit(path + v)

        visit("s")
        mandatory = set.intersection(*paths) if paths else set()
        result = idea_structure.propose(spec)
        assert result["facts"]["paths"] == len(paths)
        assert set(result["facts"]["mandatory"]) == mandatory
        assert result["pattern"] == (
            "missing_path" if not paths else "mediator" if mandatory else "signal_use"
        )


def test_reuse_boundary():
    spec = example("cache")
    ops = spec["operations"]
    ops["无关"] = ["模型版本"]
    assert idea_structure.propose(spec)["facts"]["frontier"] == ["量化商品表示"]
    ops["召回"].append("商品表示")
    assert set(idea_structure.propose(spec)["facts"]["frontier"]) == {
        "商品表示",
        "量化商品表示",
    }
    spec["inputs"]["目录版本"] = "request"
    result = idea_structure.propose(spec)
    assert result["status"] == "inspect" and result["facts"]["frontier"] == []


@pytest.mark.parametrize("deps", [[], ["未知"], ["二次检索"], ["用户问题", "用户问题"]])
def test_bad_graph(deps):
    spec = example("retrieval")
    spec["operations"]["改写查询"] = deps
    with pytest.raises(ValueError):
        idea_structure.propose(spec)


@pytest.mark.parametrize(
    "required,status", [(20, "inspect"), (120, "draft"), (121, "inspect")]
)
def test_crossing(required, status):
    result = idea_structure.propose(
        dict(example("revival"), required_capacity=required)
    )
    assert result["status"] == status
    assert ("mechanism" in result) == (status == "draft")


@pytest.mark.parametrize("value", [False, 0, float("inf"), "100"])
def test_bad_capacity(value):
    with pytest.raises(ValueError):
        idea_structure.propose(dict(example("revival"), old_capacity=value))
