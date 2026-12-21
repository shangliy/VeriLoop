"""Standard TIGER-Scale K=256, L=4 Benchmark on Amazon-Pet (15,203 items, 4-token SIDs)
comparing:
  1. MSL (arXiv:2504.04178, token-level trie-masked CE)
  2. PAG_Lookahead (SIGIR 2024 style auxiliary simultaneous lookahead head on MSL)
  3. LML_ItemCE (exact loss-matched control, n_neg=127)
  4. OTM_MaxHeap (Zhuo et al. ICML 2020 calibrated max-heap, n_neg=127)
  5. SmoothTrop_Anneal (Ours: beta-annealed tropical max-heap, n_neg=127)

Evaluates B=1, 5, 10, 50, Niche R@10, and exact inference latency (ms / 1k users) across 3 seeds.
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
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, "/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr")
import run_tropgr_pilot as P  # noqa: E402
import test_smooth_tropgr as ST  # noqa: E402

BUNDLE_PATH = Path("/tmp/sogu_data/bundles/amazon_pet_k256_L4_bundle.pt")
OUT_PATH = Path("/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr/k256_L4_results.json")


class SID4Transformer(nn.Module):
    """4-level (K=256, L=4) causal Transformer with matched backbone across all arms."""

    def __init__(self, K: int = 256, K4: int = 20, d_model: int = 128, n_heads: int = 4, n_layers: int = 2, max_len: int = 16, with_pag: bool = False):
        super().__init__()
        self.K = K
        self.K4 = K4
        self.d_model = d_model
        self.with_pag = with_pag

        self.emb_l1 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.emb_l2 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.emb_l3 = nn.Embedding(K + 1, d_model, padding_idx=K)
        self.emb_l4 = nn.Embedding(K4 + 1, d_model, padding_idx=K4)
        self.pos_emb = nn.Embedding(max_len, d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=n_heads, dim_feedforward=d_model * 2, dropout=0.1, batch_first=True, norm_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=n_layers)
        self.enc_norm = nn.LayerNorm(d_model)

        self.ar_l2 = nn.Sequential(nn.Linear(d_model * 2, d_model), nn.GELU(), nn.LayerNorm(d_model))
        self.ar_l3 = nn.Sequential(nn.Linear(d_model * 3, d_model), nn.GELU(), nn.LayerNorm(d_model))
        self.ar_l4 = nn.Sequential(nn.Linear(d_model * 4, d_model), nn.GELU(), nn.LayerNorm(d_model))

        self.head_l1 = nn.Linear(d_model, K)
        self.head_l2 = nn.Linear(d_model, K)
        self.head_l3 = nn.Linear(d_model, K)
        self.head_l4 = nn.Linear(d_model, K4)

        if with_pag:
            # Auxiliary lookahead value head predicting max future confidence
            self.pag_l1 = nn.Sequential(nn.Linear(d_model * 2, d_model // 2), nn.GELU(), nn.Linear(d_model // 2, 1))
            self.pag_l2 = nn.Sequential(nn.Linear(d_model * 2, d_model // 2), nn.GELU(), nn.Linear(d_model // 2, 1))

    def encode_history(self, hs: torch.Tensor, hm: torch.Tensor) -> torch.Tensor:
        B, T, _ = hs.shape
        x = self.emb_l1(hs[:, :, 0]) + self.emb_l2(hs[:, :, 1]) + self.emb_l3(hs[:, :, 2]) + self.emb_l4(hs[:, :, 3])
        pos = torch.arange(T, device=hs.device).unsqueeze(0)
        h = self.encoder(x + self.pos_emb(pos), src_key_padding_mask=~hm)
        lengths = hm.sum(dim=1).clamp(min=1) - 1
        return self.enc_norm(h[torch.arange(B, device=hs.device), lengths])

    def step2_logits(self, h0: torch.Tensor, c1: torch.Tensor) -> torch.Tensor:
        return self.head_l2(self.ar_l2(torch.cat([h0, self.emb_l1(c1)], dim=-1)))

    def step3_logits(self, h0: torch.Tensor, c1: torch.Tensor, c2: torch.Tensor) -> torch.Tensor:
        return self.head_l3(self.ar_l3(torch.cat([h0, self.emb_l1(c1), self.emb_l2(c2)], dim=-1)))

    def step4_logits(self, h0: torch.Tensor, c1: torch.Tensor, c2: torch.Tensor, c3: torch.Tensor) -> torch.Tensor:
        return self.head_l4(self.ar_l4(torch.cat([h0, self.emb_l1(c1), self.emb_l2(c2), self.emb_l3(c3)], dim=-1)))


def collate4(batch, sid_table: np.ndarray, K: int, K4: int, max_len: int = 16):
    B = len(batch)
    hs = np.full((B, max_len, 4), K, dtype=np.int64)
    hs[:, :, 3] = K4
    hm = np.zeros((B, max_len), dtype=np.bool_)
    tg = np.zeros((B, 4), dtype=np.int64)
    for i, (h, t) in enumerate(batch):
        L = min(len(h), max_len)
        hs[i, :L, :] = sid_table[h[-L:]]
        hm[i, :L] = True
        tg[i, :] = sid_table[t]
    return torch.from_numpy(hs), torch.from_numpy(hm), torch.from_numpy(tg)


def build_trie_tables(sids: list[tuple[int, int, int, int]], K: int, K4: int, device: torch.device):
    l1_m = torch.zeros(K, dtype=torch.bool, device=device)
    l2_m = torch.zeros(K, K, dtype=torch.bool, device=device)

    p2_to_id = {}
    p2_list = []
    l3_masks = []

    p3_to_id = {}
    p3_list = []
    l4_masks = []

    for c1, c2, c3, c4 in sids:
        l1_m[c1] = True
        l2_m[c1, c2] = True
        p2 = (c1, c2)
        if p2 not in p2_to_id:
            p2_to_id[p2] = len(p2_list)
            p2_list.append(p2)
            l3_masks.append(torch.zeros(K, dtype=torch.bool))
        l3_masks[p2_to_id[p2]][c3] = True

        p3 = (c1, c2, c3)
        if p3 not in p3_to_id:
            p3_to_id[p3] = len(p3_list)
            p3_list.append(p3)
            l4_masks.append(torch.zeros(K4, dtype=torch.bool))
        l4_masks[p3_to_id[p3]][c4] = True

    # Dense lookup tables: p2_idx[c1*K + c2] -> row in l3_table; p3_hash via sorted 1D searchsorted!
    p2_lookup = torch.zeros(K * K, dtype=torch.long, device=device)  # row 0 = dummy all-False if invalid
    l3_table = torch.zeros(len(p2_list) + 1, K, dtype=torch.bool, device=device)
    for idx, (p2, m) in enumerate(zip(p2_list, l3_masks), 1):
        p2_lookup[p2[0] * K + p2[1]] = idx
        l3_table[idx] = m.to(device)

    p3_codes = torch.tensor([a * K * K + b * K + c for (a, b, c) in p3_list], dtype=torch.long, device=device)
    p3_sorted, perm = torch.sort(p3_codes)
    l4_table = torch.zeros(len(p3_list) + 1, K4, dtype=torch.bool, device=device)
    for new_i, old_i in enumerate(perm.tolist(), 1):
        l4_table[new_i] = l4_masks[old_i].to(device)

    def get_l3_mask(c1: torch.Tensor, c2: torch.Tensor) -> torch.Tensor:
        return l3_table[p2_lookup[c1 * K + c2]]

    def get_l4_mask(c1: torch.Tensor, c2: torch.Tensor, c3: torch.Tensor) -> torch.Tensor:
        key = c1 * (K * K) + c2 * K + c3
        pos = torch.searchsorted(p3_sorted, key).clamp(max=len(p3_sorted) - 1)
        hit = p3_sorted[pos] == key
        row = torch.where(hit, pos + 1, torch.zeros_like(pos))
        return l4_table[row]

    return l1_m, l2_m, get_l3_mask, get_l4_mask


@torch.no_grad()
def eval_k256(model: SID4Transformer, mode: str, test_data: list, sid_table: np.ndarray, K: int, K4: int, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map: dict, device: torch.device, beam_widths=(1, 5, 10, 50), batch_size: int = 256):
    model.eval()
    if mode == "tropical":
        norm_fn = P.trop_norm
    elif mode == "log_softmax":
        norm_fn = P.log_softmax_masked
    else:
        norm_fn = lambda z, m=None: z.masked_fill(~m, -1e9) if m is not None else z

    n_tot = len(test_data)
    res = {bw: {"rec": 0.0, "ndcg": 0.0, "niche_rec": 0.0, "niche_n": 0, "ms": 0.0} for bw in beam_widths}

    for st in range(0, n_tot, batch_size):
        chunk = test_data[st : st + batch_size]
        hs, hm, tg = collate4(chunk, sid_table, K, K4)
        hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
        B_sz = hs.size(0)
        t1, t2, t3, t4 = tg[:, 0], tg[:, 1], tg[:, 2], tg[:, 3]
        is_niche = torch.tensor([niche_map.get(tuple(x), False) for x in tg.cpu().tolist()], device=device, dtype=torch.bool)

        for bw in beam_widths:
            if device.type == "cuda":
                torch.cuda.synchronize()
            t_b0 = time.perf_counter()
            h0 = model.encode_history(hs, hm)
            s1 = norm_fn(model.head_l1(h0), l1_m.unsqueeze(0))
            if model.with_pag:
                # Lookahead re-scoring over top-min(2*bw, K) or all K
                h0_k = h0.unsqueeze(1).expand(B_sz, K, -1)
                e1_k = model.emb_l1.weight[:K].unsqueeze(0).expand(B_sz, K, -1)
                s1 = s1 + 0.3 * model.pag_l1(torch.cat([h0_k, e1_k], dim=-1)).squeeze(-1)
            k1 = min(bw, K)
            v1, i1 = torch.topk(s1, k=k1, dim=-1)

            # L2
            h0e1 = h0.unsqueeze(1).expand(B_sz, k1, -1).reshape(B_sz * k1, -1)
            i1f = i1.reshape(-1)
            s2 = norm_fn(model.step2_logits(h0e1, i1f), l2_m[i1f])
            sc2 = (v1.reshape(-1, 1) + s2).reshape(B_sz, k1 * K)
            v2, idx2 = torch.topk(sc2, k=bw, dim=-1)
            b2_c1 = torch.gather(i1, 1, idx2 // K)
            b2_c2 = idx2 % K

            # L3
            h0e = h0.unsqueeze(1).expand(B_sz, bw, -1).reshape(B_sz * bw, -1)
            c1f, c2f = b2_c1.reshape(-1), b2_c2.reshape(-1)
            s3 = norm_fn(model.step3_logits(h0e, c1f, c2f), get_l3_mask(c1f, c2f))
            sc3 = (v2.reshape(-1, 1) + s3).reshape(B_sz, bw * K)
            v3, idx3 = torch.topk(sc3, k=bw, dim=-1)
            b3_p = idx3 // K
            b3_c3 = idx3 % K
            b3_c1 = torch.gather(b2_c1, 1, b3_p)
            b3_c2 = torch.gather(b2_c2, 1, b3_p)

            # L4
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

    return {
        str(bw): {
            "recall_at_k": round(res[bw]["rec"] / n_tot, 5),
            "ndcg_at_k": round(res[bw]["ndcg"] / n_tot, 5),
            "niche_recall": round(res[bw]["niche_rec"] / max(1, res[bw]["niche_n"]), 5),
            "ms_per_1k_users": round(res[bw]["ms"] / (n_tot / 1000.0), 2),
        }
        for bw in beam_widths
    }


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids = [tuple(int(x) for x in s) for s in bundle["sids"]]
    K = int(bundle["codebook_size"])
    K4 = max(s[3] for s in sids) + 1
    sid_table = np.array(sids, dtype=np.int64)
    train_pairs = random.Random(2026).sample(bundle["train_pairs"], 180000)
    test_targets = bundle["test_targets"]

    l1_m, l2_m, get_l3_mask, get_l4_mask = build_trie_tables(sids, K, K4, device)
    c1_counts = defaultdict(int)
    for c1, _, _, _ in sids:
        c1_counts[c1] += 1
    thresh = float(np.percentile(list(c1_counts.values()), 25))
    niche_map = {s: (c1_counts[s[0]] <= thresh) for s in set(sids)}
    unique_s4_t = torch.tensor(sids, dtype=torch.long, device=device)

    arms = [
        ("MSL", "log_softmax", False),
        ("PAG_Lookahead", "log_softmax", True),
        ("LML_ItemCE", "log_softmax", False),
        ("OTM_MaxHeap", "raw", False),
        ("SmoothTrop_Anneal", "tropical", False),
    ]
    seeds = [42, 43, 44]
    runs = []
    epochs = 8
    batch_size = 256
    n_neg = 127

    for arm, eval_mode, with_pag in arms:
        for s in seeds:
            P.set_seed(s)
            model = SID4Transformer(K=K, K4=K4, with_pag=with_pag).to(device)
            opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-2)
            order = list(range(len(train_pairs)))
            t0 = time.time()

            for ep in range(epochs):
                tau = float(1.0 * (0.08 ** (ep / max(1, epochs - 1))))
                model.train()
                random.Random(s * 100 + ep).shuffle(order)
                for st in range(0, len(order), batch_size):
                    batch = [train_pairs[i] for i in order[st : st + batch_size]]
                    hs, hm, tg = collate4(batch, sid_table, K, K4)
                    hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
                    B_sz = hs.size(0)
                    c1, c2, c3, c4 = tg[:, 0], tg[:, 1], tg[:, 2], tg[:, 3]
                    h0 = model.encode_history(hs, hm)

                    if arm in ("MSL", "PAG_Lookahead"):
                        z1 = model.head_l1(h0).masked_fill(~l1_m.unsqueeze(0), -1e9)
                        z2 = model.step2_logits(h0, c1).masked_fill(~l2_m[c1], -1e9)
                        z3 = model.step3_logits(h0, c1, c2).masked_fill(~get_l3_mask(c1, c2), -1e9)
                        z4 = model.step4_logits(h0, c1, c2, c3).masked_fill(~get_l4_mask(c1, c2, c3), -1e9)
                        loss = F.cross_entropy(z1, c1) + F.cross_entropy(z2, c2) + F.cross_entropy(z3, c3) + F.cross_entropy(z4, c4)
                        if with_pag:
                            # Auxiliary lookahead binary BCE: positive c1 vs 1 random negative c1
                            neg_c1 = torch.randint(0, K, (B_sz,), device=device)
                            pos_p = model.pag_l1(torch.cat([h0, model.emb_l1(c1)], dim=-1)).squeeze(-1)
                            neg_p = model.pag_l1(torch.cat([h0, model.emb_l1(neg_c1)], dim=-1)).squeeze(-1)
                            loss = loss + 0.5 * (F.binary_cross_entropy_with_logits(pos_p, torch.ones_like(pos_p)) + F.binary_cross_entropy_with_logits(neg_p, torch.zeros_like(neg_p)))
                    else:
                        if arm == "SmoothTrop_Anneal":
                            fn = lambda z, m: ST.smooth_trop_norm(z, m, tau=tau)
                        elif arm == "LML_ItemCE":
                            fn = P.log_softmax_masked
                        else:
                            fn = lambda z, m: z.masked_fill(~m, -1e9)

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
                        nc1, nc2, nc3, nc4 = neg_s[:, :, 0].reshape(-1), neg_s[:, :, 1].reshape(-1), neg_s[:, :, 2].reshape(-1), neg_s[:, :, 3].reshape(-1)
                        h0_r = h0.unsqueeze(1).expand(B_sz, n_neg, -1).reshape(B_sz * n_neg, -1)
                        ns1 = s1_t.gather(1, neg_s[:, :, 0]).reshape(-1)
                        ns2 = fn(model.step2_logits(h0_r, nc1), l2_m[nc1])[torch.arange(B_sz * n_neg, device=device), nc2]
                        ns3 = fn(model.step3_logits(h0_r, nc1, nc2), get_l3_mask(nc1, nc2))[torch.arange(B_sz * n_neg, device=device), nc3]
                        ns4 = fn(model.step4_logits(h0_r, nc1, nc2, nc3), get_l4_mask(nc1, nc2, nc3))[torch.arange(B_sz * n_neg, device=device), nc4]
                        neg_scores = (ns1 + ns2 + ns3 + ns4).reshape(B_sz, n_neg).masked_fill(pos_eq, -1e9)
                        loss = F.cross_entropy(torch.cat([pos_score.unsqueeze(1), neg_scores], dim=1), torch.zeros(B_sz, dtype=torch.long, device=device))
                        if arm == "OTM_MaxHeap":
                            loss = loss + 0.1 * (F.mse_loss(ps1, s2_t.max(-1).values.detach()) + F.mse_loss(ps2, s3_t.max(-1).values.detach()) + F.mse_loss(ps3, s4_t.max(-1).values.detach()))

                    opt.zero_grad()
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                    opt.step()

            tr_s = round(time.time() - t0, 1)
            ev = eval_k256(model, eval_mode, test_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, device)
            runs.append({"arm": arm, "seed": s, "train_sec": tr_s, "beam": ev})
            print(
                f"[K256_L4 | {arm:17s} s={s}] B1={ev['1']['recall_at_k']:.4f} B10={ev['10']['recall_at_k']:.4f} "
                f"N@10={ev['10']['ndcg_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} B50={ev['50']['recall_at_k']:.4f} "
                f"lat10={ev['10']['ms_per_1k_users']:.1f}ms ({tr_s}s)",
                flush=True,
            )

    summary = {}
    for arm, _, _ in arms:
        sub = [r for r in runs if r["arm"] == arm]
        summary[arm] = {
            bw: {
                k: {"mean": round(float(np.mean([r["beam"][bw][k] for r in sub])), 5), "std": round(float(np.std([r["beam"][bw][k] for r in sub])), 5)}
                for k in ("recall_at_k", "ndcg_at_k", "niche_recall", "ms_per_1k_users")
            }
            for bw in ("1", "5", "10", "50")
        }
    OUT_PATH.write_text(json.dumps({"summary": summary, "runs": runs}, indent=2) + "\n", encoding="utf-8")
    print("\n=== K=256, L=4 3-SEED SUMMARY ===")
    for arm, _, _ in arms:
        s = summary[arm]
        print(
            f"{arm:18s} | B1={s['1']['recall_at_k']['mean']:.4f} B10={s['10']['recall_at_k']['mean']:.4f}±{s['10']['recall_at_k']['std']:.4f} "
            f"N@10={s['10']['ndcg_at_k']['mean']:.4f} Niche={s['10']['niche_recall']['mean']:.4f} "
            f"B50={s['50']['recall_at_k']['mean']:.4f} lat10={s['10']['ms_per_1k_users']['mean']:.1f}ms"
        )


if __name__ == "__main__":
    main()
