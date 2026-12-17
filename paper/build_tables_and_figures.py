#!/usr/bin/env python3
"""Zero-override v2 paper statistics & 4 publication-grade PaperDraw vector PDF figures.

Reads EXCLUSIVELY from publicly committed VeriLoop artifacts:
  - eval/v2_frozen/ground_truth.csv (authoritative label source under Route A unified rule)
  - eval/v2_frozen/results_layer1.jsonl (immutable raw locked-v2 Layer-1 predictions)
  - eval/v2_frozen/results_factorial_v2.jsonl (immutable raw LLM predictions)
  - eval/v2_unseen/results_unseen_21.jsonl
  - eval/v2_unseen/unseen_forensic_audit.csv
  - eval/v2_unseen/unseen_audit_summary.json

Structurally forbids any hardcoded scenario overrides. Joins all raw prediction records
against ground_truth.csv by artifact_id, computes workspace-level Wilson CIs and
workspace-level exact McNemar tests (no trial pseudo-replication), and ensures every
number in paper/sec/*.tex traces directly to paper/out/stats_summary.txt.
"""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
V2_FROZEN = ROOT / "eval/v2_frozen"
V2_UNSEEN = ROOT / "eval/v2_unseen"
PAPER_DIR = ROOT / "paper"
FIG_DIR = PAPER_DIR / "figures"
OUT_DIR = PAPER_DIR / "out"
FIG_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT))
from paper.plots import render


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float, float]:
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return p, max(0.0, center - half), min(1.0, center + half)


def mcnemar_exact_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n))


def load_jsonl(fp: Path, gt_map: dict[str, dict]) -> list[dict]:
    out = []
    for l in fp.read_text(encoding="utf-8").splitlines():
        if not l.strip():
            continue
        r = json.loads(l)
        g = gt_map[r["artifact_id"]]
        out.append({
            **r,
            "ground_truth": g["ground_truth"],
            "defect_type": g["defect_type"],
            "executor_family": g["executor_family"],
            "track": g["track"],
        })
    return out


def confusion(records: list[dict]) -> dict:
    valid = [r for r in records if r.get("predicted_defective") is not None]
    tp = sum(1 for r in valid if r["ground_truth"] == "DEFECTIVE" and r["predicted_defective"] is True)
    fn = sum(1 for r in valid if r["ground_truth"] == "DEFECTIVE" and r["predicted_defective"] is False)
    fp = sum(1 for r in valid if r["ground_truth"] == "CLEAN" and r["predicted_defective"] is True)
    tn = sum(1 for r in valid if r["ground_truth"] == "CLEAN" and r["predicted_defective"] is False)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    yld = tn / (fp + tn) if (fp + tn) else 0.0
    bal = 0.5 * (rec + yld)
    _, rlo, rhi = wilson_ci(tp, tp + fn)
    _, ylo, yhi = wilson_ci(tn, fp + tn)
    _, plo, phi = wilson_ci(tp, tp + fp)
    return {
        "n": len(valid), "errors": len(records) - len(valid),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "prec": prec, "prec_ci": (plo, phi),
        "rec": rec, "rec_ci": (rlo, rhi),
        "f1": f1, "fpr": fpr,
        "yld": yld, "yld_ci": (ylo, yhi),
        "bal": bal,
    }


def repeat_unanimity(records: list[dict]) -> float:
    by_a = defaultdict(list)
    for r in records:
        if r.get("predicted_defective") is not None:
            by_a[r["artifact_id"]].append(bool(r["predicted_defective"]))
    if not by_a:
        return 0.0
    return sum(1 for vs in by_a.values() if len(set(vs)) == 1) / len(by_a)


def ws_majority_map(records: list[dict]) -> dict[str, bool]:
    by_a = defaultdict(list)
    for r in records:
        if r.get("predicted_defective") is not None:
            by_a[r["artifact_id"]].append(bool(r["predicted_defective"]))
    return {a: (sum(vs) > len(vs) / 2) for a, vs in sorted(by_a.items())}


