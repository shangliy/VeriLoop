"""Real GPU 3-seed micro-pilot testing the LML vs. MSL vs. OpenTrie-SID open-catalog cold-start hypothesis
on Amazon-Pet (K=64 RQ-VAE Semantic IDs, 15,203 items).

Strictly separates warm vs. cold items (cold items never appear as targets OR history tokens during training)
and evaluates BOTH:
  1. Warm-catalog accuracy (supported SID paths in T_train), and
  2. Cold-catalog reachability (unsupported SID paths: seen prefix (c1, c2), unseen edge (c1, c2)->c3 in T_train,
     matching the exact temporal cold-start failure taxonomy of arXiv:2607.21101).
"""

from __future__ import annotations

from collections import defaultdict
import json
import math
from pathlib import Path
import random
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

BUNDLE_PATH = Path("/tmp/sogu_data/bundles/amazon_pet_k64_bundle.pt")
OUT_PATH = Path("/home/shawnyang/Documents/VeriLoop/studies/ideate_frontier_gr/pilot_results.json")


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def build_split(bundle: dict, cold_frac: float = 0.20, split_seed: int = 2026):
    sids = [tuple(int(x) for x in s[:3]) for s in bundle["sids"]]
    K = int(bundle["codebook_size"])
    num_items = len(sids)

    # Group items by semantic 3-tuple (c1, c2, c3) so cold items truly occupy distinct unsupported (c1, c2)->c3 edges
    by_sid3 = defaultdict(list)
    for item_id, s3 in enumerate(sids):
        by_sid3[s3].append(item_id)

    rng = random.Random(split_seed)
    all_sid3 = sorted(by_sid3.keys())
    rng.shuffle(all_sid3)
    n_cold_s3 = int(len(all_sid3) * cold_frac)
    cold_sid3_set = set(all_sid3[:n_cold_s3])
    cold_items = {it for s3 in cold_sid3_set for it in by_sid3[s3]}
    warm_items = set(range(num_items)) - cold_items

    # Training trie T_train built STRICTLY from warm items
    warm_c1 = set()
    warm_c2_by_c1 = defaultdict(set)
    warm_c3_by_p2 = defaultdict(set)
    for it in warm_items:
        c1, c2, c3 = sids[it]
        warm_c1.add(c1)
        warm_c2_by_c1[c1].add(c2)
        warm_c3_by_p2[(c1, c2)].add(c3)

    # Full test trie T_test = warm U cold
    test_c1 = set()
    test_c2_by_c1 = defaultdict(set)
    test_c3_by_p2 = defaultdict(set)
    for it in range(num_items):
        c1, c2, c3 = sids[it]
        test_c1.add(c1)
        test_c2_by_c1[c1].add(c2)
        test_c3_by_p2[(c1, c2)].add(c3)

    # Filter training pairs: drop any pair where target is cold, and strip cold items from history (strict open-catalog)
    train_data = []
    for hist, tgt in bundle["train_pairs"]:
        if tgt in cold_items:
            continue
        clean_hist = [h for h in hist if h not in cold_items][-16:]
        if not clean_hist:
            continue
        train_data.append((clean_hist, tgt))

    # Build test sets: warm test vs cold unsupported-path test (prefix (c1,c2) in T_train, edge (c1,c2)->c3 NOT in T_train)
    warm_test = []
    cold_unsupported_test = []
    for hist, tgt in bundle["test_targets"]:
        clean_hist = [h for h in hist if h not in cold_items][-16:]
        if not clean_hist:
            continue
        c1, c2, c3 = sids[tgt]
        if tgt in warm_items:
            warm_test.append((clean_hist, tgt))
        elif (c1, c2) in warm_c3_by_p2 and c3 not in warm_c3_by_p2[(c1, c2)]:
            cold_unsupported_test.append((clean_hist, tgt))

    # Trie diagnostic stats
    p2_sizes = [len(v) for v in warm_c3_by_p2.values()]
    singleton_p2_frac = sum(1 for sz in p2_sizes if sz == 1) / max(1, len(p2_sizes))
    mean_unoccupied_l3 = np.mean([K - sz for sz in p2_sizes]) / K
    train_on_singleton = sum(1 for _, tgt in train_data if len(warm_c3_by_p2[(sids[tgt][0], sids[tgt][1])]) == 1) / len(train_data)

    # Precompute level-2 and level-3 boolean masks on GPU-friendly tables
    # l2_mask[c1, c2] = True iff c2 in warm_c2_by_c1[c1]
    warm_l2_mask = torch.zeros(K, K, dtype=torch.bool)
    for c1, cs in warm_c2_by_c1.items():
        for c2 in cs:
            warm_l2_mask[c1, c2] = True

    warm_l3_mask = torch.zeros(K * K, K, dtype=torch.bool)
    for (c1, c2), cs in warm_c3_by_p2.items():
        idx = c1 * K + c2
        for c3 in cs:
            warm_l3_mask[idx, c3] = True

    test_l2_mask = torch.zeros(K, K, dtype=torch.bool)
    for c1, cs in test_c2_by_c1.items():
        for c2 in cs:
            test_l2_mask[c1, c2] = True

    test_l3_mask = torch.zeros(K * K, K, dtype=torch.bool)
    for (c1, c2), cs in test_c3_by_p2.items():
        idx = c1 * K + c2
        for c3 in cs:
            test_l3_mask[idx, c3] = True

    stats = {
        "num_items": num_items,
        "codebook_size": K,
        "warm_items": len(warm_items),
        "cold_items": len(cold_items),
        "train_pairs_clean": len(train_data),
        "warm_test_cases": len(warm_test),
        "cold_unsupported_test_cases": len(cold_unsupported_test),
        "warm_p2_prefixes": len(warm_c3_by_p2),
        "singleton_p2_prefix_frac": round(float(singleton_p2_frac), 4),
        "train_examples_on_singleton_p2_frac": round(float(train_on_singleton), 4),
        "mean_unoccupied_l3_slots_frac": round(float(mean_unoccupied_l3), 4),
    }
    return (
        sids,
        K,
        train_data,
        warm_test,
        cold_unsupported_test,
        warm_l2_mask,
        warm_l3_mask,
        test_l2_mask,
        test_l3_mask,
        stats,
    )


