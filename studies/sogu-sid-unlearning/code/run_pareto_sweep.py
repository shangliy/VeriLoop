"""Empirical Forgetting-vs-Sibling-Preservation Pareto frontier sweep across unlearning step budgets."""

import argparse
import json
from pathlib import Path
import random
import sys

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import SIDTokenizer  # noqa: E402
from run_experiment import (  # noqa: E402
    build_trie_branch_info,
    evaluate_model,
    make_training_examples,
    run_unlearning_method,
    train_or_load_base_model,
)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("bundle", type=Path)
    p.add_argument("out_json", type=Path)
    p.add_argument("--ckpt-dir", type=Path, default=Path("/tmp/sogu_data/ckpts"))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--epochs", type=int, default=16)
    p.add_argument("--steps-list", type=str, default="20,40,80,120,160")
    args = p.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    bundle = torch.load(args.bundle, weights_only=False)
    name = bundle["name"]
    tokenizer = SIDTokenizer(bundle["sids"], bundle["codebook_size"], bundle["max_c4"])
    forget_set = set(bundle["forget_items"])
    sibling_set = set(bundle["sibling_items"])

    all_train = make_training_examples(bundle["train_seqs"], max_per_user=20)
    retrain_train = make_training_examples(bundle["train_seqs"], max_per_user=20, exclude_targets=forget_set)
    forget_examples = [(h, y) for h, y in all_train if y in forget_set]
    sibling_examples = [(h, y) for h, y in all_train if y in sibling_set]
    global_retain_examples = [(h, y) for h, y in all_train if y not in forget_set]

    rng = random.Random(42)
    forget_eval = rng.sample(forget_examples, min(500, len(forget_examples)))
    nonmember_pool = [(h, y) for h, y in bundle["test_targets"] if y not in forget_set and y not in sibling_set]
    nonmember_eval = rng.sample(nonmember_pool, min(500, len(nonmember_pool)))

    suffix_w_map, branch_surv = build_trie_branch_info(tokenizer, all_train, forget_set)

    orig_ckpt = args.ckpt_dir / f"{name}_seed{args.seed}_ep{args.epochs}_orig.pt"
    ret_ckpt = args.ckpt_dir / f"{name}_seed{args.seed}_ep{args.epochs}_retrain.pt"
    orig_model, _, _ = train_or_load_base_model(
        all_train, bundle["val_targets"], tokenizer, orig_ckpt, seed=args.seed, epochs=args.epochs, device=device
    )
    ret_model, _, _ = train_or_load_base_model(
        retrain_train, bundle["val_targets"], tokenizer, ret_ckpt, seed=args.seed, epochs=args.epochs, device=device
    )
    orig_res = evaluate_model(orig_model, tokenizer, bundle, forget_eval, nonmember_eval, device=device, split="test")
    ret_res = evaluate_model(ret_model, tokenizer, bundle, forget_eval, nonmember_eval, device=device, split="test")

    steps_list = [int(x) for x in args.steps_list.split(",")]
    methods = ["GradDiff", "NPO", "GlobalOrtho", "NAU", "SOGU"]
    rows = [
        dict(dataset=name, seed=args.seed, method="Original", steps=0, **orig_res),
        dict(dataset=name, seed=args.seed, method="Retrain", steps=-1, **ret_res),
    ]

    for m in methods:
        for st in steps_list:
            u_model, diag = run_unlearning_method(
                m,
                orig_model,
                tokenizer,
                forget_examples,
                sibling_examples,
                global_retain_examples,
                suffix_w_map,
                branch_surv,
                seed=args.seed,
                steps=st,
                lr=4e-4,
                beta=0.25,
                lambda_rkl=2.0,
                lambda_sibkl=1.0,
                lambda_nau=2.0,
                device=device,
            )
            res = evaluate_model(u_model, tokenizer, bundle, forget_eval, nonmember_eval, device=device, split="test")
            sib_nll_gap = round(abs(res["sib_nll"] - ret_res["sib_nll"]), 4)
            mia_gap = round(abs(res["mia_auc"] - ret_res["mia_auc"]), 4)
            row = dict(
                dataset=name,
                seed=args.seed,
                method=m,
                steps=st,
                sib_nll_gap=sib_nll_gap,
                mia_gap=mia_gap,
                **diag,
                **res,
            )
            rows.append(row)
            print(
                f"  [{m:11s} @ {st:3d} steps] SibR10={res['sib_r10']:.4f} SibNLL={res['sib_nll']:.4f} "
                f"(gap={sib_nll_gap:.4f}) FNLL={res['forget_nll']:.4f} FHit10={res['forget_hit10']:.4f} MIA={res['mia_auc']:.4f}",
                flush=True,
            )

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(rows, indent=2) + "\n")
    print(f"Saved {len(rows)} Pareto sweep rows -> {args.out_json}", flush=True)


if __name__ == "__main__":
    main()
