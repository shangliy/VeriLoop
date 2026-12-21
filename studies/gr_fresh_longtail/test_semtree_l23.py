"""Path 1 GPU Pilot: L1 Collaborative Routing + L2/L3 Content-Guided Joint Decoding (SemTree-GR)
on Amazon-Pet K=64 across Warm-Head (9,418), Warm-Tail (1,037), and Fresh-Cold (2,637).

Tests whether replacing/augmenting opaque L2 & L3 atomic lookup tables (W_2, W_3) with
prefix-conditioned semantic prototypes e_bar(c_<=l)^T U_l h_l(u, c_<l) + zero-mean collaborative
residuals stops the 59% P2@10 and 76% L3 drop on Warm-Tail and Fresh-Cold WITHOUT harming Warm-Head.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, "/home/shawnyang/Documents/VeriLoop/studies/ideate_frontier_gr")
import run_opentrie_pilot as P  # noqa: E402
sys.path.insert(0, "/home/shawnyang/Documents/VeriLoop/studies/gr_fresh_longtail")
import diag_fresh_longtail as D  # noqa: E402

OUT_PATH = Path("/home/shawnyang/Documents/VeriLoop/studies/gr_fresh_longtail/semtree_l23_pilot.json")


class SemTreeTransformer(P.SIDRecTransformer):
    def __init__(self, K: int, d_emb: int = 768, d_model: int = 128, n_heads: int = 4, n_layers: int = 2, max_len: int = 16):
        super().__init__(K=K, d_model=d_model, n_heads=n_heads, n_layers=n_layers, max_len=max_len)
        self.proj_l2 = nn.Linear(d_emb, d_model, bias=False)
        self.proj_l3 = nn.Linear(d_emb, d_model, bias=False)
        self.scale_l2 = nn.Parameter(torch.tensor(1.0, dtype=torch.float32))
        self.scale_l3 = nn.Parameter(torch.tensor(1.0, dtype=torch.float32))


def build_node_embs(sids: list[tuple[int, int, int]], K: int, embs: torch.Tensor, warm_items_set: set[int], device: torch.device):
    d_emb = embs.size(1)
    # Warm-only L2 node centroids: [K, K, d_emb] and L3 leaf centroids: [K*K, K, d_emb]
    w_l2_sum = torch.zeros(K, K, d_emb, device=device)
    w_l2_cnt = torch.zeros(K, K, 1, device=device)
    w_l3_sum = torch.zeros(K * K, K, d_emb, device=device)
    w_l3_cnt = torch.zeros(K * K, K, 1, device=device)
    for it in warm_items_set:
        c1, c2, c3 = sids[it]
        w_l2_sum[c1, c2] += embs[it]
        w_l2_cnt[c1, c2] += 1.0
        w_l3_sum[c1 * K + c2, c3] += embs[it]
        w_l3_cnt[c1 * K + c2, c3] += 1.0
    warm_l2_embs = F.normalize(w_l2_sum / w_l2_cnt.clamp(min=1.0), dim=-1) * (w_l2_cnt > 0).float()
    warm_l3_embs = F.normalize(w_l3_sum / w_l3_cnt.clamp(min=1.0), dim=-1) * (w_l3_cnt > 0).float()

    # Test-time catalog L2 & L3 node centroids (includes cold items for evaluation ONLY, zero train leakage)
    t_l2_sum = w_l2_sum.clone()
    t_l2_cnt = w_l2_cnt.clone()
    t_l3_sum = w_l3_sum.clone()
    t_l3_cnt = w_l3_cnt.clone()
    for it in range(len(sids)):
        if it not in warm_items_set:
            c1, c2, c3 = sids[it]
            t_l2_sum[c1, c2] += embs[it]
            t_l2_cnt[c1, c2] += 1.0
            if w_l3_cnt[c1 * K + c2, c3, 0] == 0:
                t_l3_sum[c1 * K + c2, c3] += embs[it]
                t_l3_cnt[c1 * K + c2, c3] += 1.0
    test_l2_embs = F.normalize(t_l2_sum / t_l2_cnt.clamp(min=1.0), dim=-1) * (t_l2_cnt > 0).float()
    test_l3_embs = F.normalize(t_l3_sum / t_l3_cnt.clamp(min=1.0), dim=-1) * (t_l3_cnt > 0).float()
    return warm_l2_embs, warm_l3_embs, test_l2_embs, test_l3_embs


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(P.BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids, K, train_data, warm_test, cold_test, w2, w3, t2, t3, stats = P.build_split(bundle)
    embs = D.load_norm_embeddings().to(device)
    sid_table = np.array(sids, dtype=np.int64)
    w2, w3, t2, t3 = w2.to(device), w3.to(device), t2.to(device), t3.to(device)

    warm_cnt = Counter(t for _, t in train_data)
    thresh_tail = float(np.percentile(list(warm_cnt.values()), 30))
    warm_tail_test = [(h, t) for h, t in warm_test if warm_cnt[t] <= thresh_tail]
    warm_head_test = [(h, t) for h, t in warm_test if warm_cnt[t] > thresh_tail]
    warm_items_set = {t for _, t in train_data}

    w_l2_embs, w_l3_embs, t_l2_embs, t_l3_embs = build_node_embs(sids, K, embs, warm_items_set, device)

    configs = [
        ("SemTree_PureContL23", False, 0.0),   # NO discrete W2/W3 at all — pure semantic L2/L3!
        ("SemTree_L23_NoDrop", True, 0.0),     # Zero-mean discrete residual + semantic L2/L3, no dropout
        ("SemTree_L23_Drop04", True, 0.4),     # Zero-mean discrete residual + semantic L2/L3 + Edge-Dropout=0.4
    ]

    results = {}
    for arm_name, use_disc, drop_p in configs:
        P.set_seed(42)
        model = SemTreeTransformer(K=K, d_emb=embs.size(1)).to(device)
        opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-2)
        order = list(range(len(train_data)))

        t0 = time.time()
        for ep in range(6):
            model.train()
            random.Random(4200 + ep).shuffle(order)
            for st in range(0, len(order), 256):
                batch = [train_data[i] for i in order[st : st + 256]]
                hs, hm, tg = P.collate_batch(batch, sid_table, K)
                hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
                B = hs.size(0)
                c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
                h0 = model.encode_history(hs, hm)
                h2, h3 = model.ar_states(h0, c1, c2)

                l1 = F.cross_entropy(model.head_l1(h0), c1)

                # Level 2
                wm2 = w2[c1]
                z2_c = torch.bmm(model.proj_l2(w_l2_embs[c1]), h2.unsqueeze(-1)).squeeze(-1) * model.scale_l2
                if use_disc:
                    z2_d = P.zero_center_over_mask(model.head_l2(h2), wm2)
                    if drop_p > 0:
                        z2_d = z2_d * (torch.rand(B, 1, device=device) >= drop_p).float()
                    z2 = z2_d + z2_c
                else:
                    z2 = z2_c
                l2 = P.masked_ce(z2, c2, wm2)

                # Level 3
                p2 = c1 * K + c2
                wm3 = w3[p2]
                z3_c = torch.bmm(model.proj_l3(w_l3_embs[p2]), h3.unsqueeze(-1)).squeeze(-1) * model.scale_l3
                if use_disc:
                    z3_d = P.zero_center_over_mask(model.head_l3(h3), wm3)
                    if drop_p > 0:
                        z3_d = z3_d * (torch.rand(B, 1, device=device) >= drop_p).float()
                    z3 = z3_d + z3_c
                else:
                    z3 = z3_c
                l3 = P.masked_ce(z3, c3, wm3)

                opt.zero_grad()
                (l1 + l2 + l3).backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()

        tr_sec = round(time.time() - t0, 1)
        model.eval()

        @torch.no_grad()
        def eval_split(data_split: list):
            rec10 = ndcg10 = p2_hit = l3_r1 = 0.0
            for st in range(0, len(data_split), 256):
                chunk = data_split[st : st + 256]
                hs, hm, tg = P.collate_batch(chunk, sid_table, K)
                hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
                B = hs.size(0)
                t1, t2_t, t3_t = tg[:, 0], tg[:, 1], tg[:, 2]
                h0 = model.encode_history(hs, hm)

                # Oracle L3 check
                _, h3_t = model.ar_states(h0, t1, t2_t)
                p2_t = t1 * K + t2_t
                z3_tc = torch.bmm(model.proj_l3(t_l3_embs[p2_t]), h3_t.unsqueeze(-1)).squeeze(-1) * model.scale_l3
                if use_disc:
                    z3_t = P.zero_center_over_mask(model.head_l3(h3_t), w3[p2_t]) + z3_tc
                else:
                    z3_t = z3_tc
                l3_r1 += (torch.topk(z3_t.masked_fill(~t3[p2_t], -1e9), 1, dim=-1).indices[:, 0] == t3_t).float().sum().item()

                # Beam=10
                lp1 = F.log_softmax(model.head_l1(h0), dim=-1)
                v1, i1 = torch.topk(lp1, 10, dim=-1)
                h0e = h0.unsqueeze(1).expand(B, 10, -1).reshape(B * 10, -1)
                i1f = i1.reshape(-1)
                h2f = model.ar_l2(torch.cat([h0e, model.emb_l1(i1f)], dim=-1))
                z2_c = torch.bmm(model.proj_l2(t_l2_embs[i1f]), h2f.unsqueeze(-1)).squeeze(-1) * model.scale_l2
                if use_disc:
                    z2 = P.zero_center_over_mask(model.head_l2(h2f), w2[i1f]) + z2_c
                else:
                    z2 = z2_c
                lp2 = F.log_softmax(z2.masked_fill(~t2[i1f], -1e9), dim=-1)
                sc2 = (v1.reshape(-1, 1) + lp2).reshape(B, 10 * K)
                v2, idx2 = torch.topk(sc2, 10, dim=-1)
                b2_c1 = torch.gather(i1, 1, idx2 // K)
                b2_c2 = idx2 % K
                p2_hit += ((b2_c1 == t1.unsqueeze(1)) & (b2_c2 == t2_t.unsqueeze(1))).any(-1).float().sum().item()

                c1f, c2f = b2_c1.reshape(-1), b2_c2.reshape(-1)
                p2f = c1f * K + c2f
                h3f = model.ar_l3(torch.cat([h0e, model.emb_l1(c1f), model.emb_l2(c2f)], dim=-1))
                z3_c = torch.bmm(model.proj_l3(t_l3_embs[p2f]), h3f.unsqueeze(-1)).squeeze(-1) * model.scale_l3
                if use_disc:
                    z3 = P.zero_center_over_mask(model.head_l3(h3f), w3[p2f]) + z3_c
                else:
                    z3 = z3_c
                lp3 = F.log_softmax(z3.masked_fill(~t3[p2f], -1e9), dim=-1)
                sc3 = (v2.reshape(-1, 1) + lp3).reshape(B, 10 * K)
                _, idx3 = torch.topk(sc3, 10, dim=-1)
                b3_p = idx3 // K
                b3_c3 = idx3 % K
                b3_c1 = torch.gather(b2_c1, 1, b3_p)
                b3_c2 = torch.gather(b2_c2, 1, b3_p)
                hit = (b3_c1 == t1.unsqueeze(1)) & (b3_c2 == t2_t.unsqueeze(1)) & (b3_c3 == t3_t.unsqueeze(1))
                any_h = hit.any(-1)
                rk = torch.argmax(hit.int(), dim=-1)
                rec10 += any_h.float().sum().item()
                ndcg10 += torch.where(any_h, 1.0 / torch.log2(rk.float() + 2.0), torch.zeros_like(rk, dtype=torch.float)).sum().item()
            n = max(1, len(data_split))
            return {
                "r10": round(rec10 / n, 5),
                "ndcg10": round(ndcg10 / n, 5),
                "p2_10": round(p2_hit / n, 5),
                "l3_r1": round(l3_r1 / n, 5),
            }

        res = {
            "train_sec": tr_sec,
            "warm_head": eval_split(warm_head_test),
            "warm_tail": eval_split(warm_tail_test),
            "cold_unsup": eval_split(cold_test),
        }
        results[arm_name] = res
        print(
            f"[{arm_name:19s}] head={res['warm_head']['r10']:.5f} (P2={res['warm_head']['p2_10']:.4f}) | "
            f"tail={res['warm_tail']['r10']:.5f} (P2={res['warm_tail']['p2_10']:.4f}) | "
            f"cold={res['cold_unsup']['r10']:.5f} (P2={res['cold_unsup']['p2_10']:.4f}, L3={res['cold_unsup']['l3_r1']:.4f}) ({tr_sec}s)",
            flush=True,
        )

    OUT_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
