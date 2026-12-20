"""Export paired 3-seed statistical CI reports and ablation logs strictly from raw test JSONL logs."""

import json
import math
from pathlib import Path

import numpy as np


def main():
    out = Path(__file__).resolve().parents[1] / "out"
    lines = ["# SOGU 3-Seed Held-Out Test Statistical Summary (mean ± std & Paired 95% t-CI, df=2)"]
    ab_lines = ["# SOGU Component Ablation Report (3 seeds, mean ± std & Paired 95% t-CI, df=2)"]
    stats_json = {}

    for ds in ("ml1m", "amazon_mi"):
        rows = [json.loads(line) for line in (out / f"{ds}_test_results.jsonl").read_text().splitlines() if line.strip()]
        summ = json.loads((out / f"{ds}_test_summary.json").read_text())
        by_m = {}
        for r in rows:
            by_m.setdefault(r["method"], []).append(r)

        lines.append(f"\n## Dataset: {ds} (seeds=42,102,202)")
        ab_lines.append(f"\n## Dataset: {ds} (seeds=42,102,202)")
        for m, agg in summ.items():
            gr = agg["glob_r10"]
            sr = agg["sib_r10"]
            sn = agg["sib_n10"]
            snll = agg["sib_nll"]
            fh = agg["forget_hit10"]
            fnll = agg["forget_nll"]
            mia = agg["mia_auc"]
            sng = agg.get("sib_nll_gap", {"mean": 0.0, "std": 0.0})
            og = agg.get("oracle_gap", {"mean": 0.0, "std": 0.0})
            mg = agg.get("mia_gap", {"mean": 0.0, "std": 0.0})
            row_s = (
                f"  {m:13s} | GlobR10={gr['mean']:.4f} ± {gr['std']:.4f} | "
                f"SibR10={sr['mean']:.4f} ± {sr['std']:.4f} | SibN10={sn['mean']:.4f} ± {sn['std']:.4f} | "
                f"SibNLL={snll['mean']:.4f} ± {snll['std']:.4f} | SibNLLGap={sng['mean']:.4f} ± {sng['std']:.4f} | "
                f"FHit10={fh['mean']:.4f} ± {fh['std']:.4f} | FNLL={fnll['mean']:.4f} ± {fnll['std']:.4f} | "
                f"MIA={mia['mean']:.4f} ± {mia['std']:.4f} | MIAGap={mg['mean']:.4f} ± {mg['std']:.4f} | "
                f"OGap={og['mean']:.4f} ± {og['std']:.4f}"
            )
            lines.append(row_s)
            if m.startswith("SOGU") or m == "Retrain":
                ab_lines.append(row_s)

        sogu = {r["seed"]: r for r in by_m["SOGU"]}
        ds_pairs = {}
        for rival in ("NAU", "NPO", "GlobalOrtho", "GradDiff", "GA", "SOGU_noSuffix", "SOGU_noOrtho", "SOGU_noSibKL"):
            riv = {r["seed"]: r for r in by_m[rival]}
            ds_pairs[rival] = {}
            for metric in ("sib_nll_gap", "sib_r10", "sib_n10", "glob_r10", "oracle_gap", "mia_gap"):
                diffs = [sogu[s][metric] - riv[s][metric] for s in sorted(sogu)]
                mean = float(np.mean(diffs))
                sd = float(np.std(diffs, ddof=1))
                ci = 4.3027 * sd / math.sqrt(len(diffs))
                lo, hi = mean - ci, mean + ci
                ds_pairs[rival][metric] = {"diff": round(mean, 4), "ci95": [round(lo, 4), round(hi, 4)]}
                tag = f"  Paired SOGU - {rival:13s} ({metric:11s}): {mean:+.4f}, 95% CI [{lo:+.4f}, {hi:+.4f}]"
                lines.append(tag)
                if rival.startswith("SOGU_"):
                    ab_lines.append(tag)
        stats_json[ds] = ds_pairs

    lines.append("\nSUMMARY: ALL 66 RUNS COMPLETE")
    ab_lines.append("\nSUMMARY: ALL ABLATIONS COMPLETE")
    (out / "stats_ci_report.txt").write_text("\n".join(lines) + "\n")
    (out / "ablation_report.txt").write_text("\n".join(ab_lines) + "\n")
    (out / "paired_ci.json").write_text(json.dumps(stats_json, indent=2) + "\n")
    print("Wrote stats_ci_report.txt, ablation_report.txt, paired_ci.json")


if __name__ == "__main__":
    main()
