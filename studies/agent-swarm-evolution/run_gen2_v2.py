"""Generation-2 Theory Revision & LOO Verification for RoLLA-v2 (Cost-Capped Royalty + Sign-Corrected Diffusion Annealing)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
STUDY = Path(__file__).resolve().parent
IDEATE = ROOT / "tools/ideate.py"
SIM = STUDY / "swarm_sim.py"

sys.path.insert(0, str(STUDY))
import swarm_sim  # noqa: E402


def run_cli(args: list[str], expect_rc: int | None = 0) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(IDEATE), *args],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    if expect_rc is not None and proc.returncode != expect_rc:
        raise RuntimeError(f"CLI failed ({proc.returncode}): {proc.stdout}\n{proc.stderr}")
    return proc.returncode, json.loads(proc.stdout)


def main():
    stage2_dir = STUDY / "stage2_audit"
    stage3_dir = STUDY / "stage3_pilot"
    stage4_dir = STUDY / "stage4_evolve"

    # Load Stage 1 bundle and Gen-1 priors
    bundle = json.loads((STUDY / "stage1_prepare/workflow_bundle.json").read_text(encoding="utf-8"))
    priors_p = stage4_dir / "evolution_priors.json"

    # Write revised Gen-2 spec (C3_v2_RoLLA) addressing exact Gen-1 LOO diagnosis
    c3_base = json.loads((stage2_dir / "C3_RoLLA_spec.json").read_text(encoding="utf-8"))
    c3_v2 = {
        **c3_base,
        "first_order_rewrite": "Unbounded lineage royalty (RoLLA-v1) that raises copy tax rho_t -> 0.90 upon CUSUM fitness drop.",
        "second_order_bottleneck": "Gen-1 LOO showed unbounded post-shift royalty choked fast viral adoption of newly discovered breakthroughs (recovery slowed 9.6g -> 12.5g, welfare 0.4535 vs 0.5380 spatial-only).",
        "mechanism": "Rewrite the evolutionary selection loss over the directed copy graph and bounded-degree interaction graph using cost-capped lineage royalties and sign-corrected phase annealing: when k_i copiers adopt innovator i's strategy, per-copier transfer is capped at min(rho_t * gain_j, (1+eta)*c_e / k_i) so pioneers always recover exploration cost without taxing viral breakthrough diffusion (O(1/k_i) per copier), while rho_t rises under homogenization lock-in and relaxes whenever a breakthrough score gap spikes above population mean.",
        "distinguishing_prediction": "Beats BOTH Gen-1 RoLLA-v1 AND spatial-only (-A) on long-horizon multi-shift collective welfare (T=150) while sustaining higher explorer survival and faster recovery than cheapest_rival.",
    }
    sp_v2 = stage2_dir / "C3_v2_RoLLA_spec.json"
    gt_v2 = stage2_dir / "C3_v2_RoLLA_gate.json"
    sp_v2.write_text(json.dumps(c3_v2, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Stage 2 audit WITH Gen-1 evolution memory (confirming promoted axis passes cleanly & packet verified)
    _, gate_res = run_cli(
        [
            "workflow",
            "audit",
            "--spec",
            str(sp_v2),
            "--memory",
            str(priors_p),
            "--output",
            str(gt_v2),
        ],
        expect_rc=0,
    )
    assert gate_res["status"] == "draft", gate_res["findings"]
    assert gate_res["insightpro_provenance"]["packet_verified"] is True

    # Stage 3 Gen-2 5-seed pilot on long-horizon T=150 (10 regime shifts, testing true explorer extinction!)
    py = sys.executable
    sim_abs = str(SIM.resolve())
    gen2_cfg = stage3_dir / "gen2_pilot_config.json"
    gen2_cfg.write_text(
        json.dumps(
            {
                "task_name": "agent_swarm_evolution_gen2_T150",
                "domain": "multi-agent-coordination",
                "metric_name": "post_shift_welfare",
                "direction": "higher",
                "seeds": [42, 102, 202, 302, 402],
                "min_gain": 0.05,
                "min_rival_gain": 0.05,
                "max_cost_ratio": 2.5,
                "cost_floor_sec": 0.20,
                "probe_metric": "probe_coop_div",
                "probe_direction": "higher",
                "probe_ref": "cheapest_rival",
                "min_probe_delta": 0.03,
                "baseline": {"cmd": f"{py} {sim_abs} baseline --generations 150"},
                "cheapest_rival": {"cmd": f"{py} {sim_abs} cheapest_rival --generations 150"},
                "candidates": [
                    {
                        "id": "C3_v1_RoLLA",
                        "spec_path": "../stage2_audit/C3_RoLLA_spec.json",
                        "gate_path": "../stage2_audit/C3_RoLLA_gate.json",
                        "cmd": f"{py} {sim_abs} c3_rolla --generations 150",
                    },
                    {
                        "id": "C3_v2_RoLLA",
                        "spec_path": "../stage2_audit/C3_v2_RoLLA_spec.json",
                        "gate_path": "../stage2_audit/C3_v2_RoLLA_gate.json",
                        "cmd": f"{py} {sim_abs} c3_v2_rolla --generations 150",
                    },
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gen2_rec = stage3_dir / "gen2_pilot_receipt.json"
    gen2_sum = stage3_dir / "gen2_pilot_summary.md"
    _, p2 = run_cli(
        [
            "workflow",
            "pilot",
            "--config",
            str(gen2_cfg),
            "--output",
            str(gen2_rec),
            "--summary",
            str(gen2_sum),
        ],
        expect_rc=0,
    )
    print(gen2_sum.read_text(encoding="utf-8"), flush=True)

    # Record C3_v2_RoLLA into evolution_ledger.jsonl and re-consolidate
    ledger_p = stage4_dir / "evolution_ledger.jsonl"
    run_cli(
        [
            "workflow",
            "evolve-record",
            "--ledger",
            str(ledger_p),
            "--spec",
            str(sp_v2),
            "--gate",
            str(gt_v2),
            "--pilot",
            str(gen2_rec),
            "--candidate-id",
            "C3_v2_RoLLA",
        ],
        expect_rc=0,
    )
    run_cli(
        [
            "workflow",
            "evolve-consolidate",
            "--ledger",
            str(ledger_p),
            "--output",
            str(priors_p),
            "--brief",
            str(stage4_dir / "evolution_brief.md"),
            "--min-failures",
            "1",
        ],
        expect_rc=0,
    )

    # Full LOO Component Necessity Check on BOTH T=60 and T=150 (5 seeds!)
    seeds = [42, 102, 202, 302, 402]
    arms = [
        ("RoLLA-v2 FULL (cost-cap A+B+C)", "c3_v2_rolla"),
        ("RoLLA-v2 -A (spatial only, no royalty)", "c3v2_no_A"),
        ("RoLLA-v2 -A_spec (random-recipient tax)", "c3v2_no_A_spec"),
        ("RoLLA-v2 -B (well-mixed, no locality)", "c3v2_no_B"),
        ("RoLLA-v2 rand_graph (deg=9 low clust)", "c3v2_rand_graph"),
        ("RoLLA-v2 -C (fixed rho=0.45)", "c3v2_no_C"),
        ("RoLLA-v1 (unbounded Gen-1)", "c3_rolla"),
        ("cheapest_rival (tournament+eps)", "cheapest_rival"),
        ("baseline (global softmax)", "baseline"),
    ]
    all_loo = {}
    for horizon in (60, 150):
        print(f"\n=== RoLLA-v2 LOO NECESSITY (5 seeds, N=100, T={horizon}) ===", flush=True)
        h_res = {}
        for label, m in arms:
            runs = [swarm_sim.run_simulation(m, seed=s, generations=horizon) for s in seeds]
            w = [r["post_shift_welfare"] for r in runs]
            e = [r["explorer_survival"] for r in runs]
            fe = [r["final_explorer_frac"] for r in runs]
            d = [r["effective_diversity"] for r in runs]
            pr = [r["probe_coop_div"] for r in runs]
            rec = [r["mean_recovery_gens"] for r in runs]
            h_res[m] = {
                "label": label,
                "welfare_mean": round(float(np.mean(w)), 4),
                "welfare_std": round(float(np.std(w, ddof=1)), 4),
                "welfare_per_seed": w,
                "explorer_mean": round(float(np.mean(e)), 4),
                "final_explorer_mean": round(float(np.mean(fe)), 4),
                "diversity_mean": round(float(np.mean(d)), 4),
                "probe_mean": round(float(np.mean(pr)), 4),
                "recovery_gens_mean": round(float(np.mean(rec)), 2),
            }
            r = h_res[m]
            print(
                f"  {label:40s}: welfare={r['welfare_mean']:.4f}±{r['welfare_std']:.4f} | "
                f"exp={r['explorer_mean']:.3f} (end={r['final_explorer_mean']:.3f}) div={r['diversity_mean']:.3f} rec={r['recovery_gens_mean']:.1f}g",
                flush=True,
            )
        full_w = np.array(h_res["c3_v2_rolla"]["welfare_per_seed"])
        for m, info in h_res.items():
            if m != "c3_v2_rolla":
                diffs = full_w - np.array(info["welfare_per_seed"])
                info["delta_v2_minus_arm"] = round(float(diffs.mean()), 4)
                info["v2_wins_seeds"] = int(np.sum(diffs > 0))
        all_loo[f"T{horizon}"] = h_res

    (stage3_dir / "gen2_v2_loo.json").write_text(json.dumps(all_loo, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
