"""Offline unit tests for the VeriLoop Idea Generation Workflow (prepare, audit+repair, dual-order scoring)."""

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import idea_mechanism  # noqa: E402
import idea_workflow  # noqa: E402
from tests.verifiable.test_idea_insightpro import _make_mock_fetcher  # noqa: E402


def test_workflow_prepare_and_audit_repair(tmp_path: Path):
    ws = tmp_path / "wf_ws"
    fetcher, _ = _make_mock_fetcher()
    bundle = idea_workflow.prepare_workflow(
        "semantic id unlearning",
        workspace=ws,
        cross_query="orthogonal gradient projection",
        fetcher=fetcher,
    )
    assert bundle["primary_domain"] == "generative-llm-rec"
    assert (ws / "insightpro_packet.json").is_file()
    assert (ws / "insightpro_brief.md").is_file()
    assert (ws / "workflow_bundle.json").is_file()

    # 1. Flawed spec (training violation under blackbox + fake provenance) triggers repair brief
    base_spec = json.loads((ROOT / "examples/ideation/mechanism.json").read_text())
    bad_spec = {
        **base_spec,
        "deployment_regime": "training_free_blackbox",
        "mechanism": "Apply fine-tuning with backpropagation on embedding outputs.",
        "insightpro_provenance": {
            "packet_path": "insightpro_packet.json",
            "packet_sha256": bundle["insightpro_packet_sha256"],
            "problem_ids": ["fake-P9999"],
            "insight_ids": ["instruction-following-I0155"],
        },
    }
    spec_path = ws / "spec.json"
    spec_path.write_text(json.dumps(bad_spec))
    gate_out = ws / "gate.json"
    repair_md = ws / "repair.md"
    res = idea_workflow.audit_workflow(spec_path, output_path=gate_out, repair_brief_path=repair_md)
    assert res["status"] == "inspect"
    assert res["needs_repair"] is True
    assert repair_md.is_file()
    repair_text = repair_md.read_text()
    assert "REGIME_TRAINING_VIOLATION" in repair_text
    assert "INSIGHTPRO_ID_NOT_IN_PACKET" in repair_text

    # 2. Repaired spec passes cleanly with packet_verified=True
    good_spec = {
        **base_spec,
        "insightpro_provenance": {
            "packet_path": "insightpro_packet.json",
            "packet_sha256": bundle["insightpro_packet_sha256"],
            "problem_ids": ["generative-llm-rec-P0084"],
            "insight_ids": ["instruction-following-I0155"],
        },
    }
    spec_path.write_text(json.dumps(good_spec))
    gate_ok = ws / "gate_ok.json"
    res_ok = idea_workflow.audit_workflow(spec_path, output_path=gate_ok)
    assert res_ok["status"] == "draft", res_ok["findings"]
    assert res_ok["needs_repair"] is False
    assert res_ok["insightpro_provenance"]["packet_verified"] is True


def test_dual_order_position_bias_aggregation():
    fwd = {"1": "A", "2": "A", "3": "B", "4": "A", "5": "T"}
    rev = {"1": "A", "2": "B", "3": "B", "4": "A", "5": "T"}
    agg = idea_workflow.aggregate_dual_order_judgments(fwd, rev)
    assert agg["n"] == 5
    assert agg["unanimous_A"] == 2
    assert agg["unanimous_B"] == 1
    assert agg["both_tie"] == 1
    assert agg["split"] == 1
    assert 0.0 <= agg["mcnemar_p_unanimous"] <= 1.0


def test_sigir26_50_archive_integrity_and_provenance():
    study = ROOT / "studies/sigir26_50"
    for manifest in ("design.sha256", "displays.sha256"):
        lines = [ln.strip() for ln in (study / manifest).read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert lines
        for line in lines:
            expected, fname = line.split()
            actual = hashlib.sha256((study / fname).read_bytes()).hexdigest()
            assert actual == expected, f"{manifest}: SHA-256 mismatch on {fname}"

    results = json.loads((study / "results.json").read_text(encoding="utf-8"))
    assert results["corpus_size"] == 50
    assert results["hard_gate_stats"]["workflow_v4_gemini"]["post_repair_pass"] == 50
    assert results["hard_gate_stats"]["workflow_v4_gemini"]["packet_verified_count"] == 50
    assert results["hard_gate_stats"]["claude_wf_v4_claude"]["n_generated"] == 49
    assert results["hard_gate_stats"]["claude_wf_v4_claude"]["packet_verified_count"] == 49

    # Live cryptographic provenance + 97cef50 gate check on both model families' saved specs
    for fname in ("workflow_v4_specs.jsonl", "claude_wf_v4_specs.jsonl"):
        rows = [json.loads(ln) for ln in (study / fname).read_text(encoding="utf-8").splitlines() if ln.strip()]
        checked = 0
        for row in rows[:5]:
            if row.get("spec") is None:
                continue
            out = idea_mechanism.derive(row["spec"], base_dir=study)
            assert out["insightpro_provenance"]["packet_verified"] is True
            checked += 1
        assert checked >= 4