class SIDRecTransformer(nn.Module):
    """Compact causal Transformer over Semantic-ID histories with matched backbone across all 6 arms.

    Encodes user history (each item = sum of its 3 level code embeddings) -> user state h0(u).
    Autoregressive steps:
      - Level 1: h1 = h0(u) -> logits z1(c1)
      - Level 2: h2 = AR_block(h0, emb_c1) -> logits z2(c2 | c1)
      - Level 3: h3 = AR_block(h0, emb_c1, emb_c2) -> logits z3(c3 | c1, c2)
    For OpenTrie-SID / MTP-Only:
      - Prefix-blind open heads: s_open_l = W_open_l(h0)  (ZERO access to c_<l)
      - Prefix-conditioned branch heads: s_branch_l = W_branch_l(h_l)
    """

    def __init__(self, K: int, d_model: int = 128, n_heads: int = 4, n_layers: int = 2, max_len: int = 16):
        super().__init__()
        self.K = K
        self.d_model = d_model
        # Level-specific token embeddings (0..K-1) + pad idx K
        self.emb_l1 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.emb_l2 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.emb_l3 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.pos_emb = nn.Embedding(max_len, d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=n_heads, dim_feedforward=d_model * 2, dropout=0.1, batch_first=True, norm_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=n_layers)
        self.enc_norm = nn.LayerNorm(d_model)

        # Autoregressive step refinement MLPs (conditioning on prefix tokens c1, c2)
        self.ar_l2 = nn.Sequential(nn.Linear(d_model * 2, d_model), nn.GELU(), nn.LayerNorm(d_model))
        self.ar_l3 = nn.Sequential(nn.Linear(d_model * 3, d_model), nn.GELU(), nn.LayerNorm(d_model))

        # Standard / branch output heads
        self.head_l1 = nn.Linear(d_model, K)
        self.head_l2 = nn.Linear(d_model, K)
        self.head_l3 = nn.Linear(d_model, K)

        # Prefix-blind open-catalog heads (strictly from h0)
        self.open_l2 = nn.Linear(d_model, K)
        self.open_l3 = nn.Linear(d_model, K)

    def encode_history(self, hist_sids: torch.Tensor, hist_mask: torch.Tensor) -> torch.Tensor:
        # hist_sids: [B, T, 3], hist_mask: [B, T] (True where valid)
        B, T, _ = hist_sids.shape
        x = self.emb_l1(hist_sids[:, :, 0]) + self.emb_l2(hist_sids[:, :, 1]) + self.emb_l3(hist_sids[:, :, 2])
        pos = torch.arange(T, device=hist_sids.device).unsqueeze(0)
        x = x + self.pos_emb(pos)
        key_pad = ~hist_mask
        h = self.encoder(x, src_key_padding_mask=key_pad)
        # Take last valid token representation
        lengths = hist_mask.sum(dim=1).clamp(min=1) - 1
        h0 = h[torch.arange(B, device=hist_sids.device), lengths]
        return self.enc_norm(h0)

    def ar_states(self, h0: torch.Tensor, c1: torch.Tensor, c2: torch.Tensor):
        e1 = self.emb_l1(c1)
        e2 = self.emb_l2(c2)
        h2 = self.ar_l2(torch.cat([h0, e1], dim=-1))
        h3 = self.ar_l3(torch.cat([h0, e1, e2], dim=-1))
        return h2, h3


