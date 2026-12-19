from pathlib import Path
import json
import sys
import importlib.util

import pytest

from tools import idea_construct as build, ideate

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "examples/ideation/commitment.json"


def test_cli(tmp_path, monkeypatch):
    out = tmp_path / "policy.json"
    monkeypatch.setattr(
        sys, "argv", ["ideate", "construct", "--spec", str(SPEC), "--output", str(out)]
    )
    p = ideate.main()
    assert p == ideate.read(out)
    assert p["total_cost"] == 12 and p["fixed_cost"] == 16
    for r in ideate.read(SPEC)["cases"]:
        assert build.predict(p["policy"], r["state"], r["available"]) == r["action"]
    assert build.predict(p["policy"], "?", {}) is None
    assert build.predict(p["policy"], "0", {}) is None


def test_conflict():
    spec = ideate.read(SPEC)
    spec["cases"][0]["available"] = spec["cases"][3]["available"]
    assert build.construct(spec)["status"] == "inspect"
    for row in spec["cases"]:
        row["action"] = row["state"]
    assert build.construct(spec)["status"] == "inspect"
    spec["costs"]["第二件"] = True
    with pytest.raises(ValueError):
        build.construct(spec)


def test_minimum_cost():
    spec = ideate.read(SPEC)
    for r in spec["cases"]:
        r["available"]["expensive"] = r["available"]["第二件"]
        r["action"] = r["available"]["第二件"]
    spec["costs"]["expensive"] = 3
    p = build.construct(spec)
    assert p["fixed_reads"] == ["第二件"]
    assert p["fixed_cost"] == p["total_cost"] == 8


def module(path):
    spec = importlib.util.spec_from_file_location("experiment", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bits():
    r = module(ROOT / "studies/idea-origins/quantization.py").experiment()
    assert r["cases"] == 512 and r["adaptive_errors"] == 0 < r["coarse_errors"]
    assert r["adaptive_bits"] < r["fixed_bits"] == 3072


def test_archive():
    root = ROOT / "studies/link-transfer/commitment"
    assert module(root / "analyze.py").report() == json.loads(
        (root / "result.json").read_text()
    )


def test_endpoint_bound(monkeypatch):
    pytest.importorskip("numpy")
    root = ROOT / "studies/link-transfer/commitment"
    monkeypatch.syspath_prepend(str(root))
    expand = module(root / "bounded.py").expand
    for scores in ([7, 5, 4, 3, 2, 1], [7, 7, 5, 5, 5, 1], [0] * 6):
        for mask in range(256):
            edges = {
                a: {b for b in range(2, 6) if mask & 1 << (a * 4 + b - 2)}
                for a in (0, 1)
            }
            values = {
                b: max(scores[a] + scores[b] for a in edges if b in edges[a])
                for b in edges[0] | edges[1]
            }
            expected = sorted(values, key=lambda b: (-values[b], b))[:2]
            expected.extend(
                b for b in (2, 3) if b not in expected and len(expected) < 2
            )
            for mode in ("full", "loose", "unseen"):
                assert (
                    expand(list(range(6)), scores, edges.get, mode, width=2)[0]
                    == expected
                )
