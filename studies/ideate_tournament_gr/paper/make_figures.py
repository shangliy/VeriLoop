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
    "legend.fontsize": 8.0,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def make_fig1():
    """Fig 1: Sum-vs-Max Paradox & Real-Data Pruning Gap (Amazon-Pet K=64 Oracle Audit)."""
    res_v1 = json.loads((ROOT / "tropgr_results.json").read_text())["summary"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.4, 3.1))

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
    """Fig 2: Unified d=256 L=4 Equal-Latency Pareto Frontier & (tau_tok, tau_score) Mechanism Isolation."""
    uni = json.loads((ROOT / "k256_unified_results.json").read_text())
    ms = uni["main_summary"]
    ab = uni["ablation_summary"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.8, 3.3))

    # Left: Recall@10 vs Absolute Latency (ms / 1k users) across B in {5, 10, 15, 20, 30, 50}
    bws = ["5", "10", "15", "20", "30", "50"]
    for arm, label, style, col in [
        ("MSL", "MSL (B=5..50)", "o-", "#64748b"),
        ("LML_ItemCE", "LML_ItemCE (B=5..50)", "s--", "#94a3b8"),
        ("PAG_Lookahead", "PAG Lookahead (B=5..50)", "^:", "#f59e0b"),
        ("SmoothTrop_Anneal", "SmoothTrop Anneal (B=5..50)", "*-", "#2563eb"),
        ("SmoothTrop_Fixed", "SmoothTrop Fixed τ*=0.2 (B=5..50)", "D-", "#059669"),
    ]:
        xs = [ms[arm]["beam"][b]["ms_per_1k_users"]["mean"] for b in bws]
        ys = [ms[arm]["beam"][b]["recall_at_k"]["mean"] * 100 for b in bws]
        ax1.plot(xs, ys, style, color=col, linewidth=1.6, markersize=5.2, label=label)
        if arm in ("MSL", "SmoothTrop_Anneal"):
            for b, xv, yv in zip(bws, xs, ys):
                if b in ("10", "50"):
                    dy = 6 if arm == "SmoothTrop_Anneal" else -11
                    dx = -6 if (arm == "SmoothTrop_Anneal" and b == "10") else 2
                    ax1.annotate(f"B={b}", (xv, yv), textcoords="offset points", xytext=(dx, dy), fontsize=7.2, color=col)

    ax1.set_xlabel("Decoding Latency (ms / 1k users, CUDA sync)")
    ax1.set_ylabel("Recall@10 (%)")
    ax1.set_title("(a) TIGER-Scale (d=256, L=4) Pareto Curve")
    ax1.set_xlim(28, 78)
    ax1.set_ylim(1.9, 4.35)
    ax1.legend(loc="lower right", frameon=False, fontsize=7.3)

    # Right: (tau_tok, tau_score) Mechanism Isolation + Inference-Only + Hard Train (3 seeds)
    iso_arms = [
        ("Iso_10_10_Eval10", "LML\n(1.0,1.0)"),
        ("LML_InfHard", "Inf-Only\n(1→Hard)"),
        ("Iso_10_020", "Loss-Only\n(1.0,0.2)"),
        ("Iso_020_10", "Tok-Only\n(0.2,1.0)"),
        ("Hard_Train", "Hard\n(0, 1.0)"),
        ("SmoothTrop_020", "TropGR\n(0.2,0.2)"),
    ]
    labels = [lbl for _, lbl in iso_arms]
    r10_vals = [ab[k]["beam"]["10"]["recall_at_k"]["mean"] * 100 for k, _ in iso_arms]
    niche_vals = [ab[k]["beam"]["10"]["niche_recall"]["mean"] * 100 for k, _ in iso_arms]
    x3 = np.arange(len(labels))
    w = 0.36
    ax2.bar(x3 - w / 2, r10_vals, width=w, color="#3b82f6", label="Overall R@10 (%)")
    ax2.bar(x3 + w / 2, niche_vals, width=w, color="#10b981", label="Niche Cluster R@10 (%)")
    ax2.set_xticks(x3)
    ax2.set_xticklabels(labels, fontsize=7.4)
    ax2.set_ylabel("Recall@10 (%)")
    ax2.set_ylim(0, 6.2)
    ax2.set_title(r"(b) $(\tau_{\mathrm{tok}}, \tau_{\mathrm{score}})$ Mechanism Isolation (3 seeds)")
    ax2.legend(loc="upper left", frameon=False, fontsize=7.6)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_pareto_ablation.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig2_pareto_ablation.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def make_fig3():
    """Fig 3: Multi-Dataset Cross-Bench Comparison (Amazon-MI, Pet K=64, Pet K=256 d=256, ML-1M)."""
    sm = json.loads((ROOT / "smooth_tropgr_summary.json").read_text())["datasets"]
    uni = json.loads((ROOT / "k256_unified_results.json").read_text())["main_summary"]

    fig, axes = plt.subplots(1, 4, figsize=(9.8, 2.7))
    colors = ["#94a3b8", "#64748b", "#f59e0b", "#2563eb"]
    short = ["MSL", "ItemCE", "OTM/Hard", "SmoothTrop"]

    # Panel 1, 2, 4 from smooth_tropgr_summary; Panel 3 from unified d=256 L=4
    panels = [
        ("Amazon-MI\n(K=16, L=3, d=128)", [sm["amazon_mi"]["arms"][a]["b10"] * 100 for a in ["MSL", "LML_ItemCE", "OTM_MaxHeap", "SmoothTrop_Anneal"]]),
        ("Amazon-Pet\n(K=64, L=3, d=128)", [sm["amazon_pet_k64"]["arms"][a]["b10"] * 100 for a in ["MSL", "LML_ItemCE", "OTM_MaxHeap", "SmoothTrop_Anneal"]]),
        ("Amazon-Pet\n(K=256, L=4, d=256)", [uni[a]["beam"]["10"]["recall_at_k"]["mean"] * 100 for a in ["MSL", "LML_ItemCE", "OTM_MaxHeap", "SmoothTrop_Anneal"]]),
        ("MovieLens-1M\n(K=16, L=3, d=128)", [sm["ml1m"][a]["b10"] * 100 for a in ["MSL", "LML_ItemCE_Full", "TropGR_Hard_Full", "SmoothTrop_Anneal"]]),
    ]

    for ax, (title, vals) in zip(axes, panels):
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
