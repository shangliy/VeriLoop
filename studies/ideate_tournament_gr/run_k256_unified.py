"""Unified TIGER-Scale (d=256, L=4) K=256 Benchmark & Mechanism Isolation on Amazon-Pet.

Single source of truth for all K=256, L=4 tables, figures, latencies, and ablations:
  Part A: Validation-set (val_targets) selection of tau in {0.08, 0.20, 0.35, 0.50} (zero test leakage).
  Part B: 5-seed (42..46) main benchmark comparing:
    - MSL (token-level trie-masked CE)
    - PAG_Lookahead (auxiliary lookahead head on MSL)
    - LML_ItemCE (loss-matched item-level sampled softmax, tau_tok=1.0, tau_score=1.0)
    - OTM_MaxHeap (Bellman max-heap MSE + item CE)
    - SmoothTrop_Fixed (val-selected tau*, zero extra params/inference passes)
    - SmoothTrop_Anneal (annealed 1.0 -> tau*)
    Evaluated at B in {1, 5, 10, 15, 20, 30, 50} with synchronized ms/1k-users,
    Overall R@10, NDCG@10, Niche R@10 (bottom-25% L1 cardinality), Head R@10 (top-25% L1 cardinality),
    plus training wall-clock time and peak GPU memory.
  Part C: 3-seed (42..44) Mechanism Isolation & Temperature Factorial:
    - (tau_tok, tau_score) in {(1.0, 1.0), (1.0, 0.20), (0.20, 1.0), (0.20, 0.20), (tau*, tau*)}
    - Hard_Train (tau=0 tropical normalization during training & eval)
    - Inference-only tau scaling on LML_ItemCE (tau_ev=0.20 and Hard)
"""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, "/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr")
import run_tropgr_pilot as P  # noqa: E402
import run_k256_L4_bench as K256  # noqa: E402

OUT_PATH = Path("/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr/k256_unified_results.json")


def make_norm_fn(tau_tok: float | None, tau_score: float = 1.0, mask_val: float = -1e4):
    """Returns a differentiable trie-masked normalization function."""
    if tau_tok is None or tau_tok == 0.0:
        def hard_fn(z: torch.Tensor, m: torch.Tensor | None = None) -> torch.Tensor:
            zm = z.masked_fill(~m, mask_val) if m is not None else z
            return zm - zm.max(dim=-1, keepdim=True).values
        return hard_fn
    if abs(tau_tok - 1.0) < 1e-6 and abs(tau_score - 1.0) < 1e-6:
        def lml_fn(z: torch.Tensor, m: torch.Tensor | None = None) -> torch.Tensor:
            zm = z.masked_fill(~m, mask_val) if m is not None else z
            return F.log_softmax(zm, dim=-1)
        return lml_fn
    def smooth_fn(z: torch.Tensor, m: torch.Tensor | None = None) -> torch.Tensor:
        zm = z.masked_fill(~m, mask_val) if m is not None else z
        return tau_score * F.log_softmax(zm / tau_tok, dim=-1)
    return smooth_fn


