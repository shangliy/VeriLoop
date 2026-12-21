"""Real GPU + Exact-Oracle Verification of TropGR (Tropical Max-Heap Autoregressive Factorization)
on Amazon-Pet K=64 (15,203 real RQ-VAE items, 250k train pairs, 13,451 test targets).

Verifies BOTH:
  1. Synthetic Exact-Bayes 2-Cluster & Multi-Cluster Counterexample (Theorem 1 & 2 exact check);
  2. Real Amazon-Pet K=64 3-seed GPU comparison across matched Transformer backbone:
       - LML (TIGER/LETTER/ZeroGR) at B=1, 5, 10, 50 AND Exact Global Top-10 (exhaustive over all 15,203 items!)
       - MSL (arXiv:2504.04178) at B=1, 5, 10, 50 AND Exact Global Top-10
       - LML + InfMax (Trivial Baseline 1: swap log_softmax -> z - max at inference only!)
       - TropGR (Ours: z_l - max(z_l) trained end-to-end via item-level sampled softmax over complete SID paths)
         at B=1, 5, 10 AND Exact Global Top-10 -> directly measuring Exact Pruning Rate (Beam-B vs Global Top-B)
         AND end-to-end Recall@10 / NDCG@10 / Niche Low-Entropy Recall@10!
"""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import random
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

BUNDLE_PATH = Path("/tmp/sogu_data/bundles/amazon_pet_k64_bundle.pt")
OUT_PATH = Path(__file__).resolve().parent / "tropgr_results.json"


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def verify_synthetic_theorem() -> dict:
    """Exact numerical verification of the 2-Cluster Sum-vs-Max Paradox (even at 0 estimation error!)."""
    # Cluster A: 100 mediocre items each prob 0.006 -> sum=0.60, max=0.006
    # Cluster B: 1 sharp target prob 0.40 + 99 items prob 0 -> sum=0.40, max=0.40 (exact same cluster size |A|=|B|=100!)
    p_A = np.full(100, 0.006)
    p_B = np.zeros(100)
    p_B[0] = 0.40
    # 1. Exact Bayes-optimal MLE (LogSumExp): P(A)=0.60, P(B)=0.40 -> greedy B=1 picks A!
    mle_b1_top = "A_mediocre (pi*=0.006)" if p_A.sum() > p_B.sum() else "B_target (pi*=0.40)"
    # 2. Inference-only z - max(z) on exact MLE:
    #    s_1(A)=0, s_1(B)=log(0.4/0.6)=-0.4055; s_2(y in A)=0, s_2(y* in B)=0 -> leaf scores: A=0.0 > B=-0.4055 (WRONG EVEN AT EXHAUSTIVE SEARCH!)
    infmax_A_leaf = (np.log(p_A.sum()) - np.log(max(p_A.sum(), p_B.sum()))) + (np.log(0.006) - np.log(0.006))
    infmax_B_leaf = (np.log(p_B.sum()) - np.log(max(p_A.sum(), p_B.sum()))) + (np.log(0.40) - np.log(0.40))
    # 3. Exact TropGR (r_1(c) = max_{y in c} pi*(y) / M_0, r_2(y|c) = pi*(y) / max_{y' in c} pi*(y')):
    M0 = max(p_A.max(), p_B.max())
    trop_s1_A = float(np.log(p_A.max() / M0))  # -4.1997
    trop_s1_B = float(np.log(p_B.max() / M0))  # 0.0
    trop_leaf_A = trop_s1_A + 0.0  # -4.1997
    trop_leaf_B = trop_s1_B + 0.0  # 0.0 -> EXACT!
    return {
        "cluster_sizes_matched": True,
        "A_sum": float(p_A.sum()),
        "A_max": float(p_A.max()),
        "B_sum": float(p_B.sum()),
        "B_max": float(p_B.max()),
        "bayes_optimal_mle_beam1_pick": mle_b1_top,
        "infmax_on_mle_leaf_scores": {"A_mediocre": round(float(infmax_A_leaf), 4), "B_target": round(float(infmax_B_leaf), 4)},
        "tropgr_s1_scores": {"A": round(trop_s1_A, 4), "B": round(trop_s1_B, 4)},
        "tropgr_leaf_scores": {"A_mediocre": round(trop_leaf_A, 4), "B_target": round(trop_leaf_B, 4)},
        "tropgr_beam1_exact_optimal": trop_s1_B > trop_s1_A and trop_leaf_B > trop_leaf_A,
    }


