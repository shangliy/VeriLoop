import json
import sys
from pathlib import Path
import importlib.util

import pytest

from tools import idea_transfer as transfer, ideate

ROOT = Path(__file__).resolve().parents[2]
EX = ROOT / "examples/ideation/transfer.json"


def test_all_moves():
    cards, _ = transfer.library()
    assert (
        len(cards)
        == len({c["url"] for c in cards})
        == len({c["new_question"] for c in cards})
        == 50
    )
    result = transfer.propose(
        dict(ideate.read(EX), roles={k: k for k in transfer.ROLES})
    )
    assert sum(len(p["derivations"]) for p in result["proposals"]) == 50


def test_transfer(tmp_path, monkeypatch):
    dest = tmp_path / "draft.json"
    monkeypatch.setattr(
        sys, "argv", ["ideate", "transfer", "--spec", str(EX), "--output", str(dest)]
    )
    assert ideate.main() == ideate.read(dest)
    data = ideate.read(EX)
    data["roles"].pop("state")
    assert (
        transfer.propose(data)["proposals"][0]["derivations"][0]["source"]
        == "10.1145/3862855"
    )
    assert (
        transfer.propose(dict(data, exclude=["10.1145/3862855"]))["status"] == "inspect"
    )
    with pytest.raises(ValueError):
        transfer.propose(dict(data, roles={"fake": "X", "credit": "Y"}))


def test_recheck():
    path = ROOT / "studies/link-transfer/commitment/audit.py"
    spec = importlib.util.spec_from_file_location("recheck", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.report() == json.loads(path.with_suffix(".json").read_text())
    assert m.certify(1, [(0, 1, 1)]) == 0
    assert m.certify(0, [(0, 1, 0), (0, 1, 1)]) == 2
