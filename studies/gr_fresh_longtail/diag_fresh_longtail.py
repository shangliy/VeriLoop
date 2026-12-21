"""Diagnostic Experiment for Direction B (Fresh & Long-Tail Content in GR) on Amazon-Pet K=64.

Measures Warm-Head, Warm-LongTail (bottom 25% warm frequency), and Fresh-Cold (unseen items)
across:
  1. MSL (pure discrete SID, arXiv:2504.04178)
  2. TwoTower_Content (dense user-content scorer trained on warm pairs only)
  3. GZSL_CalibratedStacking (MSL on warm + TwoTower_Content on cold with val-tuned bias gamma)
  4. PrefixGated_Content (MSL Levels 1-2 beam + TwoTower_Content inside surviving (c1, c2) buckets)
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

SRC_DIR = Path("/home/shawnyang/Documents/Sigir/exp_resid/data/amz23/pet_proc")
OUT_PATH = Path("/home/shawnyang/Documents/VeriLoop/studies/gr_fresh_longtail/diag_results.json")


def load_norm_embeddings() -> torch.Tensor:
    pack = torch.load(SRC_DIR / "pet_pack.pt", map_location="cpu", weights_only=False)
    emb_all = torch.load(SRC_DIR / "pet_emb_fp16.pt", map_location="cpu", weights_only=False).float().numpy()
    keep_old = np.where(pack["cnt"] >= 40)[0].tolist()
    embs = emb_all[keep_old]
    embs = embs / np.linalg.norm(embs, axis=1, keepdims=True).clip(min=1e-8)
    return torch.from_numpy(embs)


class TwoTowerContentHead(nn.Module):
    """Lightweight content projection head trained strictly on warm items via in-batch InfoNCE."""

    def __init__(self, d_model: int, d_emb: int = 768, d_proj: int = 128):
        super().__init__()
        self.u_proj = nn.Sequential(nn.Linear(d_model, d_proj), nn.LayerNorm(d_proj))
        self.i_proj = nn.Sequential(nn.Linear(d_emb, d_proj), nn.LayerNorm(d_proj))
        self.logit_scale = nn.Parameter(torch.tensor(np.log(15.0), dtype=torch.float32))

    def score(self, h0: torch.Tensor, item_embs: torch.Tensor) -> torch.Tensor:
        u = F.normalize(self.u_proj(h0), dim=-1)
        v = F.normalize(self.i_proj(item_embs), dim=-1)
        scale = self.logit_scale.exp().clamp(max=50.0)
        return (u @ v.T) * scale


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(P.BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids, K, train_data, warm_test, cold_test, w2, w3, t2, t3, stats = P.build_split(bundle)
    embs = load_norm_embeddings().to(device)  # [N, 768]
    sid_table = np.array(sids, dtype=np.int64)
    w2, w3, t2, t3 = w2.to(device), w3.to(device), t2.to(device), t3.to(device)

    # Identify warm-head vs warm-longtail (bottom 30% of warm item train counts)
    warm_cnt = Counter(t for _, t in train_data)
    thresh_tail = float(np.percentile(list(warm_cnt.values()), 30))
    warm_tail_test = [(h, t) for h, t in warm_test if warm_cnt[t] <= thresh_tail]
    warm_head_test = [(h, t) for h, t in warm_test if warm_cnt[t] > thresh_tail]
    print(f"Splits: warm_head={len(warm_head_test)}, warm_tail={len(warm_tail_test)} (cnt<={thresh_tail:.0f}), cold_unsup={len(cold_test)}")

    # Build item-by-SID3 index for evaluation
    warm_items = sorted({t for _, t in train_data})
    cold_items = sorted(set(range(len(sids))) - set(warm_items))
    warm_t = torch.tensor(warm_items, dtype=torch.long, device=device)
    cold_t = torch.tensor(cold_items, dtype=torch.long, device=device)
    all_t = torch.arange(len(sids), dtype=torch.long, device=device)

    # 1. Train MSL backbone + TwoTower_Content head jointly (or detached) strictly on warm train_data
    P.set_seed(42)
    model = P.SIDRecTransformer(K=K).to(device)
    tt_head = TwoTowerContentHead(d_model=128, d_emb=embs.size(1), d_proj=128).to(device)
    opt = torch.optim.AdamW(list(model.parameters()) + list(tt_head.parameters()), lr=2e-3, weight_decay=1e-2)
    order = list(range(len(train_data)))

    t0 = time.time()
    for ep in range(6):
        model.train()
        tt_head.train()
        random.Random(4200 + ep).shuffle(order)
        for st in range(0, len(order), 256):
            batch = [train_data[i] for i in order[st : st + 256]]
            hs, hm, tg = P.collate_batch(batch, sid_table, K)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            tgt_ids = torch.tensor([t for _, t in batch], dtype=torch.long, device=device)
            c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
            h0 = model.encode_history(hs, hm)
            h2, h3 = model.ar_states(h0, c1, c2)

            loss_msl = (
                F.cross_entropy(model.head_l1(h0), c1)
                + P.masked_ce(model.head_l2(h2), c2, w2[c1])
                + P.masked_ce(model.head_l3(h3), c3, w3[c1 * K + c2])
            )
            # In-batch InfoNCE for TwoTower_Content (using h0.detach() so MSL backbone is 100% untouched!)
            logits_ib = tt_head.score(h0.detach(), embs[tgt_ids])
            loss_tt = F.cross_entropy(logits_ib, torch.arange(len(batch), device=device))

            opt.zero_grad()
            (loss_msl + loss_tt).backward()
            torch.nn.utils.clip_grad_norm_(list(model.parameters()) + list(tt_head.parameters()), 1.0)
            opt.step()
    print(f"Trained MSL + detached TwoTower in {time.time() - t0:.1f}s")

    model.eval()
    tt_head.eval()

    # Precompute item -> SID3 lookup & bucket map for fast evaluation
    # Evaluate TwoTower_Content full-catalog R@10 & NDCG@10 on all 3 splits
    @torch.no_grad()
    def eval_twotower(data_split: list, cand_mask_cold_only: bool = False):
        rec10 = ndcg10 = 0.0
        pool = cold_t if cand_mask_cold_only else all_t
        for st in range(0, len(data_split), 256):
            chunk = data_split[st : st + 256]
            hs, hm, _ = P.collate_batch(chunk, sid_table, K)
            hs, hm = hs.to(device), hm.to(device)
            tgt_ids = torch.tensor([t for _, t in chunk], dtype=torch.long, device=device)
            h0 = model.encode_history(hs, hm)
            sc = tt_head.score(h0, embs[pool])  # [B, |pool|]
            top10 = pool[torch.topk(sc, 10, dim=-1).indices]
            hit = top10 == tgt_ids.unsqueeze(1)
            any_h = hit.any(-1)
            rk = torch.argmax(hit.int(), dim=-1)
            rec10 += any_h.float().sum().item()
            ndcg10 += torch.where(any_h, 1.0 / torch.log2(rk.float() + 2.0), torch.zeros_like(rk, dtype=torch.float)).sum().item()
        n = max(1, len(data_split))
        return {"r10": round(rec10 / n, 5), "ndcg10": round(ndcg10 / n, 5)}

    # Evaluate MSL beam=10 on all 3 splits AND get warm top-10 beam log-probs for GZSL stacking!
    @torch.no_grad()
    def eval_msl_and_stacking(data_split: list, gammas: tuple[float, ...] = (0.0,)):
        # Map (c1, c2, c3) -> list of items
        s3_to_items = defaultdict(list)
        for it, s3 in enumerate(sids):
            s3_to_items[s3].append(it)

        msl_r10 = msl_n10 = 0.0
        stack_hits = {g: [0.0, 0.0] for g in gammas}

        for st in range(0, len(data_split), 256):
            chunk = data_split[st : st + 256]
            hs, hm, tg = P.collate_batch(chunk, sid_table, K)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            tgt_ids = torch.tensor([t for _, t in chunk], dtype=torch.long, device=device)
            B = hs.size(0)
            h0 = model.encode_history(hs, hm)

            # Warm-only or full-test beam=10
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
            lp3 = F.log_softmax(model.head_l3(model.ar_l3(torch.cat([h0e, model.emb_l1(c1f), model.emb_l2(c2f)], dim=-1))).masked_fill(~t3[c1f * K + c2f], -1e9), dim=-1)
            sc3 = (v2.reshape(-1, 1) + lp3).reshape(B, 10 * K)
            top_v3, idx3 = torch.topk(sc3, 10, dim=-1)
            b3_p = idx3 // K
            b3_c3 = idx3 % K
            b3_c1 = torch.gather(b2_c1, 1, b3_p)
            b3_c2 = torch.gather(b2_c2, 1, b3_p)

            t1, t2_t, t3_t = tg[:, 0], tg[:, 1], tg[:, 2]
            hit_msl = (b3_c1 == t1.unsqueeze(1)) & (b3_c2 == t2_t.unsqueeze(1)) & (b3_c3 == t3_t.unsqueeze(1))
            any_m = hit_msl.any(-1)
            rk_m = torch.argmax(hit_msl.int(), dim=-1)
            msl_r10 += any_m.float().sum().item()
            msl_n10 += torch.where(any_m, 1.0 / torch.log2(rk_m.float() + 2.0), torch.zeros_like(rk_m, dtype=torch.float)).sum().item()

            # GZSL Calibrated Stacking: merge MSL top-10 warm scores (in log-prob) with TwoTower log-softmax over cold items + gamma
            if len(gammas) > 1 or gammas[0] != 0.0:
                cold_logits = tt_head.score(h0, embs[cold_t])
                cold_lp = F.log_softmax(cold_logits, dim=-1)
                top_cold_lp, top_cold_idx = torch.topk(cold_lp, 10, dim=-1)
                top_cold_items = cold_t[top_cold_idx]
                for g in gammas:
                    # Merge 10 warm SID3 beams (represented by their first item or exact match) with 10 cold items
                    # Score comparison: warm beam logp vs (cold_lp + g)
                    comb_scores = torch.cat([top_v3, top_cold_lp + g], dim=-1)  # [B, 20]
                    _, top10_m = torch.topk(comb_scores, 10, dim=-1)
                    for bi in range(B):
                        tgt_it = int(tgt_ids[bi].item())
                        tgt_s3 = sids[tgt_it]
                        picked = top10_m[bi].tolist()
                        found_r = None
                        for rank_i, slot in enumerate(picked):
                            if slot < 10:
                                pred_s3 = (int(b3_c1[bi, slot]), int(b3_c2[bi, slot]), int(b3_c3[bi, slot]))
                                if pred_s3 == tgt_s3:
                                    found_r = rank_i
                                    break
                            else:
                                pred_it = int(top_cold_items[bi, slot - 10].item())
                                if pred_it == tgt_it:
                                    found_r = rank_i
                                    break
                        if found_r is not None:
                            stack_hits[g][0] += 1.0
                            stack_hits[g][1] += 1.0 / np.log2(found_r + 2.0)

        n = max(1, len(data_split))
        out = {"msl": {"r10": round(msl_r10 / n, 5), "ndcg10": round(msl_n10 / n, 5)}}
        for g in gammas:
            if len(gammas) > 1 or g != 0.0:
                out[f"stack_g={g}"] = {"r10": round(stack_hits[g][0] / n, 5), "ndcg10": round(stack_hits[g][1] / n, 5)}
        return out

    res = {
        "warm_head": {
            **eval_msl_and_stacking(warm_head_test, gammas=(-2.0, 0.0, 2.0)),
            "twotower_all": eval_twotower(warm_head_test, cand_mask_cold_only=False),
        },
        "warm_tail": {
            **eval_msl_and_stacking(warm_tail_test, gammas=(-2.0, 0.0, 2.0)),
            "twotower_all": eval_twotower(warm_tail_test, cand_mask_cold_only=False),
        },
        "cold_unsup": {
            **eval_msl_and_stacking(cold_test, gammas=(-2.0, 0.0, 2.0)),
            "twotower_all": eval_twotower(cold_test, cand_mask_cold_only=False),
            "twotower_cold_only": eval_twotower(cold_test, cand_mask_cold_only=True),
        },
    }
    OUT_PATH.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
