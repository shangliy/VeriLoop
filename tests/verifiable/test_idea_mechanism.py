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
    spec["operator_moves"][1]["internal_operator"] = "Bias hidden state logits via fine-tuning with backpropagation and distillation."
    spec["mechanism"] = "Bias hidden state logits via fine-tuning with backpropagation and distillation at decode time."
    spec["first_order_rewrite"] = "Standard sparse projection"
    spec.pop("second_order_bottleneck", None)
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


def test_adversarial_probe1_inflected_stems_never_fail():
    """Probe 1: inflected stems like fine-tuning, backpropagation, quantization, tokenization, factorization must match."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import idea_mechanism as im

    for phrase in (
        "fine-tuning",
        "fine-tune",
        "backpropagation",
        "distillation",
        "retraining",
        "gradient updates",
    ):
        assert im._has_any(phrase, im.TRAINING_PATTERNS), f"TRAINING_PATTERNS missed {phrase!r}"

    for phrase in (
        "quantization",
        "quantize",
        "tokenization",
        "tokenize",
        "factorization",
        "factorize",
        "normalization",
        "decompression",
        "logits",
    ):
        assert im._has_any(phrase, im.INTERNAL_OPERATOR_PATTERNS), f"INTERNAL_OPERATOR_PATTERNS missed {phrase!r}"

    # Verify fine-tuning + backpropagation + distillation WITHOUT mentioning LoRA is caught under blackbox
    spec = json.loads(EXAMPLE.read_text())
    spec["deployment_regime"] = "training_free_blackbox"
    spec["operator_moves"][1]["internal_operator"] = "Apply fine-tuning with backpropagation and distillation."
    spec["mechanism"] = "Run fine-tuning with backpropagation and distillation."
    res = im.derive(spec)
    assert res["status"] == "inspect"
    assert "REGIME_TRAINING_VIOLATION" in {f["code"] for f in res["findings"]}


def test_adversarial_probe2_wrapper_on_embedding_outputs_and_hybrid_blocked():
    """Probe 2: sneaking 'on embedding outputs' into a post-hoc wrapper must still be blocked."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import idea_mechanism as im

    spec = json.loads(EXAMPLE.read_text())
    spec["operator_moves"][1]["internal_operator"] = (
        "Apply a post-hoc wrapper filter and heuristic threshold selector on embedding outputs."
    )
    spec["mechanism"] = "Apply a post-hoc wrapper filter and heuristic threshold selector on embedding outputs."
    res = im.derive(spec)
    assert res["status"] == "inspect"
    assert res["selected_operator_class"] == "external_wrapper"
    assert "EXTERNAL_WRAPPER_ONLY" in {f["code"] for f in res["findings"]}

    # Even genuine hybrid (internal rewrite + wrapper) must be blocked unless explicitly justified
    spec2 = json.loads(EXAMPLE.read_text())
    spec2["operator_moves"][1]["internal_operator"] = "Rewrite softmax normalization and add a post-hoc threshold filter."
    spec2["mechanism"] = "Rewrite softmax normalization with a post-hoc threshold filter."
    res2 = im.derive(spec2)
    assert res2["status"] == "inspect"
    assert res2["selected_operator_class"] == "hybrid_operator"
    assert "HYBRID_WRAPPER_REQUIRES_JUSTIFICATION" in {f["code"] for f in res2["findings"]}


def test_adversarial_probe3_unspecified_rule_blocked():
    """Probe 3: vague unspecified mechanisms ('Sort candidates with a simple rule.') must not pass as draft."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import idea_mechanism as im

    spec = json.loads(EXAMPLE.read_text())
    spec["operator_moves"][1]["internal_operator"] = "Sort candidates with a simple rule."
    spec["mechanism"] = "Sort candidates with a simple rule."
    res = im.derive(spec)
    assert res["status"] == "inspect"
    assert res["selected_operator_class"] == "unspecified"
    assert "UNSPECIFIED_INTERNAL_OPERATOR" in {f["code"] for f in res["findings"]}


def test_adversarial_probe4_negation_not_false_positive():
    """Probe 4: 'without fine-tuning or gradient updates' under training_free_whitebox must NOT false-positive."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import idea_mechanism as im

    spec = json.loads(EXAMPLE.read_text())
    spec["deployment_regime"] = "training_free_whitebox"
    spec["operator_moves"][1]["internal_operator"] = (
        "Modify intermediate layer attention without fine-tuning or gradient updates."
    )
    spec["mechanism"] = "Modify intermediate layer attention without fine-tuning or gradient updates."
    res = im.derive(spec)
    codes = {f["code"] for f in res["findings"]}
    assert "REGIME_TRAINING_VIOLATION" not in codes
    assert res["status"] == "draft", res["findings"]

    # But an affirmative training clause AFTER a negated clause MUST still be caught
    spec_bad = json.loads(EXAMPLE.read_text())
    spec_bad["deployment_regime"] = "training_free_whitebox"
    spec_bad["operator_moves"][1]["internal_operator"] = (
        "Avoid post-hoc wrappers while fine-tuning intermediate attention with backpropagation."
    )
    spec_bad["mechanism"] = "Avoid post-hoc wrappers while fine-tuning intermediate attention with backpropagation."
    res_bad = im.derive(spec_bad)
    assert "REGIME_TRAINING_VIOLATION" in {f["code"] for f in res_bad["findings"]}


def test_adversarial_probe6_omitted_regime_or_second_order_blocked():
    """Probe 6: omitting deployment_regime or first_order_rewrite/second_order_bottleneck must not silently skip guards."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import idea_mechanism as im

    spec = json.loads(EXAMPLE.read_text())
    spec.pop("deployment_regime", None)
    spec.pop("first_order_rewrite", None)
    spec.pop("second_order_bottleneck", None)
    res = im.derive(spec)
    assert res["status"] == "inspect"
    codes = {f["code"] for f in res["findings"]}
    assert "MISSING_DEPLOYMENT_REGIME" in codes
    assert "MISSING_FIRST_ORDER_REWRITE" in codes
    assert "MISSING_SECOND_ORDER_BOTTLENECK" in codes
