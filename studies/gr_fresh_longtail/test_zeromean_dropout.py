"""3-Minute GPU Test for Direction B: Zero-Mean Collaborative Residual + Edge-Dropout (UniLeaf-GR).

Tests whether a SINGLE unified prefix-conditioned head:
    logit(u, c1, c2, y) = centered_discrete(c3 | V_train) + e(y)^T U h_3(u, c1, c2)
trained with Edge-Dropout (randomly zeroing centered_discrete during warm training)
solves BOTH:
  - Warm-Head & Warm-Tail accuracy (no -88.7% GZSL warm flooding), AND
  - Fresh-Cold unsupported-path accuracy (beating MSL 0.00114 and GZSL Stacking at matched warm!).
"""

from __future__ import annotations

from collections import Counter, defaultdict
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

OUT_PATH = Path("/home/shawnyang/Documents/VeriLoop/studies/gr_fresh_longtail/unileaf_pilot.json")


class UniLeafTransformer(P.SIDRecTransformer):
    """Extends SIDRecTransformer with a prefix-conditioned content projection e(y)^T U h_3."""

    def __init__(self, K: int, d_emb: int = 768, d_model: int = 128, n_heads: int = 4, n_layers: int = 2, max_len: int = 16):
        super().__init__(K=K, d_model=d_model, n_heads=n_heads, n_layers=n_layers, max_len=max_len)
        self.content_proj = nn.Linear(d_emb, d_model, bias=False)
        self.content_scale = nn.Parameter(torch.tensor(1.0, dtype=torch.float32))


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(P.BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids, K, train_data, warm_test, cold_test, w2, w3, t2, t3, stats = P.build_split(bundle)
    embs = D.load_norm_embeddings().to(device)  # [N, 768]
    sid_table = np.array(sids, dtype=np.int64)
    w2, w3, t2, t3 = w2.to(device), w3.to(device), t2.to(device), t3.to(device)

    warm_cnt = Counter(t for _, t in train_data)
    thresh_tail = float(np.percentile(list(warm_cnt.values()), 30))
    warm_tail_test = [(h, t) for h, t in warm_test if warm_cnt[t] <= thresh_tail]
    warm_head_test = [(h, t) for h, t in warm_test if warm_cnt[t] > thresh_tail]

    # Build representative bucket content matrix: for each (c1, c2, c3) in catalog, average its item embeddings
    # (note: warm buckets use warm items only; cold edges use cold items' embeddings at test time ONLY, zero train leakage!)
    warm_items_set = {t for _, t in train_data}
    # Map (c1*K + c2, c3) -> warm embedding (zero if unoccupied in training)
    warm_leaf_embs = torch.zeros(K * K, K, embs.size(1), device=device)
    warm_leaf_cnt = torch.zeros(K * K, K, 1, device=device)
    for it in warm_items_set:
        c1, c2, c3 = sids[it]
        p2 = c1 * K + c2
        warm_leaf_embs[p2, c3] += embs[it]
        warm_leaf_cnt[p2, c3] += 1.0
    warm_leaf_embs = warm_leaf_embs / warm_leaf_cnt.clamp(min=1.0)

    # Full test leaf embeddings (warm + cold)
    test_leaf_embs = warm_leaf_embs.clone()
    test_cold_cnt = torch.zeros(K * K, K, 1, device=device)
    test_cold_sum = torch.zeros(K * K, K, embs.size(1), device=device)
    for it in range(len(sids)):
        if it not in warm_items_set:
            c1, c2, c3 = sids[it]
            p2 = c1 * K + c2
            if not w3[p2, c3]:
                test_cold_sum[p2, c3] += embs[it]
                test_cold_cnt[p2, c3] += 1.0
    has_cold = test_cold_cnt.squeeze(-1) > 0
    test_leaf_embs[has_cold] = test_cold_sum[has_cold] / test_cold_cnt[has_cold].clamp(min=1.0)

    results = {}
    for arm_name, drop_p, zero_center in [
        ("UniLeaf_NoDrop", 0.0, True),
        ("UniLeaf_Drop05", 0.5, True),
    ]:
        P.set_seed(42)
        model = UniLeafTransformer(K=K, d_emb=embs.size(1)).to(device)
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
                l2 = P.masked_ce(model.head_l2(h2), c2, w2[c1])

                p2 = c1 * K + c2
                wm3 = w3[p2]  # [B, K]
                z3_disc = model.head_l3(h3)
                if zero_center:
                    z3_disc = P.zero_center_over_mask(z3_disc, wm3)
                # Edge-dropout: randomly drop discrete collaborative bias so content head learns calibrated intra-bucket scale
                if drop_p > 0.0:
                    keep = (torch.rand(B, 1, device=device) >= drop_p).float()
                    z3_disc = z3_disc * keep

                # Content score inside bucket: [B, K, d] @ [B, d, 1] -> [B, K]
                bucket_embs = model.content_proj(warm_leaf_embs[p2])  # [B, K, d]
                z3_cont = torch.bmm(bucket_embs, h3.unsqueeze(-1)).squeeze(-1) * model.content_scale
                z3 = z3_disc + z3_cont
                l3 = P.masked_ce(z3, c3, wm3)

                opt.zero_grad()
                (l1 + l2 + l3).backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()

        tr_sec = round(time.time() - t0, 1)
        model.eval()

        @torch.no_grad()
        def eval_split(data_split: list):
            rec10 = ndcg10 = 0.0
            for st in range(0, len(data_split), 256):
                chunk = data_split[st : st + 256]
                hs, hm, tg = P.collate_batch(chunk, sid_table, K)
                hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
                B = hs.size(0)
                h0 = model.encode_history(hs, hm)

                lp1 = F.log_softmax(model.head_l1(h0), dim=-1)
                v1, i1 = torch.topk(lp1, 10, dim=-1)
                h0e = h0.unsqueeze(1).expand(B, 10, -1).reshape(B * 10, -1)
                i1f = i1.reshape(-1)
                lp2 = F.log_softmax(model.head_l2(model.ar_l2(torch.cat([h0e, model.emb_l1(i1f)], dim=-1))).masked_fill(~t2[i1f], -1e9), dim=-1)
                sc2 = (v1.reshape(-1, 1) + lp2).reshape(B, 10 * K)
                v2, idx2 = torch.topk(sc2, 10, dim=-1)
                b2_c1 = torch.gather(i1, 1, idx2 // K)
                b2_c2 = idx2 % K
                c1f, c2f = b2_c1.reshape(-1), b2_c2.reshape(-1)
                p2f = c1f * K + c2f
                h3f = model.ar_l3(torch.cat([h0e, model.emb_l1(c1f), model.emb_l2(c2f)], dim=-1))

                z3_d = P.zero_center_over_mask(model.head_l3(h3f), w3[p2f]) if zero_center else model.head_l3(h3f) * w3[p2f].float()
                b_embs = model.content_proj(test_leaf_embs[p2f])
                z3_c = torch.bmm(b_embs, h3f.unsqueeze(-1)).squeeze(-1) * model.content_scale
                z3 = (z3_d + z3_c).masked_fill(~t3[p2f], -1e9)
                lp3 = F.log_softmax(z3, dim=-1)

                sc3 = (v2.reshape(-1, 1) + lp3).reshape(B, 10 * K)
                _, idx3 = torch.topk(sc3, 10, dim=-1)
                b3_p = idx3 // K
                b3_c3 = idx3 % K
                b3_c1 = torch.gather(b2_c1, 1, b3_p)
                b3_c2 = torch.gather(b2_c2, 1, b3_p)
                t1, t2_t, t3_t = tg[:, 0], tg[:, 1], tg[:, 2]
                hit = (b3_c1 == t1.unsqueeze(1)) & (b3_c2 == t2_t.unsqueeze(1)) & (b3_c3 == t3_t.unsqueeze(1))
                any_h = hit.any(-1)
                rk = torch.argmax(hit.int(), dim=-1)
                rec10 += any_h.float().sum().item()
                ndcg10 += torch.where(any_h, 1.0 / torch.log2(rk.float() + 2.0), torch.zeros_like(rk, dtype=torch.float)).sum().item()
            n = max(1, len(data_split))
            return {"r10": round(rec10 / n, 5), "ndcg10": round(ndcg10 / n, 5)}

        res = {
            "train_sec": tr_sec,
            "warm_head": eval_split(warm_head_test),
            "warm_tail": eval_split(warm_tail_test),
            "cold_unsup": eval_split(cold_test),
        }
        results[arm_name] = res
        print(f"[{arm_name:15s}] head={res['warm_head']['r10']:.5f} tail={res['warm_tail']['r10']:.5f} cold={res['cold_unsup']['r10']:.5f} ({tr_sec}s)", flush=True)

    OUT_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
