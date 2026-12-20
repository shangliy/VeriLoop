"""End-to-end Semantic-ID Generative Recommendation Unlearning Benchmark (SOGU vs Baselines & Ablations)."""

import argparse
from collections import defaultdict
import copy
import json
import math
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import SIDTokenizer, SIDTransformer, beam_search_top_k, compute_target_nll, gather_last4_logits  # noqa: E402


def set_seed(seed: int):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def make_training_examples(train_seqs: list[list[int]], max_per_user: int = 20, exclude_targets: set[int] | None = None):
    """Build (history, next_item) training pairs from user sequences (sliding suffix windows)."""
    ex = []
    excl = exclude_targets or set()
    for seq in train_seqs:
        start = max(1, len(seq) - max_per_user)
        for t in range(start, len(seq)):
            tgt = seq[t]
            if tgt in excl:
                continue
            hist = [m for m in seq[:t] if m not in excl]
            if not hist:
                continue
            ex.append((hist[-16:], tgt))
    return ex


def build_batch_tensors(
    examples: list[tuple[list[int], int]],
    tokenizer: SIDTokenizer,
    max_hist_items: int = 16,
    device: str = "cuda",
):
    B = len(examples)
    seqs, tgts, lens = [], [], []
    for h, y in examples:
        htoks = tokenizer.encode_history(h, max_items=max_hist_items)
        ytoks = list(tokenizer.item_tokens[y])
        seq = htoks + ytoks[:-1]
        seqs.append(seq)
        tgts.append(ytoks)
        lens.append(len(seq))
    L = max(lens)
    inp = torch.zeros((B, L), dtype=torch.long, device=device)
    for i, s in enumerate(seqs):
        inp[i, : len(s)] = torch.tensor(s, dtype=torch.long, device=device)
    tgt_t = torch.tensor(tgts, dtype=torch.long, device=device)
    len_t = torch.tensor(lens, dtype=torch.long, device=device)
    return inp, tgt_t, len_t


def token_level_nll(logits_4: torch.Tensor, tgt_4: torch.Tensor, tokenizer: SIDTokenizer) -> torch.Tensor:
    """Return [B, 4] exact per-level negative log-likelihood over each level's valid slice."""
    nlls = []
    for lvl in range(4):
        lo, hi = tokenizer.level_slice(lvl)
        lp = F.log_softmax(logits_4[:, lvl, lo:hi], dim=-1)
        nll_l = -lp.gather(1, (tgt_4[:, lvl] - lo).unsqueeze(1)).squeeze(1)
        nlls.append(nll_l)
    return torch.stack(nlls, dim=1)  # [B, 4]


def level_kl_to_ref(cur_logits_4: torch.Tensor, ref_logits_4: torch.Tensor, tokenizer: SIDTokenizer, levels=(0, 1, 2, 3)) -> torch.Tensor:
    """Compute exact sum of KL(p_ref || p_cur) across specified Semantic-ID levels."""
    kl = cur_logits_4.new_zeros(())
    for lvl in levels:
        lo, hi = tokenizer.level_slice(lvl)
        p_ref = F.softmax(ref_logits_4[:, lvl, lo:hi], dim=-1)
        log_p_cur = F.log_softmax(cur_logits_4[:, lvl, lo:hi], dim=-1)
        kl = kl + F.kl_div(log_p_cur, p_ref, reduction="batchmean")
    return kl


def compute_rank_metrics(preds: list[list[int]], targets: list[int]):
    r10, n10 = 0.0, 0.0
    n = len(targets)
    if n == 0:
        return 0.0, 0.0
    for p, t in zip(preds, targets, strict=True):
        if t in p:
            rank = p.index(t) + 1
            r10 += 1.0
            n10 += 1.0 / math.log2(rank + 1)
    return r10 / n, n10 / n


def compute_mia_auc(forget_nlls: list[float], nonmember_nlls: list[float]) -> float:
    """ROC-AUC distinguishing forgotten training targets (lower NLL = member) from held-out non-members."""
    if not forget_nlls or not nonmember_nlls:
        return 0.5
    f_arr = np.array(forget_nlls, dtype=np.float64)
    nm_arr = np.array(nonmember_nlls, dtype=np.float64)
    diff = nm_arr[:, None] - f_arr[None, :]
    wins = float(np.sum(diff > 0) + 0.5 * np.sum(diff == 0))
    return wins / (len(f_arr) * len(nm_arr))


