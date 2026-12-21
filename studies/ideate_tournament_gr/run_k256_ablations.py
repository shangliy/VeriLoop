"""K=256, L=4 Reviewer-Requested Ablation & Equal-Latency Pareto Suite on Amazon-Pet.

Directly answers ALL missing controls from the v2 cold-start panel:
  1. Equal-Latency Beam-Width Curve:
     MSL & LML_ItemCE evaluated at B in {10, 15, 20, 30, 50} with exact ms/1k-users latency,
     directly testing SmoothTrop_Anneal @ B=10 vs MSL @ equal-latency B=15/20/30.
  2. 2x2 Temperature Factorial (isolating annealing from fixed-tau & inference-only tau):
     - LML_ItemCE (trained tau=1) evaluated at tau=1, tau=0.08, and hard trop_norm
     - FixedTau_025 (trained fixed tau=0.25) evaluated at tau=0.25 and hard trop_norm
     - FixedTau_008 (trained fixed tau=0.08) evaluated at tau=0.08 and hard trop_norm
     - SmoothTrop_Anneal_020 (annealed 1.0 -> 0.20) testing B=50 ceiling preservation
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
import test_smooth_tropgr as ST  # noqa: E402
import run_k256_L4_bench as K256  # noqa: E402

OUT_PATH = Path("/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr/k256_ablations.json")


@torch.no_grad()
def eval_k256_custom(
    model: K256.SID4Transformer,
    eval_tau: float | None,  # None -> hard tropical, 1.0 -> log_softmax, >0 -> smooth_trop_norm(tau)
    test_data: list,
    sid_table: np.ndarray,
    K: int,
    K4: int,
    l1_m,
    l2_m,
    get_l3_mask,
    get_l4_mask,
    niche_map: dict,
    device: torch.device,
    beam_widths=(10, 15, 20, 30, 50),
    batch_size: int = 256,
):
    model.eval()
    if eval_tau is None:
        norm_fn = P.trop_norm
    elif abs(eval_tau - 1.0) < 1e-6:
        norm_fn = P.log_softmax_masked
    else:
        norm_fn = lambda z, m=None: ST.smooth_trop_norm(z, m, tau=eval_tau)

    n_tot = len(test_data)
    res = {bw: {"rec": 0.0, "ndcg": 0.0, "niche_rec": 0.0, "niche_n": 0, "ms": 0.0} for bw in beam_widths}

    for st in range(0, n_tot, batch_size):
        chunk = test_data[st : st + batch_size]
        hs, hm, tg = K256.collate4(chunk, sid_table, K, K4)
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

    return {
        str(bw): {
            "recall_at_k": round(res[bw]["rec"] / n_tot, 5),
            "ndcg_at_k": round(res[bw]["ndcg"] / n_tot, 5),
            "niche_recall": round(res[bw]["niche_rec"] / max(1, res[bw]["niche_n"]), 5),
            "ms_per_1k_users": round(res[bw]["ms"] / (n_tot / 1000.0), 2),
        }
        for bw in beam_widths
    }


def train_arm(kind: str, seed: int, train_pairs, sids, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, device, epochs=8, batch_size=256, n_neg=127):
    P.set_seed(seed)
    model = K256.SID4Transformer(K=K, K4=K4, with_pag=False).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-2)
    unique_s4_t = torch.tensor(sids, dtype=torch.long, device=device)
    order = list(range(len(train_pairs)))
    t0 = time.time()

    for ep in range(epochs):
        if kind == "Anneal_020":
            tau = float(1.0 * (0.20 ** (ep / max(1, epochs - 1))))
        elif kind == "FixedTau_025":
            tau = 0.25
        elif kind == "FixedTau_008":
            tau = 0.08
        else:
            tau = 1.0

        model.train()
        random.Random(seed * 100 + ep).shuffle(order)
        for st in range(0, len(order), batch_size):
            batch = [train_pairs[i] for i in order[st : st + batch_size]]
            hs, hm, tg = K256.collate4(batch, sid_table, K, K4)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            B_sz = hs.size(0)
            c1, c2, c3, c4 = tg[:, 0], tg[:, 1], tg[:, 2], tg[:, 3]
            h0 = model.encode_history(hs, hm)

            if kind == "MSL":
                z1 = model.head_l1(h0).masked_fill(~l1_m.unsqueeze(0), -1e9)
                z2 = model.step2_logits(h0, c1).masked_fill(~l2_m[c1], -1e9)
                z3 = model.step3_logits(h0, c1, c2).masked_fill(~get_l3_mask(c1, c2), -1e9)
                z4 = model.step4_logits(h0, c1, c2, c3).masked_fill(~get_l4_mask(c1, c2, c3), -1e9)
                loss = F.cross_entropy(z1, c1) + F.cross_entropy(z2, c2) + F.cross_entropy(z3, c3) + F.cross_entropy(z4, c4)
            else:
                fn = P.log_softmax_masked if abs(tau - 1.0) < 1e-6 else (lambda z, m: ST.smooth_trop_norm(z, m, tau=tau))
                s1_t = fn(model.head_l1(h0), l1_m.unsqueeze(0))
                ps1 = s1_t[torch.arange(B_sz, device=device), c1]
                ps2 = fn(model.step2_logits(h0, c1), l2_m[c1])[torch.arange(B_sz, device=device), c2]
                ps3 = fn(model.step3_logits(h0, c1, c2), get_l3_mask(c1, c2))[torch.arange(B_sz, device=device), c3]
                ps4 = fn(model.step4_logits(h0, c1, c2, c3), get_l4_mask(c1, c2, c3))[torch.arange(B_sz, device=device), c4]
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

            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    return model, round(time.time() - t0, 1)


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(K256.BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids = [tuple(int(x) for x in s) for s in bundle["sids"]]
    K = int(bundle["codebook_size"])
    K4 = max(s[3] for s in sids) + 1
    sid_table = np.array(sids, dtype=np.int64)
    train_pairs = random.Random(2026).sample(bundle["train_pairs"], 180000)
    test_targets = bundle["test_targets"]
    l1_m, l2_m, get_l3_mask, get_l4_mask = K256.build_trie_tables(sids, K, K4, device)
    c1_counts = defaultdict(int)
    for c1, _, _, _ in sids:
        c1_counts[c1] += 1
    thresh = float(np.percentile(list(c1_counts.values()), 25))
    niche_map = {s: (c1_counts[s[0]] <= thresh) for s in set(sids)}

    seeds = [42, 43, 44]
    runs = []

    # 1. MSL beam sweep {10, 15, 20, 30, 50}
    for s in seeds:
        m, tr_s = train_arm("MSL", s, train_pairs, sids, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, device)
        ev = eval_k256_custom(m, 1.0, test_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, device, beam_widths=(10, 15, 20, 30, 50))
        runs.append({"arm": "MSL_Sweep", "seed": s, "train_sec": tr_s, "beam": ev})
        print(f"[MSL_Sweep s={s}] B10={ev['10']['recall_at_k']:.4f}({ev['10']['ms_per_1k_users']:.1f}ms) B15={ev['15']['recall_at_k']:.4f}({ev['15']['ms_per_1k_users']:.1f}ms) B20={ev['20']['recall_at_k']:.4f}({ev['20']['ms_per_1k_users']:.1f}ms) B30={ev['30']['recall_at_k']:.4f}({ev['30']['ms_per_1k_users']:.1f}ms)", flush=True)

    # 2. LML_ItemCE trained at tau=1 -> evaluated at tau=1, tau=0.08, and hard trop_norm!
    for s in seeds:
        m, tr_s = train_arm("LML_ItemCE", s, train_pairs, sids, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, device)
        for tag, etau in [("LML_ItemCE_Inf1", 1.0), ("LML_ItemCE_Inf008", 0.08), ("LML_ItemCE_InfHard", None)]:
            ev = eval_k256_custom(m, etau, test_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, device, beam_widths=(10, 20, 50))
            runs.append({"arm": tag, "seed": s, "train_sec": tr_s, "beam": ev})
            print(f"[{tag:18s} s={s}] B10={ev['10']['recall_at_k']:.4f} B20={ev['20']['recall_at_k']:.4f} B50={ev['50']['recall_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f}", flush=True)

    # 3. FixedTau_025, FixedTau_008, Anneal_020
    for kind, eval_taus in [
        ("FixedTau_025", [("FixedTau_025_Eval025", 0.25), ("FixedTau_025_EvalHard", None)]),
        ("FixedTau_008", [("FixedTau_008_EvalHard", None)]),
        ("Anneal_020", [("Anneal_020_Eval020", 0.20), ("Anneal_020_EvalHard", None)]),
    ]:
        for s in seeds:
            m, tr_s = train_arm(kind, s, train_pairs, sids, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, device)
            for tag, etau in eval_taus:
                ev = eval_k256_custom(m, etau, test_targets, sid_table, K, K4, l1_m, l2_m, get_l3_mask, get_l4_mask, niche_map, device, beam_widths=(10, 50))
                runs.append({"arm": tag, "seed": s, "train_sec": tr_s, "beam": ev})
                print(f"[{tag:21s} s={s}] B10={ev['10']['recall_at_k']:.4f} B50={ev['50']['recall_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} lat10={ev['10']['ms_per_1k_users']:.1f}ms", flush=True)

    # Aggregate means
    arms_seen = list(dict.fromkeys(r["arm"] for r in runs))
    summary = {}
    for arm in arms_seen:
        sub = [r for r in runs if r["arm"] == arm]
        bws = list(sub[0]["beam"].keys())
        summary[arm] = {
            bw: {
                k: round(float(np.mean([r["beam"][bw][k] for r in sub])), 5)
                for k in ("recall_at_k", "ndcg_at_k", "niche_recall", "ms_per_1k_users")
            }
            for bw in bws
        }

    OUT_PATH.write_text(json.dumps({"summary": summary, "runs": runs}, indent=2) + "\n", encoding="utf-8")
    print("\n=== K=256 ABLATION & EQUAL-LATENCY SUMMARY ===")
    for arm in arms_seen:
        print(arm, "->", summary[arm])


if __name__ == "__main__":
    main()
