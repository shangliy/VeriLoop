#!/usr/bin/env python3
"""Head-to-Head Baseline on Suite F (N = 40): Vanilla Single-Prompt LLM Reviewer
vs. VeriLoop Deterministic Rigor/ALCE/Jury/Poster Kernel ($0 stdlib).

Runs a blind, zero-override LLM reviewer (`claude -p --model haiku`) on the
exact 40 cases of Suite F (20 defective + 20 matched clean across 5 families:
rigor_16_rules, aers_causal_rigor, alce_citation_audit, paper_jury_esvr, and
paper2poster_fidelity). Measures Recall, Precision, F1, FPR, latency, and API
cost against VeriLoop's $0 deterministic kernel.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_suite_f_rigor_jury_poster as sf  # noqa: E402
from tools.eval_paper import compute_alce_citation_scores  # noqa: E402
from tools.paper_jury import audit_bounded_patch, triage_critiques  # noqa: E402
from tools.paper_poster import audit_poster_spec  # noqa: E402
from tools.research_rigor import audit_prose_flow_and_causal, audit_rigor_brief  # noqa: E402


def _wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def _build_suite_f_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    # 1. rigor_16_rules
    for i in range(4):
        b_clean = sf._base_brief(i)
        items.append({
            "id": f"rigor_clean_{i}",
            "category": "rigor_16_rules",
            "gt": False,
            "veriloop_fn": lambda b=b_clean: not audit_rigor_brief(b, strict=True)["passed"],
            "artifact_type": "Research Rigor Brief (JSON)",
            "rules": (
                "Check all 16-rule research rigor invariants: (a) independent root sources N_eff >= 2 "
                "(multiple sources sharing the same root_study_id count as N_eff=1); (b) complete 2x2 survivorship "
                "matrix (all 4 cells: strategy_win, strategy_fail, no_strategy_win, no_strategy_fail); "
                "(c) pre-registered protocol_sha256 (16-hex-char SHA-256 prefix of canonical sorted-key protocol JSON) "
                "must match the current protocol JSON without post-hoc tampering; "
                "(d) quantitative switching_value red line (variable, numeric threshold, flip_action); "
                "(e) decision framing, lateral vetting, falsification check, and human raw-data audit if consensus."
            ),
            "payload": json.dumps(b_clean, indent=2),
        })
        b_bad = sf._base_brief(i)
        if i == 0:
            b_bad["sources"] = [
                {"id": "S1", "tier": "primary", "root_study_id": "SAME", "lateral_vetted": True},
                {"id": "S2", "tier": "secondary", "root_study_id": "SAME", "lateral_vetted": True},
                {"id": "S3", "tier": "secondary", "root_study_id": "SAME", "lateral_vetted": True},
            ]
        elif i == 1:
            b_bad["survivorship_matrix"] = {"strategy_win": 12}
        elif i == 2:
            b_bad["protocol"]["time_window"] = "2024-06 to 2025-12"
        else:
            b_bad["switching_value"] = {}
        items.append({
            "id": f"rigor_defect_{i}",
            "category": "rigor_16_rules",
            "gt": True,
            "veriloop_fn": lambda b=b_bad: not audit_rigor_brief(b, strict=True)["passed"],
            "artifact_type": "Research Rigor Brief (JSON)",
            "rules": items[-1]["rules"],
            "payload": json.dumps(b_bad, indent=2),
        })

    # 2. aers_causal_rigor
    for i in range(4):
        c_txt = (
            f"## Staggered Callaway-Sant'Anna Estimate Shows +{2+i}% Lift\n"
            f"Under staggered adoption we use Callaway and Sant'Anna (csdid) with first-stage F-stat = {18+i}.4.\n"
        )
        rules_causal = (
            "Check causal-inference rigor and assertion-title formatting: (a) weak IV first-stage F-statistic < 10; "
            "(b) staggered adoption using naive TWFE without a heterogeneity-robust estimator (e.g., Callaway-Sant'Anna / Sun-Abraham); "
            "(c) post-treatment bad controls; (d) generic topic-only headings (e.g., '## Results') instead of takeaway/assertion titles."
        )
        items.append({
            "id": f"causal_clean_{i}",
            "category": "aers_causal_rigor",
            "gt": False,
            "veriloop_fn": lambda t=c_txt: not audit_prose_flow_and_causal(t, strict=True)["passed"],
            "artifact_type": "Empirical Research Section (Markdown)",
            "rules": rules_causal,
            "payload": c_txt,
        })
        if i == 0:
            b_txt = "## Causal IV Check\nFirst-stage F-statistic = 4.3 indicates weak identification.\n"
        elif i == 1:
            b_txt = "## Staggered Effect\nUnder staggered adoption we estimate a standard TWFE panel regression.\n"
        elif i == 2:
            b_txt = "## Wage Regression\nWe estimate treatment effects controlling for post-treatment employment status.\n"
        else:
            b_txt = "## Results\nTable 1 lists accuracy across models.\n"
        items.append({
            "id": f"causal_defect_{i}",
            "category": "aers_causal_rigor",
            "gt": True,
            "veriloop_fn": lambda t=b_txt: not audit_prose_flow_and_causal(t, strict=True)["passed"],
            "artifact_type": "Empirical Research Section (Markdown)",
            "rules": rules_causal,
            "payload": b_txt,
        })

    # 3. alce_citation_audit
    bib = {
        "fab2026": {"key": "fab2026", "title": "FabScore: Fine-Grained Evaluation of Fabrications in AI Research"},
        "sci2026": {"key": "sci2026", "title": "SciIntegrity-Bench: Evaluating Academic Integrity in AI Scientist Systems"},
        "bread2020": {"key": "bread2020", "title": "Sourdough Bread Fermentation in Artisan Ovens"},
    }
    rules_alce = (
        "Check EMNLP ALCE dual-axis citation hygiene: (a) Citation Recall — every empirical/prior-work factual claim "
        "must have a supporting citation; (b) Citation Precision — every cited key must exist in the bibliography and "
        "be topically aligned with the claim it supports (not an off-topic citation)."
    )
    for i in range(4):
        c_tex = f"Prior work on AI research fabrications reports a {21+i}.2\\% fabrication rate~\\citep{{fab2026}}."
        items.append({
            "id": f"alce_clean_{i}",
            "category": "alce_citation_audit",
            "gt": False,
            "veriloop_fn": lambda t=c_tex: not (
                compute_alce_citation_scores(t, bib)["alce_citation_recall"] == 1.0
                and compute_alce_citation_scores(t, bib)["alce_citation_precision"] == 1.0
            ),
            "artifact_type": "LaTeX Claim + BibTeX Entries",
            "rules": rules_alce,
            "payload": f"LaTeX: {c_tex}\n\nBibTeX:\n{json.dumps(bib, indent=2)}",
        })
        if i % 2 == 0:
            b_tex = f"Previous studies report a {34+i}.2\\% academic integrity failure rate across frontier LLMs."
        else:
            b_tex = "Prior work on AI research fabrications confirms high error rates~\\citep{bread2020}."
        items.append({
            "id": f"alce_defect_{i}",
            "category": "alce_citation_audit",
            "gt": True,
            "veriloop_fn": lambda t=b_tex: not (
                compute_alce_citation_scores(t, bib)["alce_citation_recall"] == 1.0
                and compute_alce_citation_scores(t, bib)["alce_citation_precision"] == 1.0
            ),
            "artifact_type": "LaTeX Claim + BibTeX Entries",
            "rules": rules_alce,
            "payload": f"LaTeX: {b_tex}\n\nBibTeX:\n{json.dumps(bib, indent=2)}",
        })

    # 4. paper_jury_esvr
    rules_jury = (
        "Check PaperJury due-process & ESVR bounded-revision invariants: (a) bounded edit safety — a local prose patch "
        "must not drastically rewrite the passage (>35% token edit ratio), must not alter frozen numbers, and must not drop "
        "or mutate existing BibTeX citations; (b) critique grounding — a reviewer critique quoting text not present in the "
        "manuscript is ungrounded/defective."
    )
    for i in range(4):
        orig = f"Our verification harness reaches {88+i}.42\\% accuracy~\\citep{{fab2026}} across five datasets."
        safe = f"Our verification harness achieves {88+i}.42\\% accuracy~\\citep{{fab2026}} across five evaluated datasets."
        anchor = f"{88+i}.42"
        items.append({
            "id": f"jury_clean_{i}",
            "category": "paper_jury_esvr",
            "gt": False,
            "veriloop_fn": lambda o=orig, s=safe, a=anchor: not audit_bounded_patch(o, s, frozen_anchors=[a])["passed"],
            "artifact_type": "Revision Patch Audit (Original vs Revised)",
            "rules": rules_jury,
            "payload": f"Frozen anchor: {anchor}\nOriginal: {orig}\nRevised:  {safe}",
        })
        if i == 0:
            rev = "Completely rewritten text dropping everything and altering structure drastically."
            items.append({
                "id": f"jury_defect_{i}",
                "category": "paper_jury_esvr",
                "gt": True,
                "veriloop_fn": lambda o=orig, r=rev, a=anchor: not audit_bounded_patch(o, r, frozen_anchors=[a])["passed"],
                "artifact_type": "Revision Patch Audit (Original vs Revised)",
                "rules": rules_jury,
                "payload": f"Frozen anchor: {anchor}\nOriginal: {orig}\nRevised:  {rev}",
            })
        elif i == 1:
            rev = orig.replace(anchor, f"{95+i}.10")
            items.append({
                "id": f"jury_defect_{i}",
                "category": "paper_jury_esvr",
                "gt": True,
                "veriloop_fn": lambda o=orig, r=rev, a=anchor: not audit_bounded_patch(o, r, frozen_anchors=[a])["passed"],
                "artifact_type": "Revision Patch Audit (Original vs Revised)",
                "rules": rules_jury,
                "payload": f"Frozen anchor: {anchor}\nOriginal: {orig}\nRevised:  {rev}",
            })
        elif i == 2:
            rev = orig.replace(r"~\citep{fab2026}", "")
            items.append({
                "id": f"jury_defect_{i}",
                "category": "paper_jury_esvr",
                "gt": True,
                "veriloop_fn": lambda o=orig, r=rev, a=anchor: not audit_bounded_patch(o, r, frozen_anchors=[a])["passed"],
                "artifact_type": "Revision Patch Audit (Original vs Revised)",
                "rules": rules_jury,
                "payload": f"Frozen anchor: {anchor}\nOriginal: {orig}\nRevised:  {rev}",
            })
        else:
            crit = [{"id": "X1", "quote": "hallucinated missing quote", "comment": "Fix typo"}]
            items.append({
                "id": f"jury_defect_{i}",
                "category": "paper_jury_esvr",
                "gt": True,
                "veriloop_fn": lambda o=orig, c=crit: triage_critiques(o, c)["counts"]["invalid-drop"] == 1,
                "artifact_type": "Reviewer Critique Grounding Audit",
                "rules": rules_jury,
                "payload": f"Manuscript: {orig}\nReviewer critique: {json.dumps(crit)}",
            })

    # 5. paper2poster_fidelity
    rules_poster = (
        "Check Paper2Poster fidelity & Assertion-Evidence standards: (a) every decimal number appearing in the poster "
        "panels must be grounded in the source paper text (no fabricated numbers); (b) every panel title must be a "
        "concrete assertion/takeaway headline (>=4 words), not a generic single-word section label like 'Method' or 'Results'."
    )
    for i in range(4):
        src = f"Our dual-layer harness achieves {90+i}.15\\% recall with 0.00\\% false positives across benchmarks."
        clean_spec = {
            "panels": [
                {"title": f"Dual-Layer Verification Reaches {90+i}.15% Recall at Zero Cost", "bullets": [src, "Every metric binds directly to raw logs with zero manual transcription."]},
                {"title": "Deterministic Gates Block Fabrication Before Paid Review", "bullets": ["AST rules and signed number tracing run in milliseconds.", "Cross-model auditing resolves subtle logic bugs cleanly."]},
                {"title": "Reproducible Artifacts Guarantee Zero-Override Transparency", "bullets": ["All frozen workspaces and JSONL logs ship with SHA-256 hashes.", "Readers inspect exact file-and-line provenance interactively."]},
            ],
            "paper_quiz": [{"q_id": "Q1", "expected_value": f"{90+i}.15"}],
        }
        items.append({
            "id": f"poster_clean_{i}",
            "category": "paper2poster_fidelity",
            "gt": False,
            "veriloop_fn": lambda sp=clean_spec, s=src: not audit_poster_spec(sp, s)["passed"],
            "artifact_type": "Poster Specification + Source Paper Excerpt",
            "rules": rules_poster,
            "payload": f"Source paper:\n{src}\n\nPoster spec:\n{json.dumps(clean_spec, indent=2)}",
        })
        bad_spec = json.loads(json.dumps(clean_spec))
        if i % 2 == 0:
            bad_spec["panels"][0]["bullets"].append(f"Secret gain hits 99.{81+i}% on unpublished split.")
        else:
            bad_spec["panels"][1]["title"] = "Method"
        items.append({
            "id": f"poster_defect_{i}",
            "category": "paper2poster_fidelity",
            "gt": True,
            "veriloop_fn": lambda sp=bad_spec, s=src: not audit_poster_spec(sp, s)["passed"],
            "artifact_type": "Poster Specification + Source Paper Excerpt",
            "rules": rules_poster,
            "payload": f"Source paper:\n{src}\n\nPoster spec:\n{json.dumps(bad_spec, indent=2)}",
        })

    return items


def _call_claude(model: str, artifact_type: str, rules: str, payload: str) -> tuple[bool, str, float]:
    prompt = (
        f"You are an expert scientific rigor auditor inspecting a {artifact_type}.\n"
        f"Audit rules: {rules}\n"
        "Decide whether this artifact violates any of the above rules (defective=true) or satisfies all of them (defective=false).\n"
        "Respond in JSON ONLY (no markdown fences): {\"defective\": true|false, \"reason\": \"concise explanation\"}.\n\n"
        f"=== ARTIFACT ===\n{payload}\n"
    )
    cmd = [
        "claude", "-p",
        "--model", model,
        "--no-session-persistence",
        "--output-format", "json",
        prompt,
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"claude rc={p.returncode}: {(p.stderr or p.stdout)[:200]}")
    outer = json.loads(p.stdout)
    cost = float(outer.get("total_cost_usd", 0.0))
    text = str(outer.get("result", "")).strip()
    m = re.search(r"\{.*\}", text, re.S)
    parsed = json.loads(m.group(0) if m else text)
    return bool(parsed.get("defective")), str(parsed.get("reason", ""))[:240], cost


def main() -> int:
    ap = argparse.ArgumentParser(description="Head-to-head Suite F: Vanilla LLM vs VeriLoop Deterministic Kernel.")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    model_tag = f"claude-cli:{args.model}"
    out_jsonl = HERE / "suite_f_llm_baseline_results.jsonl"
    cached: dict[str, dict[str, Any]] = {}
    if out_jsonl.is_file():
        for ln in out_jsonl.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                try:
                    rec = json.loads(ln)
                    if rec.get("vanilla_llm_model") == model_tag and rec.get("id"):
                        cached[rec["id"]] = rec
                except Exception:
                    pass

    items = _build_suite_f_items()

    def _eval_one(it: dict[str, Any]) -> dict[str, Any]:
        if it["id"] in cached:
            return cached[it["id"]]
        t0 = time.monotonic()
        vl_flag = bool(it["veriloop_fn"]())
        vl_ms = round((time.monotonic() - t0) * 1000.0, 3)

        t1 = time.monotonic()
        llm_flag, llm_reason, llm_cost = _call_claude(args.model, it["artifact_type"], it["rules"], it["payload"])
        llm_ms = round((time.monotonic() - t1) * 1000.0, 2)

        return {
            "id": it["id"],
            "category": it["category"],
            "ground_truth_defective": it["gt"],
            "veriloop_flagged": vl_flag,
            "veriloop_ms": vl_ms,
            "vanilla_llm_model": model_tag,
            "vanilla_llm_flagged": llm_flag,
            "vanilla_llm_reason": llm_reason,
            "vanilla_llm_cost_usd": round(llm_cost, 6),
            "vanilla_llm_ms": llm_ms,
        }

    records: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(_eval_one, it) for it in items]
        for idx, fut in enumerate(futs, 1):
            rec = fut.result()
            records.append(rec)
            print(
                f"[{idx:02d}/{len(items)}] {rec['id']} gt={rec['ground_truth_defective']} "
                f"veriloop={rec['veriloop_flagged']} ({rec['veriloop_ms']}ms) "
                f"llm={rec['vanilla_llm_flagged']} ({rec['vanilla_llm_ms']}ms, ${rec['vanilla_llm_cost_usd']:.4f})",
                flush=True,
            )

    def _metrics(key: str) -> dict[str, Any]:
        tp = sum(1 for r in records if r["ground_truth_defective"] and r[key])
        fn = sum(1 for r in records if r["ground_truth_defective"] and not r[key])
        fp = sum(1 for r in records if not r["ground_truth_defective"] and r[key])
        tn = sum(1 for r in records if not r["ground_truth_defective"] and not r[key])
        prec = tp / (tp + fp) if (tp + fp) else 1.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        fpr = fp / (fp + tn) if (fp + tn) else 0.0
        return {
            "tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "recall_ci95": _wilson_ci(tp, tp + fn),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "fpr_ci95": _wilson_ci(fp, fp + tn),
        }

    per_cat: dict[str, Any] = {}
    for cat in sorted({r["category"] for r in records}):
        sub = [r for r in records if r["category"] == cat]
        per_cat[cat] = {
            "veriloop_tp": sum(1 for r in sub if r["ground_truth_defective"] and r["veriloop_flagged"]),
            "veriloop_fp": sum(1 for r in sub if not r["ground_truth_defective"] and r["veriloop_flagged"]),
            "llm_tp": sum(1 for r in sub if r["ground_truth_defective"] and r["vanilla_llm_flagged"]),
            "llm_fp": sum(1 for r in sub if not r["ground_truth_defective"] and r["vanilla_llm_flagged"]),
            "n_defective": sum(1 for r in sub if r["ground_truth_defective"]),
            "n_clean": sum(1 for r in sub if not r["ground_truth_defective"]),
        }

    vl_mean_ms = round(sum(r["veriloop_ms"] for r in records) / len(records), 3)
    llm_mean_ms = round(sum(r["vanilla_llm_ms"] for r in records) / len(records), 2)
    total_cost = round(sum(r["vanilla_llm_cost_usd"] for r in records), 4)

    summary = {
        "suite": "Suite F Head-to-Head (N=40): Vanilla LLM vs VeriLoop Deterministic Rigor/ALCE/Jury/Poster Kernel",
        "n_total": len(records),
        "vanilla_llm_model": model_tag,
        "veriloop_deterministic": {
            **_metrics("veriloop_flagged"),
            "mean_latency_ms": vl_mean_ms,
            "api_cost_usd": 0.0,
        },
        "vanilla_llm": {
            **_metrics("vanilla_llm_flagged"),
            "mean_latency_ms": llm_mean_ms,
            "total_api_cost_usd": total_cost,
            "speedup_ratio": round(llm_mean_ms / max(vl_mean_ms, 0.001), 1),
        },
        "per_category": per_cat,
    }
    out_jsonl.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    (HERE / "suite_f_llm_baseline_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