@torch.no_grad()
def eval_unified(
    model: K256.SID4Transformer,
    eval_tau: float | None,
    targets: list,
    sid_table: np.ndarray,
    K: int,
    K4: int,
    l1_m,
    l2_m,
    get_l3_mask,
    get_l4_mask,
    niche_map: dict,
    head_map: dict,
    device: torch.device,
    beam_widths=(1, 5, 10, 15, 20, 30, 50),
    batch_size: int = 256,
):
    model.eval()
    norm_fn = make_norm_fn(eval_tau, tau_score=1.0 if eval_tau is None else eval_tau, mask_val=-1e9)
    if eval_tau is not None and abs(eval_tau - 1.0) < 1e-6:
        norm_fn = make_norm_fn(1.0, 1.0, mask_val=-1e9)

    # Warmup 1 batch so CUDA kernels don't skew latency of the first beam width
    warm_hs, warm_hm, _ = K256.collate4(targets[:min(batch_size, len(targets))], sid_table, K, K4)
    warm_hs, warm_hm = warm_hs.to(device), warm_hm.to(device)
    _ = model.encode_history(warm_hs, warm_hm)
    if device.type == "cuda":
        torch.cuda.synchronize()

    n_tot = len(targets)
    res = {
        bw: {"rec": 0.0, "ndcg": 0.0, "niche_rec": 0.0, "niche_n": 0, "head_rec": 0.0, "head_n": 0, "ms": 0.0}
        for bw in beam_widths
    }

    for st in range(0, n_tot, batch_size):
        chunk = targets[st : st + batch_size]
        hs, hm, tg = K256.collate4(chunk, sid_table, K, K4)
        hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
        B_sz = hs.size(0)
        t1, t2, t3, t4 = tg[:, 0], tg[:, 1], tg[:, 2], tg[:, 3]
        tg_list = tg.cpu().tolist()
        is_niche = torch.tensor([niche_map.get(tuple(x), False) for x in tg_list], device=device, dtype=torch.bool)
        is_head = torch.tensor([head_map.get(tuple(x), False) for x in tg_list], device=device, dtype=torch.bool)

        for bw in beam_widths:
            if device.type == "cuda":
                torch.cuda.synchronize()
            t_b0 = time.perf_counter()
            h0 = model.encode_history(hs, hm)
            s1 = norm_fn(model.head_l1(h0), l1_m.unsqueeze(0))
            if model.with_pag:
                h0_k = h0.unsqueeze(1).expand(B_sz, K, -1)
                e1_k = model.emb_l1.weight[:K].unsqueeze(0).expand(B_sz, K, -1)
                s1 = s1 + 0.3 * model.pag_l1(torch.cat([h0_k, e1_k], dim=-1)).squeeze(-1)
            k1 = min(bw, K)
            v1, i1 = torch.topk(s1, k=k1, dim=-1)

            h0e1 = h0.unsqueeze(1).expand(B_sz, k1, -1).reshape(B_sz * k1, -1)
            i1f = i1.reshape(-1)
            s2 = norm_fn(model.step2_logits(h0e1, i1f), l2_m[i1f])
            sc2 = (v1.reshape(-1, 1) + s2).reshape(B_sz, k1 * K)
            v2, idx2 = torch.topk(sc2, k=bw, dim=-1)
            b2_c1 = torch.gather(i1, 1, idx2 // K)
            b2_c2 = idx2 % K

            h0e = h0.unsqueeze(1).expand(B_sz, bw, -1).reshape(B_sz * bw, -1)
            c1f, c2f = b2_c1.reshape(-1), b2_c2.reshape(-1)
            s3 = norm_fn(model.step3_logits(h0e, c1f, c2f), get_l3_mask(c1f, c2f))
            sc3 = (v2.reshape(-1, 1) + s3).reshape(B_sz, bw * K)
            v3, idx3 = torch.topk(sc3, k=bw, dim=-1)
            b3_p = idx3 // K
            b3_c3 = idx3 % K
            b3_c1 = torch.gather(b2_c1, 1, b3_p)
            b3_c2 = torch.gather(b2_c2, 1, b3_p)

            c1f4, c2f4, c3f4 = b3_c1.reshape(-1), b3_c2.reshape(-1), b3_c3.reshape(-1)
            s4 = norm_fn(model.step4_logits(h0e, c1f4, c2f4, c3f4), get_l4_mask(c1f4, c2f4, c3f4))
            sc4 = (v3.reshape(-1, 1) + s4).reshape(B_sz, bw * K4)
            _, idx4 = torch.topk(sc4, k=bw, dim=-1)
            b4_p = idx4 // K4
            b4_c4 = idx4 % K4
            b4_c1 = torch.gather(b3_c1, 1, b4_p)
            b4_c2 = torch.gather(b3_c2, 1, b4_p)
            b4_c3 = torch.gather(b3_c3, 1, b4_p)
            if device.type == "cuda":
                torch.cuda.synchronize()
            res[bw]["ms"] += (time.perf_counter() - t_b0) * 1000.0

            k_eval = min(bw, 10)
            hit = (
                (b4_c1[:, :k_eval] == t1.unsqueeze(1))
                & (b4_c2[:, :k_eval] == t2.unsqueeze(1))
                & (b4_c3[:, :k_eval] == t3.unsqueeze(1))
                & (b4_c4[:, :k_eval] == t4.unsqueeze(1))
            )
            any_h = hit.any(dim=-1)
            rk = torch.argmax(hit.int(), dim=-1)
            nd = torch.where(any_h, 1.0 / torch.log2(rk.float() + 2.0), torch.zeros_like(rk, dtype=torch.float))
            res[bw]["rec"] += any_h.float().sum().item()
            res[bw]["ndcg"] += nd.sum().item()
            res[bw]["niche_rec"] += (any_h & is_niche).float().sum().item()
            res[bw]["niche_n"] += is_niche.int().sum().item()
            res[bw]["head_rec"] += (any_h & is_head).float().sum().item()
            res[bw]["head_n"] += is_head.int().sum().item()

    return {
        str(bw): {
            "recall_at_k": round(res[bw]["rec"] / n_tot, 5),
            "ndcg_at_k": round(res[bw]["ndcg"] / n_tot, 5),
            "niche_recall": round(res[bw]["niche_rec"] / max(1, res[bw]["niche_n"]), 5),
            "head_recall": round(res[bw]["head_rec"] / max(1, res[bw]["head_n"]), 5),
            "ms_per_1k_users": round(res[bw]["ms"] / (n_tot / 1000.0), 2),
        }
        for bw in beam_widths
    }


def train_one(
    arm: str,
    seed: int,
    train_pairs: list,
    sids: list,
    sid_table: np.ndarray,
    K: int,
    K4: int,
    l1_m,
    l2_m,
    get_l3_mask,
    get_l4_mask,
    device: torch.device,
    tau_tok: float | None = 1.0,
    tau_score: float = 1.0,
    anneal_end: float | None = None,
    with_pag: bool = False,
    epochs: int = 6,
    batch_size: int = 512,
    n_neg: int = 63,
):
    P.set_seed(seed)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()
    model = K256.SID4Transformer(K=K, K4=K4, d_model=256, n_heads=4, n_layers=4, with_pag=with_pag).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-2)
    unique_s4_t = torch.tensor(sids, dtype=torch.long, device=device)
    order = list(range(len(train_pairs)))
    t0 = time.time()

    for ep in range(epochs):
        if anneal_end is not None:
            cur_tau = float(1.0 * (anneal_end ** (ep / max(1, epochs - 1))))
            fn = make_norm_fn(cur_tau, cur_tau, mask_val=-1e4)
        else:
            fn = make_norm_fn(tau_tok, tau_score, mask_val=-1e4)

        model.train()
        random.Random(seed * 100 + ep).shuffle(order)
        for st in range(0, len(order), batch_size):
            batch = [train_pairs[i] for i in order[st : st + batch_size]]
            hs, hm, tg = K256.collate4(batch, sid_table, K, K4)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            B_sz = hs.size(0)
            c1, c2, c3, c4 = tg[:, 0], tg[:, 1], tg[:, 2], tg[:, 3]

            with torch.amp.autocast("cuda", dtype=torch.bfloat16):
                h0 = model.encode_history(hs, hm)
                if arm in ("MSL", "PAG_Lookahead"):
                    z1 = model.head_l1(h0).masked_fill(~l1_m.unsqueeze(0), -1e4)
                    z2 = model.step2_logits(h0, c1).masked_fill(~l2_m[c1], -1e4)
                    z3 = model.step3_logits(h0, c1, c2).masked_fill(~get_l3_mask(c1, c2), -1e4)
                    z4 = model.step4_logits(h0, c1, c2, c3).masked_fill(~get_l4_mask(c1, c2, c3), -1e4)
                    loss = F.cross_entropy(z1, c1) + F.cross_entropy(z2, c2) + F.cross_entropy(z3, c3) + F.cross_entropy(z4, c4)
                    if with_pag:
                        neg_c1 = torch.randint(0, K, (B_sz,), device=device)
                        pos_p = model.pag_l1(torch.cat([h0, model.emb_l1(c1)], dim=-1)).squeeze(-1)
                        neg_p = model.pag_l1(torch.cat([h0, model.emb_l1(neg_c1)], dim=-1)).squeeze(-1)
                        loss = loss + 0.5 * (
                            F.binary_cross_entropy_with_logits(pos_p, torch.ones_like(pos_p))
                            + F.binary_cross_entropy_with_logits(neg_p, torch.zeros_like(neg_p))
                        )
                else:
                    s1_t = fn(model.head_l1(h0), l1_m.unsqueeze(0))
                    ps1 = s1_t[torch.arange(B_sz, device=device), c1]
                    s2_t = fn(model.step2_logits(h0, c1), l2_m[c1])
                    ps2 = s2_t[torch.arange(B_sz, device=device), c2]
                    s3_t = fn(model.step3_logits(h0, c1, c2), get_l3_mask(c1, c2))
                    ps3 = s3_t[torch.arange(B_sz, device=device), c3]
                    s4_t = fn(model.step4_logits(h0, c1, c2, c3), get_l4_mask(c1, c2, c3))
                    ps4 = s4_t[torch.arange(B_sz, device=device), c4]
                    pos_score = ps1 + ps2 + ps3 + ps4

                    neg_idx = torch.randint(0, len(sids), (B_sz, n_neg), device=device)
                    neg_s = unique_s4_t[neg_idx]
                    pos_eq = (neg_s == tg.unsqueeze(1)).all(dim=-1)
                    nc1, nc2, nc3, nc4 = (
                        neg_s[:, :, 0].reshape(-1),
                        neg_s[:, :, 1].reshape(-1),
                        neg_s[:, :, 2].reshape(-1),
                        neg_s[:, :, 3].reshape(-1),
                    )
                    h0_r = h0.unsqueeze(1).expand(B_sz, n_neg, -1).reshape(B_sz * n_neg, -1)
                    ns1 = s1_t.gather(1, neg_s[:, :, 0]).reshape(-1)
                    ns2 = fn(model.step2_logits(h0_r, nc1), l2_m[nc1])[torch.arange(B_sz * n_neg, device=device), nc2]
                    ns3 = fn(model.step3_logits(h0_r, nc1, nc2), get_l3_mask(nc1, nc2))[torch.arange(B_sz * n_neg, device=device), nc3]
                    ns4 = fn(model.step4_logits(h0_r, nc1, nc2, nc3), get_l4_mask(nc1, nc2, nc3))[torch.arange(B_sz * n_neg, device=device), nc4]
                    neg_scores = (ns1 + ns2 + ns3 + ns4).reshape(B_sz, n_neg).masked_fill(pos_eq, -1e4)
                    loss = F.cross_entropy(
                        torch.cat([pos_score.unsqueeze(1), neg_scores], dim=1),
                        torch.zeros(B_sz, dtype=torch.long, device=device),
                    )
                    if arm == "OTM_MaxHeap":
                        loss = loss + 0.1 * (
                            F.mse_loss(ps1, s2_t.max(-1).values.detach())
                            + F.mse_loss(ps2, s3_t.max(-1).values.detach())
                            + F.mse_loss(ps3, s4_t.max(-1).values.detach())
                        )

            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    if device.type == "cuda":
        torch.cuda.synchronize()
    tr_sec = round(time.time() - t0, 1)
    peak_mb = round(torch.cuda.max_memory_allocated() / 1e6, 1) if device.type == "cuda" else 0.0
    return model, tr_sec, peak_mb