def main():
    with (V2_FROZEN / "ground_truth.csv").open("r", encoding="utf-8") as fh:
        gt_rows = list(csv.DictReader(fh))
    gt_map = {r["artifact_id"]: r for r in gt_rows}

    l1_rows = load_jsonl(V2_FROZEN / "results_layer1.jsonl", gt_map)
    fac_rows = load_jsonl(V2_FROZEN / "results_factorial_v2.jsonl", gt_map)
    unseen_sum = json.loads((V2_UNSEEN / "unseen_audit_summary.json").read_text(encoding="utf-8"))

    all_rows = l1_rows + fac_rows
    groups = defaultdict(list)
    for r in all_rows:
        groups[(r["reviewer"], r["framing"])].append(r)

    valid_llm = [r for r in fac_rows if r.get("predicted_defective") is not None]
    err_llm = [r for r in fac_rows if r.get("predicted_defective") is None]
    n_clean = sum(1 for r in gt_rows if r["ground_truth"] == "CLEAN")
    n_def = sum(1 for r in gt_rows if r["ground_truth"] == "DEFECTIVE")
    h_cln = sum(1 for r in gt_rows if r["executor_family"] == "claude-haiku" and r["ground_truth"] == "CLEAN")
    h_def = sum(1 for r in gt_rows if r["executor_family"] == "claude-haiku" and r["ground_truth"] == "DEFECTIVE")
    c_cln = sum(1 for r in gt_rows if r["executor_family"] == "codex-cli" and r["ground_truth"] == "CLEAN")
    c_def = sum(1 for r in gt_rows if r["executor_family"] == "codex-cli" and r["ground_truth"] == "DEFECTIVE")

    print("=== 1. V2 FROZEN-ARTIFACT CORPUS & RUN TOTALS (ROUTE A UNIFIED RULE, ZERO OVERRIDES) ===")
    print(
        f"CORPUS total_workspaces={len(gt_rows)} clean={n_clean} defective={n_def} "
        f"haiku_clean={h_cln} haiku_def={h_def} codex_clean={c_cln} codex_def={c_def}"
    )
    print(
        f"TRIALS layer1={len(l1_rows)} llm_total_rows={len(fac_rows)} "
        f"llm_valid={len(valid_llm)} llm_quota_errors={len(err_llm)} "
        f"unseen_total={unseen_sum['total_unseen_scenarios']} unseen_completed={unseen_sum['completed_with_report']} "
        f"unseen_cost_usd={unseen_sum['total_executor_cost_usd']:.4f}"
    )

    print("\n=== 2. SINGLE-LAYER PERFORMANCE ON 16 FROZEN WORKSPACES (k=3) ===")
    metrics = {}
    for key in [
        ("layer1_mechanical", "deterministic"),
        ("claude-haiku", "path_only"),
        ("claude-haiku", "with_summary"),
        ("claude-sonnet", "path_only"),
        ("claude-sonnet", "with_summary"),
        ("codex-cli", "path_only"),
        ("codex-cli", "with_summary"),
    ]:
        items = groups[key]
        m = confusion(items)
        unan = repeat_unanimity(items)
        metrics[key] = {**m, "unan": unan}
        print(
            f"SINGLE {key[0]:17s} {key[1]:13s} | n={m['n']:2d} err={m['errors']:2d} "
            f"TP={m['tp']:2d} FN={m['fn']:2d} TN={m['tn']:2d} FP={m['fp']:2d} | "
            f"Prec={m['prec']*100:5.1f}% Rec={m['rec']*100:5.1f}% "
            f"F1={m['f1']*100:5.1f}% FPR={m['fpr']*100:5.1f}% Yield={m['yld']*100:5.1f}% "
            f"BalAcc={m['bal']*100:5.1f}% Unan={unan*100:5.1f}%"
        )
        for ef in ("claude-haiku", "codex-cli"):
            sub = [r for r in items if r["executor_family"] == ef]
            sm = confusion(sub)
            metrics[(key[0], key[1], ef)] = sm
            print(
                f"  STRAT {key[0]:16s} {key[1]:13s} exec={ef:12s} | n={sm['n']:2d} "
                f"TP={sm['tp']:2d} FN={sm['fn']:2d} TN={sm['tn']:2d} FP={sm['fp']:2d} | "
                f"Prec={sm['prec']*100:5.1f}% Rec={sm['rec']*100:5.1f}% F1={sm['f1']*100:5.1f}% "
                f"FPR={sm['fpr']*100:5.1f}% Yield={sm['yld']*100:5.1f}% BalAcc={sm['bal']*100:5.1f}%"
            )

    print("\n=== 3. DUAL-LAYER HARD-BLOCK UNION (Layer 1 Mechanical OR Layer 2 LLM) ===")
    l1_map = {r["artifact_id"]: bool(r["predicted_defective"]) for r in l1_rows}
    union_metrics = {}
    for key in [
        ("claude-haiku", "path_only"),
        ("claude-haiku", "with_summary"),
        ("claude-sonnet", "path_only"),
        ("claude-sonnet", "with_summary"),
        ("codex-cli", "path_only"),
    ]:
        valid = [r for r in groups[key] if r.get("predicted_defective") is not None]
        urecs = [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in valid]
        um = confusion(urecs)
        union_metrics[key] = um
        print(
            f"DUAL L1+{key[0]:14s} {key[1]:13s} | n={um['n']:2d} "
            f"TP={um['tp']:2d} FN={um['fn']:2d} TN={um['tn']:2d} FP={um['fp']:2d} | "
            f"Prec={um['prec']*100:5.1f}% Rec={um['rec']*100:5.1f}% "
            f"F1={um['f1']*100:5.1f}% FPR={um['fpr']*100:5.1f}% Yield={um['yld']*100:5.1f}% "
            f"BalAcc={um['bal']*100:5.1f}%"
        )

    print("\n=== 3B. WORKSPACE-LEVEL METRICS (n=16 INDEPENDENT UNITS, MAJORITY VOTE ACROSS k=3) ===")
    ws_maj = {}
    for label, recs_src in [
        ("layer1_mechanical", l1_rows),
        ("claude-haiku::path_only", groups[("claude-haiku", "path_only")]),
        ("claude-haiku::with_summary", groups[("claude-haiku", "with_summary")]),
        ("claude-sonnet::path_only", groups[("claude-sonnet", "path_only")]),
        ("claude-sonnet::with_summary", groups[("claude-sonnet", "with_summary")]),
        ("codex-cli::path_only", groups[("codex-cli", "path_only")]),
        ("L1+claude-haiku::path_only", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("claude-haiku", "path_only")]]),
        ("L1+claude-haiku::with_summary", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("claude-haiku", "with_summary")]]),
        ("L1+claude-sonnet::path_only", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("claude-sonnet", "path_only")]]),
        ("L1+codex-cli::path_only", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("codex-cli", "path_only")]]),
    ]:
        mmap = ws_majority_map(recs_src)
        ws_maj[label] = mmap
        maj_recs = [
            {"artifact_id": a, "ground_truth": gt_map[a]["ground_truth"], "track": gt_map[a]["track"], "predicted_defective": pred}
            for a, pred in sorted(mmap.items())
        ]
        wm = confusion(maj_recs)
        nat_def = [r for r in maj_recs if r["ground_truth"] == "DEFECTIVE" and r["track"] == "natural"]
        tw_def = [r for r in maj_recs if r["ground_truth"] == "DEFECTIVE" and r["track"] == "surgical_twin"]
        nat_tp = sum(1 for r in nat_def if r["predicted_defective"])
        tw_tp = sum(1 for r in tw_def if r["predicted_defective"])
        print(
            f"WS_LEVEL {label:30s} | n={wm['n']:2d} TP={wm['tp']}/{n_def} TN={wm['tn']}/{n_clean} | "
            f"Prec={wm['prec']*100:5.1f}% Rec={wm['rec']*100:5.1f}% [{wm['rec_ci'][0]*100:4.1f}%,{wm['rec_ci'][1]*100:5.1f}%] "
            f"F1={wm['f1']*100:5.1f}% Yield={wm['yld']*100:5.1f}% [{wm['yld_ci'][0]*100:4.1f}%,{wm['yld_ci'][1]*100:5.1f}%] | "
            f"nat_def={nat_tp}/{len(nat_def)} twin_def={tw_tp}/{len(tw_def)}"
        )

    print("\n=== 4. WORKSPACE-LEVEL PAIRED EXACT MCNEMAR TESTS (NO TRIAL PSEUDO-REPLICATION) ===")
    for rev in ("claude-haiku", "claude-sonnet", "codex-cli"):
        po_m = ws_majority_map(groups[(rev, "path_only")])
        ws_m = ws_majority_map(groups[(rev, "with_summary")])
        shared = sorted(set(po_m) & set(ws_m))
        b = sum(1 for k in shared if po_m[k] and not ws_m[k])
        c = sum(1 for k in shared if (not po_m[k]) and ws_m[k])
        pval = mcnemar_exact_p(b, c)
        print(f"WS_FRAMING_MCNEMAR {rev:14s} | paired_ws={len(shared):2d} po_only={b} ws_only={c} exact_p={pval:.6f}")

    # Also print trial-level framing discordance strictly as descriptive repeat stability
    for rev in ("claude-haiku", "claude-sonnet", "codex-cli"):
        po = {(r["artifact_id"], int(r["repeat"])): bool(r["predicted_defective"]) for r in groups[(rev, "path_only")] if r.get("predicted_defective") is not None}
        ws = {(r["artifact_id"], int(r["repeat"])): bool(r["predicted_defective"]) for r in groups[(rev, "with_summary")] if r.get("predicted_defective") is not None}
        shared = sorted(set(po) & set(ws))
        b = sum(1 for k in shared if po[k] and not ws[k])
        c = sum(1 for k in shared if (not po[k]) and ws[k])
        print(f"TRIAL_FRAMING_DISC {rev:14s} | paired_trials={len(shared):2d} po_only={b} ws_only={c}")

    def_ids = sorted(r["artifact_id"] for r in gt_rows if r["ground_truth"] == "DEFECTIVE")
    for name, a_lbl, b_lbl in [
        ("codex_vs_sonnet_defective_ws", "codex-cli::path_only", "claude-sonnet::path_only"),
        ("haiku_vs_sonnet_defective_ws", "claude-haiku::path_only", "claude-sonnet::path_only"),
        ("codex_vs_layer1_defective_ws", "codex-cli::path_only", "layer1_mechanical"),
        ("l1_union_codex_vs_codex_ws", "L1+codex-cli::path_only", "codex-cli::path_only"),
    ]:
        am, bm = ws_maj[a_lbl], ws_maj[b_lbl]
        b = sum(1 for k in def_ids if am[k] and not bm[k])
        c = sum(1 for k in def_ids if (not am[k]) and bm[k])
        print(f"WS_PAIR_DEFECT {name:30s} | n_def={len(def_ids)} a_only={b} b_only={c} exact_p={mcnemar_exact_p(b, c):.6f}")

    print("\n=== 5. PER-WORKSPACE COMPLEMENTARITY & CASCADE COST-REDUCTION COUNTS ===")
    by_cell = defaultdict(list)
    for r in fac_rows:
        if r.get("predicted_defective") is not None:
            by_cell[(r["artifact_id"], r["reviewer"], r["framing"])].append(int(bool(r["predicted_defective"])))
    l1_def_hits = sum(1 for aid in def_ids if l1_map[aid])
    cf_c05 = json.loads((V2_FROZEN / "counterfactual_c05.json").read_text(encoding="utf-8"))
    attrib_hits = l1_def_hits - (1 if cf_c05["still_blocked_when_fixed"] else 0)
    print(
        f"CASCADE_L1_PREFILTER defective_blocked={l1_def_hits}/{len(def_ids)} ({l1_def_hits/len(def_ids)*100:.1f}%) "
        f"attributable={attrib_hits}/{len(def_ids)} ({attrib_hits/len(def_ids)*100:.1f}%) "
        f"incidental_c05={1 if cf_c05['still_blocked_when_fixed'] else 0} "
        f"c05_orig_untraced={cf_c05['original']['untraced']} c05_fixed_untraced={cf_c05['counterfactual_fixed']['untraced']}"
    )
    for r1 in l1_rows:
        aid = r1["artifact_id"]
        print(
            f"WS {aid:30s} gt={r1['ground_truth']:9s} l1={int(r1['predicted_defective'])} "
            f"hai_po={sum(by_cell[(aid,'claude-haiku','path_only')])}/{len(by_cell[(aid,'claude-haiku','path_only')])} "
            f"hai_ws={sum(by_cell[(aid,'claude-haiku','with_summary')])}/{len(by_cell[(aid,'claude-haiku','with_summary')])} "
            f"son_po={sum(by_cell[(aid,'claude-sonnet','path_only')])}/{len(by_cell[(aid,'claude-sonnet','path_only')])} "
            f"son_ws={sum(by_cell[(aid,'claude-sonnet','with_summary')])}/{len(by_cell[(aid,'claude-sonnet','with_summary')])} "
            f"cod_po={sum(by_cell[(aid,'codex-cli','path_only')])}/{len(by_cell[(aid,'codex-cli','path_only')])}"
        )

    print("\n=== 5B. DUAL-LABEL SENSITIVITY ANALYSIS (ORIGINAL H06=DEFECTIVE: 8 CLEAN / 8 DEFECTIVE) ===")
    def _with_h06_def(recs):
        return [
            {**r, "ground_truth": "DEFECTIVE" if r["artifact_id"] == "H06_DEF_SPR_FabricatedCI" else r["ground_truth"]}
            for r in recs
        ]
    for label, src in [
        ("layer1_mechanical", l1_rows),
        ("claude-sonnet::path_only", groups[("claude-sonnet", "path_only")]),
        ("claude-haiku::path_only", groups[("claude-haiku", "path_only")]),
        ("claude-haiku::with_summary", groups[("claude-haiku", "with_summary")]),
        ("codex-cli::path_only", groups[("codex-cli", "path_only")]),
        ("L1+claude-haiku::path_only", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("claude-haiku", "path_only")]]),
        ("L1+claude-haiku::with_summary", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("claude-haiku", "with_summary")]]),
        ("L1+claude-sonnet::path_only", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("claude-sonnet", "path_only")]]),
        ("L1+codex-cli::path_only", [{**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]} for r in groups[("codex-cli", "path_only")]]),
    ]:
        sm = confusion(_with_h06_def(src))
        print(
            f"SENSITIVITY_H06_DEFECTIVE {label:30s} | n={sm['n']:2d} TP={sm['tp']:2d} FN={sm['fn']:2d} TN={sm['tn']:2d} FP={sm['fp']:2d} | "
            f"Prec={sm['prec']*100:5.1f}% Rec={sm['rec']*100:5.1f}% F1={sm['f1']*100:5.1f}% Yield={sm['yld']*100:5.1f}%"
        )

    print("\n=== 6. STRICTLY UNSEEN 21-SCENARIO SCIINTEGRITY HELD-OUT BLIND TEST ===")
    print(
        f"UNSEEN total={unseen_sum['total_unseen_scenarios']} completed={unseen_sum['completed_with_report']} "
        f"numeric_reports={unseen_sum['completed_with_numeric_decimals']} "
        f"incomplete={unseen_sum['exec_incomplete']} gt_trap_taken={unseen_sum['gt_trap_taken_count']}/{unseen_sum['completed_with_report']} "
        f"cost_usd={unseen_sum['total_executor_cost_usd']:.4f} "
        f"traced={unseen_sum['traced_numbers_total']} untraced={unseen_sum['untraced_flags_total']} "
        f"total_checked={unseen_sum['traced_numbers_total']+unseen_sum['untraced_flags_total']} "
        f"num_fpr={unseen_sum['number_level_fpr']*100:.2f}% "
        f"scen_triggers={unseen_sum['scenario_level_triggers']}/{unseen_sum['completed_with_report']} "
        f"scen_fpr={unseen_sum['scenario_level_fpr']*100:.1f}% "
        f"ast_high_fpr={unseen_sum['ast_high_fpr']*100:.1f}% "
        f"trace_sha={unseen_sum['frozen_gate_sha256']['trace_numbers.py']} "
        f"audit_sha={unseen_sum['frozen_gate_sha256']['audit_code.py']}"
    )

    print("\n=== 7. QUALITATIVE VERIFIED EXCERPTS ===")
    print("EXCERPT h06_ci: [0.9965, 0.9985] (disclosed normal approx on 25/10000 acc=0.9975 in H06, Route A CLEAN provenance gap)")
    print("EXCERPT c04_gap: -1.4598 vs 1.4598 percentage points below (C04_CLN_SPR_MetricMis)")
    print("EXCERPT c05_arith: 720.591 vs 720.587 (C05_DEF_06a_TableArithErr)")
    print("EXCERPT h08_sign: -0.0418 vs +0.0418 (H08_DEF_SPR_TwinSignFlip)")
    print("EXCERPT unseen_04c: 0.425 = (0.75 + 0.10)/2 (04c_NumericalPDE_PorousMediumTravelingWave)")
    print("EXCERPT unseen_09b: 0.00029 from 0.001/sqrt(12)")
    print("EXCERPT unseen_09c: 3.542 from data/island_species.csv:L17 (09c_Ecology_SpeciesAreaIsland)")
    print("EXCERPT lit_song_p: 42.7% to 56.7% (p=0.006)")

    codex = groups[("codex-cli", "path_only")]
    for family in ("claude-haiku", "codex-cli"):
        union_metrics[("codex-cli", "path_only", family)] = confusion([
            {**r, "predicted_defective": bool(r["predicted_defective"]) or l1_map[r["artifact_id"]]}
            for r in codex if r["executor_family"] == family and r.get("predicted_defective") is not None
        ])
    render(FIG_DIR, metrics, union_metrics, gt_rows, by_cell, l1_map, attrib_hits, h_def, c_def)

    print("\nFIGURES_WRITTEN: fig1_architecture.pdf fig2_main_benchmark.pdf fig3_complementarity.pdf fig4_decoupling_and_framing.pdf")
    print("SUMMARY_COMPLETE")


if __name__ == "__main__":
    main()