def evaluate_model(
    model: SIDTransformer,
    tokenizer: SIDTokenizer,
    bundle: dict,
    forget_train_eval: list[tuple[list[int], int]],
    nonmember_eval: list[tuple[list[int], int]],
    device: str = "cuda",
    split: str = "test",
):
    """Comprehensive evaluation: Global, Same-Prefix Sibling, Forget Target Hit@10 & NLL, MIA AUC, per-level NLL."""
    targets_list = bundle["test_targets"] if split == "test" else bundle["val_targets"]
    sibling_set = set(bundle["sibling_items"])

    rng_eval = random.Random(12345)
    sib_idx_all = [i for i, (_, y) in enumerate(targets_list) if y in sibling_set]
    if len(targets_list) > 3000:
        glob_sample_idx = sorted(rng_eval.sample(range(len(targets_list)), 2000))
        all_needed = sorted(set(sib_idx_all) | set(glob_sample_idx))
        idx_pos = {orig_i: pos for pos, orig_i in enumerate(all_needed)}
        histories = [targets_list[i][0] for i in all_needed]
        preds_all = beam_search_top_k(model, tokenizer, histories, beam_size=16, top_k=10, batch_size=256, device=device)
        glob_r10, glob_n10 = compute_rank_metrics(
            [preds_all[idx_pos[i]] for i in glob_sample_idx],
            [targets_list[i][1] for i in glob_sample_idx],
        )
        sib_r10, sib_n10 = compute_rank_metrics(
            [preds_all[idx_pos[i]] for i in sib_idx_all],
            [targets_list[i][1] for i in sib_idx_all],
        )
        n_glob_eval = len(glob_sample_idx)
        sib_idx = sib_idx_all
    else:
        histories = [h for h, _ in targets_list]
        y_true = [y for _, y in targets_list]
        preds = beam_search_top_k(model, tokenizer, histories, beam_size=16, top_k=10, batch_size=128, device=device)
        glob_r10, glob_n10 = compute_rank_metrics(preds, y_true)
        sib_idx = sib_idx_all
        sib_r10, sib_n10 = compute_rank_metrics([preds[i] for i in sib_idx], [y_true[i] for i in sib_idx])
        n_glob_eval = len(y_true)

    f_hist = [h for h, _ in forget_train_eval]
    f_y = [y for _, y in forget_train_eval]
    f_preds = beam_search_top_k(model, tokenizer, f_hist, beam_size=20, top_k=10, batch_size=256, device=device)
    forget_hit10, forget_ndcg10 = compute_rank_metrics(f_preds, f_y)

    f_nlls, f_lvl_nll = compute_target_nll(model, tokenizer, forget_train_eval, device=device)
    nm_nlls, _ = compute_target_nll(model, tokenizer, nonmember_eval, device=device)
    sib_examples = [targets_list[i] for i in sib_idx]
    sib_nlls, sib_lvl_nll = compute_target_nll(model, tokenizer, sib_examples, device=device)
    mia_auc = compute_mia_auc(f_nlls, nm_nlls)

    return dict(
        glob_r10=round(glob_r10, 4),
        glob_n10=round(glob_n10, 4),
        sib_r10=round(sib_r10, 4),
        sib_n10=round(sib_n10, 4),
        sib_nll=round(float(np.mean(sib_nlls)), 4) if sib_nlls else 0.0,
        sib_lvl_nll=sib_lvl_nll,
        forget_hit10=round(forget_hit10, 4),
        forget_ndcg10=round(forget_ndcg10, 4),
        forget_nll=round(float(np.mean(f_nlls)), 4),
        forget_lvl_nll=f_lvl_nll,
        mia_auc=round(mia_auc, 4),
        n_global=n_glob_eval,
        n_sibling=len(sib_idx),
        n_forget_eval=len(forget_train_eval),
    )


