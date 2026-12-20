"""Unit tests for structured algorithmic mechanism derivation (ideate derive)."""

import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples/ideation/mechanism.json"


def run_derive(spec_path, out_path):
    return subprocess.run(
        [
            str(ROOT / "veriloop"),
            "ideate",
            "derive",
            "--spec",
            str(spec_path),
            "--output",
            str(out_path),
        ],
        text=True,
        capture_output=True,
    )


def test_example_passes_as_draft(tmp_path):
    out = tmp_path / "out.json"
    res = run_derive(EXAMPLE, out)
    assert res.returncode == 0, res.stderr
    data = json.loads(out.read_text())
    assert data["status"] == "draft"
    assert data["selected_operator_class"] == "internal_operator"
    assert data["findings"] == []
    assert len(data["spec_sha256"]) == 64


def test_external_wrapper_only_flagged(tmp_path):
    spec = json.loads(EXAMPLE.read_text())
    spec["operator_moves"][1]["internal_operator"] = "Add a post-hoc filter and heuristic threshold selector on outputs."
    spec["mechanism"] = "Apply a post-hoc wrapper filter and heuristic threshold selector after generation."
    sp = tmp_path / "wrap.json"
    sp.write_text(json.dumps(spec))
    out = tmp_path / "wrap_out.json"
    res = run_derive(sp, out)
    assert res.returncode == 0
    data = json.loads(out.read_text())
    assert data["status"] == "inspect"
    codes = {f["code"] for f in data["findings"]}
    assert "EXTERNAL_WRAPPER_ONLY" in codes


def test_higher_cost_without_justification_and_cheaper_rewrite_flagged(tmp_path):
    spec = json.loads(EXAMPLE.read_text())
    spec["operator_moves"][1]["online_cost_delta"] = "higher"
    sp = tmp_path / "cost.json"
    sp.write_text(json.dumps(spec))
    out = tmp_path / "cost_out.json"
    res = run_derive(sp, out)
    assert res.returncode == 0
    data = json.loads(out.read_text())
    assert data["status"] == "inspect"
    codes = {f["code"] for f in data["findings"]}
    assert "MISSING_COST_JUSTIFICATION" in codes
    assert "CHEAPER_INTERNAL_REWRITE_AVAILABLE" in codes


def test_rejects_fewer_than_three_axes(tmp_path):
    spec = json.loads(EXAMPLE.read_text())
    spec["operator_moves"] = spec["operator_moves"][:2]
    sp = tmp_path / "short.json"
    sp.write_text(json.dumps(spec))
    out = tmp_path / "short_out.json"
    res = run_derive(sp, out)
    assert res.returncode == 2
    assert not out.exists()


def test_unseen50_one_shot_archive():
    import sys

    out = subprocess.check_output(
        [sys.executable, str(ROOT / "studies/unseen50/evaluate.py")], text=True
    )
    assert "50 unseen 2026 papers verified." in out
    data = json.loads((ROOT / "studies/unseen50/results.json").read_text())
    assert data["all"]["n"] == 50
    assert data["all"]["op_rates"]["derive_v2"]["op"] == 32
    assert data["all"]["mcnemar"]["derive_v2_vs_derive_v1"]["OP_discordant"] == [9, 0]


def test_unseen50_r2_one_shot_archive():
    import sys

    out = subprocess.check_output(
        [sys.executable, str(ROOT / "studies/unseen50_r2/evaluate.py")], text=True
    )
    assert "50 unseen 2026 R2 papers verified." in out
    data = json.loads((ROOT / "studies/unseen50_r2/results.json").read_text())
    assert data["all"]["n"] == 50
    assert data["all"]["op_rates"]["derive_v2"]["op"] == 42
    assert data["all"]["bare_joint"]["derive_v2__derive_v3"]["derive_v2"] == 19
    assert data["all"]["bare_joint"]["derive_v2__derive_v3"]["derive_v3"] == 1


def test_regime_and_second_order_guards(tmp_path):
    spec = json.loads(EXAMPLE.read_text())
    spec["deployment_regime"] = "training_free_blackbox"
    spec["operator_moves"][1]["internal_operator"] = "Bias hidden state logits via LoRA fine-tuning."
    spec["mechanism"] = "Bias hidden state logits via LoRA fine-tuning at decode time."
    spec["first_order_rewrite"] = "Standard sparse projection"
    sp = tmp_path / "regime.json"
    sp.write_text(json.dumps(spec))
    out = tmp_path / "regime_out.json"
    res = run_derive(sp, out)
    assert res.returncode == 0
    data = json.loads(out.read_text())
    assert data["status"] == "inspect"
    codes = {f["code"] for f in data["findings"]}
    assert "REGIME_TRAINING_VIOLATION" in codes
    assert "REGIME_WHITEBOX_VIOLATION" in codes
    assert "MISSING_SECOND_ORDER_BOTTLENECK" in codes
