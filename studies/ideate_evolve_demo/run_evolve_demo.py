"""End-to-end 2-generation real-code validation of VeriLoop Self-Evolving Ideation Workflow (Stages 2 -> 3 -> 4 -> feedback)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
DEMO = Path(__file__).resolve().parent
IDEATE = ROOT / "tools/ideate.py"


def run_cli(args: list[str], expect_rc: int | None = 0) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(IDEATE), *args],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    if expect_rc is not None and proc.returncode != expect_rc:
        raise RuntimeError(
            f"Command {' '.join(args)} returned {proc.returncode} (expected {expect_rc})\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    payload = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {"raw": proc.stdout}
    return proc.returncode, payload


def make_spec(
    *,
    selected_axis: str,
    mechanism: str,
    internal_op: str,
    first_order: str,
    second_order: str,
    override: str | None = None,
) -> dict:
    spec = {
        "task": "Fuse heterogeneous sparse BM25 and dense cosine retrieval scores under query-dependent tail SNR shift without training.",
        "deployment_regime": "training_free_whitebox",
        "bottleneck_object": "representation",
        "baseline_operator": "Uncalibrated linear sum of raw dense cosine and sparse BM25 candidate scores.",
        "first_order_rewrite": first_order,
        "second_order_bottleneck": second_order,
        "anti_wrapper_counterexample": {
            "setup": "A rare-entity tail query where BM25 scores span [0, 40] with crisp top-3 separation while dense scores collapse near noise floor.",
            "baseline_failure": "Raw scale disparity lets uncalibrated BM25 drown dense scores on paraphrase queries.",
            "wrapper_failure": "A fixed post-hoc score threshold or static global weight ignores query-level retriever SNR inversion.",
            "why_wrapper_fails": "Static external thresholds cannot detect per-query retriever collapse from candidate score distributions.",
        },
        "operator_moves": [
            {
                "axis": "representation_transform",
                "internal_operator": internal_op if selected_axis == "representation_transform" else "Apply global tanh temperature normalization over corpus-standardized dense and sparse candidate logits.",
                "replaced_or_removed_step": "Replaces raw uncalibrated linear score addition.",
                "online_cost_delta": "equal",
                "breaks_counterexample": True,
            },
            {
                "axis": "decoding_index_rewrite",
                "internal_operator": internal_op if selected_axis == "decoding_index_rewrite" else "Rewrite the top-K score-fusion operator to weight per-query z-scored logits by peak-to-IQR SNR precision weights.",
                "replaced_or_removed_step": "Replaces static fixed-weight fusion with query-adaptive precision decoding over candidate logits.",
                "online_cost_delta": "equal",
                "breaks_counterexample": True,
            },
            {
                "axis": "compute_placement_shift",
                "internal_operator": "Move per-query percentile calibration into inverted-list scoring traversal using streaming quantiles.",
                "replaced_or_removed_step": "Replaces post-retrieval full-sort normalization.",
                "online_cost_delta": "lower",
                "breaks_counterexample": True,
            },
        ],
        "selected_axis": selected_axis,
        "mechanism": mechanism,
        "cheapest_rival": "Per-query z-score standardization followed by fixed 0.5/0.5 linear fusion.",
        "distinguishing_prediction": "Improves both overall NDCG@10 and tail-query NDCG@10 across >=4/5 seeds over per-query z-score fusion at <=2x runtime.",
    }
    if override:
        spec["prior_failure_override"] = override
    return spec


def main():
    work = DEMO / "artifacts"
    work.mkdir(parents=True, exist_ok=True)
    ledger = work / "evolution_ledger.jsonl"
    if ledger.exists():
        ledger.unlink()

    # =========================================================================
    # GENERATION 1: 1 wrapper (blocked at Stage 2) + 2 representation_transform
    #               candidates (pass Stage 2, KILLED by Stage 3 vs cheapest_rival)
    # =========================================================================
    sp_wrap = work / "g1_wrapper_spec.json"
    sp_wrap.write_text(
        json.dumps(
            make_spec(
                selected_axis="representation_transform",
                internal_op="Apply a post-hoc wrapper filter and heuristic threshold selector on embedding outputs.",
                mechanism="Apply a post-hoc wrapper filter and heuristic threshold selector on embedding outputs.",
                first_order="Global min-max rescaling.",
                second_order="Thresholding ignores per-query SNR.",
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gt_wrap = work / "g1_wrapper_gate.json"
    rc_w, res_w = run_cli(["workflow", "audit", "--spec", str(sp_wrap), "--output", str(gt_wrap)], expect_rc=0)
    assert res_w["status"] == "inspect", f"Wrapper should have been blocked: {res_w}"
    # Record Stage 2 wrapper rejection into evolution ledger
    run_cli(
        [
            "workflow",
            "evolve-record",
            "--ledger",
            str(ledger),
            "--spec",
            str(sp_wrap),
            "--gate",
            str(gt_wrap),
            "--candidate-id",
            "G1_wrapper",
            "--domain",
            "hybrid_retrieval",
        ],
        expect_rc=0,
    )

    sp_g1a = work / "g1_global_temp_spec.json"
    sp_g1a.write_text(
        json.dumps(
            make_spec(
                selected_axis="representation_transform",
                internal_op="Standardize dense and sparse candidate logits globally and pass through bounded tanh activation prior to fusion.",
                mechanism="Standardize dense and sparse candidate logits globally across the retrieval batch and apply bounded tanh representation normalization before linear scoring.",
                first_order="Linear score scaling.",
                second_order="Global scaling still suffers query-level variance shift between head and tail queries.",
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gt_g1a = work / "g1_global_temp_gate.json"
    _, res_g1a = run_cli(["workflow", "audit", "--spec", str(sp_g1a), "--output", str(gt_g1a)], expect_rc=0)
    assert res_g1a["status"] == "draft", res_g1a["findings"]

    sp_g1b = work / "g1_l2_clip_spec.json"
    sp_g1b.write_text(
        json.dumps(
            make_spec(
                selected_axis="representation_transform",
                internal_op="Clip outlier candidate logits at 5th-95th percentiles and apply row-wise L2 representation normalization before scoring.",
                mechanism="Clip extreme dense and sparse candidate logits at global percentile bounds and project each candidate score vector onto the unit L2 sphere before fixed fusion.",
                first_order="Raw variance clipping.",
                second_order="Unit-sphere normalization removes magnitude cues distinguishing high-SNR from collapsed retrievers.",
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gt_g1b = work / "g1_l2_clip_gate.json"
    _, res_g1b = run_cli(["workflow", "audit", "--spec", str(sp_g1b), "--output", str(gt_g1b)], expect_rc=0)
    assert res_g1b["status"] == "draft", res_g1b["findings"]

    # Stage 3 Gen-1 real executable micro-pilot (5 paired seeds!)
    py = sys.executable
    bench = str((DEMO / "hybrid_retrieval.py").resolve())
    gen1_cfg = work / "gen1_pilot_config.json"
    gen1_cfg.write_text(
        json.dumps(
            {
                "task_name": "hybrid_retrieval_gen1",
                "domain": "hybrid_retrieval",
                "metric_name": "ndcg10",
                "direction": "higher",
                "seeds": [42, 102, 202, 302, 402],
                "min_gain": 0.01,
                "min_rival_gain": 0.01,
                "max_cost_ratio": 2.5,
                "cost_floor_sec": 0.1,
                "probe_metric": "worst_slice_ndcg10",
                "probe_direction": "higher",
                "probe_ref": "cheapest_rival",
                "min_probe_delta": 0.01,
                "baseline": {"cmd": f"{py} {bench} baseline"},
                "cheapest_rival": {"cmd": f"{py} {bench} cheapest_rival"},
                "candidates": [
                    {
                        "id": "G1_global_temp",
                        "spec_path": sp_g1a.name,
                        "gate_path": gt_g1a.name,
                        "cmd": f"{py} {bench} g1_global_temp",
                    },
                    {
                        "id": "G1_l2_clip",
                        "spec_path": sp_g1b.name,
                        "gate_path": gt_g1b.name,
                        "cmd": f"{py} {bench} g1_l2_clip",
                    },
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gen1_receipt = work / "gen1_pilot_receipt.json"
    gen1_summary = work / "gen1_pilot_summary.md"
    rc1, p1 = run_cli(
        [
            "workflow",
            "pilot",
            "--config",
            str(gen1_cfg),
            "--output",
            str(gen1_receipt),
            "--summary",
            str(gen1_summary),
        ],
        expect_rc=2,  # Expect kill-switch exit code 2!
    )
    assert p1["status"] == "killed"
    assert p1["winner_id"] is None

    # Stage 4a: Record Gen-1 pilot episodes -> Stage 4b: Consolidate into evolution_priors.json
    run_cli(
        [
            "workflow",
            "evolve-record",
            "--ledger",
            str(ledger),
            "--spec",
            str(sp_g1a),
            "--gate",
            str(gt_g1a),
            "--pilot",
            str(gen1_receipt),
            "--candidate-id",
            "G1_global_temp",
        ],
        expect_rc=0,
    )
    run_cli(
        [
            "workflow",
            "evolve-record",
            "--ledger",
            str(ledger),
            "--spec",
            str(sp_g1b),
            "--gate",
            str(gt_g1b),
            "--pilot",
            str(gen1_receipt),
            "--candidate-id",
            "G1_l2_clip",
        ],
        expect_rc=0,
    )
    priors_gen1 = work / "evolution_priors_gen1.json"
    brief_gen1 = work / "evolution_brief_gen1.md"
    _, pr1 = run_cli(
        [
            "workflow",
            "evolve-consolidate",
            "--ledger",
            str(ledger),
            "--output",
            str(priors_gen1),
            "--brief",
            str(brief_gen1),
            "--min-failures",
            "2",
        ],
        expect_rc=0,
    )
    assert any(b["selected_axis"] == "representation_transform" for b in pr1["blocked_axes"])

    # =========================================================================
    # GENERATION 2: Memory-guided Stage 2 blocks naive repeat on dead-end axis,
    #               forces orthogonal pivot to `decoding_index_rewrite` -> PROMOTE!
    # =========================================================================
    gt_g2_blocked = work / "g2_repeat_blocked_gate.json"
    rep_g2_blocked = work / "g2_repeat_repair_brief.md"
    _, res_block = run_cli(
        [
            "workflow",
            "audit",
            "--spec",
            str(sp_g1a),
            "--memory",
            str(priors_gen1),
            "--output",
            str(gt_g2_blocked),
            "--repair-brief",
            str(rep_g2_blocked),
        ],
        expect_rc=0,
    )
    assert res_block["status"] == "inspect"
    assert any(f["code"] == "MEMORY_REPEATED_FAILURE_AXIS" for f in res_block["findings"])

    # Pivoted Gen-2 candidate on untried orthogonal axis `decoding_index_rewrite`
    sp_g2 = work / "g2_snr_fusion_spec.json"
    sp_g2.write_text(
        json.dumps(
            make_spec(
                selected_axis="decoding_index_rewrite",
                internal_op="Rewrite the candidate decoding fusion operator to estimate per-query peak-to-IQR SNR over standardized logits and apply softmax precision weights.",
                mechanism="Rewrite the hybrid candidate decoding operator to estimate each retriever's query-specific reliability via top-3 peak-over-IQR signal-to-noise ratio on standardized candidate logits, combining retrievers through temperature-scaled softmax precision weights without parameter training.",
                first_order="Per-query z-score standardization with static 0.5/0.5 weights.",
                second_order="Static equal weights under-weight the crisp retriever on tail entity queries where dense retrieval collapses.",
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gt_g2 = work / "g2_snr_fusion_gate.json"
    _, res_g2 = run_cli(
        [
            "workflow",
            "audit",
            "--spec",
            str(sp_g2),
            "--memory",
            str(priors_gen1),
            "--output",
            str(gt_g2),
        ],
        expect_rc=0,
    )
    assert res_g2["status"] == "draft", res_g2["findings"]

    gen2_cfg = work / "gen2_pilot_config.json"
    gen2_cfg.write_text(
        json.dumps(
            {
                "task_name": "hybrid_retrieval_gen2",
                "domain": "hybrid_retrieval",
                "metric_name": "ndcg10",
                "direction": "higher",
                "seeds": [42, 102, 202, 302, 402],
                "min_gain": 0.01,
                "min_rival_gain": 0.01,
                "max_cost_ratio": 2.5,
                "cost_floor_sec": 0.1,
                "probe_metric": "worst_slice_ndcg10",
                "probe_direction": "higher",
                "probe_ref": "cheapest_rival",
                "min_probe_delta": 0.01,
                "baseline": {"cmd": f"{py} {bench} baseline"},
                "cheapest_rival": {"cmd": f"{py} {bench} cheapest_rival"},
                "candidates": [
                    {
                        "id": "G2_snr_precision_fusion",
                        "spec_path": sp_g2.name,
                        "gate_path": gt_g2.name,
                        "cmd": f"{py} {bench} g2_snr_precision_fusion",
                    }
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gen2_receipt = work / "gen2_pilot_receipt.json"
    gen2_summary = work / "gen2_pilot_summary.md"
    _, p2 = run_cli(
        [
            "workflow",
            "pilot",
            "--config",
            str(gen2_cfg),
            "--output",
            str(gen2_receipt),
            "--summary",
            str(gen2_summary),
        ],
        expect_rc=0,
    )
    assert p2["status"] == "draft"
    assert p2["winner_id"] == "G2_snr_precision_fusion"

    # Record Gen-2 winner and consolidate final evolution_priors.json
    run_cli(
        [
            "workflow",
            "evolve-record",
            "--ledger",
            str(ledger),
            "--spec",
            str(sp_g2),
            "--gate",
            str(gt_g2),
            "--pilot",
            str(gen2_receipt),
            "--candidate-id",
            "G2_snr_precision_fusion",
        ],
        expect_rc=0,
    )
    priors_final = work / "evolution_priors_final.json"
    brief_final = work / "evolution_brief_final.md"
    _, pr_final = run_cli(
        [
            "workflow",
            "evolve-consolidate",
            "--ledger",
            str(ledger),
            "--output",
            str(priors_final),
            "--brief",
            str(brief_final),
            "--min-failures",
            "2",
        ],
        expect_rc=0,
    )

    print("=== GEN-1 SUMMARY ===")
    print(gen1_summary.read_text(encoding="utf-8"))
    print("=== GEN-2 SUMMARY ===")
    print(gen2_summary.read_text(encoding="utf-8"))
    print("=== FINAL CONSOLIDATED EVOLUTION BRIEF ===")
    print(brief_final.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