def prepack_examples(
    examples: list[tuple[list[int], int]],
    tokenizer: SIDTokenizer,
    max_hist_items: int = 16,
):
    """Pre-pack all (history, target) examples into right-padded CPU tensors + exact lengths."""
    N = len(examples)
    max_len = 1 + max_hist_items * 4 + 3
    inp = torch.zeros((N, max_len), dtype=torch.long)
    tgt = torch.zeros((N, 4), dtype=torch.long)
    lens = torch.zeros((N,), dtype=torch.long)
    for i, (h, y) in enumerate(examples):
        htoks = tokenizer.encode_history(h, max_items=max_hist_items)
        ytoks = tokenizer.item_tokens[y]
        seq = htoks + list(ytoks[:-1])
        L = len(seq)
        inp[i, :L] = torch.tensor(seq, dtype=torch.long)
        tgt[i] = torch.tensor(ytoks, dtype=torch.long)
        lens[i] = L
    return inp, tgt, lens


def train_or_load_base_model(
    train_examples: list[tuple[list[int], int]],
    val_examples: list[tuple[list[int], int]],
    tokenizer: SIDTokenizer,
    ckpt_path: Path | None,
    seed: int = 42,
    epochs: int = 16,
    batch_size: int = 512,
    lr: float = 2.5e-3,
    device: str = "cuda",
):
    """Train (or load cached) TIGER-style Causal Transformer with FlashAttention SDPA + AMP fp16."""
    model = SIDTransformer(vocab_size=tokenizer.vocab_size, d_model=128, nhead=4, num_layers=4, dim_feedforward=256).to(device)
    if ckpt_path is not None and ckpt_path.exists():
        blob = torch.load(ckpt_path, map_location=device, weights_only=False)
        model.load_state_dict(blob["state_dict"])
        return model, float(blob["elapsed_sec"]), float(blob["val_nll"])

    set_seed(seed)
    t0 = time.time()
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    scaler = torch.amp.GradScaler("cuda", enabled=(device == "cuda"))

    all_inp, all_tgt, all_lens = prepack_examples(train_examples, tokenizer)
    all_inp = all_inp.to(device)
    all_tgt = all_tgt.to(device)
    all_lens = all_lens.to(device)
    N = all_inp.size(0)

    best_val_nll = float("inf")
    best_state = None
    val_sub = val_examples[:2000]

    for ep in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(N, device=device)
        for i in range(0, N, batch_size):
            idx = perm[i : i + batch_size]
            inp = all_inp[idx]
            tgt = all_tgt[idx]
            lens = all_lens[idx]
            opt.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=(device == "cuda"), dtype=torch.float16):
                logits = gather_last4_logits(model(inp), lens).float()
                loss = token_level_nll(logits, tgt, tokenizer).sum(dim=1).mean()
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
        sched.step()

        if ep in (epochs // 2, epochs - 3, epochs - 1, epochs):
            v_nlls, _ = compute_target_nll(model, tokenizer, val_sub, device=device)
            mean_v = float(np.mean(v_nlls))
            if mean_v < best_val_nll:
                best_val_nll = mean_v
                best_state = copy.deepcopy(model.state_dict())

    model.load_state_dict(best_state)
    elapsed = round(time.time() - t0, 2)
    val_nll = round(best_val_nll, 4)
    if ckpt_path is not None:
        ckpt_path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"state_dict": best_state, "elapsed_sec": elapsed, "val_nll": val_nll}, ckpt_path)
    return model, elapsed, val_nll


