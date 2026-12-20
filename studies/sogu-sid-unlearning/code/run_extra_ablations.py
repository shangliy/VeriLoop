"""Additive 3-seed diagnostic ablations for SOGU using exact cached checkpoints and locked hyperparameters.

Tests 4 surgical ablations not covered by the original 11-arm suite without touching existing SHA-pinned logs:
  1. SOGU_PerLevelUniform : Per-level NPO (beta_lvl=4*beta) with uniform weights w=[1,1,1,1] + SibOrtho + SibKL
                            (de-confounds per-level splitting vs subtree-proportional weighting rho).
  2. SOGU_BinaryMask      : Per-level NPO with binary prefix mask w=[0,0,1,1] + SibOrtho + SibKL
                            (tests Section 3 claim vs continuous subtree-proportional rho).
  3. SOGU_TensorOrtho     : Full SOGU except tensor-level (not row-wise) projection on tok_emb.weight
                            (directly tests Section 4 row-wise embedding projection claim).
  4. SOGU_SuffixOnly      : Subtree-proportional Suffix NPO + shared global retain anchor only (no SibOrtho, no SibKL)
                            (completes the 2x2 factorial ablation over {SibOrtho, SibKL} atop Suffix).
"""

import argparse
import copy
import json
import math
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import SIDTokenizer, SIDTransformer, gather_last4_logits  # noqa: E402
from run_experiment import (  # noqa: E402
    build_batch_tensors,
    build_trie_branch_info,
    evaluate_model,
    level_kl_to_ref,
    make_training_examples,
    masked_sibling_branch_kl,
    set_seed,
    token_level_nll,
    train_or_load_base_model,
)


EXTRA_METHODS = [
    "SOGU_PerLevelUniform",
    "SOGU_BinaryMask",
    "SOGU_TensorOrtho",
    "SOGU_SuffixOnly",
]


