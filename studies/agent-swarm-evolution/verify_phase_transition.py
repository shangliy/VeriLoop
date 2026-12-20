"""Test the two sharpened scientific hypotheses uncovered by LOO falsification:
  1. Degree-Bounded Information Bottleneck Phase Transition: sweep interaction degree d in {3, 5, 9, 16, 32, 64, 100}
     on N=100 random d-regular graphs (T=150, 5 seeds) to check for an inverted-U collective-intelligence peak!
  2. Absorbing-Extinction Replicator Regime (no artificial mutation floor on p_exp: agents are pure Explorers p=0.85
     or pure Copiers p=0.0): tests whether Lineage Royalty (A) becomes STRICTLY NECESSARY when explorer extinction
     is absorbing (whereas spatial locality alone suffices when mutation continually regenerates explorers).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import numpy as np

STUDY = Path(__file__).resolve().parent
sys.path.insert(0, str(STUDY))
import swarm_sim  # noqa: E402


def run_custom(
    *,
    seed: int,
    degree: int,
    use_royalty: bool,
    absorbing_extinction: bool,
    n_agents: int = 100,
    dim: int = 16,
    generations: int = 150,
    shift_period: int = 15,
    explore_cost: float = 0.14,
    copy_cost: float = 0.01,
) -> dict:
    rng = np.random.default_rng(seed)
    peaks = swarm_sim.make_regimes(rng, (generations // shift_period) + 2, dim)
    theta = peaks[0][None, :] + rng.normal(0.0, 1.4, size=(n_agents, dim))

    if absorbing_extinction:
        # Half pure explorers (p=0.85), half pure copiers (p=0.0); ZERO p_exp mutation (absorbing extinction!)
        p_exp = np.array([0.85 if i % 2 == 0 else 0.0 for i in range(n_agents)], dtype=float)
    else:
        p_exp = rng.uniform(0.25, 0.75, size=n_agents)

    if degree >= n_agents:
        nbrs = [np.arange(n_agents, dtype=int) for _ in range(n_agents)]
    else:
        nbrs = swarm_sim.build_random_regular_neighbors(n_agents, degree=degree, rng=np.random.default_rng(seed + 777))

    prev_rewards = swarm_sim.task_reward(theta, peaks[0])
    post_w, post_e, post_d = [], [], []

    for t in range(generations):
        peak = peaks[t // shift_period]
        pre_r = swarm_sim.task_reward(theta, peak)
        is_exp = rng.random(n_agents) < p_exp
        costs = np.where(is_exp, explore_cost, copy_cost)
        parent_copy = np.full(n_agents, -1, dtype=int)
        new_theta = theta.copy()

        for i in range(n_agents):
            if is_exp[i]:
                best_c, best_v = theta[i], pre_r[i]
                for _ in range(3):
                    cand = theta[i] + rng.normal(0.0, 0.95, size=dim)
                    val = float(swarm_sim.task_reward(cand[None, :], peak)[0])
                    if val > best_v:
                        best_v, best_c = val, cand
                new_theta[i] = best_c
            else:
                pool = nbrs[i]
                demo = int(pool[int(np.argmax(prev_rewards[pool]))])
                parent_copy[i] = demo
                new_theta[i] = theta[demo] + rng.normal(0.0, 0.08, size=dim)

        theta = new_theta
        raw_r = swarm_sim.task_reward(theta, peak)
        raw_fit = raw_r - costs
        eff_fit = raw_fit.copy()

        if use_royalty:
            transfers = np.zeros(n_agents, dtype=float)
            copiers_of: dict[int, list[tuple[int, float]]] = {}
            for j in range(n_agents):
                if parent_copy[j] >= 0:
                    demo = int(parent_copy[j])
                    gain_j = max(0.0, float(raw_r[j] - pre_r[j]))
                    copiers_of.setdefault(demo, []).append((j, gain_j))
            cap_total = 1.25 * explore_cost
            for demo, clist in copiers_of.items():
                per_cap = cap_total / max(1, len(clist))
                for j, gj in clist:
                    pay = min(0.45 * gj, per_cap)
                    transfers[j] -= pay
                    transfers[demo] += pay
            eff_fit = raw_fit + transfers

        centroid = theta.mean(axis=0, keepdims=True)
        norm_div = min(1.0, float(np.mean(np.linalg.norm(theta - centroid, axis=1))) / 3.5)
        if t >= shift_period:
            post_w.append(float(raw_r.mean()))
            post_e.append(float(np.mean(p_exp > 0.25)))
            post_d.append(norm_div)

        next_theta = np.zeros_like(theta)
        next_p = np.zeros_like(p_exp)
        for i in range(n_agents):
            pool = nbrs[i]
            cand_idx = rng.choice(pool, size=min(3, len(pool)), replace=False)
            winner = int(cand_idx[int(np.argmax(eff_fit[cand_idx]))])
            next_theta[i] = theta[winner] + rng.normal(0.0, 0.15, size=dim)
            if absorbing_extinction:
                next_p[i] = p_exp[winner]  # Pure replicator inheritance (zero mutation back to explorer!)
            else:
                next_p[i] = float(np.clip(p_exp[winner] + rng.normal(0.0, 0.05), 0.02, 0.98))

        if degree < n_agents:
            n_mig = max(1, int(0.05 * n_agents))
            ma = rng.choice(n_agents, size=n_mig, replace=False)
            mb = rng.choice(n_agents, size=n_mig, replace=False)
            for a_i, b_i in zip(ma, mb):
                next_theta[a_i], next_theta[b_i] = next_theta[b_i].copy(), next_theta[a_i].copy()
                next_p[a_i], next_p[b_i] = next_p[b_i], next_p[a_i]

        prev_rewards = raw_fit.copy()
        theta, p_exp = next_theta, next_p

    return {
        "welfare": float(np.mean(post_w)),
        "exp": float(np.mean(post_e)),
        "final_exp": float(np.mean(p_exp > 0.25)),
        "div": float(np.mean(post_d)),
    }


def main():
    seeds = [42, 102, 202, 302, 402]
    out = {"degree_phase_transition": [], "absorbing_extinction_test": {}}

    print("=== 1. DEGREE-BOUNDED INFORMATION BOTTLENECK PHASE TRANSITION (N=100, T=150, 5 seeds) ===")
    for d in (3, 5, 9, 16, 32, 64, 100):
        runs = [run_custom(seed=s, degree=d, use_royalty=False, absorbing_extinction=False) for s in seeds]
        row = {
            "degree": d,
            "welfare_mean": round(float(np.mean([r["welfare"] for r in runs])), 4),
            "welfare_std": round(float(np.std([r["welfare"] for r in runs], ddof=1)), 4),
            "div_mean": round(float(np.mean([r["div"] for r in runs])), 4),
            "exp_mean": round(float(np.mean([r["exp"] for r in runs])), 4),
        }
        out["degree_phase_transition"].append(row)
        print(
            f"  degree={d:3d}: welfare={row['welfare_mean']:.4f}±{row['welfare_std']:.4f} | "
            f"div={row['div_mean']:.3f} exp={row['exp_mean']:.3f}"
        )

    print("\n=== 2. ABSORBING EXPLORER-EXTINCTION REGIME (Zero p_exp Mutation, N=100, T=150, 5 seeds) ===")
    for label, deg, roy in [
        ("Well-mixed (d=100), NO royalty", 100, False),
        ("Well-mixed (d=100), WITH cost-cap royalty", 100, True),
        ("Sparse (d=9), NO royalty (spatial only)", 9, False),
        ("Sparse (d=9), WITH cost-cap royalty (RoLLA-v2)", 9, True),
    ]:
        runs = [run_custom(seed=s, degree=deg, use_royalty=roy, absorbing_extinction=True) for s in seeds]
        row = {
            "label": label,
            "welfare_mean": round(float(np.mean([r["welfare"] for r in runs])), 4),
            "welfare_std": round(float(np.std([r["welfare"] for r in runs], ddof=1)), 4),
            "exp_mean": round(float(np.mean([r["exp"] for r in runs])), 4),
            "final_exp_mean": round(float(np.mean([r["final_exp"] for r in runs])), 4),
            "extinct_seeds": int(sum(1 for r in runs if r["final_exp"] == 0.0)),
            "div_mean": round(float(np.mean([r["div"] for r in runs])), 4),
        }
        out["absorbing_extinction_test"][label] = row
        print(
            f"  {label:46s}: welfare={row['welfare_mean']:.4f}±{row['welfare_std']:.4f} | "
            f"exp={row['exp_mean']:.3f} (end={row['final_exp_mean']:.3f}, extinct={row['extinct_seeds']}/5) div={row['div_mean']:.3f}"
        )

    (STUDY / "stage3_pilot/phase_and_extinction.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