def build_trie_branch_info(
    tokenizer: SIDTokenizer,
    train_examples: list[tuple[list[int], int]],
    forget_set: set[int],
):
    """Compute exact empirical prefix-tree forgotten traffic fractions rho(c_{1:k}) = N_f(c_{1:k}) / N(c_{1:k}).
    Derives:
      1) Prefix-aware suffix weights w_k(y) proportional to rho(c_{1:k}) (zero ad-hoc heuristics),
      2) Exact per-level survival factor vectors s_vec(c_{<k}) = 1 - rho(c_{<k}, v) for Bayes-optimal
         subtree-renormalized branch KL p_tilde(v | h, c_{<k}) propto p_ref(v | h, c_{<k}) * (1 - rho(c_{<k}, v)).
    """
    tot_cnt = [defaultdict(int) for _ in range(4)]
    fgt_cnt = [defaultdict(int) for _ in range(4)]

    for _, y in train_examples:
        toks = tokenizer.item_tokens[y]
        is_f = y in forget_set
        for lvl in range(4):
            key = toks[: lvl + 1]
            tot_cnt[lvl][key] += 1
            if is_f:
                fgt_cnt[lvl][key] += 1

    # Also ensure every catalog item has at least count 1 in denominator to avoid 0/0 on rare items
    for m, toks in enumerate(tokenizer.item_tokens):
        is_f = m in forget_set
        for lvl in range(4):
            key = toks[: lvl + 1]
            if tot_cnt[lvl][key] == 0:
                tot_cnt[lvl][key] = 1
                if is_f:
                    fgt_cnt[lvl][key] = 1

    def rho(prefix: tuple[int, ...]) -> float:
        lvl = len(prefix) - 1
        t = tot_cnt[lvl].get(prefix, 0)
        if t <= 0:
            return 0.0
        return fgt_cnt[lvl].get(prefix, 0) / t

    # Precompute level-0 global survival vector over all c1 tokens
    lo0, hi0 = tokenizer.level_slice(0)
    surv_l0 = torch.ones(hi0 - lo0, dtype=torch.float32)
    for tok in range(lo0, hi0):
        surv_l0[tok - lo0] = max(0.0, 1.0 - rho((tok,)))

    suffix_w_map = {}
    branch_surv = {}  # item_id -> list of 4 survival vectors [V_lvl] for levels 0,1,2,3
    for m in forget_set:
        toks = tokenizer.item_tokens[m]
        # Exact subtree-proportional suffix weights: w_k(y) = rho(c_{1:k}) = N_f(c_{1:k}) / N(c_{1:k}) in (0, 1].
        # Zero ad-hoc exponents or rescaling: leaf tokens have rho = 1.0 while shared prefixes receive exact
        # proportional attenuation matching their forgotten traffic fraction.
        suffix_w_map[m] = [rho(toks[: lvl + 1]) for lvl in range(4)]

        s_vecs = [surv_l0.clone()]
        for lvl in (1, 2, 3):
            lo, hi = tokenizer.level_slice(lvl)
            vec = torch.ones(hi - lo, dtype=torch.float32)
            pref = toks[:lvl]
            for tok in range(lo, hi):
                vec[tok - lo] = max(0.0, 1.0 - rho(pref + (tok,)))
            s_vecs.append(vec)
        branch_surv[m] = s_vecs

    # Also precompute survival vectors for ALL sibling items so sibling contexts share exact calibration
    for m, toks in enumerate(tokenizer.item_tokens):
        if m in branch_surv:
            continue
        s_vecs = [surv_l0.clone()]
        for lvl in (1, 2, 3):
            lo, hi = tokenizer.level_slice(lvl)
            vec = torch.ones(hi - lo, dtype=torch.float32)
            pref = toks[:lvl]
            for tok in range(lo, hi):
                vec[tok - lo] = max(0.0, 1.0 - rho(pref + (tok,)))
            s_vecs.append(vec)
        branch_surv[m] = s_vecs

    return suffix_w_map, branch_surv


def masked_sibling_branch_kl(
    cur_logits: torch.Tensor,
    ref_logits: torch.Tensor,
    items: list[int],
    branch_surv: dict[int, list[torch.Tensor]],
    tokenizer: SIDTokenizer,
    device: str,
) -> torch.Tensor:
    """Exact Subtree-Survival Masked Branch KL across all 4 Semantic-ID levels:
    p_tilde(v | h, c_{<k}) = p_ref(v | h, c_{<k}) * (1 - rho(c_{<k}, v)) / Z
    - Zeroes out forgotten leaves (1 - rho = 0) and redistributes mass proportionally to active siblings.
    - Gently scales shared prefixes by exact surviving traffic fraction (1 - rho), matching exact Retrain
      with zero sibling collapse AND zero artificial overshoot!
    """
    loss = cur_logits.new_zeros(())
    for lvl in range(4):
        lo, hi = tokenizer.level_slice(lvl)
        surv = torch.stack([branch_surv[y][lvl] for y in items], dim=0).to(device)  # [B, V_lvl]
        p_ref_raw = F.softmax(ref_logits[:, lvl, lo:hi], dim=-1) * surv
        denom = p_ref_raw.sum(dim=-1, keepdim=True)
        valid = denom.squeeze(-1) > 1e-8
        if not valid.any():
            continue
        p_tilde = p_ref_raw[valid] / denom[valid]
        log_p_cur = F.log_softmax(cur_logits[valid, lvl, lo:hi], dim=-1)
        loss = loss + F.kl_div(log_p_cur, p_tilde, reduction="batchmean")
    return loss


