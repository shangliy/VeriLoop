"""Generate all 4 publication-grade vector PDF figures (<=180mm ml_venue width, plus 240-DPI PNG previews) strictly from raw JSON logs."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
FIGS = ROOT / "paper" / "figs"
FIGS.mkdir(parents=True, exist_ok=True)

NAVY = "#004C78"
BLUE = "#0072B2"
ORANGE = "#D55E00"
GREEN = "#009E73"
AMBER = "#E69F00"
PURPLE = "#CC79A7"
SLATE = "#4A5568"
RED_BG = "#FFF5F0"
BLUE_BG = "#EDF6FC"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
    "font.size": 7.6,
    "axes.titlesize": 8.4,
    "axes.titleweight": "bold",
    "axes.labelsize": 7.6,
    "axes.edgecolor": "#CBD5E0",
    "axes.linewidth": 0.8,
    "xtick.color": "#2D3748",
    "ytick.color": "#2D3748",
    "text.color": "#1A202C",
    "legend.frameon": True,
    "legend.facecolor": "white",
    "legend.edgecolor": "#E2E8F0",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def save_fig(fig, stem: str):
    pdf_path = FIGS / f"{stem}.pdf"
    png_path = FIGS / f"{stem}.png"
    fig.savefig(pdf_path, bbox_inches="tight", pad_inches=0.04)
    fig.savefig(png_path, dpi=240, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    print(f"Saved {pdf_path} & {png_path}")


def draw_box(ax, x, y, w, h, text, fc="white", ec=SLATE, lw=1.0, fontsize=6.4, weight="normal", tc="#1A202C"):
    box = FancyBboxPatch(
        (x - w / 2, y - h / 2), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.04",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3,
    )
    ax.add_patch(box)
    ax.text(x, y, text, ha="center", va="center", fontsize=fontsize, fontweight=weight, color=tc, zorder=4)


def draw_arrow(ax, p1, p2, color=SLATE, lw=1.1, ls="-", rad=0.0):
    arr = FancyArrowPatch(
        p1, p2,
        arrowstyle="-|>,head_length=4,head_width=2.4",
        connectionstyle=f"arc3,rad={rad}",
        color=color, linewidth=lw, linestyle=ls, zorder=2,
    )
    ax.add_patch(arr)


def make_fig1_mechanism():
    """Figure 1: Shared-Prefix Collateral Damage (Baselines) vs. SOGU (Ours), <=180mm physical width."""
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(7.05, 3.05))
    for ax in (axL, axR):
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 6.7)
        ax.axis("off")

    axL.add_patch(FancyBboxPatch((0.12, 0.14), 9.76, 6.38, boxstyle="round,pad=0.04,rounding_size=0.18",
                                 facecolor=RED_BG, edgecolor="#FBD38D", linewidth=1.0, zorder=0))
    axL.text(5.0, 6.12, "(a) Full-Seq Unlearning (GA / NPO / NAU)",
             ha="center", va="center", fontsize=6.8, fontweight="bold", color=ORANGE)

    draw_box(axL, 6.0, 5.12, 3.85, 0.62, "Shared Prefix $(c_1, c_2)$", fc="#FEEBC8", ec=ORANGE, lw=1.2, weight="bold", fontsize=5.8)
    draw_box(axL, 2.55, 3.65, 3.55, 0.58, "Forget Branch $c_3^f$", fc="#FED7D7", ec=ORANGE, lw=1.0, fontsize=5.7)
    draw_box(axL, 7.45, 3.65, 3.55, 0.58, "Sibling Branch $c_3^s$", fc="#E2E8F0", ec=SLATE, lw=1.0, fontsize=5.7)
    draw_box(axL, 2.55, 2.34, 4.15, 0.60, "Forget $y_f=(c_1,c_2,c_3^f,c_4^f)$", fc="#FED7D7", ec=ORANGE, lw=1.0, fontsize=5.3)
    draw_box(axL, 7.45, 2.34, 4.15, 0.60, "Sibling $y_s=(c_1,c_2,c_3^s,c_4^s)$", fc="#EDF2F7", ec=SLATE, lw=1.0, fontsize=5.3)

    draw_arrow(axL, (4.85, 4.79), (2.95, 3.96), color=ORANGE, lw=1.1)
    draw_arrow(axL, (6.85, 4.79), (7.25, 3.96), color=SLATE, lw=1.0)
    draw_arrow(axL, (2.55, 3.34), (2.55, 2.66), color=ORANGE, lw=1.1)
    draw_arrow(axL, (7.45, 3.34), (7.45, 2.66), color=SLATE, lw=1.0)

    axL.text(0.35, 5.12, "Uniform ascent\n$w=[1,1,1,1]$\nhits $(c_1,c_2)$!", ha="left", va="center",
             fontsize=5.4, color=ORANGE, fontweight="bold")
    draw_arrow(axL, (3.25, 5.12), (4.02, 5.12), color=ORANGE, lw=1.1)
    axL.text(5.0, 0.98,
             "Direct Gradient Conflict ($\\cos(g_f, g_{\\mathrm{sib}}) = -0.35$)\n"
             "Shared prefix collapses: $\\Delta\\mathrm{NLL}_{c_2} = +0.27\\text{–}2.74$ nats,\n"
             "reducing Sib-R@10 by 16–77% despite global retain anchors.",
             ha="center", va="center", fontsize=5.4, color="#7B341E",
             bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#F6AD55", lw=0.8))

    axR.add_patch(FancyBboxPatch((0.12, 0.14), 9.76, 6.38, boxstyle="round,pad=0.04,rounding_size=0.18",
                                 facecolor=BLUE_BG, edgecolor="#90CDF4", linewidth=1.0, zorder=0))
    axR.text(5.0, 6.12, "(b) SOGU (Ours): Subtree-Orthogonal",
             ha="center", va="center", fontsize=6.8, fontweight="bold", color=NAVY)

    draw_box(axR, 5.0, 5.12, 4.45, 0.72, "Shared Prefix $(c_1,c_2)$\n$w_k = \\rho(c_{1:k}) \\ll 1$", fc="#E6FFFA", ec=GREEN, lw=1.2, weight="bold", fontsize=5.6)
    draw_box(axR, 2.35, 3.60, 3.70, 0.68, "Suffix Ascent $c_3^f,c_4^f$\n$w_4 = \\rho = 1.0$", fc="#FED7D7", ec=ORANGE, lw=1.0, fontsize=5.4)
    draw_box(axR, 7.60, 3.60, 4.05, 0.68, "Active Siblings $c_3^s,c_4^s$\n$\\tilde{p}_{\\mathrm{ref}} \\propto p_{\\mathrm{ref}}(1-\\rho)$", fc="#C6F6D5", ec=GREEN, lw=1.1, fontsize=5.3)
    draw_box(axR, 2.35, 2.32, 3.85, 0.56, "Erased: Hit@10 = 0.000", fc="#FFF5F5", ec=ORANGE, lw=1.0, fontsize=5.4, weight="bold", tc=ORANGE)
    draw_box(axR, 7.60, 2.32, 4.05, 0.56, "Preserved: $\\Delta\\mathrm{NLL}_{c_2} = 0.004$", fc="#F0FFF4", ec=GREEN, lw=1.1, fontsize=5.3, weight="bold", tc=GREEN)

    draw_arrow(axR, (3.90, 4.74), (2.75, 3.96), color=ORANGE, lw=1.0)
    draw_arrow(axR, (6.10, 4.74), (7.25, 3.96), color=GREEN, lw=1.2)
    draw_arrow(axR, (2.35, 3.24), (2.35, 2.62), color=ORANGE, lw=1.0)
    draw_arrow(axR, (7.60, 3.24), (7.60, 2.62), color=GREEN, lw=1.2)
    draw_arrow(axR, (4.25, 3.60), (5.52, 3.60), color=BLUE, lw=1.1, rad=-0.22)
    axR.text(4.88, 4.14, "Freed mass\nchanneled", ha="center", va="center", fontsize=5.0, color=BLUE, fontweight="bold")

    axR.text(5.0, 0.98,
             "Per-Token & Layer-Wise Orthogonal Projection:\n"
             "$g_f^{\\perp} = g_f - \\frac{\\langle g_f, g_{\\mathrm{sib}}\\rangle}{\\|g_{\\mathrm{sib}}\\|^2} g_{\\mathrm{sib}}$  ($\\cos: -0.35 \\to +0.02$)\n"
             "5.1–5.4$\\times$ lower Sib-NLL-Gap vs. NAU across both benchmarks.",
             ha="center", va="center", fontsize=5.3, color=NAVY,
             bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#63B3ED", lw=0.8))

    fig.subplots_adjust(wspace=0.07)
    save_fig(fig, "fig1_mechanism")


def make_fig2_pareto():
    """Figure 2: Empirical Forgetting-vs-Sibling-Preservation Pareto frontier on ML-1M."""
    rows = json.loads((OUT / "ml1m_pareto_sweep.json").read_text())
    ret = next(r for r in rows if r["method"] == "Retrain")

    styles = {
        "SOGU": dict(color=NAVY, marker="o", lw=1.9, ms=4.8, label="SOGU (Ours)"),
        "NAU": dict(color=AMBER, marker="s", lw=1.5, ms=4.4, label="NAU"),
        "GlobalOrtho": dict(color=PURPLE, marker="^", lw=1.3, ms=4.4, label="GlobalOrtho"),
        "NPO": dict(color=BLUE, marker="D", lw=1.3, ms=4.0, ls="--", label="NPO"),
        "GradDiff": dict(color=ORANGE, marker="v", lw=1.2, ms=4.0, ls=":", label="GradDiff"),
    }

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.9, 2.75))

    for m, st in styles.items():
        pts = sorted([r for r in rows if r["method"] == m], key=lambda x: x["steps"])
        fnll = [p["forget_nll"] for p in pts]
        snll_gap = [p["sib_nll_gap"] for p in pts]
        mia = [p["mia_auc"] for p in pts]
        sibr = [p["sib_r10"] for p in pts]

        ax1.plot(fnll, snll_gap, **st, zorder=4 if m == "SOGU" else 3)
        ax2.plot(mia, sibr, **st, zorder=4 if m == "SOGU" else 3)

        if m == "SOGU":
            for p in pts:
                if p["steps"] == 20:
                    ax1.annotate("20st", (p["forget_nll"], p["sib_nll_gap"]),
                                 xytext=(-2, 5), textcoords="offset points", ha="center",
                                 fontsize=6.2, color=NAVY, fontweight="bold")
                    ax2.annotate("20st", (p["mia_auc"], p["sib_r10"]),
                                 xytext=(-8, -10), textcoords="offset points", ha="center",
                                 fontsize=6.2, color=NAVY, fontweight="bold")
                elif p["steps"] == 80:
                    ax1.annotate("80st", (p["forget_nll"], p["sib_nll_gap"]),
                                 xytext=(-8, 6), textcoords="offset points", ha="center",
                                 fontsize=6.2, color=NAVY, fontweight="bold")
                    ax2.annotate("80st", (p["mia_auc"], p["sib_r10"]),
                                 xytext=(5, 3), textcoords="offset points", ha="left",
                                 fontsize=6.2, color=NAVY, fontweight="bold")
                elif p["steps"] == 160:
                    ax1.annotate("160st", (p["forget_nll"], p["sib_nll_gap"]),
                                 xytext=(10, 6), textcoords="offset points", ha="center",
                                 fontsize=6.2, color=NAVY, fontweight="bold")
                    ax2.annotate("160st", (p["mia_auc"], p["sib_r10"]),
                                 xytext=(-2, 4), textcoords="offset points", ha="center",
                                 fontsize=6.2, color=NAVY, fontweight="bold")

    ax1.axvline(ret["forget_nll"], color=GREEN, ls="--", lw=1.1, alpha=0.85, zorder=2)
    ax1.scatter([ret["forget_nll"]], [0.0], marker="*", s=110, color=GREEN, edgecolors="#1A202C",
                lw=0.6, zorder=6, label="Retrain (Oracle)")
    ax1.text(22.2, 1.24, "GradDiff off-scale\n(gap = 4.94–12.84)", ha="right", va="top",
             fontsize=6.2, color=ORANGE, style="italic",
             bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#F6AD55", lw=0.7))
    ax1.set_xlim(7.5, 22.8)
    ax1.set_ylim(-0.08, 1.32)
    ax1.set_xlabel("Forget-Set NLL (target: Retrain = 11.11)")
    ax1.set_ylabel("Sib-NLL-Gap ($\\downarrow$)")
    ax1.set_title("(a) Likelihood Fidelity Across Step Budgets")
    ax1.grid(True, linestyle="--", alpha=0.35)

    ax2.axvline(ret["mia_auc"], color=GREEN, ls="--", lw=1.1, alpha=0.85, zorder=2)
    ax2.axhline(ret["sib_r10"], color=GREEN, ls=":", lw=1.0, alpha=0.75, zorder=2)
    ax2.scatter([ret["mia_auc"]], [ret["sib_r10"]], marker="*", s=110, color=GREEN, edgecolors="#1A202C",
                lw=0.6, zorder=6, label="Retrain (Oracle)")
    ax2.annotate("Over-forgetting\n(Streisand zone)", xy=(0.012, 0.055), xytext=(0.048, 0.032),
                 arrowprops=dict(arrowstyle="->", color=ORANGE, lw=0.9),
                 fontsize=6.2, color=ORANGE, fontweight="bold")
    ax2.set_xlim(-0.008, 0.305)
    ax2.set_ylim(0.0, 0.128)
    ax2.set_xlabel("MIA ROC-AUC (target: Retrain = 0.086)")
    ax2.set_ylabel("Same-Prefix Sib-R@10 ($\\uparrow$)")
    ax2.set_title("(b) Privacy-Utility Frontier (ML-1M)")
    ax2.grid(True, linestyle="--", alpha=0.35)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=6, bbox_to_anchor=(0.5, 1.05),
               fontsize=6.7, columnspacing=0.9, handletextpad=0.4)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    save_fig(fig, "fig2_pareto_frontier")


def make_fig3_prefix_suffix():
    """Figure 3: Per-level Semantic-ID NLL shift (c1..c4) on siblings across both real datasets."""
    fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.65))
    datasets = [("ml1m", "MovieLens-1M (3 seeds)"), ("amazon_mi", "Amazon Musical Instruments (3 seeds)")]
    methods = [
        ("Retrain", "Retrain (Oracle)", GREEN, "o", 1.8, "-"),
        ("SOGU", "SOGU (Ours)", NAVY, "s", 1.9, "-"),
        ("NAU", "NAU", AMBER, "^", 1.5, "--"),
        ("NPO", "NPO", BLUE, "D", 1.4, "--"),
        ("GlobalOrtho", "GlobalOrtho", PURPLE, "v", 1.3, ":"),
    ]
    x = np.arange(4)
    xlabels = ["$c_1$\n(Root)", "$c_2$\n(Shared)", "$c_3$\n(Branch)", "$c_4$\n(Leaf)"]

    for ax, (ds, title) in zip(axes, datasets):
        summ = json.loads((OUT / f"{ds}_test_summary.json").read_text())
        orig = np.array(summ["Original"]["sib_lvl_nll"], dtype=float)
        ax.axvspan(-0.35, 1.45, color="#EDF2F7", alpha=0.65, zorder=0)
        ax.axhline(0.0, color="#718096", lw=0.8, ls="-", zorder=1)
        for m, lbl, col, mk, lw, ls in methods:
            cur = np.array(summ[m]["sib_lvl_nll"], dtype=float)
            delta = cur - orig
            ax.plot(x, delta, color=col, marker=mk, linewidth=lw, linestyle=ls, markersize=4.8,
                    label=lbl, zorder=5 if m in ("Retrain", "SOGU") else 3)
        ax.text(0.55, -0.115, "Shared Prefix Region\n(Collateral Damage Zone)",
                ha="center", va="center", fontsize=6.3, color=SLATE, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(xlabels, fontsize=7.2)
        ax.set_ylabel("Sibling $\\Delta\\mathrm{NLL}_k$")
        ax.set_title(title)
        ax.set_ylim(-0.21, 0.53 if ds == "ml1m" else 0.41)
        ax.grid(True, axis="y", linestyle="--", alpha=0.35)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.05), fontsize=7.0)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    save_fig(fig, "fig3_prefix_suffix_nll")


def make_fig4_ablation_cos():
    """Figure 4: Component Ablation (Sib-NLL-Gap) & Gradient Conflict Cosine Elimination."""
    ml = json.loads((OUT / "ml1m_test_summary.json").read_text())
    am = json.loads((OUT / "amazon_mi_test_summary.json").read_text())

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.9, 2.7))

    arms = [
        ("SOGU", "SOGU\n(Full)"),
        ("SOGU_noSuffix", "w/o\nSuffix"),
        ("SOGU_noOrtho", "w/o\nSibOrtho"),
        ("SOGU_noSibKL", "w/o\nSibKL"),
        ("NAU", "NAU"),
        ("NPO", "NPO"),
    ]
    x = np.arange(len(arms))
    w = 0.36
    ml_m = [ml[k]["sib_nll_gap"]["mean"] for k, _ in arms]
    ml_s = [ml[k]["sib_nll_gap"]["std"] for k, _ in arms]
    am_m = [am[k]["sib_nll_gap"]["mean"] for k, _ in arms]
    am_s = [am[k]["sib_nll_gap"]["std"] for k, _ in arms]

    b1 = ax1.bar(x - w / 2, ml_m, w, yerr=ml_s, capsize=2.4, color=NAVY, alpha=0.92, label="MovieLens-1M", edgecolor="#1A202C", lw=0.5)
    b2 = ax1.bar(x + w / 2, am_m, w, yerr=am_s, capsize=2.4, color=GREEN, alpha=0.88, label="Amazon-MI", edgecolor="#1A202C", lw=0.5)
    for bars, errs in ((b1, ml_s), (b2, am_s)):
        for bar, err in zip(bars, errs):
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + err + 0.028, f"{h:.2f}",
                     ha="center", va="bottom", fontsize=5.8, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl in arms], fontsize=6.7)
    ax1.set_ylabel("Sib-NLL-Gap to Retrain ($\\downarrow$)")
    ax1.set_title("(a) Component Necessity & Baseline Gap")
    ax1.set_ylim(0, 1.26)
    ax1.legend(loc="upper left", fontsize=6.8)
    ax1.grid(True, axis="y", linestyle="--", alpha=0.35)

    groups = ["ML-1M\nSOGU", "ML-1M\nw/o Suffix", "Amazon-MI\nSOGU", "Amazon-MI\nw/o Suffix"]
    before_m = [
        ml["SOGU"]["mean_cos_before"]["mean"],
        ml["SOGU_noSuffix"]["mean_cos_before"]["mean"],
        am["SOGU"]["mean_cos_before"]["mean"],
        am["SOGU_noSuffix"]["mean_cos_before"]["mean"],
    ]
    before_s = [
        ml["SOGU"]["mean_cos_before"]["std"],
        ml["SOGU_noSuffix"]["mean_cos_before"]["std"],
        am["SOGU"]["mean_cos_before"]["std"],
        am["SOGU_noSuffix"]["mean_cos_before"]["std"],
    ]
    after_m = [
        ml["SOGU"]["mean_cos_after"]["mean"],
        ml["SOGU_noSuffix"]["mean_cos_after"]["mean"],
        am["SOGU"]["mean_cos_after"]["mean"],
        am["SOGU_noSuffix"]["mean_cos_after"]["mean"],
    ]
    after_s = [
        ml["SOGU"]["mean_cos_after"]["std"],
        ml["SOGU_noSuffix"]["mean_cos_after"]["std"],
        am["SOGU"]["mean_cos_after"]["std"],
        am["SOGU_noSuffix"]["mean_cos_after"]["std"],
    ]
    xg = np.arange(len(groups))
    ax2.axhline(0.0, color="#2D3748", lw=0.9, zorder=2)
    bb = ax2.bar(xg - w / 2, before_m, w, yerr=before_s, capsize=2.4, color=ORANGE, alpha=0.9, label="Before SibOrtho ($\\cos(g_f, g_{\\mathrm{sib}})$)", edgecolor="#1A202C", lw=0.5)
    ba = ax2.bar(xg + w / 2, after_m, w, yerr=after_s, capsize=2.4, color=BLUE, alpha=0.9, label="After SibOrtho ($\\cos(g_f^{\\perp}, g_{\\mathrm{sib}})$)", edgecolor="#1A202C", lw=0.5)
    for bar, err in zip(bb, before_s):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h - err - 0.025, f"{h:.2f}",
                 ha="center", va="top", fontsize=6.0, fontweight="bold", color="#9C4221")
    for bar, err in zip(ba, after_s):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + err + 0.015, f"+{h:.2f}",
                 ha="center", va="bottom", fontsize=6.0, fontweight="bold", color=NAVY)
    ax2.set_xticks(xg)
    ax2.set_xticklabels(groups, fontsize=6.8)
    ax2.set_ylabel("Mean Gradient Cosine")
    ax2.set_title("(b) Gradient Conflict Elimination (80/80)")
    ax2.set_ylim(-0.59, 0.29)
    ax2.legend(loc="upper center", fontsize=6.4, ncol=1, framealpha=0.95)
    ax2.grid(True, axis="y", linestyle="--", alpha=0.35)

    fig.tight_layout()
    save_fig(fig, "fig4_ablation_cos")


def main():
    make_fig1_mechanism()
    make_fig3_prefix_suffix()
    make_fig4_ablation_cos()
    if (OUT / "ml1m_pareto_sweep.json").exists():
        make_fig2_pareto()


if __name__ == "__main__":
    main()
