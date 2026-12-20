"""Compute exact derived delta log (orig_mia_gap & per-level sibling NLL shifts) from raw test summaries."""

import json
from pathlib import Path
import numpy as np

OUT = Path(__file__).resolve().parents[1] / "out"
deltas = {}
for ds in ("ml1m", "amazon_mi"):
    summ = json.loads((OUT / f"{ds}_test_summary.json").read_text())
    orig_mia = summ["Original"]["mia_auc"]["mean"]
    ret_mia = summ["Retrain"]["mia_auc"]["mean"]
    orig_lvl = np.array(summ["Original"]["sib_lvl_nll"], dtype=float)
    lvl_deltas = {}
    for m, agg in summ.items():
        cur = np.array(agg["sib_lvl_nll"], dtype=float)
        diff = cur - orig_lvl
        lvl_deltas[m] = [f"{x:+.3f}" for x in diff]
    deltas[ds] = {
        "orig_mia_gap": round(abs(orig_mia - ret_mia), 4),
        "sib_lvl_nll_delta_vs_orig": lvl_deltas,
    }
(OUT / "derived_deltas.json").write_text(json.dumps(deltas, indent=2) + "\n")
print("Wrote", OUT / "derived_deltas.json")
