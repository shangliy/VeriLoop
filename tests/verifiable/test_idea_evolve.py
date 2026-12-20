"""Adversarial and end-to-end tests for VeriLoop Stage 3 Micro-Pilot Kill-Switch & Stage 4 Self-Evolution Memory."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import idea_evolve  # noqa: E402
import idea_mechanism  # noqa: E402
import idea_panel  # noqa: E402
import idea_workflow  # noqa: E402
from tests.verifiable.test_idea_insightpro import _make_mock_fetcher  # noqa: E402


def _make_valid_spec(
    ws: Path,
    name: str,
    *,
    selected_axis: str = "representation_transform",
    bottleneck: str = "representation",
    regime: str = "trainable",
    insight_id: str | None = None,
    packet_sha: str | None = None,
    override: str | None = None,
) -> tuple[Path, Path]:
    base = json.loads((ROOT / "examples/ideation/mechanism.json").read_text(encoding="utf-8"))
    spec = {
        **base,
        "deployment_regime": regime,
        "bottleneck_object": bottleneck,
        "selected_axis": selected_axis,
    }
    if insight_id and packet_sha:
        spec["insightpro_provenance"] = {
            "packet_path": "insightpro_packet.json",
            "packet_sha256": packet_sha,
            "problem_ids": ["generative-llm-rec-P0084"],
            "insight_ids": [insight_id],
        }
    if override is not None:
        spec["prior_failure_override"] = override
    spec_path = ws / f"{name}_spec.json"
    gate_path = ws / f"{name}_gate.json"
    spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    res = idea_workflow.audit_workflow(spec_path, output_path=gate_path)
    assert res["status"] == "draft", f"Expected draft gate for {name}, got {res['findings']}"
    return spec_path, gate_path


def test_pilot_rejects_unaudited_and_tampered_specs(tmp_path: Path):
    spec_p, gate_p = _make_valid_spec(tmp_path, "cand1")
    # Tamper spec after Stage 2 audit -> must refuse before running anything
    spec_data = json.loads(spec_p.read_text(encoding="utf-8"))
    spec_data["task"] = "Tampered after gate audit"
    spec_p.write_text(json.dumps(spec_data), encoding="utf-8")

    cfg = {
        "task_name": "tamper_test",
        "metric_name": "ndcg10",
        "direction": "higher",
        "seeds": [1, 2, 3],
        "baseline": {"cmd": f"{sys.executable} -c \"print('ndcg10=0.5')\""},
        "cheapest_rival": {"cmd": f"{sys.executable} -c \"print('ndcg10=0.55')\""},
        "candidates": [{"id": "C1", "spec_path": spec_p.name, "gate_path": gate_p.name, "cmd": "echo ndcg10=0.9"}],
    }
    cfg_p = tmp_path / "pilot.json"
    cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(ValueError, match="spec_sha256 mismatch"):
        idea_evolve.run_pilot(cfg_p, output_path=tmp_path / "receipt.json")

    # Gate with status=inspect must also be rejected
    gate_data = json.loads(gate_p.read_text(encoding="utf-8"))
    gate_data["status"] = "inspect"
    gate_p.write_text(json.dumps(gate_data), encoding="utf-8")
    with pytest.raises(ValueError, match="failed Stage 2 gate"):
        idea_evolve.run_pilot(cfg_p, output_path=tmp_path / "receipt.json")


def test_pilot_kill_switch_all_failure_modes(tmp_path: Path):
    # Write a real deterministic micro-pilot runner script
    runner = tmp_path / "sim_pilot.py"
    runner.write_text(
        """
import json, os, sys, time
mode = sys.argv[1]
seed = int(os.environ["VERILOOP_SEED"])
if mode == "baseline":
    print(json.dumps({"ndcg10": 0.50 + 0.001 * seed, "grad_cos": -0.40}))
elif mode == "rival":
    print(json.dumps({"ndcg10": 0.55 + 0.001 * seed, "grad_cos": -0.25}))
elif mode == "crash":
    print("ndcg10=nan")
    sys.exit(1)
elif mode == "strawman":
    # Beats baseline (0.50), loses to rival (0.55), probe flat
    print(json.dumps({"ndcg10": 0.53 + 0.001 * seed, "grad_cos": -0.41}))