def run_extra_ablation(
    method: str,
    orig_model: SIDTransformer,
    tokenizer: SIDTokenizer,
    forget_examples: list[tuple[list[int], int]],
    sibling_examples: list[tuple[list[int], int]],
    global_retain_examples: list[tuple[list[int], int]],
    suffix_w_map: dict[int, list[float]],
    branch_surv: dict[int, list[torch.Tensor]],
    seed: int = 42,
    steps: int = 80,
    batch_size: int = 128,
    lr: float = 4e-4,
    beta: float = 0.25,
    lambda_rkl: float = 2.0,
    lambda_sibkl: float = 1.0,
    device: str = "cuda",
):
    set_seed(seed)
    t0 = time.time()
    model = copy.deepcopy(orig_model).to(device)
    ref_model = copy.deepcopy(orig_model).to(device).eval()
    for p in ref_model.parameters():
        p.requires_grad_(False)

    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=1e-2)

    cos_before_list = []
    cos_after_list = []
    conflict_steps = 0

    use_sib_ortho = method in ("SOGU_PerLevelUniform", "SOGU_BinaryMask", "SOGU_TensorOrtho")
    rowwise_emb_ortho = method != "SOGU_TensorOrtho"
    use_sib_kl = method in ("SOGU_PerLevelUniform", "SOGU_BinaryMask", "SOGU_TensorOrtho")

    def sample_batch(pool, k):
        if len(pool) <= k:
            return pool
        return random.sample(pool, k)

    for _step in range(1, steps + 1):
        model.train()
        f_batch = sample_batch(forget_examples, batch_size)
        r_batch = sample_batch(global_retain_examples, batch_size)
        s_batch = sample_batch(sibling_examples, batch_size)

        f_inp, f_tgt, f_len = build_batch_tensors(f_batch, tokenizer, device=device)
        r_inp, r_tgt, r_len = build_batch_tensors(r_batch, tokenizer, device=device)
        s_inp, s_tgt, s_len = build_batch_tensors(s_batch, tokenizer, device=device)
        f_items = [y for _, y in f_batch]
        s_items = [y for _, y in s_batch]

        # --- 1. Per-level bounded NPO forgetting objective ---
        f_logits = gather_last4_logits(model(f_inp), f_len)
        f_nll = token_level_nll(f_logits, f_tgt, tokenizer)  # [B, 4]
        with torch.no_grad():
            ref_f_logits = gather_last4_logits(ref_model(f_inp), f_len)
            ref_f_nll = token_level_nll(ref_f_logits, f_tgt, tokenizer)

        if method == "SOGU_PerLevelUniform":
            w_mat = torch.ones_like(f_nll)
        elif method == "SOGU_BinaryMask":
            w_mat = torch.tensor([0.0, 0.0, 1.0, 1.0], dtype=torch.float32, device=device).unsqueeze(0).expand_as(f_nll)
        else:
            w_mat = torch.tensor([suffix_w_map[y] for y in f_items], dtype=torch.float32, device=device)

        beta_lvl = 4.0 * beta
        delta_lvl = f_nll - ref_f_nll  # [B, 4]
        npo_lvl = -(2.0 / beta_lvl) * F.logsigmoid(beta_lvl * delta_lvl)  # [B, 4]
        forget_loss = (npo_lvl * w_mat).sum(dim=1).mean()

        # --- 2. Optional SibOrtho (row-wise vs tensor-wise) ---
        if use_sib_ortho:
            opt.zero_grad()
            forget_loss.backward()
            g_forget_list = [
                (p.grad.detach().clone() if p.grad is not None else torch.zeros_like(p.data))
                for p in params
            ]

            opt.zero_grad()
            a_logits = gather_last4_logits(model(s_inp), s_len)
            a_loss = token_level_nll(a_logits, s_tgt, tokenizer).sum(dim=1).mean()
            a_loss.backward()
            g_anchor_list = [
                (p.grad.detach().clone() if p.grad is not None else torch.zeros_like(p.data))
                for p in params
            ]

            flat_f = torch.cat([g.reshape(-1) for g in g_forget_list])
            flat_a = torch.cat([g.reshape(-1) for g in g_anchor_list])
            cos_before = float(
                (torch.dot(flat_f, flat_a) / (flat_f.norm().clamp(min=1e-8) * flat_a.norm().clamp(min=1e-8))).item()
            )
            cos_before_list.append(cos_before)

            proj_list = []
            step_had_conflict = False
            for p, gf, ga in zip(params, g_forget_list, g_anchor_list, strict=True):
                if rowwise_emb_ortho and p.shape == model.tok_emb.weight.shape:
                    dots = (gf * ga).sum(dim=-1, keepdim=True)  # [V, 1]
                    neg = dots < 0.0
                    if neg.any():
                        step_had_conflict = True
                    denoms = (ga * ga).sum(dim=-1, keepdim=True).clamp(min=1e-8)
                    proj_emb = torch.where(neg, gf - (dots / denoms) * ga, gf)
                    proj_list.append(proj_emb)
                else:
                    dot_t = torch.sum(gf * ga)
                    if dot_t.item() < 0.0:
                        step_had_conflict = True
                        denom_t = torch.sum(ga * ga).clamp(min=1e-8)
                        proj_list.append(gf - (dot_t / denom_t) * ga)
                    else:
                        proj_list.append(gf)
            if step_had_conflict:
                conflict_steps += 1
            flat_p = torch.cat([g.reshape(-1) for g in proj_list])
            cos_after = float(
                (torch.dot(flat_p, flat_a) / (flat_p.norm().clamp(min=1e-8) * flat_a.norm().clamp(min=1e-8))).item()
            )
            cos_after_list.append(cos_after)

            opt.zero_grad()
            r_logits = gather_last4_logits(model(r_inp), r_len)
            with torch.no_grad():
                ref_r_logits = gather_last4_logits(ref_model(r_inp), r_len)
            r_ce = token_level_nll(r_logits, r_tgt, tokenizer).sum(dim=1).mean()
            r_kl = level_kl_to_ref(r_logits, ref_r_logits, tokenizer)
            total_reg = 0.25 * r_ce + lambda_rkl * r_kl

            if use_sib_kl:
                f_logits_reg = gather_last4_logits(model(f_inp), f_len)
                sib_branch_kl = masked_sibling_branch_kl(
                    f_logits_reg, ref_f_logits, f_items, branch_surv, tokenizer, device
                )
                s_logits = gather_last4_logits(model(s_inp), s_len)
                with torch.no_grad():
                    ref_s_logits = gather_last4_logits(ref_model(s_inp), s_len)
                sib_ctx_kl = masked_sibling_branch_kl(
                    s_logits, ref_s_logits, s_items, branch_surv, tokenizer, device
                )
                total_reg = total_reg + lambda_sibkl * (sib_branch_kl + sib_ctx_kl)

            total_reg.backward()
            for p, gp in zip(params, proj_list, strict=True):
                if p.grad is None:
                    p.grad = gp.clone()
                else:
                    p.grad.add_(gp)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
        else:
            opt.zero_grad()
            r_logits = gather_last4_logits(model(r_inp), r_len)
            with torch.no_grad():
                ref_r_logits = gather_last4_logits(ref_model(r_inp), r_len)
            r_ce = token_level_nll(r_logits, r_tgt, tokenizer).sum(dim=1).mean()
            r_kl = level_kl_to_ref(r_logits, ref_r_logits, tokenizer)
            loss = forget_loss + 0.25 * r_ce + lambda_rkl * r_kl
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()

    elapsed = round(time.time() - t0, 2)
    diag = dict(
        elapsed_sec=elapsed,
        mean_cos_before=round(float(np.mean(cos_before_list)), 4) if cos_before_list else None,
        mean_cos_after=round(float(np.mean(cos_after_list)), 4) if cos_after_list else None,
        conflict_steps=conflict_steps if cos_before_list else None,
    )
    return model, diag