def aggregate_runs(runs: list[dict]) -> dict:
    arms_seen = list(dict.fromkeys(r["arm"] for r in runs))
    summary = {}
    for arm in arms_seen:
        sub = [r for r in runs if r["arm"] == arm]
        bws = list(sub[0]["beam"].keys())
        summary[arm] = {
            "n_seeds": len(sub),
            "train_sec_mean": round(float(np.mean([r["train_sec"] for r in sub])), 1),
            "peak_mem_mb_mean": round(float(np.mean([r["peak_mem_mb"] for r in sub])), 1),
            "beam": {
                bw: {
                    k: {
                        "mean": round(float(np.mean([r["beam"][bw][k] for r in sub])), 5),
                        "std": round(float(np.std([r["beam"][bw][k] for r in sub])), 5),
                    }
                    for k in ("recall_at_k", "ndcg_at_k", "niche_recall", "head_recall", "ms_per_1k_users")
                }
                for bw in bws
            },
        }
    return summary


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(K256.BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids = [tuple(int(x) for x in s) for s in bundle["sids"]]
    K = int(bundle["codebook_size"])
    K4 = max(s[3] for s in sids) + 1
    sid_table = np.array(sids, dtype=np.int64)
    train_pairs = random.Random(2026).sample(bundle["train_pairs"], 180000)
    val_targets = bundle["val_targets"]
    test_targets = bundle["test_targets"]

    l1_m, l2_m, get_l3_mask, get_l4_mask = K256.build_trie_tables(sids, K, K4, device)
    c1_counts = defaultdict(int)
    for c1, _, _, _ in sids:
        c1_counts[c1] += 1
    q25 = float(np.percentile(list(c1_counts.values()), 25))
    q75 = float(np.percentile(list(c1_counts.values()), 75))
    niche_map = {s: (c1_counts[s[0]] <= q25) for s in set(sids)}
    head_map = {s: (c1_counts[s[0]] >= q75) for s in set(sids)}

    # Verify algebraic identity numerically
    rng_z = torch.randn(4, 16)
    rng_m = torch.ones(4, 16, dtype=torch.bool)
    diff = (make_norm_fn(0.2, 0.2)(rng_z, rng_m) - (0.2 * F.log_softmax(rng_z / 0.2, dim=-1))).abs().max().item()
    print(f"Algebraic identity max abs diff: {diff:.2e}", flush=True)

    # Part A: Validation tau selection (seed 42 on val_targets)
    val_sweep = {}
    for cand_tau in [0.08, 0.20, 0.35, 0.50]:
        m, tr_s, mem = train_one("SmoothTrop_ValCand", 42, train_pairs, sids, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, device, tau_tok=cand_tau, tau_score=cand_tau)
        ev = eval_unified(m, cand_tau, val_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, head_map, device, beam_widths=(1, 10, 50))
        val_sweep[str(cand_tau)] = ev
        print(f"[ValSweep tau={cand_tau}] B10={ev['10']['recall_at_k']:.5f} B50={ev['50']['recall_at_k']:.5f} Niche={ev['10']['niche_recall']:.5f}", flush=True)
    best_tau = float(max(val_sweep.keys(), key=lambda t: val_sweep[t]["10"]["recall_at_k"]))
    print(f"Selected tau* on val_targets = {best_tau}", flush=True)

    main_runs = []
    ablation_runs = []
    seeds_main = [42, 43, 44, 45, 46]
    seeds_abl = [42, 43, 44]
    all_bws = (1, 5, 10, 15, 20, 30, 50)

    # Part B: 5-Seed Main Benchmark
    for arm, kwargs, etau, bws in [
        ("MSL", dict(tau_tok=1.0, tau_score=1.0), 1.0, all_bws),
        ("PAG_Lookahead", dict(tau_tok=1.0, tau_score=1.0, with_pag=True), 1.0, all_bws),
        ("LML_ItemCE", dict(tau_tok=1.0, tau_score=1.0), 1.0, all_bws),
        ("OTM_MaxHeap", dict(tau_tok=None, tau_score=1.0), None, (1, 5, 10, 50)),
        ("SmoothTrop_Fixed", dict(tau_tok=best_tau, tau_score=best_tau), best_tau, all_bws),
        ("SmoothTrop_Anneal", dict(anneal_end=best_tau), best_tau, all_bws),
    ]:
        for s in seeds_main:
            m, tr_s, mem = train_one(arm, s, train_pairs, sids, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, device, **kwargs)
            ev = eval_unified(m, etau, test_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, head_map, device, beam_widths=bws)
            main_runs.append({"arm": arm, "seed": s, "train_sec": tr_s, "peak_mem_mb": mem, "beam": ev})
            print(f"[Main | {arm:17s} s={s}] B1={ev['1']['recall_at_k']:.4f} B10={ev['10']['recall_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} Head={ev['10']['head_recall']:.4f} B50={ev['50']['recall_at_k']:.4f} lat10={ev['10']['ms_per_1k_users']:.1f}ms ({tr_s}s)", flush=True)

            # Reuse LML_ItemCE checkpoints for inference-only ablation on seeds 42..44
            if arm == "LML_ItemCE" and s in seeds_abl:
                ablation_runs.append({"arm": "Iso_10_10_Eval10", "seed": s, "train_sec": tr_s, "peak_mem_mb": mem, "beam": ev})
                for tag, inf_t in [("LML_Inf020", 0.20), ("LML_InfHard", None)]:
                    ev_inf = eval_unified(m, inf_t, test_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, head_map, device, beam_widths=(1, 10, 50))
                    ablation_runs.append({"arm": tag, "seed": s, "train_sec": tr_s, "peak_mem_mb": mem, "beam": ev_inf})
                    print(f"[Abl  | {tag:17s} s={s}] B10={ev_inf['10']['recall_at_k']:.4f} B50={ev_inf['50']['recall_at_k']:.4f} Niche={ev_inf['10']['niche_recall']:.4f}", flush=True)
            if arm == "SmoothTrop_Fixed" and s in seeds_abl:
                ablation_runs.append({"arm": f"SmoothTrop_{best_tau}", "seed": s, "train_sec": tr_s, "peak_mem_mb": mem, "beam": ev})

    # Part C: Mechanism Isolation (3 seeds)
    for arm, kwargs, etau in [
        ("Iso_10_020", dict(tau_tok=1.0, tau_score=0.20), 1.0),
        ("Iso_020_10", dict(tau_tok=0.20, tau_score=1.0), 0.20),
        ("SmoothTrop_020", dict(tau_tok=0.20, tau_score=0.20), 0.20),
        ("Hard_Train", dict(tau_tok=None, tau_score=1.0), None),
    ]:
        for s in seeds_abl:
            m, tr_s, mem = train_one(arm, s, train_pairs, sids, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, device, **kwargs)
            ev = eval_unified(m, etau, test_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, head_map, device, beam_widths=(1, 10, 50))
            ablation_runs.append({"arm": arm, "seed": s, "train_sec": tr_s, "peak_mem_mb": mem, "beam": ev})
            print(f"[Abl  | {arm:17s} s={s}] B1={ev['1']['recall_at_k']:.4f} B10={ev['10']['recall_at_k']:.4f} B50={ev['50']['recall_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} ({tr_s}s)", flush=True)

    payload = {
        "backbone": {"d_model": 256, "n_layers": 4, "n_heads": 4, "batch_size": 512, "epochs": 6, "n_neg": 63, "dtype": "bfloat16"},
        "val_sweep": val_sweep,
        "selected_tau": best_tau,
        "main_summary": aggregate_runs(main_runs),
        "ablation_summary": aggregate_runs(ablation_runs),
        "main_runs": main_runs,
        "ablation_runs": ablation_runs,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("Saved unified results to", OUT_PATH, flush=True)


if __name__ == "__main__":
    main()
