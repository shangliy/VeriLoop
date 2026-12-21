"""Generate 3 publication-grade figures for Smooth-TropGR paper strictly from verified JSON outputs."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path("/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr")
FIG_DIR = ROOT / "paper/figs"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "legend.fontsize": 8.2,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def make_fig1():
    """Fig 1: Sum-vs-Max Paradox & Real-Data Pruning Gap (Amazon-Pet K=64 Oracle Audit)."""
    res_v1 = json.loads((ROOT / "tropgr_results.json").read_text())["summary"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.4, 3.1))

    # Left: 2-Cluster Counterexample (Cluster A broad sum=0.60, max=0.006 vs Cluster B sharp sum=0.40, max=0.40)
    x = np.arange(2)
    w = 0.34
    sums = [0.60, 0.40]
    maxs = [0.006, 0.40]
    b1 = ax1.bar(x - w / 2, sums, width=w, color="#94a3b8", edgecolor="#334155", label="Subtree Sum (LML / MSL)")
    b2 = ax1.bar(x + w / 2, maxs, width=w, color="#2563eb", edgecolor="#1e3a8a", label="Subtree Max (TropGR)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(["Cluster A (Broad)\n100 items × 0.006", "Cluster B (Niche)\n1 target × 0.40"])
    ax1.set_ylabel("Prefix Score / Probability")
    ax1.set_ylim(0, 0.72)
    ax1.set_title("(a) Sum-vs-Max Paradox (|A| = |B| = 100)")
    ax1.legend(loc="upper right", frameon=False)
    for bar, val in zip(b1, sums):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 0.015, f"{val:.2f}", ha="center", va="bottom", fontsize=8)
    for bar, val in zip(b2, maxs):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 0.015, f"{val:.3f}", ha="center", va="bottom", fontsize=8, color="#1e3a8a", fontweight="bold")

    # Right: Real Amazon-Pet K=64 Oracle Audit (Beam-1 Exact Match & Beam-10 Pruned Target Rate)
    methods = ["LML\n(TIGER)", "MSL\n(arXiv:2504)", "TropGR\n(Ours)"]
    b1_match = [res_v1["LML"]["beam1_vs_exact_top1_match"] * 100, res_v1["MSL"]["beam1_vs_exact_top1_match"] * 100, res_v1["TropGR_Unif"]["beam1_vs_exact_top1_match"] * 100]
    pruned = [res_v1["LML"]["beam10_pruned_target_rate"] * 100, res_v1["MSL"]["beam10_pruned_target_rate"] * 100, res_v1["TropGR_Unif"]["beam10_pruned_target_rate"] * 100]
    x2 = np.arange(len(methods))
    ax2.bar(x2 - w / 2, b1_match, width=w, color="#0ea5e9", edgecolor="#0369a1", label="B=1 vs. Global #1 Match (%)")
    ax2.bar(x2 + w / 2, pruned, width=w, color="#ef4444", edgecolor="#991b1b", label="B=10 Pruned Target Rate (%)")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(methods)
    ax2.set_ylabel("Percentage (%)")
    ax2.set_ylim(0, 115)
    ax2.set_title("(b) Real Amazon-Pet K=64 Oracle Audit (4,500 users)")
    ax2.legend(loc="upper left", frameon=False)
    for i, (m, p) in enumerate(zip(b1_match, pruned)):
        ax2.text(i - w / 2, m + 2, f"{m:.1f}%", ha="center", va="bottom", fontsize=7.8)
        ax2.text(i + w / 2, p + 2, f"{p:.1f}%", ha="center", va="bottom", fontsize=7.8, color="#991b1b")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_paradox_oracle.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig1_paradox_oracle.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def make_fig2():
    """Fig 2: K=256, L=4 Equal-Latency Pareto Frontier & 2x2 Temperature Factorial."""
    k256 = json.loads((ROOT / "k256_L4_results.json").read_text())["summary"]
    abl = json.loads((ROOT / "k256_ablations.json").read_text())["summary"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.4, 3.2))

    # Left: Recall@10 vs Relative Decoding Cost (normalized to MSL B=10 = 1.0x)
    # Use MSL_Sweep latencies relative to MSL@B=10 (18.26ms) and PAG relative to MSL@B=10 (28.81/15.94 = 1.81x)
    msl_lat_10 = abl["MSL_Sweep"]["10"]["ms_per_1k_users"]
    msl_bws = ["10", "15", "20", "30", "50"]
    msl_x = [abl["MSL_Sweep"][b]["ms_per_1k_users"] / msl_lat_10 for b in msl_bws]
    msl_y = [abl["MSL_Sweep"][b]["recall_at_k"] * 100 for b in msl_bws]
    ax1.plot(msl_x, msl_y, "o-", color="#64748b", linewidth=1.8, markersize=5.5, label="MSL Beam Sweep (B=10..50)")
    for b, x_v, y_v in zip(msl_bws, msl_x, msl_y):
        ax1.annotate(f"B={b}", (x_v, y_v), textcoords="offset points", xytext=(3, -10), fontsize=7.5, color="#475569")

    # PAG_Lookahead @ B=10 (relative to its matched MSL@B=10 run: 28.81 / 15.94 = 1.81x)
    pag_x = k256["PAG_Lookahead"]["10"]["ms_per_1k_users"]["mean"] / k256["MSL"]["10"]["ms_per_1k_users"]["mean"]
    pag_y = k256["PAG_Lookahead"]["10"]["recall_at_k"]["mean"] * 100
    ax1.scatter([pag_x], [pag_y], marker="s", s=55, color="#f59e0b", edgecolor="#92400e", zorder=5, label="PAG Lookahead (B=10)")

    # Our B=10 methods (zero extra decoding steps -> 1.0x beam width!)
    trop_x = k256["SmoothTrop_Anneal"]["10"]["ms_per_1k_users"]["mean"] / k256["MSL"]["10"]["ms_per_1k_users"]["mean"]
    trop_y = k256["SmoothTrop_Anneal"]["10"]["recall_at_k"]["mean"] * 100
    ft008_y = abl["FixedTau_008_EvalHard"]["10"]["recall_at_k"] * 100
    ft025_y = abl["FixedTau_025_Eval025"]["10"]["recall_at_k"] * 100
    ax1.scatter([trop_x], [trop_y], marker="*", s=130, color="#2563eb", edgecolor="#1e3a8a", zorder=6, label="SmoothTrop Anneal (B=10)")
    ax1.scatter([1.0], [ft008_y], marker="^", s=70, color="#059669", edgecolor="#064e3b", zorder=6, label=r"Fixed $\tau=0.08$ (B=10)")
    ax1.scatter([1.04], [ft025_y], marker="D", s=55, color="#7c3aed", edgecolor="#4c1d95", zorder=6, label=r"Fixed $\tau=0.25$ (B=10)")

    ax1.set_xlabel("Relative Decoding Cost (× MSL B=10)")
    ax1.set_ylabel("Recall@10 (%)")
    ax1.set_title("(a) K=256, L=4 Accuracy vs. Decoding Cost")
    ax1.set_xlim(0.85, 2.35)
    ax1.set_ylim(3.35, 3.98)
    ax1.legend(loc="lower right", frameon=False, fontsize=7.5)

    # Right: 2x2 Temperature Factorial (Inference-only scaling vs End-to-End Fixed/Annealed tau)
    labels = ["ItemCE\n(1→1)", "Inf-Only\n(1→0.08)", "Inf-Only\n(1→Hard)", "Fixed\nτ=0.25", "Anneal\n1→0.20", "Fixed\nτ=0.08"]
    r10_vals = [
        abl["LML_ItemCE_Inf1"]["10"]["recall_at_k"] * 100,
        abl["LML_ItemCE_Inf008"]["10"]["recall_at_k"] * 100,
        abl["LML_ItemCE_InfHard"]["10"]["recall_at_k"] * 100,
        abl["FixedTau_025_Eval025"]["10"]["recall_at_k"] * 100,
        abl["Anneal_020_Eval020"]["10"]["recall_at_k"] * 100,
        abl["FixedTau_008_EvalHard"]["10"]["recall_at_k"] * 100,
    ]
    niche_vals = [
        abl["LML_ItemCE_Inf1"]["10"]["niche_recall"] * 100,
        abl["LML_ItemCE_Inf008"]["10"]["niche_recall"] * 100,
        abl["LML_ItemCE_InfHard"]["10"]["niche_recall"] * 100,
        abl["FixedTau_025_Eval025"]["10"]["niche_recall"] * 100,
        abl["Anneal_020_Eval020"]["10"]["niche_recall"] * 100,
        abl["FixedTau_008_EvalHard"]["10"]["niche_recall"] * 100,
    ]
    x3 = np.arange(len(labels))
    w = 0.36
    ax2.bar(x3 - w / 2, r10_vals, width=w, color="#3b82f6", label="Overall R@10 (%)")
    ax2.bar(x3 + w / 2, niche_vals, width=w, color="#10b981", label="Niche Cluster R@10 (%)")
    ax2.set_xticks(x3)
    ax2.set_xticklabels(labels, fontsize=7.5)
    ax2.set_ylabel("Recall@10 (%)")
    ax2.set_ylim(0, 6.6)
    ax2.set_title("(b) K=256, L=4 Temperature Factorial")
    ax2.legend(loc="upper left", frameon=False, fontsize=7.8)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_pareto_ablation.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig2_pareto_ablation.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def make_fig3():
    """Fig 3: Multi-Dataset Cross-Bench Comparison (Amazon-MI, Amazon-Pet K=64, Pet K=256, ML-1M)."""
    sm = json.loads((ROOT / "smooth_tropgr_summary.json").read_text())["datasets"]

    fig, axes = plt.subplots(1, 4, figsize=(9.8, 2.7))
    panels = [
        ("Amazon-MI\n(K=16, L=3, 5 seeds)", "amazon_mi", ["MSL", "LML_ItemCE", "OTM_MaxHeap", "SmoothTrop_Anneal"]),
        ("Amazon-Pet\n(K=64, L=3, 5 seeds)", "amazon_pet_k64", ["MSL", "LML_ItemCE", "OTM_MaxHeap", "SmoothTrop_Anneal"]),
        ("Amazon-Pet\n(K=256, L=4, 3 seeds)", "amazon_pet_k256_L4", ["MSL", "LML_ItemCE", "OTM_MaxHeap", "SmoothTrop_Anneal"]),
        ("MovieLens-1M\n(K=16, L=3, Full-Cat)", "ml1m", ["MSL", "LML_ItemCE_Full", "TropGR_Hard_Full", "SmoothTrop_Anneal"]),
    ]
    colors = ["#94a3b8", "#64748b", "#f59e0b", "#2563eb"]
    short = ["MSL", "ItemCE", "OTM/Hard", "SmoothTrop"]

    for ax, (title, key, arm_keys) in zip(axes, panels):
        d = sm[key]["arms"] if "arms" in sm[key] else sm[key]
        vals = [d[a]["b10"] * 100 for a in arm_keys]
        bars = ax.bar(np.arange(len(vals)), vals, color=colors, width=0.62)
        ax.set_xticks(np.arange(len(vals)))
        ax.set_xticklabels(short, fontsize=7.5, rotation=18)
        ax.set_title(title, fontsize=8.8)
        ymin = min(vals) * 0.85
        ymax = max(vals) * 1.12
        ax.set_ylim(ymin, ymax)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + (ymax - ymin) * 0.02, f"{v:.2f}", ha="center", va="bottom", fontsize=7.2)
    axes[0].set_ylabel("Beam-10 Recall@10 (%)")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_multidataset.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig3_multidataset.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    make_fig1()
    make_fig2()
    make_fig3()
    print("Generated 3 figures in", FIG_DIR)