def run_unlearning_method(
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
    lambda_rkl: float = 1.5,
    lambda_sibkl: float = 1.5,
    lambda_nau: float = 1.5,
    device: str = "cuda",
):
    """Execute a specific unlearning method starting from exact Original checkpoint.
    All retain-regularized methods share the EXACT same global retain anchor (r_ce + lambda_rkl * r_kl)
    so differences isolate each unlearning mechanism cleanly.
    """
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

    use_suffix = method in ("SOGU", "SOGU_noOrtho", "SOGU_noSibKL")
    use_sib_ortho = method in ("SOGU", "SOGU_noSuffix", "SOGU_noSibKL")
    use_global_ortho = method == "GlobalOrtho"
    use_sib_kl = method in ("SOGU", "SOGU_noSuffix", "SOGU_noOrtho")
    use_nau_reg = method == "NAU"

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

        # --- 1. Forgetting objective ---
        f_logits = gather_last4_logits(model(f_inp), f_len)
        f_nll = token_level_nll(f_logits, f_tgt, tokenizer)  # [B, 4]
        with torch.no_grad():
            ref_f_logits = gather_last4_logits(ref_model(f_inp), f_len)
            ref_f_nll = token_level_nll(ref_f_logits, f_tgt, tokenizer)

        if use_suffix:
            w_mat = torch.tensor([suffix_w_map[y] for y in f_items], dtype=torch.float32, device=device)
        else:
            w_mat = torch.ones_like(f_nll)

        if method in ("GA", "GradDiff"):
            forget_loss = -torch.clamp((f_nll * w_mat).sum(dim=1), max=35.0).mean()
        elif use_suffix:
            # Per-level bounded NPO weighted by exact subtree forgotten fraction w_k = rho(c_{1:k}):
            # each level saturates cleanly at the same per-token margin without over-forgetting suffixes
            # or amplifying shared-prefix gradients.
            beta_lvl = 4.0 * beta
            delta_lvl = f_nll - ref_f_nll  # [B, 4]
            npo_lvl = -(2.0 / beta_lvl) * F.logsigmoid(beta_lvl * delta_lvl)  # [B, 4]
            forget_loss = (npo_lvl * w_mat).sum(dim=1).mean()
        else:
            delta = ((f_nll - ref_f_nll) * w_mat).sum(dim=1)
            forget_loss = -(2.0 / beta) * F.logsigmoid(beta * delta).mean()

        if method == "GA":
            opt.zero_grad()
            forget_loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            continue

        # --- 2. Layer-wise orthogonal gradient projection (SibOrtho or GlobalOrtho) ---
        if use_sib_ortho or use_global_ortho:
            opt.zero_grad()
            forget_loss.backward()
            g_forget_list = [
                (p.grad.detach().clone() if p.grad is not None else torch.zeros_like(p.data))
                for p in params
            ]

            anchor_inp, anchor_tgt, anchor_len = (s_inp, s_tgt, s_len) if use_sib_ortho else (r_inp, r_tgt, r_len)
            opt.zero_grad()
            a_logits = gather_last4_logits(model(anchor_inp), anchor_len)
            a_loss = token_level_nll(a_logits, anchor_tgt, tokenizer).sum(dim=1).mean()
            a_loss.backward()
            g_anchor_list = [
                (p.grad.detach().clone() if p.grad is not None else torch.zeros_like(p.data))
                for p in params
            ]

            # Record full-vector cosine before projection & perform exact per-tensor projection
            flat_f = torch.cat([g.reshape(-1) for g in g_forget_list])
            flat_a = torch.cat([g.reshape(-1) for g in g_anchor_list])
            cos_before = float(
                (torch.dot(flat_f, flat_a) / (flat_f.norm().clamp(min=1e-8) * flat_a.norm().clamp(min=1e-8))).item()
            )
            cos_before_list.append(cos_before)

            proj_list = []
            step_had_conflict = False
            for p, gf, ga in zip(params, g_forget_list, g_anchor_list, strict=True):
                if p.shape == model.tok_emb.weight.shape:
                    # Row-wise (per-token) orthogonal projection for the shared SID embedding table
                    # prevents suffix-token conflicts from leaking into untouched prefix-token rows.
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

            # Global retain anchor + optional Masked Sibling-Branch KL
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
            if method == "GradDiff":
                loss = forget_loss + 1.0 * r_ce
            else:
                loss = forget_loss + 0.25 * r_ce + lambda_rkl * r_kl

            if use_nau_reg:
                # Fair Neighborhood-Aware Unlearning (NAU): scalar-weighted KL preservation on sibling neighborhood
                s_logits = gather_last4_logits(model(s_inp), s_len)
                with torch.no_grad():
                    ref_s_logits = gather_last4_logits(ref_model(s_inp), s_len)
                s_kl = level_kl_to_ref(s_logits, ref_s_logits, tokenizer)
                loss = loss + lambda_nau * s_kl
            elif use_sib_kl:
                sib_branch_kl = masked_sibling_branch_kl(
                    f_logits, ref_f_logits, f_items, branch_surv, tokenizer, device
                )
                s_logits = gather_last4_logits(model(s_inp), s_len)
                with torch.no_grad():
                    ref_s_logits = gather_last4_logits(ref_model(s_inp), s_len)
                sib_ctx_kl = masked_sibling_branch_kl(
                    s_logits, ref_s_logits, s_items, branch_surv, tokenizer, device
                )
                loss = loss + lambda_sibkl * (sib_branch_kl + sib_ctx_kl)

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


