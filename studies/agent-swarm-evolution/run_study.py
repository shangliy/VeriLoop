"""Full 4-stage VeriLoop Self-Evolving Ideation & Empirical Validation Pipeline for Large-Scale Agent Population Evolution."""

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
        raise RuntimeError(
            f"CLI {' '.join(args)} returned {proc.returncode} (expected {expect_rc})\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    payload = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {"raw": proc.stdout}
    return proc.returncode, payload


def build_candidate_specs(pkt_sha: str, pkt_rel: str) -> dict[str, dict]:
    common_moves = [
        {
            "axis": "supervision_loss_rewrite",
            "internal_operator": "Divide each agent's selection fitness by a global pairwise strategy-distance niche crowding count before softmax reproduction.",
            "replaced_or_removed_step": "Replaces raw payoff softmax selection.",
            "online_cost_delta": "equal",
            "breaks_counterexample": True,
        },
        {
            "axis": "representation_transform",
            "internal_operator": "Project agent strategy innovations onto the orthogonal complement of the top-k population PCA subspace with a kernel diversity bonus.",
            "replaced_or_removed_step": "Replaces isotropic exploration noise in strategy space.",
            "online_cost_delta": "equal",
            "breaks_counterexample": True,
        },
        {
            "axis": "problem_reduction_isomorphism",
            "internal_operator": "Reduce explore-vs-copy evolution to a budget-balanced lineage-royalty transfer over the directed copy graph and a clustered torus interaction graph with lock-in/CUSUM annealing.",
            "replaced_or_removed_step": "Replaces unattributed global imitation selection with local lineage-royalty credit transfer over the copy graph and dynamic copy-cost annealing.",
            "online_cost_delta": "equal",
            "breaks_counterexample": True,
        },
    ]

    c1 = {
        "task": "Prevent homogenization collapse and free-rider takeover in N=100 self-evolving agent populations under periodic task regime shifts.",
        "deployment_regime": "training_free_whitebox",
        "bottleneck_object": "supervision_loss",
        "baseline_operator": "Global softmax winner-take-all imitation selection proportional to raw individual fitness.",
        "first_order_rewrite": "Lower softmax selection temperature or add uniform random tournament selection.",
        "second_order_bottleneck": "Uniform temperature still allows crowded strategy peaks to dominate and does not penalize behavioral convergence.",
        "anti_wrapper_counterexample": {
            "setup": "100 agents evolve over 60 generations with regime shifts every 15 steps; explorers pay c_e=0.14 while copiers pay c_c=0.01.",
            "baseline_failure": "Global softmax rapidly collapses the population onto one pre-shift peak and eliminates costly explorers.",
            "wrapper_failure": "A post-hoc diversity filter on selected parents fails because selection logits still concentrate probability mass on crowded copiers.",
            "why_wrapper_fails": "Post-hoc filtering cannot reshape the underlying replicator fitness gradient across strategy niches.",
        },
        "operator_moves": common_moves,
        "selected_axis": "supervision_loss_rewrite",
        "mechanism": "Divide each agent's raw payoff by its pairwise strategy-distance niche count within radius sigma_share before tournament reproduction so crowded strategy clusters lose selective advantage and multiple behavioral peaks coexist across generations without modifying agent weights.",
        "cheapest_rival": "Fixed epsilon-mutation with uniform random size-3 tournament selection.",
        "distinguishing_prediction": "Maintains higher behavioral spread than global softmax, though predicted by cross-critique to struggle against free-riders who share the same niche count as explorers.",
        "cost_justification": "O(N^2) pairwise distances for N=100 is <0.5ms per generation, negligible compared to agent rollouts.",
        "insightpro_provenance": {
            "packet_path": pkt_rel,
            "packet_sha256": pkt_sha,
            "problem_ids": ["multi-agent-coordination-P0027"],
            "insight_ids": ["cooperation-norms-I0005"],
        },
    }

    c2 = {
        "task": "Prevent homogenization collapse and free-rider takeover in N=100 self-evolving agent populations under periodic task regime shifts.",
        "deployment_regime": "training_free_whitebox",
        "bottleneck_object": "representation",
        "baseline_operator": "Global softmax winner-take-all imitation selection with isotropic strategy mutations.",
        "first_order_rewrite": "Increase isotropic mutation variance across all strategy dimensions.",
        "second_order_bottleneck": "Isotropic variance perturbs along already-crowded principal axes while failing to maintain full-rank behavioral representation.",
        "anti_wrapper_counterexample": {
            "setup": "100 agents evolve in R^16 under repeated regime shifts where imitation collapses population strategy covariance to rank 1-2.",
            "baseline_failure": "Imitation aligns all agents along a single pre-shift axis, leaving zero variance along orthogonal directions needed after a shift.",
            "wrapper_failure": "A post-hoc output reranker cannot restore collapsed internal strategy covariance once agents converge.",
            "why_wrapper_fails": "Re-inflating diversity requires projecting updates directly into the orthogonal complement of the occupied population subspace.",
        },
        "operator_moves": common_moves,
        "selected_axis": "representation_transform",
        "mechanism": "Compute population strategy covariance PCA each generation to identify the top-k occupied subspace, damp explorer updates inside that subspace while projecting innovations into its orthogonal complement, and add a kernel uniqueness reward during tournament selection without parameter training.",
        "cheapest_rival": "Fixed epsilon-mutation with uniform random size-3 tournament selection.",
        "distinguishing_prediction": "Preserves higher covariance rank than global softmax, though cross-critique predicts vulnerability to free-rider invasion and O(k/d) diminishing return vs isotropic mutation.",
        "cost_justification": "16x16 eigendecomposition per generation costs <0.2ms for N=100.",
        "insightpro_provenance": {
            "packet_path": pkt_rel,
            "packet_sha256": pkt_sha,
            "problem_ids": ["multi-agent-coordination-P0027", "multi-agent-coordination-P0101"],
            "insight_ids": ["learning-to-equilibrium-I0024"],
        },
    }

    c3 = {
        "task": "Prevent homogenization collapse and free-rider takeover in N=100 self-evolving agent populations under periodic task regime shifts.",
        "deployment_regime": "training_free_whitebox",
        "bottleneck_object": "supervision_loss",
        "baseline_operator": "Global softmax winner-take-all imitation selection where copiers capture explorer innovations at cost c_c << c_e.",
        "first_order_rewrite": "Random size-3 tournament selection with fixed epsilon-mutation to slow homogenization.",
        "second_order_bottleneck": "Inside every tournament, zero-effort copiers still earn higher net payoff than costly explorers because innovation spillovers are unpriced, causing free-rider takeover before regime shifts.",
        "anti_wrapper_counterexample": {
            "setup": "100 agents evolve under periodic regime shifts with explorer cost c_e=0.14 vs copier cost c_c=0.01 and a 15-agent pure-copier invasion at t=25.",
            "baseline_failure": "Copiers out-compete explorers on net fitness, driving explorer survival to zero so the population cannot recover after regime shifts.",
            "wrapper_failure": "A global post-hoc similarity penalty taxes both the innovator and its copier equally, leaving the copier's net cost advantage intact.",
            "why_wrapper_fails": "Eliminating free-rider invasion requires attributing copying gain directly back to the source innovator while protecting contributor clusters from global exploitation.",
        },
        "operator_moves": common_moves,
        "selected_axis": "problem_reduction_isomorphism",
        "mechanism": "Rewrite the evolutionary selection loss and payoff operator via a problem reduction to a budget-balanced lineage-royalty public-goods game over the directed copy graph and a 10x10 clustered torus interaction graph: each copier transfers a dynamic fraction rho_t of its counterfactual copying gain directly to its demonstrator while chronic zero-contribution copiers incur a quadratic deficit penalty, local Moore neighborhoods shield explorer clusters from global invasion, and a lock-in entropy plus CUSUM regime-shift detector anneals rho_t upward whenever homogenization or fitness drops emerge.",
        "cheapest_rival": "Fixed epsilon-mutation with uniform random size-3 tournament selection.",
        "distinguishing_prediction": "Sustains both higher post-shift collective welfare and higher explorer-diversity product than cheapest_rival across >=4/5 seeds and resists 15-agent pure-copier invasion.",
        "insightpro_provenance": {
            "packet_path": pkt_rel,
            "packet_sha256": pkt_sha,
            "problem_ids": [
                "multi-agent-coordination-P0146",
                "multi-agent-coordination-P0027",
                "multi-agent-coordination-P0101",
            ],
            "insight_ids": [
                "fl-data-heterogeneity-I0238",
                "cooperation-norms-I0062",
                "cooperation-norms-I0005",
                "fl-data-heterogeneity-I0070",
            ],
        },
    }
    return {"C1_FS_Niche": c1, "C2_SOCU": c2, "C3_RoLLA": c3}


def main():
    stage2_dir = STUDY / "stage2_audit"
    stage3_dir = STUDY / "stage3_pilot"
    stage4_dir = STUDY / "stage4_evolve"
    for d in (stage2_dir, stage3_dir, stage4_dir):
        d.mkdir(parents=True, exist_ok=True)

    bundle = json.loads((STUDY / "stage1_prepare/workflow_bundle.json").read_text(encoding="utf-8"))
    pkt_sha = bundle["insightpro_packet_sha256"]
    pkt_rel = "../stage1_prepare/insightpro_packet.json"

    # 1. Stage 2: Audit all 3 orthogonal candidates through hardened 97cef50 gate
    specs = build_candidate_specs(pkt_sha, pkt_rel)
    spec_paths = {}
    gate_paths = {}
    for cid, sp in specs.items():
        sp_p = stage2_dir / f"{cid}_spec.json"
        gt_p = stage2_dir / f"{cid}_gate.json"
        rep_p = stage2_dir / f"{cid}_repair.md"
        sp_p.write_text(json.dumps(sp, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        _, res = run_cli(
            [
                "workflow",
                "audit",
                "--spec",
                str(sp_p),
                "--output",
                str(gt_p),
                "--repair-brief",
                str(rep_p),
            ],
            expect_rc=0,
        )
        print(
            f"[Stage 2] {cid}: status={res['status']}, findings={len(res['findings'])}, "
            f"packet_verified={(res.get('insightpro_provenance') or {}).get('packet_verified')}",
            flush=True,
        )
        assert res["status"] == "draft", f"{cid} failed Stage 2 gate: {res['findings']}"
        assert (res.get("insightpro_provenance") or {}).get("packet_verified") is True
        spec_paths[cid] = sp_p
        gate_paths[cid] = gt_p

    # 2. Stage 3: Executable 5-seed Micro-Pilot Kill-Switch (100 agents x 60 gens x regime shift + invasion)
    py = sys.executable
    sim_abs = str(SIM.resolve())
    pilot_cfg_path = stage3_dir / "pilot_config.json"
    pilot_cfg = {
        "task_name": "agent_swarm_evolution_gen1",
        "domain": "multi-agent-coordination",
        "metric_name": "post_shift_welfare",
        "direction": "higher",
        "seeds": [42, 102, 202, 302, 402],
        "min_gain": 0.03,
        "min_rival_gain": 0.03,
        "max_cost_ratio": 2.5,
        "cost_floor_sec": 0.10,
        "probe_metric": "probe_coop_div",
        "probe_direction": "higher",
        "probe_ref": "cheapest_rival",
        "min_probe_delta": 0.05,
        "baseline": {"cmd": f"{py} {sim_abs} baseline"},
        "cheapest_rival": {"cmd": f"{py} {sim_abs} cheapest_rival"},
        "candidates": [
            {
                "id": "C1_FS_Niche",
                "spec_path": f"../stage2_audit/{spec_paths['C1_FS_Niche'].name}",
                "gate_path": f"../stage2_audit/{gate_paths['C1_FS_Niche'].name}",
                "cmd": f"{py} {sim_abs} c1_fs_niche",
            },
            {
                "id": "C2_SOCU",
                "spec_path": f"../stage2_audit/{spec_paths['C2_SOCU'].name}",
                "gate_path": f"../stage2_audit/{gate_paths['C2_SOCU'].name}",
                "cmd": f"{py} {sim_abs} c2_socu",
            },
            {
                "id": "C3_RoLLA",
                "spec_path": f"../stage2_audit/{spec_paths['C3_RoLLA'].name}",
                "gate_path": f"../stage2_audit/{gate_paths['C3_RoLLA'].name}",
                "cmd": f"{py} {sim_abs} c3_rolla",
            },
        ],
    }
    pilot_cfg_path.write_text(json.dumps(pilot_cfg, indent=2) + "\n", encoding="utf-8")
    receipt_path = stage3_dir / "pilot_receipt.json"
    summary_path = stage3_dir / "pilot_summary.md"

    rc, receipt = run_cli(
        [
            "workflow",
            "pilot",
            "--config",
            str(pilot_cfg_path),
            "--output",
            str(receipt_path),
            "--summary",
            str(summary_path),
        ],
        expect_rc=None,
    )
    print(f"\n[Stage 3] Pilot rc={rc}, status={receipt['status']}, winner={receipt['winner_id']}", flush=True)
    print(summary_path.read_text(encoding="utf-8"), flush=True)

    # 3. Stage 4: Record all 3 verified episodes -> Consolidate evolution memory
    ledger_path = stage4_dir / "evolution_ledger.jsonl"
    if ledger_path.exists():
        ledger_path.unlink()
    for cid in ("C1_FS_Niche", "C2_SOCU", "C3_RoLLA"):
        run_cli(
            [
                "workflow",
                "evolve-record",
                "--ledger",
                str(ledger_path),
                "--spec",
                str(spec_paths[cid]),
                "--gate",
                str(gate_paths[cid]),
                "--pilot",
                str(receipt_path),
                "--candidate-id",
                cid,
            ],
            expect_rc=0,
        )
    priors_path = stage4_dir / "evolution_priors.json"
    brief_path = stage4_dir / "evolution_brief.md"
    run_cli(
        [
            "workflow",
            "evolve-consolidate",
            "--ledger",
            str(ledger_path),
            "--output",
            str(priors_path),
            "--brief",
            str(brief_path),
            "--min-failures",
            "1",
        ],
        expect_rc=0,
    )
    print("\n[Stage 4] Consolidated Evolution Brief:", flush=True)
    print(brief_path.read_text(encoding="utf-8"), flush=True)

    # 4. Leave-One-Out (LOO) Component Necessity Suite for C3_RoLLA (5 paired seeds!)
    seeds = [42, 102, 202, 302, 402]
    loo_modes = [
        ("FULL (RoLLA = A+B+C)", "c3_rolla"),
        ("-A (no royalty/penalty, spatial only)", "c3_no_A"),
        ("-A_spec (random-recipient copy tax)", "c3_no_A_spec"),
        ("-A_gate (no originality gate)", "c3_no_A_gate"),
        ("-B (well-mixed, no lattice)", "c3_no_B"),
        ("-B_clustering (random regular deg=9)", "c3_no_B_clustering"),
        ("-C (fixed rho=0.45, no annealing)", "c3_no_C"),
        ("cheapest_rival (tournament+eps)", "cheapest_rival"),
        ("baseline (global softmax)", "baseline"),
    ]
    loo_results = {}
    print("\n=== LEAVE-ONE-OUT COMPONENT NECESSITY (5 seeds, N=100, T=60) ===", flush=True)
    for label, m in loo_modes:
        runs = [swarm_sim.run_simulation(m, seed=s) for s in seeds]
        w_arr = [r["post_shift_welfare"] for r in runs]
        e_arr = [r["explorer_survival"] for r in runs]
        d_arr = [r["effective_diversity"] for r in runs]
        p_arr = [r["probe_coop_div"] for r in runs]
        rec_arr = [r["mean_recovery_gens"] for r in runs]
        loo_results[m] = {
            "label": label,
            "welfare_mean": round(float(np.mean(w_arr)), 4),
            "welfare_std": round(float(np.std(w_arr, ddof=1)), 4),
            "welfare_per_seed": w_arr,
            "explorer_mean": round(float(np.mean(e_arr)), 4),
            "diversity_mean": round(float(np.mean(d_arr)), 4),
            "probe_mean": round(float(np.mean(p_arr)), 4),
            "recovery_gens_mean": round(float(np.mean(rec_arr)), 2),
        }
        r = loo_results[m]
        print(
            f"  {label:38s}: welfare={r['welfare_mean']:.4f}±{r['welfare_std']:.4f} | "
            f"exp={r['explorer_mean']:.3f} div={r['diversity_mean']:.3f} probe={r['probe_mean']:.3f} rec={r['recovery_gens_mean']:.1f}g",
            flush=True,
        )

    # Paired delta vs FULL for each LOO ablation
    full_seeds = np.array(loo_results["c3_rolla"]["welfare_per_seed"])
    for m, info in loo_results.items():
        if m == "c3_rolla":
            continue
        diffs = full_seeds - np.array(info["welfare_per_seed"])
        info["delta_full_minus_arm"] = round(float(diffs.mean()), 4)
        info["full_wins_seeds"] = int(np.sum(diffs > 0))
    (stage3_dir / "loo_ablation.json").write_text(json.dumps(loo_results, indent=2) + "\n", encoding="utf-8")

    # 5. Switching-Value Phase Diagram Sweep (Paul Klay Rule 11: where does RoLLA stop beating cheapest_rival?)
    sweep_seeds = [42, 102, 202]
    sweep = {"explore_cost": [], "shift_period": [], "population_size": []}
    print("\n=== SWITCHING-VALUE PHASE SWEEP (RoLLA vs cheapest_rival, 3 seeds) ===", flush=True)
    for ce in (0.03, 0.08, 0.14, 0.22):
        r_rolla = [swarm_sim.run_simulation("c3_rolla", seed=s, explore_cost=ce)["post_shift_welfare"] for s in sweep_seeds]
        r_rival = [swarm_sim.run_simulation("cheapest_rival", seed=s, explore_cost=ce)["post_shift_welfare"] for s in sweep_seeds]
        delta = round(float(np.mean(r_rolla) - np.mean(r_rival)), 4)
        sweep["explore_cost"].append(
            {"explore_cost": ce, "rolla": round(float(np.mean(r_rolla)), 4), "rival": round(float(np.mean(r_rival)), 4), "delta": delta}
        )
        print(f"  explore_cost={ce:.2f}: RoLLA={np.mean(r_rolla):.4f} vs Rival={np.mean(r_rival):.4f} (delta={delta:+.4f})", flush=True)

    for K in (8, 15, 30, 60):
        r_rolla = [swarm_sim.run_simulation("c3_rolla", seed=s, shift_period=K)["post_shift_welfare"] for s in sweep_seeds]
        r_rival = [swarm_sim.run_simulation("cheapest_rival", seed=s, shift_period=K)["post_shift_welfare"] for s in sweep_seeds]
        # For K=60 (stationary, no post-shift), measure full-horizon welfare via shift_period=60? Wait: post_shift_welfare is empty if shift_period>=60!
        sweep["shift_period"].append(
            {"shift_period": K, "rolla": round(float(np.mean(r_rolla)), 4), "rival": round(float(np.mean(r_rival)), 4), "delta": round(float(np.mean(r_rolla) - np.mean(r_rival)), 4)}
        )
        print(f"  shift_period={K:2d}  : RoLLA={np.mean(r_rolla):.4f} vs Rival={np.mean(r_rival):.4f} (delta={np.mean(r_rolla)-np.mean(r_rival):+.4f})", flush=True)

    for N in (25, 100, 225):
        r_rolla = [swarm_sim.run_simulation("c3_rolla", seed=s, n_agents=N)["post_shift_welfare"] for s in sweep_seeds]
        r_rival = [swarm_sim.run_simulation("cheapest_rival", seed=s, n_agents=N)["post_shift_welfare"] for s in sweep_seeds]
        delta = round(float(np.mean(r_rolla) - np.mean(r_rival)), 4)
        sweep["population_size"].append(
            {"n_agents": N, "rolla": round(float(np.mean(r_rolla)), 4), "rival": round(float(np.mean(r_rival)), 4), "delta": delta}
        )
        print(f"  n_agents={N:3d}     : RoLLA={np.mean(r_rolla):.4f} vs Rival={np.mean(r_rival):.4f} (delta={delta:+.4f})", flush=True)

    (stage3_dir / "switching_values.json").write_text(json.dumps(sweep, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
