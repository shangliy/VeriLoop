"""Real 100-agent x 60-generation population evolution & emergent behavior simulator.

Models large-scale self-evolving agent populations under coupled regime shifts and free-rider invasion:
  - N agents (default 100, arranged on sqrt(N)xsqrt(N) torus for spatial arms), strategy vector theta_i in R^d (d=16),
    heritable exploration propensity p_i in [0.02, 0.98].
  - Each generation t = 0..T-1:
      * Environment regime r(t) shifts every K generations (orthogonal target peaks in R^d).
      * Each agent chooses to EXPLORE (prob p_i): pays exploration cost c_e, proposes a directed local search step
        (best of 3 local innovations in R^d) -> discovers high-reward strategies after regime shifts.
      * Or COPY (prob 1 - p_i): pays cheap copy cost c_c << c_e, copies highest-fitness demonstrator in its
        interaction neighborhood (recording exact lineage edge j -> i and counterfactual pre-copy payoff f_j^pre).
      * Free-rider invasion stress test (optional, enabled by default at t=25): injects 15 pure copiers (p_i = 0.03)
        that echo top peers without paying exploration cost.
  - Evaluates:
      * `post_shift_welfare`: mean true task reward R(theta_i; r(t)) across generations AFTER the first regime shift
        (captures genuine collective intelligence & adaptation, independent of internal transfer bookkeeping).
      * `explorer_survival`: mean fraction of active explorers (p_i > 0.25) in the second half of evolution.
      * `effective_diversity`: mean normalized behavioral dispersion / niche spread post-shift.
      * `probe_coop_div`: harmonic/product probe = explorer_survival * effective_diversity (verifies BOTH anti-free-rider
        and anti-homogenization mechanisms actually hold!).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import numpy as np


def make_regimes(rng: np.random.Generator, n_regimes: int, dim: int) -> np.ndarray:
    """Create well-separated multimodal regime peaks on a sphere of radius 3.5 in R^d."""
    peaks = []
    for _ in range(n_regimes):
        v = rng.normal(0.0, 1.0, size=dim)
        v = v / (np.linalg.norm(v) + 1e-12) * 3.5
        peaks.append(v)
    return np.stack(peaks, axis=0)


def task_reward(theta: np.ndarray, peak: np.ndarray) -> np.ndarray:
    """Smooth Gaussian + linear alignment landscape with reward in (0, 1.0]."""
    d2 = np.sum((theta - peak[None, :]) ** 2, axis=1)
    return np.exp(-d2 / (2.0 * 3.2 * 3.2))


def build_torus_neighbors(side: int, radius: int = 1) -> list[np.ndarray]:
    n = side * side
    nbrs = []
    for idx in range(n):
        r, c = divmod(idx, side)
        loc = []
        for dr in range(-radius, radius + 1):
            for dc in range(-radius, radius + 1):
                nr = (r + dr) % side
                nc = (c + dc) % side
                loc.append(nr * side + nc)
        nbrs.append(np.array(sorted(set(loc)), dtype=int))
    return nbrs


def build_random_regular_neighbors(n: int, degree: int, rng: np.random.Generator) -> list[np.ndarray]:
    """Fixed-degree low-clustering random neighborhood (control `-B_clustering` isolating clustering from locality)."""
    nbrs = []
    for i in range(n):
        others = [j for j in range(n) if j != i]
        chosen = rng.choice(others, size=min(degree - 1, len(others)), replace=False)
        nbrs.append(np.array(sorted([i] + chosen.tolist()), dtype=int))
    return nbrs


def run_simulation(
    mode: str,
    *,
    seed: int = 42,
    n_agents: int = 100,
    dim: int = 16,
    generations: int = 60,
    shift_period: int = 15,
    explore_cost: float = 0.14,
    copy_cost: float = 0.01,
    invasion_gen: int = 25,
    invasion_count: int = 15,
) -> dict:
    rng = np.random.default_rng(seed)
    side = int(round(math.sqrt(n_agents)))
    assert side * side == n_agents, "n_agents must be a perfect square for torus layout"

    n_regimes = (generations // shift_period) + 2
    peaks = make_regimes(rng, n_regimes, dim)

    # Initial population: moderately dispersed around regime 0 with mixed explore propensity
    theta = peaks[0][None, :] + rng.normal(0.0, 1.4, size=(n_agents, dim))
    p_exp = rng.uniform(0.25, 0.75, size=n_agents)

    torus_nbrs = build_torus_neighbors(side, radius=1)  # 9-agent Moore neighborhood (high clustering)
    rand_nbrs = build_random_regular_neighbors(n_agents, degree=9, rng=np.random.default_rng(seed + 999))

    # RoLLA / ablation state
    mc_ema = np.zeros(n_agents, dtype=float)
    cusum_s = 0.0
    mu_ref = 0.55
    prev_theta = theta.copy()

    # Tracking series
    welfare_hist = []
    explorer_hist = []
    diversity_hist = []
    post_shift_welfare = []
    post_shift_explorer = []
    post_shift_div = []
    recovery_times = []

    use_lattice = mode in (
        "c3_rolla",
        "c3_no_A",
        "c3_no_A_spec",
        "c3_no_C",
        "c3_no_A_gate",
        "c3_v2_rolla",
        "c3v2_no_A",
        "c3v2_no_A_spec",
        "c3v2_no_C",
    )
    use_rand_graph = mode in ("c3_no_B_clustering", "c3v2_rand_graph")
    use_royalty = mode in (
        "c3_rolla",
        "c3_no_B",
        "c3_no_B_clustering",
        "c3_no_C",
        "c3_no_A_gate",
        "c3_v2_rolla",
        "c3v2_no_B",
        "c3v2_rand_graph",
        "c3v2_no_C",
    )
    use_random_recipient = mode in ("c3_no_A_spec", "c3v2_no_A_spec")
    use_annealing = mode in (
        "c3_rolla",
        "c3_no_B",
        "c3_no_B_clustering",
        "c3_no_A_gate",
        "c3_v2_rolla",
        "c3v2_no_B",
        "c3v2_rand_graph",
    )
    is_v2 = mode.startswith("c3_v2") or mode.startswith("c3v2_")

    prev_rewards = task_reward(theta, peaks[0])
    last_shift_gen = -1
    recovered_flag = True

    for t in range(generations):
        regime_idx = t // shift_period
        peak = peaks[regime_idx]

        if t > 0 and (t % shift_period == 0):
            last_shift_gen = t
            recovered_flag = False

        # Stress test: free-rider invasion (15 pure copiers enter at t = invasion_gen)
        if invasion_gen > 0 and t == invasion_gen:
            inv_idx = rng.choice(n_agents, size=min(invasion_count, n_agents), replace=False)
            p_exp[inv_idx] = 0.03

        # 1. Decide explore vs copy for each agent
        pre_rewards = task_reward(theta, peak)
        is_explore = rng.random(n_agents) < p_exp
        costs = np.where(is_explore, explore_cost, copy_cost)

        # Copy graph edges: parent_copy[j] = demonstrator i (or -1 if explored)
        parent_copy = np.full(n_agents, -1, dtype=int)
        new_theta = theta.copy()

        # Precompute PCA occupied subspace for C2 (SOCU)
        proj_k = None
        if mode == "c2_socu":
            tc = theta - theta.mean(axis=0, keepdims=True)
            cov = (tc.T @ tc) / n_agents
            eigvals, eigvecs = np.linalg.eigh(cov)
            order = np.argsort(eigvals)[::-1]
            eigvals = np.maximum(eigvals[order], 0.0)
            eigvecs = eigvecs[:, order]
            cum = np.cumsum(eigvals) / (eigvals.sum() + 1e-12)
            k = int(np.searchsorted(cum, 0.80)) + 1
            k = max(1, min(k, dim - 1))
            uk = eigvecs[:, :k]
            proj_k = uk @ uk.T

        for i in range(n_agents):
            if is_explore[i]:
                # Explorer pays c_e to test 3 candidate innovations and keeps the best local improvement
                best_cand = theta[i]
                best_val = pre_rewards[i]
                for _ in range(3):
                    step = rng.normal(0.0, 0.95, size=dim)
                    if proj_k is not None:
                        # SOCU: damp mutations in occupied subspace, push into orthogonal complement
                        step = (np.eye(dim) - proj_k) @ step + 0.25 * (proj_k @ step)
                    cand = theta[i] + step
                    val = float(task_reward(cand[None, :], peak)[0])
                    if val > best_val:
                        best_val = val
                        best_cand = cand
                new_theta[i] = best_cand
            else:
                # Copier pays c_c << c_e to copy best demonstrator in neighborhood (or global)
                if use_lattice:
                    pool = torus_nbrs[i]
                elif use_rand_graph:
                    pool = rand_nbrs[i]
                else:
                    pool = np.arange(n_agents)
                # Demonstrator chosen by highest prior net payoff inside pool
                demo = int(pool[int(np.argmax(prev_rewards[pool]))])
                parent_copy[i] = demo
                # Tiny copying jitter
                new_theta[i] = theta[demo] + rng.normal(0.0, 0.08, size=dim)

        theta = new_theta
        raw_reward = task_reward(theta, peak)
        raw_fitness = raw_reward - costs

        # Behavioral dispersion (mean distance to population centroid, normalized to [0, 1])
        centroid = theta.mean(axis=0, keepdims=True)
        disp = float(np.mean(np.linalg.norm(theta - centroid, axis=1)))
        norm_div = min(1.0, disp / 3.5)

        # Track recovery time after shift (to reach 0.65 true reward)
        mean_r = float(raw_reward.mean())
        if last_shift_gen >= 0 and not recovered_flag and mean_r >= 0.65:
            recovery_times.append(t - last_shift_gen)
            recovered_flag = True

        welfare_hist.append(mean_r)
        exp_frac = float(np.mean(p_exp > 0.25))
        explorer_hist.append(exp_frac)
        diversity_hist.append(norm_div)
        if t >= shift_period:
            post_shift_welfare.append(mean_r)
            post_shift_explorer.append(exp_frac)
            post_shift_div.append(norm_div)

        # 2. Compute effective selection fitness F_i according to candidate operator
        eff_fitness = raw_fitness.copy()

        if mode == "c1_fs_niche":
            # Global Niche-Crowding Fitness Sharing (Goldberg-Richardson)
            diff = theta[:, None, :] - theta[None, :, :]
            dists = np.linalg.norm(diff, axis=2)
            sigma_share = 2.2
            sh = np.where(dists < sigma_share, 1.0 - (dists / sigma_share), 0.0)
            m_i = np.maximum(sh.sum(axis=1), 1.0)
            # Shift positive before dividing by niche count
            eff_fitness = (raw_fitness + 0.5) / m_i

        elif mode == "c2_socu":
            # Spectral diversity bonus via pairwise kernel uniqueness
            diff = theta[:, None, :] - theta[None, :, :]
            d2 = np.sum(diff ** 2, axis=2)
            K_mat = np.exp(-d2 / (2.0 * 2.0 * 2.0))
            crowding = (K_mat.sum(axis=1) - 1.0) / n_agents
            eff_fitness = raw_fitness + 0.12 * (1.0 - crowding)

        elif mode.startswith("c3_") or mode.startswith("c3v2_"):
            # Lock-in index L_t (1 - normalized dispersion) + CUSUM shift detector S_t
            lock_in = max(0.0, 1.0 - norm_div)
            cusum_s = max(0.0, cusum_s + (mu_ref - mean_r) - 0.05)
            mu_ref = 0.85 * mu_ref + 0.15 * mean_r

            if is_v2:
                # RoLLA-v2 (Theory Revision):
                # 1. Sign-corrected annealing: raise rho_t during lock-in, RELAX rho_t when a breakthrough
                #    pioneer jumps far above population mean (enabling fast post-shift diffusion!).
                breakthrough_gap = max(0.0, float(raw_reward.max() - mean_r))
                if use_annealing:
                    z = 4.5 * (lock_in - 0.45) - 5.0 * (breakthrough_gap - 0.18)
                    rho_t = 0.25 + 0.45 / (1.0 + math.exp(-max(-20.0, min(20.0, z))))
                else:
                    rho_t = 0.45

                transfers = np.zeros(n_agents, dtype=float)
                # Count how many copiers copied each demonstrator i (for 1/k_i cost-recovery cap!)
                copiers_of: dict[int, list[tuple[int, float]]] = {}
                for j in range(n_agents):
                    if parent_copy[j] >= 0:
                        demo = int(parent_copy[j])
                        gain_j = max(0.0, float(raw_reward[j] - pre_rewards[j]))
                        copiers_of.setdefault(demo, []).append((j, gain_j))

                # Exact cost-recovery cap: innovator recovers at most (1 + eta) * explore_cost
                # split across its k_i copiers -> O(1/k_i) per copier during viral breakthroughs!
                cap_total = 1.25 * explore_cost
                for demo, clist in copiers_of.items():
                    k_i = len(clist)
                    per_copier_cap = cap_total / max(1, k_i)
                    for j, gain_j in clist:
                        pay = min(rho_t * gain_j, per_copier_cap)
                        if use_royalty:
                            transfers[j] -= pay
                            transfers[demo] += pay
                        elif use_random_recipient:
                            transfers[j] -= pay
                            rand_recip = int(rng.integers(0, n_agents))
                            transfers[rand_recip] += pay

                eff_fitness = raw_fitness + transfers
            else:
                if use_annealing:
                    # Dynamic royalty rate rho_t in [0.35, 0.90] rising sharply under lock-in or shift drop
                    z = 5.0 * (lock_in - 0.45) + 4.0 * cusum_s
                    rho_t = 0.35 + 0.55 / (1.0 + math.exp(-max(-20.0, min(20.0, z))))
                else:
                    rho_t = 0.45  # Fixed royalty (`-C` ablation)

                transfers = np.zeros(n_agents, dtype=float)
                contrib_now = np.zeros(n_agents, dtype=float)

                # Originality distance to previous generation (anti-laundering gate)
                if mode == "c3_no_A_gate":
                    orig_ok = np.ones(n_agents, dtype=bool)
                else:
                    d_prev = np.linalg.norm(theta[:, None, :] - prev_theta[None, :, :], axis=2)
                    orig_ok = d_prev.min(axis=1) > 0.25

                for j in range(n_agents):
                    if parent_copy[j] >= 0:
                        demo = parent_copy[j]
                        gain_j = max(0.0, float(raw_reward[j] - pre_rewards[j]))
                        if use_royalty:
                            pay = rho_t * gain_j
                            transfers[j] -= pay
                            transfers[demo] += pay
                            contrib_now[demo] += gain_j
                        elif use_random_recipient:
                            # `-A_specificity`: same total copy tax, paid to a uniform random recipient (tests attribution!)
                            pay = rho_t * gain_j
                            transfers[j] -= pay
                            rand_recip = int(rng.integers(0, n_agents))
                            transfers[rand_recip] += pay
                    elif is_explore[j] and orig_ok[j]:
                        own_gain = max(0.0, float(raw_reward[j] - pre_rewards[j]))
                        contrib_now[j] += own_gain

                # Quadratic free-rider penalty for chronic zero-contribution copiers (I0238)
                mc_ema = 0.70 * mc_ema + 0.30 * contrib_now
                if use_royalty:
                    mean_mc = float(mc_ema.mean()) + 1e-6
                    deficit = np.maximum(0.0, 0.35 - (mc_ema / mean_mc))
                    penalty = 0.10 * (deficit ** 2)
                    eff_fitness = raw_fitness + transfers - penalty
                elif use_random_recipient:
                    eff_fitness = raw_fitness + transfers
                else:
                    eff_fitness = raw_fitness

        # 3. Reproduction / Selection into next generation
        next_theta = np.zeros_like(theta)
        next_p = np.zeros_like(p_exp)

        if mode == "baseline":
            # Global softmax winner-take-all imitation selection (beta=12)
            logits = 12.0 * (eff_fitness - eff_fitness.max())
            probs = np.exp(logits)
            probs = probs / probs.sum()
            parents = rng.choice(n_agents, size=n_agents, replace=True, p=probs)
            next_theta = theta[parents] + rng.normal(0.0, 0.08, size=(n_agents, dim))
            next_p = np.clip(p_exp[parents] + rng.normal(0.0, 0.04, size=n_agents), 0.02, 0.98)

        elif mode in ("cheapest_rival", "c1_fs_niche", "c2_socu", "c3_no_B", "c3v2_no_B"):
            # Size-3 random tournament + fixed epsilon mutation (same mutation budget across arms!)
            for i in range(n_agents):
                cand_idx = rng.choice(n_agents, size=3, replace=False)
                winner = int(cand_idx[int(np.argmax(eff_fitness[cand_idx]))])
                next_theta[i] = theta[winner] + rng.normal(0.0, 0.15, size=dim)
                next_p[i] = float(np.clip(p_exp[winner] + rng.normal(0.0, 0.05), 0.02, 0.98))

        elif use_lattice or use_rand_graph:
            # Local neighborhood tournament + low migration (m=0.05) preserving spatial clusters
            nbr_table = torus_nbrs if use_lattice else rand_nbrs
            for i in range(n_agents):
                pool = nbr_table[i]
                cand_idx = rng.choice(pool, size=min(3, len(pool)), replace=False)
                winner = int(cand_idx[int(np.argmax(eff_fitness[cand_idx]))])
                next_theta[i] = theta[winner] + rng.normal(0.0, 0.15, size=dim)
                next_p[i] = float(np.clip(p_exp[winner] + rng.normal(0.0, 0.05), 0.02, 0.98))
            # Low random migration (swap 5% of lattice positions)
            n_mig = max(1, int(0.05 * n_agents))
            mig_a = rng.choice(n_agents, size=n_mig, replace=False)
            mig_b = rng.choice(n_agents, size=n_mig, replace=False)
            for a_i, b_i in zip(mig_a, mig_b):
                next_theta[a_i], next_theta[b_i] = next_theta[b_i].copy(), next_theta[a_i].copy()
                next_p[a_i], next_p[b_i] = next_p[b_i], next_p[a_i]
        else:
            raise ValueError(f"Unknown mode: {mode}")

        prev_theta = theta.copy()
        prev_rewards = raw_fitness.copy()
        theta = next_theta
        p_exp = next_p

    mean_post_welfare = float(np.mean(post_shift_welfare)) if post_shift_welfare else float(np.mean(welfare_hist[min(15, len(welfare_hist)-1):]))
    mean_post_exp = float(np.mean(post_shift_explorer)) if post_shift_explorer else float(np.mean(explorer_hist[min(15, len(explorer_hist)-1):]))
    mean_post_div = float(np.mean(post_shift_div)) if post_shift_div else float(np.mean(diversity_hist[min(15, len(diversity_hist)-1):]))
    probe_coop_div = mean_post_exp * mean_post_div
    mean_recovery = float(np.mean(recovery_times)) if recovery_times else float(shift_period)

    return {
        "mode": mode,
        "seed": seed,
        "n_agents": n_agents,
        "shift_period": shift_period,
        "explore_cost": explore_cost,
        "post_shift_welfare": round(mean_post_welfare, 6),
        "explorer_survival": round(mean_post_exp, 6),
        "effective_diversity": round(mean_post_div, 6),
        "probe_coop_div": round(probe_coop_div, 6),
        "final_explorer_frac": round(float(explorer_hist[-1]), 6),
        "mean_recovery_gens": round(mean_recovery, 3),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--n-agents", type=int, default=100)
    p.add_argument("--generations", type=int, default=60)
    p.add_argument("--shift-period", type=int, default=15)
    p.add_argument("--explore-cost", type=float, default=0.14)
    p.add_argument("--copy-cost", type=float, default=0.01)
    p.add_argument("--invasion-gen", type=int, default=25)
    args = p.parse_args()
    seed = args.seed if args.seed is not None else int(os.environ.get("VERILOOP_SEED", "42"))
    res = run_simulation(
        args.mode,
        seed=seed,
        n_agents=args.n_agents,
        generations=args.generations,
        shift_period=args.shift_period,
        explore_cost=args.explore_cost,
        copy_cost=args.copy_cost,
        invasion_gen=args.invasion_gen,
    )
    print(json.dumps(res))


if __name__ == "__main__":
    main()