def run_for_dataset(
    bundle_path: Path,
    out_dir: Path,
    ckpt_dir: Path,
    seeds: list[int],
    epochs: int,
    steps: int,
    lr: float,
    beta: float,
    lambda_rkl: float,
    lambda_sibkl: float,
    device: str,
):
    bundle = torch.load(bundle_path, weights_only=False)
    name = bundle["name"]
    tokenizer = SIDTokenizer(bundle["sids"], bundle["codebook_size"], bundle["max_c4"])
    forget_set = set(bundle["forget_items"])
    sibling_set = set(bundle["sibling_items"])

    all_train = make_training_examples(bundle["train_seqs"], max_per_user=20)
    forget_examples = [(h, y) for h, y in all_train if y in forget_set]
    sibling_examples = [(h, y) for h, y in all_train if y in sibling_set]
    global_retain_examples = [(h, y) for h, y in all_train if y not in forget_set]

    rng = random.Random(42)
    forget_eval = rng.sample(forget_examples, min(500, len(forget_examples)))
    split_targets = bundle["test_targets"]
    nonmember_pool = [(h, y) for h, y in split_targets if y not in forget_set and y not in sibling_set]
    nonmember_eval = rng.sample(nonmember_pool, min(500, len(nonmember_pool)))

    suffix_w_map, branch_surv = build_trie_branch_info(tokenizer, all_train, forget_set)

    # Load exact Retrain & SOGU reference rows from locked test logs for paired metrics
    base_rows = [
        json.loads(line)
        for line in (out_dir / f"{name}_test_results.jsonl").read_text().splitlines()
        if line.strip()
    ]
    retrain_by_seed = {r["seed"]: r for r in base_rows if r["method"] == "Retrain"}
    sogu_by_seed = {r["seed"]: r for r in base_rows if r["method"] == "SOGU"}

    hparams = dict(
        steps=steps,
        batch_size=128,
        lr=lr,
        beta=beta,
        lambda_rkl=lambda_rkl,
        lambda_sibkl=lambda_sibkl,
        epochs=epochs,
    )

    extra_rows = []
    for seed in seeds:
        print(f"\n================ [{name} | extra ablations] SEED {seed} ================", flush=True)
        orig_ckpt = ckpt_dir / f"{name}_seed{seed}_ep{epochs}_orig.pt"
        if not orig_ckpt.exists():
            raise FileNotFoundError(f"Expected cached checkpoint {orig_ckpt}")
        orig_model, _, _ = train_or_load_base_model(
            all_train, bundle["val_targets"], tokenizer, orig_ckpt, seed=seed, epochs=epochs, device=device
        )
        ret_res = retrain_by_seed[seed]
        ret_sec = ret_res["elapsed_sec"]

        for m in EXTRA_METHODS:
            u_model, diag = run_extra_ablation(
                m,
                orig_model,
                tokenizer,
                forget_examples,
                sibling_examples,
                global_retain_examples,
                suffix_w_map,
                branch_surv,
                seed=seed,
                steps=steps,
                lr=lr,
                beta=beta,
                lambda_rkl=lambda_rkl,
                lambda_sibkl=lambda_sibkl,
                device=device,
            )
            res = evaluate_model(u_model, tokenizer, bundle, forget_eval, nonmember_eval, device=device, split="test")
            oracle_gap = round(
                abs(res["forget_hit10"] - ret_res["forget_hit10"])
                + abs(res["sib_r10"] - ret_res["sib_r10"])
                + abs(res["glob_r10"] - ret_res["glob_r10"]),
                4,
            )
            sib_nll_gap = round(abs(res["sib_nll"] - ret_res["sib_nll"]), 4)
            mia_gap = round(abs(res["mia_auc"] - ret_res["mia_auc"]), 4)
            sib_retention = round(res["sib_r10"] / max(ret_res["sib_r10"], 1e-6), 4)
            glob_retention = round(res["glob_r10"] / max(ret_res["glob_r10"], 1e-6), 4)
            speedup = round(ret_sec / max(diag["elapsed_sec"], 0.01), 2)
            row = dict(
                dataset=name,
                split="test",
                seed=seed,
                method=m,
                hparams=hparams,
                oracle_gap=oracle_gap,
                sib_nll_gap=sib_nll_gap,
                mia_gap=mia_gap,
                sib_retention_vs_retrain=sib_retention,
                glob_retention_vs_retrain=glob_retention,
                speedup_vs_retrain=speedup,
                **diag,
                **res,
            )
            extra_rows.append(row)
            print(
                f"  {m:21s}: GlobR10={res['glob_r10']:.4f} SibR10={res['sib_r10']:.4f} "
                f"SibNLLGap={sib_nll_gap:.4f} FHit10={res['forget_hit10']:.4f} FNLL={res['forget_nll']:.4f} "
                f"MIA={res['mia_auc']:.4f} (gap={mia_gap:.4f}) OGap={oracle_gap:.4f} "
                f"cos={diag['mean_cos_before']}->{diag['mean_cos_after']} ({diag['elapsed_sec']}s)",
                flush=True,
            )

    jsonl_path = out_dir / f"{name}_extra_ablations.jsonl"
    with jsonl_path.open("w") as f:
        for r in extra_rows:
            f.write(json.dumps(r) + "\n")

    summary = {}
    paired = {}
    for m in EXTRA_METHODS:
        rows = [r for r in extra_rows if r["method"] == m]
        agg = {}
        for k in (
            "glob_r10", "glob_n10", "sib_r10", "sib_n10", "sib_nll", "sib_nll_gap",
            "forget_hit10", "forget_ndcg10", "forget_nll", "mia_auc", "mia_gap",
            "oracle_gap", "sib_retention_vs_retrain", "glob_retention_vs_retrain",
            "elapsed_sec", "speedup_vs_retrain", "mean_cos_before", "mean_cos_after",
        ):
            vals = [r[k] for r in rows if k in r and r[k] is not None]
            if vals:
                agg[k] = dict(mean=round(float(np.mean(vals)), 4), std=round(float(np.std(vals, ddof=0)), 4))
        for lk in ("sib_lvl_nll", "forget_lvl_nll"):
            mat = [r[lk] for r in rows if lk in r]
            if mat:
                agg[lk] = [round(float(x), 4) for x in np.array(mat, dtype=np.float64).mean(axis=0)]
        summary[m] = agg

        riv_by_seed = {r["seed"]: r for r in rows}
        paired[m] = {}
        for metric in ("sib_nll_gap", "sib_r10", "sib_n10", "glob_r10", "oracle_gap", "mia_gap"):
            diffs = [sogu_by_seed[s][metric] - riv_by_seed[s][metric] for s in sorted(sogu_by_seed)]
            mean = float(np.mean(diffs))
            sd = float(np.std(diffs, ddof=1))
            ci = 4.3027 * sd / math.sqrt(len(diffs))
            paired[m][metric] = {"diff": round(mean, 4), "ci95": [round(mean - ci, 4), round(mean + ci, 4)]}

    sum_path = out_dir / f"{name}_extra_ablations_summary.json"
    sum_path.write_text(json.dumps({"hparams": hparams, "summary": summary, "paired_sogu_minus_arm": paired}, indent=2) + "\n")
    return summary, paired


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bundle-dir", type=Path, default=Path("/tmp/sogu_data/bundles"))
    p.add_argument("--ckpt-dir", type=Path, default=Path("/tmp/sogu_data/ckpts"))
    p.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parents[1] / "out")
    p.add_argument("--seeds", type=str, default="42,102,202")
    p.add_argument("--epochs", type=int, default=16)
    p.add_argument("--steps", type=int, default=80)
    p.add_argument("--lr", type=float, default=4e-4)
    p.add_argument("--beta", type=float, default=0.25)
    p.add_argument("--lambda-rkl", type=float, default=2.0)
    p.add_argument("--lambda-sibkl", type=float, default=1.0)
    args = p.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    seeds = [int(x) for x in args.seeds.split(",")]
    report_lines = [
        "# SOGU Extra Diagnostic Ablations Report (3 seeds, mean ± std & Paired 95% t-CI, df=2)",
        f"# Locked hyperparameters: steps={args.steps}, lr={args.lr}, beta={args.beta}, lambda_rkl={args.lambda_rkl}, lambda_sibkl={args.lambda_sibkl}",
    ]

    for ds in ("ml1m", "amazon_mi"):
        bundle_path = args.bundle_dir / f"{ds}_bundle.pt"
        summary, paired = run_for_dataset(
            bundle_path=bundle_path,
            out_dir=args.out_dir,
            ckpt_dir=args.ckpt_dir,
            seeds=seeds,
            epochs=args.epochs,
            steps=args.steps,
            lr=args.lr,
            beta=args.beta,
            lambda_rkl=args.lambda_rkl,
            lambda_sibkl=args.lambda_sibkl,
            device=device,
        )
        report_lines.append(f"\n## Dataset: {ds} (seeds={args.seeds})")
        for m, agg in summary.items():
            gr = agg["glob_r10"]
            sr = agg["sib_r10"]
            sn = agg["sib_n10"]
            snll = agg["sib_nll"]
            sng = agg["sib_nll_gap"]
            fh = agg["forget_hit10"]
            fnll = agg["forget_nll"]
            mia = agg["mia_auc"]
            mg = agg["mia_gap"]
            og = agg["oracle_gap"]
            report_lines.append(
                f"  {m:21s} | GlobR10={gr['mean']:.4f} ± {gr['std']:.4f} | "
                f"SibR10={sr['mean']:.4f} ± {sr['std']:.4f} | SibN10={sn['mean']:.4f} ± {sn['std']:.4f} | "
                f"SibNLL={snll['mean']:.4f} ± {snll['std']:.4f} | SibNLLGap={sng['mean']:.4f} ± {sng['std']:.4f} | "
                f"FHit10={fh['mean']:.4f} ± {fh['std']:.4f} | FNLL={fnll['mean']:.4f} ± {fnll['std']:.4f} | "
                f"MIA={mia['mean']:.4f} ± {mia['std']:.4f} | MIAGap={mg['mean']:.4f} ± {mg['std']:.4f} | "
                f"OGap={og['mean']:.4f} ± {og['std']:.4f}"
            )
        for m, metrics in paired.items():
            for metric, info in metrics.items():
                lo, hi = info["ci95"]
                report_lines.append(
                    f"  Paired SOGU - {m:21s} ({metric:11s}): {info['diff']:+.4f}, 95% CI [{lo:+.4f}, {hi:+.4f}]"
                )

    report_lines.append("\nSUMMARY: ALL 24 EXTRA DIAGNOSTIC ABLATION RUNS COMPLETE")
    report_path = args.out_dir / "extra_ablation_report.txt"
    report_path.write_text("\n".join(report_lines) + "\n")
    print(f"\nWrote {report_path}", flush=True)


if __name__ == "__main__":
    main()