elif mode == "fluke":
    # Huge lucky spike on seed 1 (+0.20), loses to rival on seeds 2 and 3
    val = 0.75 if seed == 1 else 0.54
    print(json.dumps({"ndcg10": val, "grad_cos": 0.05}))
elif mode == "slow":
    time.sleep(0.22)
    print(json.dumps({"ndcg10": 0.62 + 0.001 * seed, "grad_cos": 0.05}))
elif mode == "probe_falsified":
    # Beats rival on primary metric, but theoretical mechanism probe moved WRONG way (-0.50 < -0.40)
    print(json.dumps({"ndcg10": 0.61 + 0.001 * seed, "grad_cos": -0.50}))
elif mode == "probe_decoupled":
    # Mechanism probe improved strongly (+0.10 > -0.40), yet failed to beat rival on primary metric
    print(json.dumps({"ndcg10": 0.54 + 0.001 * seed, "grad_cos": 0.10}))
elif mode == "winner":
    print(json.dumps({"ndcg10": 0.63 + 0.001 * seed, "grad_cos": 0.08}))
""",
        encoding="utf-8",
    )

    modes = [
        ("C_crash", "crash"),
        ("C_strawman", "strawman"),
        ("C_fluke", "fluke"),
        ("C_slow", "slow"),
        ("C_probe_falsified", "probe_falsified"),
        ("C_probe_decoupled", "probe_decoupled"),
        ("C_winner", "winner"),
    ]
    cands = []
    for cid, mode in modes:
        sp, gp = _make_valid_spec(tmp_path, cid)
        cands.append(
            {
                "id": cid,
                "spec_path": sp.name,
                "gate_path": gp.name,
                "cmd": f"{sys.executable} {runner.name} {mode}",
            }
        )

    cfg = {
        "task_name": "kill_switch_full_matrix",
        "domain": "retrieval",
        "metric_name": "ndcg10",
        "direction": "higher",
        "seeds": [1, 2, 3],
        "min_gain": 0.02,
        "min_rival_gain": 0.02,
        "max_cost_ratio": 2.0,
        "cost_floor_sec": 0.06,
        "probe_metric": "grad_cos",
        "probe_direction": "higher",
        "min_probe_delta": 0.05,
        "baseline": {"cmd": f"{sys.executable} {runner.name} baseline"},
        "cheapest_rival": {"cmd": f"{sys.executable} {runner.name} rival"},
        "candidates": cands,
    }
    cfg_p = tmp_path / "pilot_cfg.json"
    cfg_p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    receipt_p = tmp_path / "pilot_receipt.json"
    summary_p = tmp_path / "pilot_summary.md"

    receipt = idea_evolve.run_pilot(cfg_p, output_path=receipt_p, summary_path=summary_p)
    assert receipt["status"] == "draft"
    assert receipt["winner_id"] == "C_winner"
    assert summary_p.is_file()

    by_id = {c["id"]: c for c in receipt["candidates"]}
    assert (by_id["C_crash"]["verdict"], by_id["C_crash"]["failure_mode"]) == ("KILL", "crash_or_nan")
    assert (by_id["C_strawman"]["verdict"], by_id["C_strawman"]["failure_mode"]) == ("KILL", "lost_to_cheapest_rival")
    assert (by_id["C_fluke"]["verdict"], by_id["C_fluke"]["failure_mode"]) == ("KILL", "seed_instability")
    assert (by_id["C_slow"]["verdict"], by_id["C_slow"]["failure_mode"]) == ("KILL", "cost_budget_exceeded")
    assert (by_id["C_probe_falsified"]["verdict"], by_id["C_probe_falsified"]["failure_mode"]) == (
        "REVISE_THEORY",
        "probe_falsified",
    )
    assert (by_id["C_probe_decoupled"]["verdict"], by_id["C_probe_decoupled"]["failure_mode"]) == (
        "REVISE_THEORY",
        "probe_decoupled",
    )
    assert (by_id["C_winner"]["verdict"], by_id["C_winner"]["failure_mode"]) == ("PROMOTE", "promoted")


def test_self_evolution_closed_loop_tamper_guards_and_memory_feedback(tmp_path: Path):
    # Stage 1 initial prepare with mocked InsightPro
    fetcher, _ = _make_mock_fetcher()
    bundle1 = idea_workflow.prepare_workflow(
        "semantic id unlearning",
        workspace=tmp_path,
        cross_query="orthogonal gradient projection",
        fetcher=fetcher,
    )
    pkt_sha = bundle1["insightpro_packet_sha256"]

    # Create 2 different specs sharing the same dead-end (regime, bottleneck, axis) & insight_id
    sp1, gp1 = _make_valid_spec(
        tmp_path,
        "dead1",
        selected_axis="representation_transform",
        insight_id="instruction-following-I0155",
        packet_sha=pkt_sha,
    )
    sp2, gp2 = _make_valid_spec(
        tmp_path,
        "dead2",
        selected_axis="representation_transform",
        insight_id="instruction-following-I0155",
        packet_sha=pkt_sha,
    )
    # Differentiate sp2 text so spec_sha256 is distinct
    s2 = json.loads(sp2.read_text(encoding="utf-8"))
    s2["cheapest_rival"] = "Static per-bucket normalization without representation transform."
    sp2.write_text(json.dumps(s2, indent=2), encoding="utf-8")
    idea_workflow.audit_workflow(sp2, output_path=gp2)

    cfg = {
        "task_name": "gen1_dead_end",
        "domain": "recsys",
        "metric_name": "recall10",
        "direction": "higher",
        "seeds": [1, 2, 3],
        "baseline": {"cmd": f"{sys.executable} -c \"print('recall10=0.50')\""},
        "cheapest_rival": {"cmd": f"{sys.executable} -c \"print('recall10=0.56')\""},
        "candidates": [
            {"id": "D1", "spec_path": sp1.name, "gate_path": gp1.name, "cmd": f"{sys.executable} -c \"print('recall10=0.52')\""},
            {"id": "D2", "spec_path": sp2.name, "gate_path": gp2.name, "cmd": f"{sys.executable} -c \"print('recall10=0.53')\""},
        ],
    }
    cfg_p = tmp_path / "gen1_pilot.json"
    cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
    receipt_p = tmp_path / "gen1_receipt.json"
    receipt = idea_evolve.run_pilot(cfg_p, output_path=receipt_p)
    assert receipt["status"] == "killed"
    assert receipt["winner_id"] is None

    # Record verified episodes into evolution_ledger.jsonl
    ledger_p = tmp_path / "evolution_ledger.jsonl"
    idea_evolve.record_episode(ledger_path=ledger_p, spec_path=sp1, gate_path=gp1, pilot_path=receipt_p, candidate_id="D1")
    idea_evolve.record_episode(ledger_path=ledger_p, spec_path=sp2, gate_path=gp2, pilot_path=receipt_p, candidate_id="D2")

    # Duplicate recording must fail
    with pytest.raises(ValueError, match="Duplicate episode"):
        idea_evolve.record_episode(ledger_path=ledger_p, spec_path=sp1, gate_path=gp1, pilot_path=receipt_p, candidate_id="D1")

    # Tampered receipt must fail
    bad_rec = tmp_path / "bad_receipt.json"
    rec_obj = json.loads(receipt_p.read_text(encoding="utf-8"))
    rec_obj["winner_id"] = "D1"
    bad_rec.write_text(json.dumps(rec_obj), encoding="utf-8")
    with pytest.raises(ValueError, match="Tampered pilot receipt SHA-256"):
        idea_evolve.record_episode(ledger_path=ledger_p, spec_path=sp1, gate_path=gp1, pilot_path=bad_rec, candidate_id="D1")

    # Consolidate into evolution_priors.json + brief
    priors_p = tmp_path / "evolution_priors.json"
    brief_p = tmp_path / "evolution_brief.md"
    priors = idea_evolve.consolidate_memory(ledger_p, output_path=priors_p, brief_path=brief_p, min_failures=2)
    assert len(priors["blocked_axes"]) == 1
    assert priors["blocked_axes"][0]["selected_axis"] == "representation_transform"
    assert len(priors["blocked_insights"]) == 1
    assert priors["blocked_insights"][0]["insight_id"] == "instruction-following-I0155"
    assert brief_p.is_file()

    # Stage 1 Gen-2 prepare injects evolution memory automatically
    gen2_ws = tmp_path / "gen2"
    bundle2 = idea_workflow.prepare_workflow(
        "semantic id unlearning",
        workspace=gen2_ws,
        cross_query="orthogonal gradient projection",
        memory_priors_path=priors_p,
        fetcher=fetcher,
    )
    assert bundle2["evolution_priors_sha256"] == priors["priors_sha256"]
    assert (gen2_ws / "evolution_brief.md").is_file()

    # Stage 2 Gen-2 audit blocks blind repetition of dead-end axis & insight
    repair_md = tmp_path / "gen2_repair.md"
    blocked_gate = idea_workflow.audit_workflow(
        sp1,
        output_path=tmp_path / "gen2_blocked_gate.json",
        repair_brief_path=repair_md,
        memory_priors_path=priors_p,
    )
    codes = {f["code"] for f in blocked_gate["findings"]}
    assert blocked_gate["status"] == "inspect"
    assert "MEMORY_REPEATED_FAILURE_AXIS" in codes
    assert "MEMORY_REPEATED_FAILURE_INSIGHT" in codes
    assert "MEMORY_REPEATED_FAILURE_AXIS" in repair_md.read_text(encoding="utf-8")

    # Lazy short override (<5 words) still blocked
    sp_lazy = tmp_path / "lazy_spec.json"
    lazy = json.loads(sp1.read_text(encoding="utf-8"))
    lazy["prior_failure_override"] = "fixed it"
    sp_lazy.write_text(json.dumps(lazy), encoding="utf-8")
    lazy_gate = idea_workflow.audit_workflow(sp_lazy, output_path=tmp_path / "lazy_gate.json", memory_priors_path=priors_p)
    assert lazy_gate["status"] == "inspect"

    # Substantive structural override (>=5 words, >=24 chars) cleanly unblocks
    sp_override = tmp_path / "override_spec.json"
    ov = json.loads(sp1.read_text(encoding="utf-8"))
    ov["prior_failure_override"] = (
        "Replaced global representation shift with per-prefix orthogonal residual projection to eliminate sibling collapse."
    )
    sp_override.write_text(json.dumps(ov), encoding="utf-8")
    ov_gate = idea_workflow.audit_workflow(sp_override, output_path=tmp_path / "ov_gate.json", memory_priors_path=priors_p)
    assert ov_gate["status"] == "draft", ov_gate["findings"]


def test_consolidation_anti_bloat_and_stagnation_guard(tmp_path: Path):
    ledger_p = tmp_path / "big_ledger.jsonl"
    axes = list(idea_evolve.ALL_OPERATOR_AXES)
    lines = []
    # 36 synthetic verified episodes across many axes, with last 4 Stage-3 pilots all failing
    for idx in range(36):
        axis = axes[idx % len(axes)]
        is_recent = idx >= 32
        verdict = "KILL" if (is_recent or idx % 3 != 0) else "PROMOTE"
        core = {
            "schema_version": 1,
            "stage": "stage3_pilot",
            "domain": "ir",
            "task_name": f"t_{idx}",
            "candidate_id": f"C_{idx}",
            "spec_sha256": f"{idx:064x}",
            "pilot_receipt_sha256": f"{idx + 100:064x}",
            "deployment_regime": "trainable",
            "bottleneck_object": "representation" if idx % 2 == 0 else "supervision_loss",
            "selected_axis": axis,
            "insight_ids": [f"cross-I{idx % 10:04d}"],
            "problem_ids": [],
            "gate_findings": [],
            "verdict": verdict,
            "failure_mode": "promoted" if verdict == "PROMOTE" else "lost_to_cheapest_rival",
            "mean_gain_vs_baseline": 0.04 if verdict == "PROMOTE" else -0.01,
            "mean_gain_vs_rival": 0.03 if verdict == "PROMOTE" else -0.02,
            "cost_ratio_vs_baseline": 1.1,
            "probe_verified": True,
            "lesson": f"Episode {idx} diagnostic note.",
        }
        ep = {**core, "episode_sha256": idea_evolve._canon_sha256(core), "recorded_at": "2026-12-20T00:00:00Z"}
        lines.append(json.dumps(ep))
    ledger_p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    priors_p = tmp_path / "priors.json"
    brief_p = tmp_path / "brief.md"
    priors = idea_evolve.consolidate_memory(
        ledger_p,
        output_path=priors_p,
        brief_path=brief_p,
        max_rules=6,
        stagnation_window=4,
        max_brief_words=450,
    )
    assert len(priors["blocked_axes"]) <= 3
    assert len(priors["promoted_axes"]) <= 3
    assert len(priors["blocked_insights"]) <= 3
    assert priors["stagnation_guard"]["stagnation_detected"] is True
    assert len(priors["stagnation_guard"]["recommended_pivot_axes"]) >= 1
    assert len(brief_p.read_text(encoding="utf-8").split()) <= 450


def test_cli_workflow_pilot_exit_code_2_on_killed(tmp_path: Path):
    sp, gp = _make_valid_spec(tmp_path, "cli_kill")
    cfg = {
        "task_name": "cli_kill_test",
        "metric_name": "acc",
        "direction": "higher",
        "seeds": [1, 2, 3],
        "baseline": {"cmd": f"{sys.executable} -c \"print('acc=0.70')\""},
        "cheapest_rival": {"cmd": f"{sys.executable} -c \"print('acc=0.75')\""},
        "candidates": [{"id": "K1", "spec_path": sp.name, "gate_path": gp.name, "cmd": f"{sys.executable} -c \"print('acc=0.71')\""}],
    }
    cfg_p = tmp_path / "cli_pilot.json"
    cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
    out_p = tmp_path / "cli_receipt.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools/ideate.py"), "workflow", "pilot", "--config", str(cfg_p), "--output", str(out_p)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert json.loads(out_p.read_text(encoding="utf-8"))["status"] == "killed"


def test_ideate_evolve_demo_archive_verified():
    art = ROOT / "studies/ideate_evolve_demo/artifacts"
    priors = idea_evolve.load_verified_priors(art / "evolution_priors_final.json")
    assert priors["ledger_episodes"] == 4
    assert priors["promoted_total"] == 1
    assert priors["killed_or_revised_total"] == 3
    assert any(b["selected_axis"] == "representation_transform" for b in priors["blocked_axes"])
    assert any(p["selected_axis"] == "decoding_index_rewrite" for p in priors["promoted_axes"])

    p1 = idea_evolve._verify_pilot_receipt(art / "gen1_pilot_receipt.json")
    p2 = idea_evolve._verify_pilot_receipt(art / "gen2_pilot_receipt.json")
    assert p1["status"] == "killed"
    assert p2["status"] == "draft"
    assert p2["winner_id"] == "G2_snr_precision_fusion"


def test_agent_swarm_evolution_study_archive_verified():
    study = ROOT / "studies/agent-swarm-evolution"
    priors = idea_evolve.load_verified_priors(study / "stage4_evolve/evolution_priors.json")
    assert priors["ledger_episodes"] == 4
    assert priors["promoted_total"] == 2
    assert priors["killed_or_revised_total"] == 2

    p1 = idea_evolve._verify_pilot_receipt(study / "stage3_pilot/pilot_receipt.json")
    p2 = idea_evolve._verify_pilot_receipt(study / "stage3_pilot/gen2_pilot_receipt.json")
    assert p1["winner_id"] == "C3_RoLLA"
    assert p2["winner_id"] == "C3_v2_RoLLA"

    phase = json.loads((study / "stage3_pilot/phase_and_extinction.json").read_text(encoding="utf-8"))
    by_d = {r["degree"]: r["welfare_mean"] for r in phase["degree_phase_transition"]}
    assert by_d[5] > by_d[100] + 0.25
    assert by_d[5] > by_d[3]


def test_strict_novelty_and_physics_washing_guards(tmp_path: Path):
    base = json.loads((ROOT / "examples/ideation/mechanism.json").read_text(encoding="utf-8"))
    law_spec = {
        **base,
        "distinguishing_prediction": "Exhibits a sharp phase transition and universal scaling law across N.",
    }
    res_pw = idea_mechanism.derive(law_spec, strict_novelty=True)
    codes = {f["code"] for f in res_pw["findings"]}
    assert res_pw["status"] == "inspect"
    assert "UNVERIFIED_LAW_CLAIM" in codes
    assert "MISSING_DOMAIN_PHYSICS_GAP" in codes
    assert "MISSING_DUAL_CHANNEL_PRIOR_ART" in codes
    assert "MISSING_MATCHED_CONTROL_PLAN" in codes

    clean_spec = {
        **law_spec,
        "extrapolation_prediction": "Predicts optimal d* shifts from 5 at N=100 to 8 at N=400 and K=30 within 10% error.",
        "domain_physics_gap": {
            "abstract_model_assumption": "Independent zero-correlation Gaussian searchers.",
            "target_system_physics": "Shared pretrained LLM prior correlation rho_0 > 0 and O(d*L) context window cost.",
            "why_mechanism_needs_target_physics": "Exploits cross-family prior decorrelation that does not exist in independent Gaussian toy models.",
        },
        "prior_art_audit": {
            "classic_foundations": ["Lazer & Friedman (2007) ASQ", "Giacobini et al. (2005) IEEE TEVC"],
            "frontier_2025_2026": ["Chen et al. (arXiv:2604.18005) ACL 2026 Findings"],
            "explicit_differentiation": "Models shared-prior correlation rho_0 > 0 and proves d* increases with rho_0, reversing Lazer 2007.",
        },
        "matched_control_plan": "Dynamic random-d tournament resampled every step with zero persistent graph edges.",
    }
    res_ok = idea_mechanism.derive(clean_spec, strict_novelty=True)
    assert res_ok["status"] == "draft", res_ok["findings"]
    assert res_ok["strict_novelty_audit"]["classic_prior_count"] == 2
    assert res_ok["strict_novelty_audit"]["frontier_prior_count"] == 1


def test_pilot_sanity_null_matched_control_and_loo_gate(tmp_path: Path):
    sp, gp = _make_valid_spec(tmp_path, "loo_cand")

    # 1. Sanity null leak aborts benchmark immediately
    leak_cfg = tmp_path / "leak.json"
    leak_cfg.write_text(
        json.dumps(
            {
                "task_name": "leaky_sim",
                "metric_name": "score",
                "direction": "higher",
                "seeds": [1, 2, 3],
                "sanity_null": {"cmd": f"{sys.executable} -c \"print('score=0.58')\"", "max_allowed_metric": 0.40},
                "baseline": {"cmd": f"{sys.executable} -c \"print('score=0.30')\""},
                "cheapest_rival": {"cmd": f"{sys.executable} -c \"print('score=0.35')\""},
                "candidates": [{"id": "C1", "spec_path": sp.name, "gate_path": gp.name, "cmd": f"{sys.executable} -c \"print('score=0.60')\""}],
            }
        ),
        encoding="utf-8",
    )
    leak_rec = idea_evolve.run_pilot(leak_cfg, output_path=tmp_path / "leak_rec.json")
    assert leak_rec["status"] == "invalid_benchmark"
    assert "SANITY_NULL_LEAKED" in leak_rec["error"]

    # 2. Matched control kills candidate that beats baseline & rival but loses to matched control
    mc_cfg = tmp_path / "mc.json"
    mc_cfg.write_text(
        json.dumps(
            {
                "task_name": "mc_test",
                "metric_name": "score",
                "direction": "higher",
                "seeds": [1, 2, 3],
                "baseline": {"cmd": f"{sys.executable} -c \"print('score=0.30')\""},
                "cheapest_rival": {"cmd": f"{sys.executable} -c \"print('score=0.35')\""},
                "matched_control": {"name": "dynamic_rand_d", "cmd": f"{sys.executable} -c \"print('score=0.59')\""},
                "candidates": [{"id": "C1", "spec_path": sp.name, "gate_path": gp.name, "cmd": f"{sys.executable} -c \"print('score=0.55')\""}],
            }
        ),
        encoding="utf-8",
    )
    mc_rec = idea_evolve.run_pilot(mc_cfg, output_path=tmp_path / "mc_rec.json")
    assert mc_rec["status"] == "killed"
    assert mc_rec["candidates"][0]["failure_mode"] == "lost_to_matched_control"

    # 3. LOO ablation gate catches redundant component (removing comp_A beats FULL -> REVISE_THEORY)
    loo_cfg = tmp_path / "loo.json"
    loo_cfg.write_text(
        json.dumps(
            {
                "task_name": "loo_test",
                "metric_name": "score",
                "direction": "higher",
                "seeds": [1, 2, 3],
                "min_loo_margin": 0.01,
                "baseline": {"cmd": f"{sys.executable} -c \"print('score=0.30')\""},
                "cheapest_rival": {"cmd": f"{sys.executable} -c \"print('score=0.35')\""},
                "matched_control": {"name": "dynamic_rand_d", "cmd": f"{sys.executable} -c \"print('score=0.40')\""},
                "candidates": [
                    {
                        "id": "C_bloated",
                        "spec_path": sp.name,
                        "gate_path": gp.name,
                        "cmd": f"{sys.executable} -c \"print('score=0.52')\"",
                        "loo_ablations": [
                            {"component": "royalty_A", "cmd": f"{sys.executable} -c \"print('score=0.56')\""},
                            {"component": "sparse_B", "cmd": f"{sys.executable} -c \"print('score=0.30')\""},
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    loo_rec = idea_evolve.run_pilot(loo_cfg, output_path=tmp_path / "loo_rec.json")
    assert loo_rec["status"] == "killed"
    c0 = loo_rec["candidates"][0]
    assert c0["verdict"] == "REVISE_THEORY"
    assert c0["failure_mode"] == "redundant_component"
    assert c0["redundant_components"] == ["royalty_A"]


def test_panel_aggregation_and_stage4_memory_ingestion(tmp_path: Path):
    sp, gp = _make_valid_spec(tmp_path, "panel_cand")
    r1 = idea_panel.normalize_review(
        {
            "novelty": 3, "soundness": 4, "significance": 4, "overall": 3,
            "verdict": "Clear Reject", "scoop_risk_pct": 80,
            "failure_tags": ["SCOOPED_CLASSIC", "MISSING_MATCHED_CONTROL"],
            "prior_art_overlap": "Covered by Lazer 2007.",
            "fatal_flaws": ["Missing dynamic random-d control"],
            "salvageable_core": "LOO falsification.",
            "killer_control_required": "Dynamic random-d tournament.",
            "actionable_upgrade": "Model shared prior rho_0.",
        },
        "claude-opus-5.5",
    )
    r2 = idea_panel.normalize_review(
        {
            "novelty": 2, "soundness": 3, "significance": 4, "overall": 2,
            "verdict": "Clear Reject", "scoop_risk_pct": 85,
            "failure_tags": ["SCOOPED_CLASSIC", "TOY_TO_LLM_GAP"],
            "prior_art_overlap": "Lazer 2007 + Chen 2026.",
            "fatal_flaws": ["No LLM runs"],
            "salvageable_core": "Cost boundary.",
            "killer_control_required": "Temperature-matched well-mixed.",
            "actionable_upgrade": "Run real LLM agents.",
        },
        "openai-codex-gpt-6-luna",
    )
    panel_rec = idea_panel.aggregate_panel([r1, r2], pitch_sha256="a" * 64, domain="agent", idea_title="Test Idea")
    assert panel_rec["panel_decision"] == "REJECT_BEFORE_CODING"
    assert "SCOOPED_CLASSIC" in panel_rec["consensus_failure_tags"]
    panel_p = tmp_path / "panel_receipt.json"
    panel_p.write_text(json.dumps(panel_rec, indent=2), encoding="utf-8")

    ledger_p = tmp_path / "ledger.jsonl"
    ep = idea_evolve.record_episode(ledger_path=ledger_p, spec_path=sp, gate_path=gp, panel_path=panel_p, domain="agent")
    assert ep["stage"] == "stage2_5_panel"
    assert ep["verdict"] == "KILL"
    priors = idea_evolve.consolidate_memory(
        ledger_p, output_path=tmp_path / "priors.json", brief_path=tmp_path / "brief.md", min_failures=1
    )
    assert priors["recurring_panel_failure_tags"]["SCOOPED_CLASSIC"] == 1
    assert "SCOOPED_CLASSIC" in (tmp_path / "brief.md").read_text(encoding="utf-8")


def test_ideate_5round_evolve_archive_verified():
    study = ROOT / "studies/ideate_5round_evolve"
    priors = idea_evolve.load_verified_priors(study / "memory/evolution_priors.json")
    assert priors["ledger_episodes"] == 5
    assert priors["recurring_panel_failure_tags"]["SCOOPED_CLASSIC"] == 5
    assert priors["recurring_panel_failure_tags"]["MISSING_MATCHED_CONTROL"] == 5

    traj = json.loads((study / "trajectory.json").read_text(encoding="utf-8"))
    assert traj["evolution_priors_sha256"] == priors["priors_sha256"]
    assert len(traj["rounds"]) == 6  # Round 0 baseline + 5 evolved rounds
    for r in traj["rounds"][1:]:
        p = idea_panel.verify_panel_receipt(ROOT / r["panel_receipt_path"])
        assert p["panel_sha256"] == r["panel_sha256"]
        assert p["n_reviewers"] == 3