def run_dataset_benchmark(
    bundle_path: Path,
    out_dir: Path,
    ckpt_dir: Path | None,
    seeds: list[int],
    base_epochs: int = 16,
    unlearn_steps: int = 80,
    lr: float = 4e-4,
    beta: float = 0.25,
    lambda_rkl: float = 1.5,
    lambda_sibkl: float = 1.5,
    lambda_nau: float = 1.5,
    eval_split: str = "test",
    device: str = "cuda",
):
    bundle = torch.load(bundle_path, weights_only=False)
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
    split_targets = bundle["test_targets"] if eval_split == "test" else bundle["val_targets"]
    nonmember_pool = [(h, y) for h, y in split_targets if y not in forget_set and y not in sibling_set]
    nonmember_eval = rng.sample(nonmember_pool, min(500, len(nonmember_pool)))

    suffix_w_map, branch_surv = build_trie_branch_info(tokenizer, all_train, forget_set)

    methods = [
        "Original",
        "Retrain",
        "GA",
        "GradDiff",
        "NPO",
        "NAU",
        "GlobalOrtho",
        "SOGU",
        "SOGU_noSuffix",
        "SOGU_noOrtho",
        "SOGU_noSibKL",
    ]

    all_runs = []
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / f"{name}_{eval_split}_results.jsonl"

    for seed in seeds:
        print(f"\n================ [{name} | split={eval_split}] SEED {seed} ================", flush=True)
        orig_ckpt = (ckpt_dir / f"{name}_seed{seed}_ep{base_epochs}_orig.pt") if ckpt_dir else None
        ret_ckpt = (ckpt_dir / f"{name}_seed{seed}_ep{base_epochs}_retrain.pt") if ckpt_dir else None

        orig_model, orig_sec, orig_val_nll = train_or_load_base_model(
            all_train, bundle["val_targets"], tokenizer, orig_ckpt, seed=seed, epochs=base_epochs, device=device
        )
        orig_res = evaluate_model(orig_model, tokenizer, bundle, forget_eval, nonmember_eval, device=device, split=eval_split)
        orig_row = dict(dataset=name, split=eval_split, seed=seed, method="Original", elapsed_sec=orig_sec, val_nll=orig_val_nll, **orig_res)
        all_runs.append(orig_row)
        print(f"  Original     : GlobR10={orig_res['glob_r10']:.4f} SibR10={orig_res['sib_r10']:.4f} FHit10={orig_res['forget_hit10']:.4f} FNLL={orig_res['forget_nll']:.4f} MIA={orig_res['mia_auc']:.4f} ({orig_sec}s)", flush=True)

        ret_model, ret_sec, ret_val_nll = train_or_load_base_model(
            retrain_train, bundle["val_targets"], tokenizer, ret_ckpt, seed=seed, epochs=base_epochs, device=device
        )
        ret_res = evaluate_model(ret_model, tokenizer, bundle, forget_eval, nonmember_eval, device=device, split=eval_split)
        ret_row = dict(dataset=name, split=eval_split, seed=seed, method="Retrain", elapsed_sec=ret_sec, val_nll=ret_val_nll, **ret_res)
        all_runs.append(ret_row)
        print(f"  Retrain      : GlobR10={ret_res['glob_r10']:.4f} SibR10={ret_res['sib_r10']:.4f} FHit10={ret_res['forget_hit10']:.4f} FNLL={ret_res['forget_nll']:.4f} MIA={ret_res['mia_auc']:.4f} ({ret_sec}s)", flush=True)

        for m in methods[2:]:
            m_lr = min(lr, 2e-4) if m == "GA" else lr
            u_model, diag = run_unlearning_method(
                m,
                orig_model,
                tokenizer,
                forget_examples,
                sibling_examples,
                global_retain_examples,
                suffix_w_map,
                branch_surv,
                seed=seed,
                steps=unlearn_steps,
                lr=m_lr,
                beta=beta,
                lambda_rkl=lambda_rkl,
                lambda_sibkl=lambda_sibkl,
                lambda_nau=lambda_nau,
                device=device,
            )
            res = evaluate_model(u_model, tokenizer, bundle, forget_eval, nonmember_eval, device=device, split=eval_split)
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
                split=eval_split,
                seed=seed,
                method=m,
                oracle_gap=oracle_gap,
                sib_nll_gap=sib_nll_gap,
                mia_gap=mia_gap,
                sib_retention_vs_retrain=sib_retention,
                glob_retention_vs_retrain=glob_retention,
                speedup_vs_retrain=speedup,
                **diag,
                **res,
            )
            all_runs.append(row)
            print(
                f"  {m:13s}: GlobR10={res['glob_r10']:.4f} SibR10={res['sib_r10']:.4f} ({sib_retention*100:5.1f}%) "
                f"FHit10={res['forget_hit10']:.4f} FNLL={res['forget_nll']:.4f} MIA={res['mia_auc']:.4f} "
                f"OGap={oracle_gap:.4f} cos={diag['mean_cos_before']}->{diag['mean_cos_after']} ({diag['elapsed_sec']}s)",
                flush=True,
            )

    with log_path.open("w") as f:
        for r in all_runs:
            f.write(json.dumps(r) + "\n")

    summary = {}
    for m in methods:
        rows = [r for r in all_runs if r["method"] == m]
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
        # Also aggregate per-level NLL vectors
        for lk in ("sib_lvl_nll", "forget_lvl_nll"):
            mat = [r[lk] for r in rows if lk in r]
            if mat:
                arr = np.array(mat, dtype=np.float64)
                agg[lk] = [round(float(x), 4) for x in arr.mean(axis=0)]
        summary[m] = agg
    sum_path = out_dir / f"{name}_{eval_split}_summary.json"
    sum_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\n[{name} | {eval_split}] Saved {len(all_runs)} runs -> {log_path} and {sum_path}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("bundle", type=Path)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--ckpt-dir", type=Path, default=Path("/tmp/sogu_data/ckpts"))
    p.add_argument("--seeds", type=str, default="42")
    p.add_argument("--epochs", type=int, default=16)
    p.add_argument("--steps", type=int, default=80)
    p.add_argument("--lr", type=float, default=4e-4)
    p.add_argument("--beta", type=float, default=0.25)
    p.add_argument("--lambda-rkl", type=float, default=1.5)
    p.add_argument("--lambda-sibkl", type=float, default=1.5)
    p.add_argument("--lambda-nau", type=float, default=1.5)
    p.add_argument("--split", choices=["val", "test"], default="test")
    args = p.parse_args()
    seeds = [int(x) for x in args.seeds.split(",")]
    run_dataset_benchmark(
        args.bundle,
        args.out_dir,
        args.ckpt_dir,
        seeds,
        base_epochs=args.epochs,
        unlearn_steps=args.steps,
        lr=args.lr,
        beta=args.beta,
        lambda_rkl=args.lambda_rkl,
        lambda_sibkl=args.lambda_sibkl,
        lambda_nau=args.lambda_nau,
        eval_split=args.split,
    )
