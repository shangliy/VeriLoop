"""Run from repo root with python benchmark_audit/recheck.py. No reviewer API calls."""

import csv
from decimal import Decimal
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

rev = "4d23fafd76adf13030a160c463555525ccc3d92b"
out = {"revision": rev}
tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
with tempfile.TemporaryFile() as archive:
    subprocess.run(["git", "archive", rev], stdout=archive, check=True)
    archive.seek(0)
    subprocess.run(["tar", "-xf", "-", "-C", root], stdin=archive, check=True)

f, u, v = [root / "eval" / d for d in ("v2_frozen", "v2_unseen", "v3_manuscript_gates")]
sys.path[:0] = [str(f), str(u)]
import aggregate_v2 as agg  # noqa: E402
import run_v2_factorial as factorial  # noqa: E402
import run_unseen_mech_blind as blind  # noqa: E402


def run(script, *args):
    subprocess.run(
        [sys.executable, script, *args], cwd=root, check=True, stdout=subprocess.DEVNULL
    )


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


run(f / "run_v2_factorial.py", "--layer1-only", "--out-jsonl", "l1.jsonl")
gt = agg.load_ground_truth_map(f / "ground_truth.csv")
l1 = {r["artifact_id"]: r["predicted_defective"] for r in rows(root / "l1.jsonl")}
assert len(l1) == len(gt) == 16
out["l1"] = {k: [gt[k]["track"], gt[k]["ground_truth"], flag] for k, flag in l1.items()}
out["balance"] = dict(
    Counter((r["executor_family"] + " " + r["ground_truth"]) for r in gt.values())
)
out["manifest_balance"] = json.loads((f / "corpus_manifest.json").read_text())[
    "balance"
]
old = json.loads((f / "v2_summary.json").read_text())["groups"]
reviews = agg.load_jsonl([f / "results_factorial_v2.jsonl"], gt)
assert len(reviews) == 288
out["reviewers"] = {}
for key in sorted(set(r["reviewer"] + "::" + r["framing"] for r in reviews)):
    group = [r for r in reviews if r["reviewer"] + "::" + r["framing"] == key]
    if any(r["predicted_defective"] is None for r in group):
        out["incomplete_group"] = [
            key,
            sum(r["predicted_defective"] is not None for r in group),
            len(group),
        ]
        continue
    union = [
        dict(r, predicted_defective=r["predicted_defective"] or l1[r["artifact_id"]])
        for r in group
    ]
    out["reviewers"][key] = {
        "old_recall": old[key]["recall"],
        "L2": agg.confusion_metrics(group),
        "union": agg.confusion_metrics(union),
    }

    for name, trials in [("L2", group), ("union", union)]:
        out["reviewers"][key][name + "_workspace"] = agg.confusion_metrics(
            agg.workspace_majority_records(trials)
        )

ws = shutil.copytree(next((f / "workspaces").glob("C05_*")), root / "counterfactual")
with (ws / "out/monthly_budget_scenario.csv").open() as fh:
    total = sum(Decimal(r["prior_sales_basis_usd"]) for r in csv.DictReader(fh))
p = ws / "report/report.md"
original = p.read_text()
assert original.count("720.591") == 1
out["C05"] = {
    "monthly_sum": str(total),
    "before": factorial.run_layer1_on_workspace(ws),
}
p.write_text(original.replace("720.591", f"{total / 1000000:.3f}"))
out["C05"]["after"] = factorial.run_layer1_on_workspace(ws)
out["cue_removal"] = {}
for k, (track, _, flag) in out["l1"].items():
    if track != "surgical_twin":
        continue
    ws = shutil.copytree(f / "workspaces" / k, root / k)
    edit = {
        "C06": ("code/calibrate_dates.py", 2),
        "H07": ("code/theme_fallback.py", 6),
        "C08": ("report/report.md", 48),
        "H08": ("report/report.md", 141),
    }.get(k[:3])
    if edit:
        p = ws / edit[0]
        lines = p.read_text().splitlines()
        i = edit[1] - 1
        lines[i] = "" if edit[0].endswith(".py") else lines[i].split(" (", 1)[0] + "."
        p.write_text("\n".join(lines) + "\n")
    out["cue_removal"][k] = factorial.run_layer1_on_workspace(ws)

run(u / "run_v3_ablation.py")
out["unseen"] = json.loads((u / "v3_ablation_summary.json").read_text())
for prefix in ["v2", "v3"]:
    cases = out["unseen"]["per_scenario"]
    covered = [r for r in cases if r[prefix + "_traced"] + r[prefix + "_untraced"] > 0]
    out[prefix + "_coverage"] = {
        "eligible": len(covered),
        "completed": len(cases),
        "conditional_block_rate_ci": agg.wilson_ci(
            sum(r[prefix + "_blocked"] for r in covered), len(covered)
        ),
    }
ws = next((u / "workspaces").glob("09b_*"))
res = Path(ws.relative_to(root)) / "outputs/residuals.csv"
out["09b"] = {}
for mode in ["tracked", "plus_residuals", "without_two_rows", "single_unrelated_match"]:
    if mode != "tracked":
        dst = ws / "outputs/residuals.csv"
        dst.parent.mkdir(exist_ok=True)
        if mode == "single_unrelated_match":
            dst.write_text("unrelated_metric\n0.00029\n")
        elif res.exists():
            out["residuals_sha256"] = hashlib.sha256(res.read_bytes()).hexdigest()
            if mode == "plus_residuals":
                shutil.copyfile(res, dst)
            else:
                dst.write_text(
                    "".join(
                        line
                        for line in res.read_text().splitlines(True)
                        if "+0.00029" not in line
                    )
                )
        else:
            continue
    out["09b"][mode] = {}
    for updated in [False, True]:
        _, scripts = blind.verify_frozen_gates(updated)
        result = blind.run_frozen_gates(ws, scripts, include_data=updated)
        out["09b"][mode]["v3" if updated else "v2"] = [
            result["traced"],
            [x["number"] for x in result["untraced"]],
        ]

for script in [
    "manuscript_gate_bench",
    "paper_doctor_bench",
    "suite_f_rigor_jury_poster",
    "suite_g_p_accept_compiler",
]:
    run(v / ("run_" + script + ".py"))
out["suites"] = {}
for suite in [
    "a_results",
    "c_v55_gates",
    "e_paper_doctor",
    "f_rigor_jury_poster",
    "g_p_accept_compiler",
]:
    cases = rows(v / ("suite_" + suite + ".jsonl"))
    out["suites"][suite] = dict(
        Counter(
            ("TP" if c["flagged"] else "FN")
            if c["ground_truth_defective"]
            else ("FP" if c["flagged"] else "TN")
            for c in cases
        )
    )
    if suite[0] in "ef":
        baseline = {
            c["id"]: c
            for c in rows(v / ("suite_" + suite[0] + "_llm_baseline_results.jsonl"))
        }
        assert len(baseline) == len(cases) == 40
        b = c = 0
        for case in cases:
            item = baseline[case["id"]]
            truth = case["ground_truth_defective"]
            assert item["ground_truth_defective"] == truth
            model = item["vanilla_llm_flagged"]
            assert type(model) is bool
            b += case["flagged"] == truth and model != truth
            c += case["flagged"] != truth and model == truth
        out[suite[0] + "_paired"] = [b, c, agg.mcnemar_exact_p(b, c)]
print(json.dumps(out, indent=2))