def masked_ce(logits: torch.Tensor, target: torch.Tensor, valid_mask: torch.Tensor) -> torch.Tensor:
    """MSL-style masked cross-entropy over valid children V_train(p). Safe on singletons (contributes 0 loss)."""
    masked_logits = logits.masked_fill(~valid_mask, -1e9)
    return F.cross_entropy(masked_logits, target)


def zero_center_over_mask(logits: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Zero-center logits strictly over active entries in `mask`; entries outside `mask` set to 0.0."""
    mf = mask.float()
    denom = mf.sum(dim=-1, keepdim=True).clamp(min=1.0)
    mean_v = (logits * mf).sum(dim=-1, keepdim=True) / denom
    return (logits - mean_v) * mf


def collate_batch(batch, sid_table: np.ndarray, K: int, max_len: int = 16):
    B = len(batch)
    hist_arr = np.full((B, max_len, 3), K, dtype=np.int64)
    mask_arr = np.zeros((B, max_len), dtype=np.bool_)
    tgt_arr = np.zeros((B, 3), dtype=np.int64)
    for i, (h, t) in enumerate(batch):
        L = min(len(h), max_len)
        h_slice = h[-L:]
        hist_arr[i, :L, :] = sid_table[h_slice]
        mask_arr[i, :L] = True
        tgt_arr[i, :] = sid_table[t]
    return torch.from_numpy(hist_arr), torch.from_numpy(mask_arr), torch.from_numpy(tgt_arr)


@torch.no_grad()
def evaluate_arm(
    model: SIDRecTransformer,
    arm: str,
    eval_data: list,
    sid_table: np.ndarray,
    K: int,
    warm_l2_mask: torch.Tensor,
    warm_l3_mask: torch.Tensor,
    test_l2_mask: torch.Tensor,
    test_l3_mask: torch.Tensor,
    device: torch.device,
    beam_size: int = 10,
    batch_size: int = 512,
):
    model.eval()
    rec10 = 0.0
    ndcg10 = 0.0
    l3_cond_rec1 = 0.0
    l3_cond_rec3 = 0.0
    l3_logit_gaps = []
    n_tot = len(eval_data)

    for start in range(0, n_tot, batch_size):
        chunk = eval_data[start : start + batch_size]
        hist_s, hist_m, tgt = collate_batch(chunk, sid_table, K)
        hist_s, hist_m, tgt = hist_s.to(device), hist_m.to(device), tgt.to(device)
        B = hist_s.size(0)
        h0 = model.encode_history(hist_s, hist_m)

        # 1. Exact conditional level-3 diagnostic (given true prefix (c1, c2), rank target c3 among test_l3_mask)
        t1, t2, t3 = tgt[:, 0], tgt[:, 1], tgt[:, 2]
        h2_t, h3_t = model.ar_states(h0, t1, t2)
        p2_idx = t1 * K + t2
        w_m3 = warm_l3_mask[p2_idx]  # [B, K]
        t_m3 = test_l3_mask[p2_idx]  # [B, K]

        if arm in ("LML", "MSL", "LML_MSL_Mix"):
            z3_t = model.head_l3(h3_t)
        elif arm == "MTP_Only":
            z3_t = model.open_l3(h0)
        elif arm == "OpenTrie_NoCenter":
            # Add branch logits only on warm-supported edges without zero-centering
            z3_t = model.open_l3(h0) + model.head_l3(h3_t) * w_m3.float()
        elif arm == "OpenTrie_SID":
            z3_t = model.open_l3(h0) + zero_center_over_mask(model.head_l3(h3_t), w_m3)
        else:
            raise ValueError(arm)

        # Measure target logit minus mean warm-sibling logit under prefix (c1, c2)
        warm_cnt = w_m3.float().sum(dim=-1).clamp(min=1.0)
        warm_mean_z = (z3_t * w_m3.float()).sum(dim=-1) / warm_cnt
        tgt_z = z3_t[torch.arange(B, device=device), t3]
        l3_logit_gaps.extend((tgt_z - warm_mean_z).cpu().tolist())

        # Conditional L3 Recall@1 and Recall@3 over valid test trie children
        z3_masked = z3_t.masked_fill(~t_m3, -1e9)
        top3 = torch.topk(z3_masked, k=3, dim=-1).indices
        l3_cond_rec1 += (top3[:, 0] == t3).float().sum().item()
        l3_cond_rec3 += (top3 == t3.unsqueeze(1)).any(dim=-1).float().sum().item()

        # 2. Full end-to-end constrained beam search (beam=10) over T_test for (c1, c2, c3)
        lp1 = F.log_softmax(model.head_l1(h0), dim=-1)  # [B, K]
        top_b1_val, top_b1_c1 = torch.topk(lp1, k=beam_size, dim=-1)  # [B, B1]

        # Expand to level 2
        h0_exp = h0.unsqueeze(1).expand(B, beam_size, -1).reshape(B * beam_size, -1)
        c1_flat = top_b1_c1.reshape(-1)
        e1_flat = model.emb_l1(c1_flat)
        h2_flat = model.ar_l2(torch.cat([h0_exp, e1_flat], dim=-1))
        w_m2_flat = warm_l2_mask[c1_flat]
        t_m2_flat = test_l2_mask[c1_flat]

        if arm in ("LML", "MSL", "LML_MSL_Mix"):
            z2_flat = model.head_l2(h2_flat)
        elif arm == "MTP_Only":
            z2_flat = model.open_l2(h0_exp)
        elif arm == "OpenTrie_NoCenter":
            z2_flat = model.open_l2(h0_exp) + model.head_l2(h2_flat) * w_m2_flat.float()
        elif arm == "OpenTrie_SID":
            z2_flat = model.open_l2(h0_exp) + zero_center_over_mask(model.head_l2(h2_flat), w_m2_flat)
        lp2_flat = F.log_softmax(z2_flat.masked_fill(~t_m2_flat, -1e9), dim=-1)
        scores_2 = (top_b1_val.reshape(-1, 1) + lp2_flat).reshape(B, beam_size * K)
        top_b2_val, top_b2_idx = torch.topk(scores_2, k=beam_size, dim=-1)
        b2_parent = top_b2_idx // K
        b2_c2 = top_b2_idx % K
        b2_c1 = torch.gather(top_b1_c1, 1, b2_parent)

        # Expand to level 3
        c1_f2 = b2_c1.reshape(-1)
        c2_f2 = b2_c2.reshape(-1)
        e1_f2 = model.emb_l1(c1_f2)
        e2_f2 = model.emb_l2(c2_f2)
        h3_flat = model.ar_l3(torch.cat([h0_exp, e1_f2, e2_f2], dim=-1))
        p2_f2 = c1_f2 * K + c2_f2
        w_m3_flat = warm_l3_mask[p2_f2]
        t_m3_flat = test_l3_mask[p2_f2]

        if arm in ("LML", "MSL", "LML_MSL_Mix"):
            z3_flat = model.head_l3(h3_flat)
        elif arm == "MTP_Only":
            z3_flat = model.open_l3(h0_exp)
        elif arm == "OpenTrie_NoCenter":
            z3_flat = model.open_l3(h0_exp) + model.head_l3(h3_flat) * w_m3_flat.float()
        elif arm == "OpenTrie_SID":
            z3_flat = model.open_l3(h0_exp) + zero_center_over_mask(model.head_l3(h3_flat), w_m3_flat)

        lp3_flat = F.log_softmax(z3_flat.masked_fill(~t_m3_flat, -1e9), dim=-1)
        scores_3 = (top_b2_val.reshape(-1, 1) + lp3_flat).reshape(B, beam_size * K)
        _, top_b3_idx = torch.topk(scores_3, k=beam_size, dim=-1)
        b3_parent = top_b3_idx // K
        b3_c3 = top_b3_idx % K
        b3_c1 = torch.gather(b2_c1, 1, b3_parent)
        b3_c2 = torch.gather(b2_c2, 1, b3_parent)

        hit = (b3_c1 == t1.unsqueeze(1)) & (b3_c2 == t2.unsqueeze(1)) & (b3_c3 == t3.unsqueeze(1))
        any_hit = hit.any(dim=-1)
        rec10 += any_hit.float().sum().item()
        # NDCG@10
        ranks = torch.argmax(hit.int(), dim=-1)
        ndcg10 += torch.where(any_hit, 1.0 / torch.log2(ranks.float() + 2.0), torch.zeros_like(ranks, dtype=torch.float)).sum().item()

    return {
        "recall10": round(rec10 / max(1, n_tot), 5),
        "ndcg10": round(ndcg10 / max(1, n_tot), 5),
        "l3_cond_rec1": round(l3_cond_rec1 / max(1, n_tot), 5),
        "l3_cond_rec3": round(l3_cond_rec3 / max(1, n_tot), 5),
        "mean_l3_logit_vs_warm": round(float(np.mean(l3_logit_gaps)), 4),
    }


def train_one_arm(
    arm: str,
    seed: int,
    train_data: list,
    warm_test: list,
    cold_test: list,
    sid_table: np.ndarray,
    K: int,
    warm_l2_mask: torch.Tensor,
    warm_l3_mask: torch.Tensor,
    test_l2_mask: torch.Tensor,
    test_l3_mask: torch.Tensor,
    device: torch.device,
    epochs: int = 6,
    batch_size: int = 512,
    lr: float = 2e-3,
):
    set_seed(seed)
    model = SIDRecTransformer(K=K).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    idx_order = list(range(len(train_data)))

    t0 = time.time()
    for ep in range(epochs):
        model.train()
        random.Random(seed * 100 + ep).shuffle(idx_order)
        for start in range(0, len(idx_order), batch_size):
            batch_idx = idx_order[start : start + batch_size]
            batch = [train_data[i] for i in batch_idx]
            hist_s, hist_m, tgt = collate_batch(batch, sid_table, K)
            hist_s, hist_m, tgt = hist_s.to(device), hist_m.to(device), tgt.to(device)
            t1, t2, t3 = tgt[:, 0], tgt[:, 1], tgt[:, 2]

            h0 = model.encode_history(hist_s, hist_m)
            loss_l1 = F.cross_entropy(model.head_l1(h0), t1)
            h2, h3 = model.ar_states(h0, t1, t2)
            w_m2 = warm_l2_mask[t1]
            w_m3 = warm_l3_mask[t1 * K + t2]

            if arm == "LML":
                loss = loss_l1 + F.cross_entropy(model.head_l2(h2), t2) + F.cross_entropy(model.head_l3(h3), t3)
            elif arm == "MSL":
                loss = loss_l1 + masked_ce(model.head_l2(h2), t2, w_m2) + masked_ce(model.head_l3(h3), t3, w_m3)
            elif arm == "LML_MSL_Mix":
                l_lml = F.cross_entropy(model.head_l2(h2), t2) + F.cross_entropy(model.head_l3(h3), t3)
                l_msl = masked_ce(model.head_l2(h2), t2, w_m2) + masked_ce(model.head_l3(h3), t3, w_m3)
                loss = loss_l1 + 0.5 * l_lml + 0.5 * l_msl
            elif arm == "MTP_Only":
                loss = loss_l1 + F.cross_entropy(model.open_l2(h0), t2) + F.cross_entropy(model.open_l3(h0), t3)
            elif arm == "OpenTrie_NoCenter":
                s_o2 = model.open_l2(h0)
                s_o3 = model.open_l3(h0)
                l_open = F.cross_entropy(s_o2, t2) + F.cross_entropy(s_o3, t3)
                l_br = (
                    masked_ce(s_o2.detach() + model.head_l2(h2), t2, w_m2)
                    + masked_ce(s_o3.detach() + model.head_l3(h3), t3, w_m3)
                )
                loss = loss_l1 + l_open + l_br
            elif arm == "OpenTrie_SID":
                s_o2 = model.open_l2(h0)
                s_o3 = model.open_l3(h0)
                l_open = F.cross_entropy(s_o2, t2) + F.cross_entropy(s_o3, t3)
                b2 = zero_center_over_mask(model.head_l2(h2), w_m2)
                b3 = zero_center_over_mask(model.head_l3(h3), w_m3)
                l_br = (
                    masked_ce(s_o2.detach() + b2, t2, w_m2)
                    + masked_ce(s_o3.detach() + b3, t3, w_m3)
                )
                loss = loss_l1 + l_open + l_br
            else:
                raise ValueError(arm)

            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    elapsed = round(time.time() - t0, 2)
    warm_res = evaluate_arm(model, arm, warm_test, sid_table, K, warm_l2_mask, warm_l3_mask, test_l2_mask, test_l3_mask, device)
    cold_res = evaluate_arm(model, arm, cold_test, sid_table, K, warm_l2_mask, warm_l3_mask, test_l2_mask, test_l3_mask, device)
    return {"arm": arm, "seed": seed, "train_sec": elapsed, "warm": warm_res, "cold_unsupported": cold_res}


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(BUNDLE_PATH, map_location="cpu", weights_only=False)
    (
        sids,
        K,
        train_data,
        warm_test,
        cold_test,
        warm_l2_mask,
        warm_l3_mask,
        test_l2_mask,
        test_l3_mask,
        stats,
    ) = build_split(bundle)
    print("Dataset Split Diagnostics:", json.dumps(stats, indent=2))
    sid_table = np.array(sids, dtype=np.int64)
    warm_l2_mask = warm_l2_mask.to(device)
    warm_l3_mask = warm_l3_mask.to(device)
    test_l2_mask = test_l2_mask.to(device)
    test_l3_mask = test_l3_mask.to(device)

    arms = ["LML", "MSL", "LML_MSL_Mix", "MTP_Only", "OpenTrie_NoCenter", "OpenTrie_SID"]
    seeds = [42, 43, 44]
    raw_runs = []
    for arm in arms:
        for s in seeds:
            r = train_one_arm(
                arm, s, train_data, warm_test, cold_test, sid_table, K,
                warm_l2_mask, warm_l3_mask, test_l2_mask, test_l3_mask, device,
                epochs=6, batch_size=512, lr=2e-3,
            )
            raw_runs.append(r)
            print(
                f"[{arm:17s} s={s}] warm R@10={r['warm']['recall10']:.4f} N@10={r['warm']['ndcg10']:.4f} | "
                f"cold R@10={r['cold_unsupported']['recall10']:.4f} N@10={r['cold_unsupported']['ndcg10']:.4f} "
                f"L3_R@1={r['cold_unsupported']['l3_cond_rec1']:.4f} gap={r['cold_unsupported']['mean_l3_logit_vs_warm']:+.2f} "
                f"({r['train_sec']}s)",
                flush=True,
            )

    summary = {}
    for arm in arms:
        sub = [r for r in raw_runs if r["arm"] == arm]
        summary[arm] = {}
        for split_k in ("warm", "cold_unsupported"):
            summary[arm][split_k] = {
                m: {
                    "mean": round(float(np.mean([r[split_k][m] for r in sub])), 5),
                    "std": round(float(np.std([r[split_k][m] for r in sub])), 5),
                }
                for m in ("recall10", "ndcg10", "l3_cond_rec1", "l3_cond_rec3", "mean_l3_logit_vs_warm")
            }

    out = {"device": str(device), "dataset_stats": stats, "summary": summary, "runs": raw_runs}
    OUT_PATH.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("\n=== 3-SEED SUMMARY ===")
    for arm in arms:
        w = summary[arm]["warm"]
        c = summary[arm]["cold_unsupported"]
        print(
            f"{arm:18s} | Warm R@10={w['recall10']['mean']:.4f}±{w['recall10']['std']:.4f} N@10={w['ndcg10']['mean']:.4f} | "
            f"Cold R@10={c['recall10']['mean']:.4f}±{c['recall10']['std']:.4f} N@10={c['ndcg10']['mean']:.4f} "
            f"L3_R@1={c['l3_cond_rec1']['mean']:.4f} LogitGap={c['mean_l3_logit_vs_warm']['mean']:+.2f}"
        )


if __name__ == "__main__":
    main()