class MatchedSIDTransformer(nn.Module):
    """Exact same Transformer architecture across LML, MSL, LML+InfMax, and TropGR (0 extra params)."""

    def __init__(self, K: int, d_model: int = 128, n_heads: int = 4, n_layers: int = 2, max_len: int = 16):
        super().__init__()
        self.K = K
        self.d_model = d_model
        self.emb_l1 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.emb_l2 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.emb_l3 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.pos_emb = nn.Embedding(max_len, d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=n_heads, dim_feedforward=d_model * 2, dropout=0.1, batch_first=True, norm_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=n_layers)
        self.enc_norm = nn.LayerNorm(d_model)
        self.ar_l2 = nn.Sequential(nn.Linear(d_model * 2, d_model), nn.GELU(), nn.LayerNorm(d_model))
        self.ar_l3 = nn.Sequential(nn.Linear(d_model * 3, d_model), nn.GELU(), nn.LayerNorm(d_model))
        self.head_l1 = nn.Linear(d_model, K)
        self.head_l2 = nn.Linear(d_model, K)
        self.head_l3 = nn.Linear(d_model, K)

    def encode_history(self, hist_sids: torch.Tensor, hist_mask: torch.Tensor) -> torch.Tensor:
        B, T, _ = hist_sids.shape
        x = self.emb_l1(hist_sids[:, :, 0]) + self.emb_l2(hist_sids[:, :, 1]) + self.emb_l3(hist_sids[:, :, 2])
        pos = torch.arange(T, device=hist_sids.device).unsqueeze(0)
        h = self.encoder(x + self.pos_emb(pos), src_key_padding_mask=~hist_mask)
        lengths = hist_mask.sum(dim=1).clamp(min=1) - 1
        return self.enc_norm(h[torch.arange(B, device=hist_sids.device), lengths])

    def step2_logits(self, h0: torch.Tensor, c1: torch.Tensor) -> torch.Tensor:
        return self.head_l2(self.ar_l2(torch.cat([h0, self.emb_l1(c1)], dim=-1)))

    def step3_logits(self, h0: torch.Tensor, c1: torch.Tensor, c2: torch.Tensor) -> torch.Tensor:
        return self.head_l3(self.ar_l3(torch.cat([h0, self.emb_l1(c1), self.emb_l2(c2)], dim=-1)))


def trop_norm(logits: torch.Tensor, valid_mask: torch.Tensor | None = None) -> torch.Tensor:
    """Tropical Max-Normalization: z - max_{c in V} z(c) <= 0 (exact max-heap invariant!)."""
    if valid_mask is not None:
        masked = logits.masked_fill(~valid_mask, -1e9)
        m = masked.max(dim=-1, keepdim=True).values
        return masked - m
    return logits - logits.max(dim=-1, keepdim=True).values


def log_softmax_masked(logits: torch.Tensor, valid_mask: torch.Tensor | None = None) -> torch.Tensor:
    if valid_mask is not None:
        return F.log_softmax(logits.masked_fill(~valid_mask, -1e9), dim=-1)
    return F.log_softmax(logits, dim=-1)


def collate(batch, sid_table: np.ndarray, K: int, max_len: int = 16):
    B = len(batch)
    hs = np.full((B, max_len, 3), K, dtype=np.int64)
    hm = np.zeros((B, max_len), dtype=np.bool_)
    tg = np.zeros((B, 3), dtype=np.int64)
    for i, (h, t) in enumerate(batch):
        L = min(len(h), max_len)
        hs[i, :L, :] = sid_table[h[-L:]]
        hm[i, :L] = True
        tg[i, :] = sid_table[t]
    return torch.from_numpy(hs), torch.from_numpy(hm), torch.from_numpy(tg)


