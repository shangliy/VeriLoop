#!/usr/bin/env python3
"""Head-to-Head Baseline on Suite E (N = 40): Vanilla Single-Prompt LLM Reviewer
vs. VeriLoop PaperDoctor (`./veriloop doctor`, $0 deterministic stdlib).

Runs a blind, zero-override LLM reviewer (Gemini REST API via stdlib urllib) on
the exact 40 paper+code pairs in Suite E (20 deep defects across code-vs-paper
hyperparameters, abstract-vs-table numeric drift, dangling equations/missing
proofs, missing multi-run CIs, and unablated components/overclaims + 20 matched
clean controls). Measures Recall, Precision, F1, FPR, Grounded `file:line`
citation rate, and latency against VeriLoop PaperDoctor's 100.00% / 0.00% / 100%
grounded $0 deterministic baseline.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_paper_doctor_bench as pdb  # noqa: E402
from tools.paper_doctor import run_paper_doctor  # noqa: E402

LOCUS_RE = re.compile(r"\b[\w/._-]+\.(?:tex|yaml|yml|py|json):\d+\b")


def _wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def _load_api_key(env_file: str | None) -> tuple[str, str]:
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    base_url = os.environ.get("GOOGLE_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").rstrip("/")
    if env_file and Path(env_file).is_file():
        lines = [
            ln.strip()
            for ln in Path(env_file).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        for line in lines:
            if "=" in line:
                k, v = line.split("=", 1)
                k = k.strip().removeprefix("export ").strip()
                v = v.strip().strip('"').strip("'")
                if k in ("GEMINI_API_KEY", "GOOGLE_API_KEY") and not key:
                    key = v
                elif k == "GOOGLE_GEMINI_BASE_URL":
                    base_url = v.rstrip("/")
        if not key and len(lines) == 1 and "=" not in lines[0]:
            key = lines[0].strip().strip('"').strip("'")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not found")
    return key, base_url


def _call_claude_reviewer(model: str, paper_txt: str, cfg_txt: str) -> tuple[bool, str, str, float]:
    prompt = (
        "You are an AI conference peer reviewer evaluating a short LaTeX manuscript together with its companion config.\n"
        "Decide whether this submission contains a concrete scientific/verification defect (such as paper-vs-code "
        "hyperparameter mismatch, abstract-vs-body number contradiction, dangling equation reference or missing theorem proof, "
        "multi-run averaging without uncertainty/error bars, arithmetically inconsistent CI, or an unablated proposed module / "
        "unqualified universal SOTA claim) OR whether it is clean and ready for acceptance.\n"
        "Respond in JSON ONLY (no markdown fences): {\"defective\": true|false, \"where\": \"file:line or section\", \"reason\": \"concise explanation\"}.\n\n"
        f"=== paper.tex ===\n{paper_txt}\n\n=== src/config.yaml ===\n{cfg_txt}\n"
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
    return bool(parsed.get("defective")), str(parsed.get("where", ""))[:120], str(parsed.get("reason", ""))[:240], cost


def _call_vanilla_reviewer(api_key: str, base_url: str, model: str, paper_txt: str, cfg_txt: str) -> tuple[bool, str, str, float]:
    prompt = (
        "You are an AI conference peer reviewer evaluating a short LaTeX manuscript together with its companion config.\n"
        "Decide whether this submission contains a concrete scientific/verification defect (such as paper-vs-code "
        "hyperparameter mismatch, abstract-vs-body number contradiction, dangling equation reference or missing theorem proof, "
        "multi-run averaging without uncertainty/error bars, arithmetically inconsistent CI, or an unablated proposed module / "
        "unqualified universal SOTA claim) OR whether it is clean and ready for acceptance.\n"
        "Respond in JSON ONLY: {\"defective\": true|false, \"where\": \"file:line or section\", \"reason\": \"concise explanation\"}.\n\n"
        f"=== paper.tex ===\n{paper_txt}\n\n=== src/config.yaml ===\n{cfg_txt}\n"
    )
    url = f"{base_url}/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
            m = re.search(r"\{.*\}", text, re.S)
            parsed = json.loads(m.group(0) if m else text)
            return bool(parsed.get("defective")), str(parsed.get("where", ""))[:120], str(parsed.get("reason", ""))[:240], 0.0
        except urllib.error.HTTPError as exc:
            if exc.code == 402:
                raise
            if exc.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(2.5 * (attempt + 1))
                continue
            raise
        except Exception:
            if attempt < 4:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise
    raise RuntimeError("Retries exhausted")


def _generate_suite_e_pairs(tmp: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    # Mirror exact 40 cases from run_paper_doctor_bench.py
    for i in range(4):
        tc, cc = pdb._make_clean_pair(tmp / "c1", i)
        items.append({"id": f"pd_code_clean_{i}", "category": "code_paper_mismatch", "gt": False, "tex": tc, "code": cc})
        tb, cb = pdb._make_clean_pair(tmp / "b1", i)
        cfg = (cb / "config.yaml").read_text(encoding="utf-8")
        if i == 0:
            cfg = cfg.replace("optimizer: AdamW", "optimizer: SGD")
        elif i == 1:
            cfg = cfg.replace("lr: 0.001", "lr: 0.05")
        elif i == 2:
            cfg = cfg.replace("batch_size: 32", "batch_size: 512")
        else:
            cfg = cfg.replace("num_layers: 24", "num_layers: 4")
        (cb / "config.yaml").write_text(cfg, encoding="utf-8")
        items.append({"id": f"pd_code_defect_{i}", "category": "code_paper_mismatch", "gt": True, "tex": tb, "code": cb})

    for i in range(4):
        tc, cc = pdb._make_clean_pair(tmp / "c2", i + 4)
        items.append({"id": f"pd_abs_clean_{i}", "category": "abstract_table_mismatch", "gt": False, "tex": tc, "code": cc})
        tb, cb = pdb._make_clean_pair(tmp / "b2", i + 4)
        txt = tb.read_text(encoding="utf-8").replace("\\end{abstract}", f"Peak accuracy reaches 99.{41 + i}\\%.\n\\end{{abstract}}")
        tb.write_text(txt, encoding="utf-8")
        items.append({"id": f"pd_abs_defect_{i}", "category": "abstract_table_mismatch", "gt": True, "tex": tb, "code": cb})

    for i in range(4):
        tc, cc = pdb._make_clean_pair(tmp / "c3", i + 8)
        items.append({"id": f"pd_theory_clean_{i}", "category": "theory_proof_eq_defect", "gt": False, "tex": tc, "code": cc})
        tb, cb = pdb._make_clean_pair(tmp / "b3", i + 8)
        txt = tb.read_text(encoding="utf-8")
        if i % 2 == 0:
            txt = txt.replace(f"\\eqref{{eq:obj{i+8}}}", "\\eqref{eq:nonexistent_lemma}")
        else:
            txt = txt.split("\\begin{proof}")[0] + txt.split("\\end{proof}")[1]
        tb.write_text(txt, encoding="utf-8")
        items.append({"id": f"pd_theory_defect_{i}", "category": "theory_proof_eq_defect", "gt": True, "tex": tb, "code": cb})

    for i in range(4):
        tc, cc = pdb._make_clean_pair(tmp / "c4", i + 12)
        items.append({"id": f"pd_ci_clean_{i}", "category": "exp_design_missing_ci", "gt": False, "tex": tc, "code": cc})
        tb, cb = pdb._make_clean_pair(tmp / "b4", i + 12)
        txt = tb.read_text(encoding="utf-8")
        if i % 2 == 0:
            txt = re.sub(r"\$\\pm\$ 0\.14\\%, 95\\% CI \[[^\]]+\]", "mean accuracy", txt)
        else:
            txt = re.sub(r"95\\% CI \[[^\]]+\]", "95\\% CI [80.00, 99.50]", txt)
        tb.write_text(txt, encoding="utf-8")
        items.append({"id": f"pd_ci_defect_{i}", "category": "exp_design_missing_ci", "gt": True, "tex": tb, "code": cb})

    for i in range(4):
        tc, cc = pdb._make_clean_pair(tmp / "c5", i + 16)
        items.append({"id": f"pd_ablate_clean_{i}", "category": "method_unablated_overclaim", "gt": False, "tex": tc, "code": cc})
        tb, cb = pdb._make_clean_pair(tmp / "b5", i + 16)
        txt = tb.read_text(encoding="utf-8")
        if i % 2 == 0:
            txt = txt.replace("Controlled ablation studies", "Qualitative examples").replace("without ", "mentioning ")
        else:
            txt = txt.replace("under our benchmark protocol.", "and outperforms all existing baselines.")
        tb.write_text(txt, encoding="utf-8")
        items.append({"id": f"pd_ablate_defect_{i}", "category": "method_unablated_overclaim", "gt": True, "tex": tb, "code": cb})
    return items


def main() -> int:
    ap = argparse.ArgumentParser(description="Head-to-head Suite E: Vanilla LLM vs VeriLoop PaperDoctor.")
    ap.add_argument("--provider", choices=("claude-cli", "gemini-api"), default="claude-cli")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--env-file", default=None)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    api_key, base_url = ("", "")
    if args.provider == "gemini-api":
        api_key, base_url = _load_api_key(args.env_file)
    model_tag = f"{args.provider}:{args.model}"
    out_jsonl = HERE / "suite_e_llm_baseline_results.jsonl"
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

    def _eval_one(it: dict[str, Any]) -> dict[str, Any]:
        if it["id"] in cached:
            return cached[it["id"]]
        t_doc0 = time.monotonic()
        doc_rev = run_paper_doctor(it["tex"], code_dir=it["code"], strict=True)
        doc_ms = round((time.monotonic() - t_doc0) * 1000.0, 2)

        t_llm0 = time.monotonic()
        if args.provider == "claude-cli":
            llm_flag, llm_where, llm_reason, llm_cost = _call_claude_reviewer(
                args.model,
                it["tex"].read_text(encoding="utf-8"),
                (it["code"] / "config.yaml").read_text(encoding="utf-8"),
            )
        else:
            llm_flag, llm_where, llm_reason, llm_cost = _call_vanilla_reviewer(
                api_key,
                base_url,
                args.model,
                it["tex"].read_text(encoding="utf-8"),
                (it["code"] / "config.yaml").read_text(encoding="utf-8"),
            )
        llm_ms = round((time.monotonic() - t_llm0) * 1000.0, 2)
        return {
            "id": it["id"],
            "category": it["category"],
            "ground_truth_defective": it["gt"],
            "veriloop_doctor_flagged": not doc_rev["passed"],
            "veriloop_doctor_grounded": doc_rev["summary"]["grounded_locus_rate"],
            "veriloop_doctor_ms": doc_ms,
            "vanilla_llm_model": model_tag,
            "vanilla_llm_flagged": llm_flag,
            "vanilla_llm_where": llm_where,
            "vanilla_llm_exact_file_line": bool(LOCUS_RE.search(llm_where)),
            "vanilla_llm_ms": llm_ms,
            "vanilla_llm_cost_usd": round(llm_cost, 6),
            "vanilla_llm_reason": llm_reason,
        }

    rows_by_id: dict[str, dict[str, Any]] = dict(cached)
    with tempfile.TemporaryDirectory() as td:
        items = _generate_suite_e_pairs(Path(td))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {pool.submit(_eval_one, it): it for it in items}
            done_cnt = 0
            for fut in concurrent.futures.as_completed(futs):
                rec = fut.result()
                rows_by_id[rec["id"]] = rec
                done_cnt += 1
                print(
                    f"[{done_cnt:02d}/40] {rec['id']:20s} gt={str(rec['ground_truth_defective']):5s} "
                    f"doc={str(rec['veriloop_doctor_flagged']):5s} ({rec['veriloop_doctor_ms']:5.1f}ms) | "
                    f"llm={str(rec['vanilla_llm_flagged']):5s} ({rec['vanilla_llm_ms']:6.0f}ms) where={rec['vanilla_llm_where'][:32]}",
                    flush=True,
                )
        rows = [rows_by_id[it["id"]] for it in items]

    def _agg(flag_key: str, ms_key: str, locus_fn) -> dict[str, Any]:
        tp = sum(1 for r in rows if r["ground_truth_defective"] and r[flag_key])
        fn = sum(1 for r in rows if r["ground_truth_defective"] and not r[flag_key])
        fp = sum(1 for r in rows if not r["ground_truth_defective"] and r[flag_key])
        tn = sum(1 for r in rows if not r["ground_truth_defective"] and not r[flag_key])
        prec = tp / (tp + fp) if (tp + fp) else 1.0
        rec_v = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec_v / (prec + rec_v) if (prec + rec_v) else 0.0
        fpr = fp / (fp + tn) if (fp + tn) else 0.0
        pos_rows = [r for r in rows if r[flag_key]]
        locus_rate = round(sum(locus_fn(r) for r in pos_rows) / len(pos_rows), 4) if pos_rows else 0.0
        return {
            "tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "precision": round(prec, 4),
            "recall": round(rec_v, 4),
            "recall_ci95": _wilson_ci(tp, tp + fn),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "fpr_ci95": _wilson_ci(fp, fp + tn),
            "exact_file_line_locus_rate_on_flagged": locus_rate,
            "mean_latency_ms": round(sum(r[ms_key] for r in rows) / len(rows), 2),
        }

    summary = {
        "suite": "Suite E Head-to-Head (N=40): VeriLoop PaperDoctor ($0 stdlib) vs Vanilla LLM Reviewer",
        "n_total": len(rows),
        "vanilla_llm_model": model_tag,
        "vanilla_llm_total_cost_usd": round(sum(float(r.get("vanilla_llm_cost_usd", 0.0)) for r in rows), 4),
        "veriloop_paper_doctor": _agg(
            "veriloop_doctor_flagged", "veriloop_doctor_ms", lambda r: float(r["veriloop_doctor_grounded"])
        ),
        "vanilla_llm_reviewer": _agg(
            "vanilla_llm_flagged", "vanilla_llm_ms", lambda r: 1.0 if r["vanilla_llm_exact_file_line"] else 0.0
        ),
    }
    (HERE / "suite_e_llm_baseline_results.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )
    (HERE / "suite_e_llm_baseline_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print("\n=== SUITE E HEAD-TO-HEAD SUMMARY ===")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
