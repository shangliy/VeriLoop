"""Plot paired uncertainty and the implied composition sensitivity."""

import json
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from analyze import HERE

plt.rcParams.update(
    {
        "font.size": 8,
        "pdf.fonttype": 42,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#999999",
    }
)
data = json.loads((HERE / "results.json").read_text())
extra = json.loads((HERE / "sensitivity.json").read_text())
fig, (ax, bx) = plt.subplots(
    1, 2, figsize=(430 / 72, 2.1), layout="constrained", gridspec_kw={"wspace": 0.09}
)
for a in ax, bx:
    a.tick_params(length=0, pad=5)
    a.set_axisbelow(True)
for j, (name, color, marker) in enumerate(
    [("test", "#006994", "o"), ("train", "#b54912", "s")]
):
    s = data[name]
    for y, d in enumerate(
        [s["multi"]["hit"]["delta"], extra[name]["single"], s["all"]["hit"]["delta"]]
    ):
        m, lo, hi = np.array(d) * 100
        ax.errorbar(
            m,
            y + 0.12 - j * 0.24,
            xerr=[[m - lo], [hi - m]],
            fmt=marker,
            capsize=3,
            color=color,
            ms=5,
            lw=1.6,
        )
    x = np.array([0, 1])
    vals = 100 * np.array([extra[name]["single"][0], s["multi"]["hit"]["delta"][0]])
    bx.plot(x * 100, vals, color=color, lw=1.8, ls=["-", "--"][j], label=name.title())
    bx.plot(extra[name]["threshold"] * 100, 0, marker, color=color)
    p = s["multi"]["n"] / s["all"]["n"]
    bx.plot(p * 100, np.interp(p, x, vals), marker, mfc="white", mec=color, mew=1.5)
ax.axvline(0, color="#888888", lw=1, zorder=0)
ax.set(
    yticks=[0, 1, 2],
    yticklabels=["Multi", "Single available", "All"],
    ylim=(-0.45, 2.45),
    xlim=(-11, 11),
    xlabel="Completion difference (pp)",
)
bx.set(xlim=(0, 100), ylim=(-9, 7), xlabel="Multi share (%)", ylabel="Difference (pp)")
bx.axhline(0, color="#888888", lw=1, zorder=0)
bx.legend(frameon=False, loc="upper left", borderaxespad=0.1)
fig.savefig(HERE / "mixture.pdf")