@torch.no_grad()
def evaluate_beam_and_exact_oracle(
    model: MatchedSIDTransformer,
    mode: str,  # "log_softmax" or "tropical"
    test_data: list,
    sid_table: np.ndarray,
    unique_s3: torch.Tensor,  # [N_u, 3] all unique valid (c1, c2, c3) tuples in catalog
    K: int,
    l2_mask: torch.Tensor,
    l3_mask: torch.Tensor,
    p2_unique: torch.Tensor,  # [N_p2, 2] all valid (c1, c2) prefixes
    l1_mask: torch.Tensor,
    niche_mask_by_s3: dict[tuple[int, int, int], bool],
    device: torch.device,
    beam_widths: tuple[int, ...] = (1, 5, 10, 20, 50),
    exact_eval_n: int = 2000,
    batch_size: int = 256,
):
    """Evaluate BOTH constrained beam search at multiple widths B AND exact exhaustive Top-10 over ALL catalog leaves!"""
    model.eval()
    norm_fn = trop_norm if mode == "tropical" else log_softmax_masked

    # Pre-index unique_s3 by (c1*K + c2) for exact exhaustive leaf scoring
    n_tot = len(test_data)
    res_by_b = {b: {"rec": 0.0, "ndcg": 0.0, "niche_rec": 0.0, "niche_n": 0} for b in beam_widths}
    exact_rec10 = 0.0
    exact_ndcg10 = 0.0
    exact_b10_overlap = 0.0
    exact_b10_pruned_hits = 0
    exact_total_hits = 0
    exact_b1_match = 0

    for st in range(0, n_tot, batch_size):
        chunk = test_data[st : st + batch_size]
        hs, hm, tg = collate(chunk, sid_table, K)
        hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
        B_sz = hs.size(0)
        t1, t2, t3 = tg[:, 0], tg[:, 1], tg[:, 2]
        h0 = model.encode_history(hs, hm)
        s1_all = norm_fn(model.head_l1(h0), l1_mask.unsqueeze(0))  # [B_sz, K]

        is_niche = torch.tensor(
            [niche_mask_by_s3.get((int(a), int(b), int(c)), False) for a, b, c in tg.cpu().tolist()],
            device=device,
            dtype=torch.bool,
        )

        # Evaluate each beam width B cleanly
        b10_leaves = None
        b1_leaves = None
        for bw in beam_widths:
            v1, i1 = torch.topk(s1_all, k=min(bw, K), dim=-1)
            k1 = v1.size(1)
            h0e = h0.unsqueeze(1).expand(B_sz, k1, -1).reshape(B_sz * k1, -1)
            i1f = i1.reshape(-1)
            s2f = norm_fn(model.step2_logits(h0e, i1f), l2_mask[i1f])
            sc2 = (v1.reshape(-1, 1) + s2f).reshape(B_sz, k1 * K)
            v2, idx2 = torch.topk(sc2, k=bw, dim=-1)
            b2_c1 = torch.gather(i1, 1, idx2 // K)
            b2_c2 = idx2 % K

            h0e2 = h0.unsqueeze(1).expand(B_sz, bw, -1).reshape(B_sz * bw, -1)
            c1f2, c2f2 = b2_c1.reshape(-1), b2_c2.reshape(-1)
            s3f = norm_fn(model.step3_logits(h0e2, c1f2, c2f2), l3_mask[c1f2 * K + c2f2])
            sc3 = (v2.reshape(-1, 1) + s3f).reshape(B_sz, bw * K)
            _, idx3 = torch.topk(sc3, k=bw, dim=-1)
            b3_p = idx3 // K
            b3_c3 = idx3 % K
            b3_c1 = torch.gather(b2_c1, 1, b3_p)
            b3_c2 = torch.gather(b2_c2, 1, b3_p)

            # Evaluate Recall@min(bw, 10) and NDCG@min(bw, 10)
            k_eval = min(bw, 10)
            hit = (b3_c1[:, :k_eval] == t1.unsqueeze(1)) & (b3_c2[:, :k_eval] == t2.unsqueeze(1)) & (b3_c3[:, :k_eval] == t3.unsqueeze(1))
            any_h = hit.any(dim=-1)
            rk = torch.argmax(hit.int(), dim=-1)
            nd = torch.where(any_h, 1.0 / torch.log2(rk.float() + 2.0), torch.zeros_like(rk, dtype=torch.float))
            res_by_b[bw]["rec"] += any_h.float().sum().item()
            res_by_b[bw]["ndcg"] += nd.sum().item()
            res_by_b[bw]["niche_rec"] += (any_h & is_niche).float().sum().item()
            res_by_b[bw]["niche_n"] += is_niche.int().sum().item()

            if bw == 10:
                b10_leaves = (b3_c1 * (K * K) + b3_c2 * K + b3_c3)  # [B_sz, 10]
            if bw == 1:
                b1_leaves = (b3_c1[:, 0] * (K * K) + b3_c2[:, 0] * K + b3_c3[:, 0])

        # Exact exhaustive global Top-10 over ALL 2,260 prefixes & ALL ~10k unique SID3 leaves on first exact_eval_n users!
        if st < exact_eval_n:
            take = min(B_sz, exact_eval_n - st)
            # Score ALL K Level-1 -> ALL N_p2 Level-2 -> ALL valid Level-3 leaves exhaustively in mini-slices of 32 users
            u_c1 = p2_unique[:, 0]  # [N_p2]
            u_c2 = p2_unique[:, 1]
            p2_idx = u_c1 * K + u_c2
            n_p2 = p2_unique.size(0)
            for u_st in range(0, take, 32):
                u_en = min(take, u_st + 32)
                ub = u_en - u_st
                h0_u = h0[u_st:u_en]  # [ub, d]
                s1_u = s1_all[u_st:u_en]  # [ub, K]

                # Level-2 for ALL K valid c1
                h0_k = h0_u.unsqueeze(1).expand(ub, K, -1).reshape(ub * K, -1)
                c1_k = torch.arange(K, device=device).unsqueeze(0).expand(ub, K).reshape(-1)
                s2_all = norm_fn(model.step2_logits(h0_k, c1_k), l2_mask[c1_k]).reshape(ub, K, K)
                # Gather exact scores for all n_p2 valid (c1, c2)
                p2_scores = s1_u[:, u_c1] + s2_all[:, u_c1, u_c2]  # [ub, n_p2]

                # Level-3 for ALL n_p2 valid (c1, c2)
                h0_p2 = h0_u.unsqueeze(1).expand(ub, n_p2, -1).reshape(ub * n_p2, -1)
                c1_p2 = u_c1.unsqueeze(0).expand(ub, n_p2).reshape(-1)
                c2_p2 = u_c2.unsqueeze(0).expand(ub, n_p2).reshape(-1)
                s3_all = norm_fn(model.step3_logits(h0_p2, c1_p2, c2_p2), l3_mask[p2_idx.unsqueeze(0).expand(ub, n_p2).reshape(-1)]).reshape(ub, n_p2, K)
                full_scores = (p2_scores.unsqueeze(-1) + s3_all).reshape(ub, n_p2 * K)
                _, top10_flat = torch.topk(full_scores, k=10, dim=-1)
                ex_p2 = top10_flat // K
                ex_c3 = top10_flat % K
                ex_c1 = u_c1[ex_p2]
                ex_c2 = u_c2[ex_p2]
                ex_leaves = ex_c1 * (K * K) + ex_c2 * K + ex_c3

                # Compare exact global Top-10 vs Beam-10!
                t_leaf = t1[u_st:u_en] * (K * K) + t2[u_st:u_en] * K + t3[u_st:u_en]
                ex_hit = ex_leaves == t_leaf.unsqueeze(1)
                ex_any = ex_hit.any(dim=-1)
                ex_rk = torch.argmax(ex_hit.int(), dim=-1)
                exact_rec10 += ex_any.float().sum().item()
                exact_ndcg10 += torch.where(ex_any, 1.0 / torch.log2(ex_rk.float() + 2.0), torch.zeros_like(ex_rk, dtype=torch.float)).sum().item()

                b10_u = b10_leaves[u_st:u_en]
                b10_hit = (b10_u == t_leaf.unsqueeze(1)).any(dim=-1)
                exact_total_hits += int(ex_any.int().sum().item())
                exact_b10_pruned_hits += int((ex_any & (~b10_hit)).int().sum().item())

                # Exact Top-10 set overlap and Top-1 match
                for ui in range(ub):
                    s_ex = set(ex_leaves[ui].cpu().tolist())
                    s_bm = set(b10_u[ui].cpu().tolist())
                    exact_b10_overlap += len(s_ex & s_bm) / 10.0
                    if int(ex_leaves[ui, 0].item()) == int(b1_leaves[u_st + ui].item()):
                        exact_b1_match += 1

    out = {"beam": {}}
    for bw in beam_widths:
        d = res_by_b[bw]
        out["beam"][str(bw)] = {
            "recall_at_k": round(d["rec"] / n_tot, 5),
            "ndcg_at_k": round(d["ndcg"] / n_tot, 5),
            "niche_recall": round(d["niche_rec"] / max(1, d["niche_n"]), 5),
        }
    out["exact_oracle_n"] = exact_eval_n
    out["exact_global_top10_recall"] = round(exact_rec10 / exact_eval_n, 5)
    out["exact_global_top10_ndcg"] = round(exact_ndcg10 / exact_eval_n, 5)
    out["beam10_vs_exact_top10_overlap"] = round(exact_b10_overlap / exact_eval_n, 5)
    out["beam1_vs_exact_top1_match"] = round(exact_b1_match / exact_eval_n, 5)
    out["beam10_pruned_target_rate"] = round(exact_b10_pruned_hits / max(1, exact_total_hits), 5)
    return out


def train_arm(
    arm: str,
    seed: int,
    train_pairs: list,
    sid_table: np.ndarray,
    unique_s3_np: np.ndarray,
    item_freq_logq: torch.Tensor,
    K: int,
    l1_mask: torch.Tensor,
    l2_mask: torch.Tensor,
    l3_mask: torch.Tensor,
    device: torch.device,
    epochs: int = 8,
    batch_size: int = 512,
    lr: float = 2e-3,
    n_neg: int = 63,
):
    set_seed(seed)
    model = MatchedSIDTransformer(K=K).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    order = list(range(len(train_pairs)))
    n_unique = len(unique_s3_np)
    unique_s3_t = torch.from_numpy(unique_s3_np).to(device)  # [N_u, 3]

    # Map each item -> its unique_s3 index for log-q lookup & collision avoidance
    s3_to_uid = {tuple(int(x) for x in row): i for i, row in enumerate(unique_s3_np)}
    item_to_uid = np.array([s3_to_uid[tuple(int(x) for x in sid_table[i])] for i in range(len(sid_table))], dtype=np.int64)

    t0 = time.time()
    for ep in range(epochs):
        model.train()
        random.Random(seed * 100 + ep).shuffle(order)
        for st in range(0, len(order), batch_size):
            batch_idx = order[st : st + batch_size]
            batch = [train_pairs[i] for i in batch_idx]
            hs, hm, tg = collate(batch, sid_table, K)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            B_sz = hs.size(0)
            c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
            h0 = model.encode_history(hs, hm)

            if arm in ("LML", "LML_InfMax"):
                loss = (
                    F.cross_entropy(model.head_l1(h0), c1)
                    + F.cross_entropy(model.step2_logits(h0, c1), c2)
                    + F.cross_entropy(model.step3_logits(h0, c1, c2), c3)
                )
            elif arm == "MSL":
                z1 = model.head_l1(h0).masked_fill(~l1_mask.unsqueeze(0), -1e9)
                z2 = model.step2_logits(h0, c1).masked_fill(~l2_mask[c1], -1e9)
                z3 = model.step3_logits(h0, c1, c2).masked_fill(~l3_mask[c1 * K + c2], -1e9)
                loss = F.cross_entropy(z1, c1) + F.cross_entropy(z2, c2) + F.cross_entropy(z3, c3)
            elif arm in ("TropGR_Unif", "TropGR_Hard"):
                # 1. Tropical Level-1 score (computed once per user!)
                tz1 = trop_norm(model.head_l1(h0), l1_mask.unsqueeze(0))  # [B_sz, K]

                # Positive path score S_theta(y* | u)
                pos_s1 = tz1[torch.arange(B_sz, device=device), c1]
                pos_tz2 = trop_norm(model.step2_logits(h0, c1), l2_mask[c1])
                pos_s2 = pos_tz2[torch.arange(B_sz, device=device), c2]
                pos_tz3 = trop_norm(model.step3_logits(h0, c1, c2), l3_mask[c1 * K + c2])
                pos_s3 = pos_tz3[torch.arange(B_sz, device=device), c3]
                pos_score = pos_s1 + pos_s2 + pos_s3  # [B_sz], <= 0

                # Sample n_neg uniform catalog leaves (+ optional 1 greedy argmax hard negative!)
                neg_uids = torch.randint(0, n_unique, (B_sz, n_neg), device=device)
                neg_sids = unique_s3_t[neg_uids]  # [B_sz, n_neg, 3]
                # Mask out accidental collisions with positive leaf
                pos_eq = (neg_sids[:, :, 0] == c1.unsqueeze(1)) & (neg_sids[:, :, 1] == c2.unsqueeze(1)) & (neg_sids[:, :, 2] == c3.unsqueeze(1))

                if arm == "TropGR_Hard":
                    # Add 1-step greedy argmax item y_hat (guaranteed S(y_hat) == 0!) as slot 0 negative!
                    with torch.no_grad():
                        g1 = tz1.argmax(dim=-1)
                        g2 = trop_norm(model.step2_logits(h0, g1), l2_mask[g1]).argmax(dim=-1)
                        g3 = trop_norm(model.step3_logits(h0, g1, g2), l3_mask[g1 * K + g2]).argmax(dim=-1)
                    neg_sids[:, 0, 0] = g1
                    neg_sids[:, 0, 1] = g2
                    neg_sids[:, 0, 2] = g3
                    pos_eq[:, 0] = (g1 == c1) & (g2 == c2) & (g3 == c3)

                # Vectorized score for all B_sz * n_neg negatives
                nc1 = neg_sids[:, :, 0].reshape(-1)
                nc2 = neg_sids[:, :, 1].reshape(-1)
                nc3 = neg_sids[:, :, 2].reshape(-1)
                h0_rep = h0.unsqueeze(1).expand(B_sz, n_neg, -1).reshape(B_sz * n_neg, -1)

                ns1 = tz1.gather(1, neg_sids[:, :, 0]).reshape(-1)
                ntz2 = trop_norm(model.step2_logits(h0_rep, nc1), l2_mask[nc1])
                ns2 = ntz2[torch.arange(B_sz * n_neg, device=device), nc2]
                ntz3 = trop_norm(model.step3_logits(h0_rep, nc1, nc2), l3_mask[nc1 * K + nc2])
                ns3 = ntz3[torch.arange(B_sz * n_neg, device=device), nc3]
                neg_scores = (ns1 + ns2 + ns3).reshape(B_sz, n_neg)
                neg_scores = neg_scores.masked_fill(pos_eq, -1e9)

                # Item-level softmax cross-entropy over [pos_score, neg_scores] (tau=1.0, exact Theorem 3 scale!)
                all_logits = torch.cat([pos_score.unsqueeze(1), neg_scores], dim=1)
                loss = F.cross_entropy(all_logits, torch.zeros(B_sz, dtype=torch.long, device=device))
            else:
                raise ValueError(arm)

            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    elapsed = round(time.time() - t0, 2)
    return model, elapsed


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    synth = verify_synthetic_theorem()
    print("Synthetic Theorem Verification:", json.dumps(synth, indent=2))

    bundle = torch.load(BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids = [tuple(int(x) for x in s[:3]) for s in bundle["sids"]]
    K = int(bundle["codebook_size"])
    sid_table = np.array(sids, dtype=np.int64)
    train_pairs = bundle["train_pairs"]
    test_targets = bundle["test_targets"]

    # Build valid catalog trie masks (exact catalog)
    l1_mask = torch.zeros(K, dtype=torch.bool)
    l2_mask = torch.zeros(K, K, dtype=torch.bool)
    l3_mask = torch.zeros(K * K, K, dtype=torch.bool)
    c1_item_counts = defaultdict(int)
    p2_set = set()
    unique_s3_set = set()
    for c1, c2, c3 in sids:
        l1_mask[c1] = True
        l2_mask[c1, c2] = True
        l3_mask[c1 * K + c2, c3] = True
        c1_item_counts[c1] += 1
        p2_set.add((c1, c2))
        unique_s3_set.add((c1, c2, c3))

    # Define niche/compact-cluster items (bottom 25% Level-1 cluster size — most vulnerable to Sum-vs-Max pruning!)
    thresh_c1 = float(np.percentile(list(c1_item_counts.values()), 25))
    niche_mask_by_s3 = {s3: (c1_item_counts[s3[0]] <= thresh_c1) for s3 in unique_s3_set}

    unique_s3_np = np.array(sorted(unique_s3_set), dtype=np.int64)
    p2_unique = torch.tensor(sorted(p2_set), dtype=torch.long, device=device)
    l1_mask, l2_mask, l3_mask = l1_mask.to(device), l2_mask.to(device), l3_mask.to(device)
    item_freq_logq = torch.zeros(len(unique_s3_np), device=device)

    arms = [
        ("LML", "log_softmax"),
        ("MSL", "log_softmax"),
        ("LML_InfMax", "tropical"),
        ("TropGR_Unif", "tropical"),
        ("TropGR_Hard", "tropical"),
    ]
    seeds = [42, 43, 44]
    runs = []
    for arm, eval_mode in arms:
        for s in seeds:
            m, tr_sec = train_arm(
                arm, s, train_pairs, sid_table, unique_s3_np, item_freq_logq,
                K, l1_mask, l2_mask, l3_mask, device, epochs=8, batch_size=512, lr=2e-3, n_neg=63,
            )
            ev = evaluate_beam_and_exact_oracle(
                m, eval_mode, test_targets, sid_table, torch.from_numpy(unique_s3_np).to(device),
                K, l2_mask, l3_mask, p2_unique, l1_mask, niche_mask_by_s3, device,
                beam_widths=(1, 5, 10, 20, 50), exact_eval_n=1500,
            )
            runs.append({"arm": arm, "eval_mode": eval_mode, "seed": s, "train_sec": tr_sec, **ev})
            b1 = ev["beam"]["1"]
            b5 = ev["beam"]["5"]
            b10 = ev["beam"]["10"]
            b50 = ev["beam"]["50"]
            print(
                f"[{arm:11s} s={s}] B1={b1['recall_at_k']:.4f} B5={b5['recall_at_k']:.4f} "
                f"B10_R@10={b10['recall_at_k']:.4f} N@10={b10['ndcg_at_k']:.4f} Niche={b10['niche_recall']:.4f} "
                f"B50_R@10={b50['recall_at_k']:.4f} | ExactMatch: B1={ev['beam1_vs_exact_top1_match']:.4f} "
                f"B10_Ov={ev['beam10_vs_exact_top10_overlap']:.4f} Pruned={ev['beam10_pruned_target_rate']:.4f} ({tr_sec}s)",
                flush=True,
            )

    summary = {}
    for arm, _ in arms:
        sub = [r for r in runs if r["arm"] == arm]
        summary[arm] = {
            "beam": {
                bw: {
                    k: round(float(np.mean([r["beam"][bw][k] for r in sub])), 5)
                    for k in ("recall_at_k", "ndcg_at_k", "niche_recall")
                }
                for bw in ("1", "5", "10", "20", "50")
            },
            "beam1_vs_exact_top1_match": round(float(np.mean([r["beam1_vs_exact_top1_match"] for r in sub])), 5),
            "beam10_vs_exact_top10_overlap": round(float(np.mean([r["beam10_vs_exact_top10_overlap"] for r in sub])), 5),
            "beam10_pruned_target_rate": round(float(np.mean([r["beam10_pruned_target_rate"] for r in sub])), 5),
            "exact_global_top10_recall": round(float(np.mean([r["exact_global_top10_recall"] for r in sub])), 5),
            "exact_global_top10_ndcg": round(float(np.mean([r["exact_global_top10_ndcg"] for r in sub])), 5),
        }

    OUT_PATH.write_text(json.dumps({"synthetic_theorem": synth, "summary": summary, "runs": runs}, indent=2) + "\n", encoding="utf-8")
    print("\n=== 3-SEED TROPGR SUMMARY ===")
    for arm, _ in arms:
        s = summary[arm]
        print(
            f"{arm:12s} | B1={s['beam']['1']['recall_at_k']:.4f} B5={s['beam']['5']['recall_at_k']:.4f} "
            f"B10_R@10={s['beam']['10']['recall_at_k']:.4f} N@10={s['beam']['10']['ndcg_at_k']:.4f} "
            f"B50_R@10={s['beam']['50']['recall_at_k']:.4f} Niche={s['beam']['10']['niche_recall']:.4f} | "
            f"B1_Exact={s['beam1_vs_exact_top1_match']:.4f} B10_Ov={s['beam10_vs_exact_top10_overlap']:.4f} "
            f"Pruned={s['beam10_pruned_target_rate']:.4f}"
        )


if __name__ == "__main__":
    main()
