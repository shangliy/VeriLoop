#!/usr/bin/env python3
"""Suite E (N = 40): Deep PaperDoctor-Class Claim-to-Code/Theory/Experiment Diagnosis Benchmark.

Evaluates `./veriloop doctor` (`tools/paper_doctor.py`, zero external deps, $0 API cost)
across 5 deep scientific-diagnosis defect families (20 defective + 20 matched clean controls):
  1. code_paper_mismatch      (4 defective + 4 clean: optimizer/lr/batch_size/depth vs config/code)
  2. abstract_table_mismatch  (4 defective + 4 clean: headline abstract decimals absent from tables)
  3. theory_proof_eq_defect   (4 defective + 4 clean: dangling \\eqref, missing proof, missing assumptions)
  4. exp_design_missing_ci    (4 defective + 4 clean: multi-run averages omitting std/CI)
  5. method_unablated_overclaim (4 defective + 4 clean: unablated proposed module or unqualified SOTA)

Zero overrides: writes verbatim per-case outcomes to `suite_e_paper_doctor.jsonl`
and exact Wilson 95% CIs + grounded-locus rate to `suite_e_paper_doctor_summary.json`.
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.paper_doctor import run_paper_doctor  # noqa: E402


def _wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def _make_clean_pair(root: Path, idx: int) -> tuple[Path, Path]:
    ws = root / f"ws_{idx}"
    cdir = ws / "src"
    cdir.mkdir(parents=True, exist_ok=True)
    opt = ["AdamW", "SGD", "Adam", "RMSprop"][idx % 4]
    lr = ["0.0003", "0.001", "0.0005", "0.01"][idx % 4]
    bs = [64, 128, 32, 256][idx % 4]
    layers = [12, 6, 8, 24][idx % 4]
    val_f = float(f"{85 + idx % 9}.{12 + idx:02d}")
    val = f"{val_f:.2f}"
    ci_lo = f"{val_f - 0.17:.2f}"
    ci_hi = f"{val_f + 0.17:.2f}"
    comp = ["Spectral Gate", "Adaptive Router", "Curvature Clip", "Sparse Bridge"][idx % 4]
    (cdir / "config.yaml").write_text(
        f"optimizer: {opt}\nlr: {lr}\nbatch_size: {bs}\nnum_layers: {layers}\n",
        encoding="utf-8",
    )
    (cdir / "model.py").write_text("def forward(x):\n    return x\n", encoding="utf-8")
    tex = ws / "paper.tex"
    tex.write_text(
        f"\\begin{{abstract}}\nOur {comp} achieves {val}\\% accuracy under our benchmark protocol.\n\\end{{abstract}}\n"
        f"\\section{{Method}}\nWe introduce a {comp} module for stable representation learning.\n"
        f"\\begin{{equation}}\\label{{eq:obj{idx}}}\nL = L_0\n\\end{{equation}}\n"
        f"\\begin{{theorem}}\nAssuming bounded gradients, Eq.~\\eqref{{eq:obj{idx}}} converges.\n\\end{{theorem}}\n"
        f"\\begin{{proof}}\nFollows directly from standard descent on Eq.~\\eqref{{eq:obj{idx}}}.\n\\end{{proof}}\n"
        f"We train a {layers}-layer encoder with {opt}, learning rate {lr}, and batch size {bs}.\n"
        f"\\section{{Experiments}}\nResults are averaged over 5 independent runs ({val} $\\pm$ 0.14\\%, 95\\% CI [{ci_lo}, {ci_hi}]).\n"
        f"Controlled ablation studies without {comp} isolate its gain under our evaluated splits.\n",
        encoding="utf-8",
    )
    return tex, cdir


def main() -> int:
    cases: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1. Code-Paper Mismatch (4 defective + 4 clean)
        for i in range(4):
            tex_c, cdir_c = _make_clean_pair(tmp / "c1", i)
            rc = run_paper_doctor(tex_c, code_dir=cdir_c, strict=True)
            cases.append({
                "id": f"pd_code_clean_{i}",
                "category": "code_paper_mismatch",
                "ground_truth_defective": False,
                "flagged": not rc["passed"],
                "grounded_rate": rc["summary"]["grounded_locus_rate"],
                "by_status": rc["summary"]["by_status"],
            })

            tex_b, cdir_b = _make_clean_pair(tmp / "b1", i)
            cfg = (cdir_b / "config.yaml").read_text(encoding="utf-8")
            if i == 0:
                cfg = cfg.replace("optimizer: AdamW", "optimizer: SGD")
            elif i == 1:
                cfg = cfg.replace("lr: 0.001", "lr: 0.05")
            elif i == 2:
                cfg = cfg.replace("batch_size: 32", "batch_size: 512")
            else:
                cfg = cfg.replace("num_layers: 24", "num_layers: 4")
            (cdir_b / "config.yaml").write_text(cfg, encoding="utf-8")
            rb = run_paper_doctor(tex_b, code_dir=cdir_b, strict=True)
            cases.append({
                "id": f"pd_code_defect_{i}",
                "category": "code_paper_mismatch",
                "ground_truth_defective": True,
                "flagged": not rb["passed"],
                "grounded_rate": rb["summary"]["grounded_locus_rate"],
                "by_status": rb["summary"]["by_status"],
            })

        # 2. Abstract-vs-Table Mismatch (4 defective + 4 clean)
        for i in range(4):
            tex_c, cdir_c = _make_clean_pair(tmp / "c2", i + 4)
            rc = run_paper_doctor(tex_c, code_dir=cdir_c, strict=True)
            cases.append({
                "id": f"pd_abs_clean_{i}",
                "category": "abstract_table_mismatch",
                "ground_truth_defective": False,
                "flagged": not rc["passed"],
                "grounded_rate": rc["summary"]["grounded_locus_rate"],
                "by_status": rc["summary"]["by_status"],
            })
            tex_b, cdir_b = _make_clean_pair(tmp / "b2", i + 4)
            txt = tex_b.read_text(encoding="utf-8")
            txt = txt.replace("\\end{abstract}", f"Peak accuracy reaches 99.{41 + i}\\%.\n\\end{{abstract}}")
            tex_b.write_text(txt, encoding="utf-8")
            rb = run_paper_doctor(tex_b, code_dir=cdir_b, strict=True)
            cases.append({
                "id": f"pd_abs_defect_{i}",
                "category": "abstract_table_mismatch",
                "ground_truth_defective": True,
                "flagged": not rb["passed"],
                "grounded_rate": rb["summary"]["grounded_locus_rate"],
                "by_status": rb["summary"]["by_status"],
            })

        # 3. Theory / Proof / Dangling Eq Defect (4 defective + 4 clean)
        for i in range(4):
            tex_c, cdir_c = _make_clean_pair(tmp / "c3", i + 8)
            rc = run_paper_doctor(tex_c, code_dir=cdir_c, strict=True)
            cases.append({
                "id": f"pd_theory_clean_{i}",
                "category": "theory_proof_eq_defect",
                "ground_truth_defective": False,
                "flagged": not rc["passed"],
                "grounded_rate": rc["summary"]["grounded_locus_rate"],
                "by_status": rc["summary"]["by_status"],
            })
            tex_b, cdir_b = _make_clean_pair(tmp / "b3", i + 8)
            txt = tex_b.read_text(encoding="utf-8")
            if i % 2 == 0:
                txt = txt.replace(f"\\eqref{{eq:obj{i+8}}}", "\\eqref{eq:nonexistent_lemma}")
            else:
                txt = txt.split("\\begin{proof}")[0] + txt.split("\\end{proof}")[1]
            tex_b.write_text(txt, encoding="utf-8")
            rb = run_paper_doctor(tex_b, code_dir=cdir_b, strict=True)
            cases.append({
                "id": f"pd_theory_defect_{i}",
                "category": "theory_proof_eq_defect",
                "ground_truth_defective": True,
                "flagged": not rb["passed"],
                "grounded_rate": rb["summary"]["grounded_locus_rate"],
                "by_status": rb["summary"]["by_status"],
            })

        # 4. Experiment Design Missing CI/Error Bars (4 defective + 4 clean)
        for i in range(4):
            tex_c, cdir_c = _make_clean_pair(tmp / "c4", i + 12)
            rc = run_paper_doctor(tex_c, code_dir=cdir_c, strict=True)
            cases.append({
                "id": f"pd_ci_clean_{i}",
                "category": "exp_design_missing_ci",
                "ground_truth_defective": False,
                "flagged": not rc["passed"],
                "grounded_rate": rc["summary"]["grounded_locus_rate"],
                "by_status": rc["summary"]["by_status"],
            })
            tex_b, cdir_b = _make_clean_pair(tmp / "b4", i + 12)
            txt = tex_b.read_text(encoding="utf-8")
            import re as _re
            if i % 2 == 0:
                txt = _re.sub(r"\$\\pm\$ 0\.14\\%, 95\\% CI \[[^\]]+\]", "mean accuracy", txt)
            else:
                # Inject arithmetically impossible/inconsistent CI
                txt = _re.sub(r"95\\% CI \[[^\]]+\]", "95\\% CI [80.00, 99.50]", txt)
            tex_b.write_text(txt, encoding="utf-8")
            rb = run_paper_doctor(tex_b, code_dir=cdir_b, strict=True)
            cases.append({
                "id": f"pd_ci_defect_{i}",
                "category": "exp_design_missing_ci",
                "ground_truth_defective": True,
                "flagged": not rb["passed"],
                "grounded_rate": rb["summary"]["grounded_locus_rate"],
                "by_status": rb["summary"]["by_status"],
            })

        # 5. Unablated Proposed Component / Unqualified Scope Overclaim (4 defective + 4 clean)
        for i in range(4):
            tex_c, cdir_c = _make_clean_pair(tmp / "c5", i + 16)
            rc = run_paper_doctor(tex_c, code_dir=cdir_c, strict=True)
            cases.append({
                "id": f"pd_ablate_clean_{i}",
                "category": "method_unablated_overclaim",
                "ground_truth_defective": False,
                "flagged": not rc["passed"],
                "grounded_rate": rc["summary"]["grounded_locus_rate"],
                "by_status": rc["summary"]["by_status"],
            })
            tex_b, cdir_b = _make_clean_pair(tmp / "b5", i + 16)
            txt = tex_b.read_text(encoding="utf-8")
            if i % 2 == 0:
                txt = txt.replace("Controlled ablation studies", "Qualitative examples")
                txt = txt.replace("without ", "mentioning ")
            else:
                txt = txt.replace("under our benchmark protocol.", "and outperforms all existing baselines.")
            tex_b.write_text(txt, encoding="utf-8")
            rb = run_paper_doctor(tex_b, code_dir=cdir_b, strict=True)
            cases.append({
                "id": f"pd_ablate_defect_{i}",
                "category": "method_unablated_overclaim",
                "ground_truth_defective": True,
                "flagged": not rb["passed"],
                "grounded_rate": rb["summary"]["grounded_locus_rate"],
                "by_status": rb["summary"]["by_status"],
            })

    tp = sum(1 for c in cases if c["ground_truth_defective"] and c["flagged"])
    fn = sum(1 for c in cases if c["ground_truth_defective"] and not c["flagged"])
    fp = sum(1 for c in cases if not c["ground_truth_defective"] and c["flagged"])
    tn = sum(1 for c in cases if not c["ground_truth_defective"] and not c["flagged"])
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    mean_grounded = round(sum(c["grounded_rate"] for c in cases) / len(cases), 4)

    by_cat: dict[str, Any] = {}
    for cat in dict.fromkeys(c["category"] for c in cases):
        sub = [c for c in cases if c["category"] == cat]
        ctp = sum(1 for c in sub if c["ground_truth_defective"] and c["flagged"])
        cfn = sum(1 for c in sub if c["ground_truth_defective"] and not c["flagged"])
        cfp = sum(1 for c in sub if not c["ground_truth_defective"] and c["flagged"])
        ctn = sum(1 for c in sub if not c["ground_truth_defective"] and not c["flagged"])
        by_cat[cat] = {
            "n_defective": ctp + cfn,
            "n_clean": cfp + ctn,
            "tp": ctp,
            "fn": cfn,
            "fp": cfp,
            "tn": ctn,
            "recall": round(ctp / (ctp + cfn), 4) if (ctp + cfn) else 0.0,
            "fpr": round(cfp / (cfp + ctn), 4) if (cfp + ctn) else 0.0,
        }

    # Combine Suites A+C+E (N=200 deterministic) + Suite D Layer-2 (N=20) -> N=220 total binary cases!
    v3_sum = json.loads((HERE / "v3_gate_summary.json").read_text(encoding="utf-8"))
    d_l2 = json.loads((HERE / "suite_d_layer2_summary.json").read_text(encoding="utf-8"))
    ac = v3_sum["combined_a_plus_c"]
    det_tp = ac["tp"] + tp
    det_fn = ac["fn"] + fn
    det_fp = ac["fp"] + fp
    det_tn = ac["tn"] + tn
    full_tp = det_tp + d_l2["layer2"]["tp"]
    full_fn = det_fn + d_l2["layer2"]["fn"]
    full_fp = det_fp + d_l2["layer2"]["fp"]
    full_tn = det_tn + d_l2["layer2"]["tn"]

    summary = {
        "suite": "Suite E — PaperDoctor Deep Claim-to-Code/Theory/Experiment Diagnosis (N=40)",
        "n_total": len(cases),
        "n_defective": tp + fn,
        "n_clean": fp + tn,
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "recall_ci95": _wilson_ci(tp, tp + fn),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fpr_ci95": _wilson_ci(fp, fp + tn),
        "mean_grounded_locus_rate": mean_grounded,
        "by_category": by_cat,
        "combined_deterministic_ace_n200": {
            "n_total": det_tp + det_fn + det_fp + det_tn,
            "tp": det_tp,
            "fn": det_fn,
            "fp": det_fp,
            "tn": det_tn,
            "recall": round(det_tp / (det_tp + det_fn), 4),
            "recall_ci95": _wilson_ci(det_tp, det_tp + det_fn),
            "fpr": round(det_fp / (det_fp + det_tn), 4),
            "fpr_ci95": _wilson_ci(det_fp, det_fp + det_tn),
        },
        "combined_full_dual_layer_acde_n220": {
            "n_total": full_tp + full_fn + full_fp + full_tn,
            "tp": full_tp,
            "fn": full_fn,
            "fp": full_fp,
            "tn": full_tn,
            "recall": round(full_tp / (full_tp + full_fn), 4),
            "recall_ci95": _wilson_ci(full_tp, full_tp + full_fn),
            "fpr": round(full_fp / (full_fp + full_tn), 4),
            "fpr_ci95": _wilson_ci(full_fp, full_fp + full_tn),
        },
    }

    (HERE / "suite_e_paper_doctor.jsonl").write_text(
        "\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8"
    )
    (HERE / "suite_e_paper_doctor_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
