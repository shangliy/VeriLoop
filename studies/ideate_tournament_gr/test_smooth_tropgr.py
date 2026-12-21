"""Option A Quick Verification: Does Smooth Temperature-Annealed Tropical Normalization (beta-TropGR)
fix dense ML-1M Top-10 calibration (0.1773 -> >=0.1835) while keeping Niche & Amazon-Pet gains?

Runs 3 seeds (42, 43, 44) on:
  1. ML-1M (Full-Catalog exact softmax, batch_size=128):
     - SmoothTrop_Tau025 (tau=0.25 smooth max-heap in training & eval)
     - SmoothTrop_Anneal (tau annealed 1.0 -> 0.10 over 10 epochs, tropical max eval)
  2. Amazon-Pet K=64 (sampled n_neg=127, batch_size=512):
     - SmoothTrop_Tau025
     - SmoothTrop_Anneal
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_tropgr_pilot as P  # noqa: E402
import run_tropgr_v2_controls as V2  # noqa: E402

OUT_PATH = Path(__file__).resolve().parent / "smooth_tropgr_results.json"


def smooth_trop_norm(logits: torch.Tensor, valid_mask: torch.Tensor | None = None, tau: float = 0.25) -> torch.Tensor:
    """Smooth temperature-scaled max-heap normalization: z - tau * LogSumExp(z / tau) <= 0."""
    if valid_mask is not None:
        masked = logits.masked_fill(~valid_mask, -1e9)
    else:
        masked = logits
    if tau <= 1e-4:
        return masked - masked.max(dim=-1, keepdim=True).values
    lse = tau * torch.logsumexp(masked / tau, dim=-1, keepdim=True)
    out = masked - lse
    if valid_mask is not None:
        out = out.masked_fill(~valid_mask, -1e9)
    return out


def train_ml1m_smooth(
    mode: str,
    seed: int,
    train_pairs: list,
    sid_table: np.ndarray,
    p2_unique: torch.Tensor,
    K: int,
    l1_m: torch.Tensor,
    l2_m: torch.Tensor,
    l3_m: torch.Tensor,
    device: torch.device,
    epochs: int = 10,
    batch_size: int = 128,
):
    P.set_seed(seed)
    model = P.MatchedSIDTransformer(K=K).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-2)
    u_c1, u_c2 = p2_unique[:, 0], p2_unique[:, 1]
    n_p2 = p2_unique.size(0)
    p2_idx = u_c1 * K + u_c2
    p2_lookup = torch.full((K * K,), -1, dtype=torch.long, device=device)
    p2_lookup[p2_idx] = torch.arange(n_p2, device=device)
    order = list(range(len(train_pairs)))

    t0 = time.time()
    for ep in range(epochs):
        tau = 0.25 if mode == "tau025" else float(1.0 * (0.08 ** (ep / max(1, epochs - 1))))
        model.train()
        random.Random(seed * 100 + ep).shuffle(order)
        for st in range(0, len(order), batch_size):
            batch = [train_pairs[i] for i in order[st : st + batch_size]]
            hs, hm, tg = P.collate(batch, sid_table, K)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            B_sz = hs.size(0)
            c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
            h0 = model.encode_history(hs, hm)

            s1 = smooth_trop_norm(model.head_l1(h0), l1_m.unsqueeze(0), tau=tau)
            h0_k = h0.unsqueeze(1).expand(B_sz, K, -1).reshape(B_sz * K, -1)
            c1_k = torch.arange(K, device=device).unsqueeze(0).expand(B_sz, K).reshape(-1)
            s2_all = smooth_trop_norm(model.step2_logits(h0_k, c1_k), l2_m[c1_k], tau=tau).reshape(B_sz, K, K)
            p2_scores = s1[:, u_c1] + s2_all[:, u_c1, u_c2]

            h0_p2 = h0.unsqueeze(1).expand(B_sz, n_p2, -1).reshape(B_sz * n_p2, -1)
            c1_p2 = u_c1.unsqueeze(0).expand(B_sz, n_p2).reshape(-1)
            c2_p2 = u_c2.unsqueeze(0).expand(B_sz, n_p2).reshape(-1)
            m3_p2 = l3_m[p2_idx.unsqueeze(0).expand(B_sz, n_p2).reshape(-1)]
            s3_all = smooth_trop_norm(model.step3_logits(h0_p2, c1_p2, c2_p2), m3_p2, tau=tau).reshape(B_sz, n_p2, K)

            full_logits = (p2_scores.unsqueeze(-1) + s3_all).masked_fill(~l3_m[p2_idx].unsqueeze(0), -1e9).reshape(B_sz, n_p2 * K)
            tgt_flat = p2_lookup[c1 * K + c2] * K + c3
            loss = F.cross_entropy(full_logits, tgt_flat)

            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    return model, round(time.time() - t0, 2)


def train_pet_smooth(
    mode: str,
    seed: int,
    train_pairs: list,
    sid_table: np.ndarray,
    unique_s3_np: np.ndarray,
    K: int,
    l1_m: torch.Tensor,
    l2_m: torch.Tensor,
    l3_m: torch.Tensor,
    device: torch.device,
    epochs: int = 8,
    batch_size: int = 256,
    n_neg: int = 127,
):
    P.set_seed(seed)
    model = P.MatchedSIDTransformer(K=K).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-2)
    order = list(range(len(train_pairs)))
    n_unique = len(unique_s3_np)
    unique_s3_t = torch.from_numpy(unique_s3_np).to(device)

    t0 = time.time()
    for ep in range(epochs):
        tau = 0.25 if mode == "tau025" else float(1.0 * (0.08 ** (ep / max(1, epochs - 1))))
        model.train()
        random.Random(seed * 100 + ep).shuffle(order)
        for st in range(0, len(order), batch_size):
            batch = [train_pairs[i] for i in order[st : st + batch_size]]
            hs, hm, tg = P.collate(batch, sid_table, K)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            B_sz = hs.size(0)
            c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
            h0 = model.encode_history(hs, hm)

            s1_t = smooth_trop_norm(model.head_l1(h0), l1_m.unsqueeze(0), tau=tau)
            pos_s1 = s1_t[torch.arange(B_sz, device=device), c1]
            pos_s2 = smooth_trop_norm(model.step2_logits(h0, c1), l2_m[c1], tau=tau)[torch.arange(B_sz, device=device), c2]
            pos_s3 = smooth_trop_norm(model.step3_logits(h0, c1, c2), l3_m[c1 * K + c2], tau=tau)[torch.arange(B_sz, device=device), c3]
            pos_score = pos_s1 + pos_s2 + pos_s3

            neg_uids = torch.randint(0, n_unique, (B_sz, n_neg), device=device)
            neg_sids = unique_s3_t[neg_uids]
            pos_eq = (neg_sids[:, :, 0] == c1.unsqueeze(1)) & (neg_sids[:, :, 1] == c2.unsqueeze(1)) & (neg_sids[:, :, 2] == c3.unsqueeze(1))
            nc1, nc2, nc3 = neg_sids[:, :, 0].reshape(-1), neg_sids[:, :, 1].reshape(-1), neg_sids[:, :, 2].reshape(-1)
            h0_rep = h0.unsqueeze(1).expand(B_sz, n_neg, -1).reshape(B_sz * n_neg, -1)

            ns1 = s1_t.gather(1, neg_sids[:, :, 0]).reshape(-1)
            ns2 = smooth_trop_norm(model.step2_logits(h0_rep, nc1), l2_m[nc1], tau=tau)[torch.arange(B_sz * n_neg, device=device), nc2]
            ns3 = smooth_trop_norm(model.step3_logits(h0_rep, nc1, nc2), l3_m[nc1 * K + nc2], tau=tau)[torch.arange(B_sz * n_neg, device=device), nc3]
            neg_scores = (ns1 + ns2 + ns3).reshape(B_sz, n_neg).masked_fill(pos_eq, -1e9)
            loss = F.cross_entropy(torch.cat([pos_score.unsqueeze(1), neg_scores], dim=1), torch.zeros(B_sz, dtype=torch.long, device=device))

            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    return model, round(time.time() - t0, 2)


def prep_dataset(bpath: Path):
    bundle = torch.load(bpath, map_location="cpu", weights_only=False)
    sids = [tuple(int(x) for x in s[:3]) for s in bundle["sids"]]
    K = int(bundle["codebook_size"])
    sid_table = np.array(sids, dtype=np.int64)
    train_pairs = V2.build_train_pairs(bundle, max_pairs=180000)
    test_targets = bundle["test_targets"]
    l1_m = torch.zeros(K, dtype=torch.bool)
    l2_m = torch.zeros(K, K, dtype=torch.bool)
    l3_m = torch.zeros(K * K, K, dtype=torch.bool)
    c1_counts = defaultdict(int)
    p2_set, u_s3 = set(), set()
    for c1, c2, c3 in sids:
        l1_m[c1] = True
        l2_m[c1, c2] = True
        l3_m[c1 * K + c2, c3] = True
        c1_counts[c1] += 1
        p2_set.add((c1, c2))
        u_s3.add((c1, c2, c3))
    thresh = float(np.percentile(list(c1_counts.values()), 25))
    niche_map = {s3: (c1_counts[s3[0]] <= thresh) for s3 in u_s3}
    return K, sid_table, train_pairs, test_targets, l1_m, l2_m, l3_m, niche_map, np.array(sorted(u_s3), dtype=np.int64), torch.tensor(sorted(p2_set), dtype=torch.long)


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    seeds = [42, 43, 44]
    results = {}

    # 1. ML-1M
    K, sid_table, tr, te, l1, l2, l3, niche, u_s3, p2_u = prep_dataset(V2.BUNDLES["ml1m"])
    l1, l2, l3, p2_u = l1.to(device), l2.to(device), l3.to(device), p2_u.to(device)
    ml_runs = []
    for mode, ev_mode in [("tau025", "tropical"), ("anneal", "tropical")]:
        for s in seeds:
            m, tr_s = train_ml1m_smooth(mode, s, tr, sid_table, p2_u, K, l1, l2, l3, device)
            ev = V2.evaluate_beams_fast(m, ev_mode, te, sid_table, K, l1, l2, l3, niche, device, batch_size=128)
            ml_runs.append({"mode": mode, "seed": s, "train_sec": tr_s, "beam": ev})
            print(f"[ml1m       | {mode:6s} s={s}] B1={ev['1']['recall_at_k']:.4f} B10={ev['10']['recall_at_k']:.4f} N@10={ev['10']['ndcg_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} ({tr_s}s)", flush=True)
    results["ml1m"] = ml_runs

    # 2. Amazon-Pet K=64
    K, sid_table, tr, te, l1, l2, l3, niche, u_s3, p2_u = prep_dataset(V2.BUNDLES["amazon_pet_k64"])
    l1, l2, l3 = l1.to(device), l2.to(device), l3.to(device)
    pet_runs = []
    for mode, ev_mode in [("tau025", "tropical"), ("anneal", "tropical")]:
        for s in seeds:
            m, tr_s = train_pet_smooth(mode, s, tr, sid_table, u_s3, K, l1, l2, l3, device)
            ev = V2.evaluate_beams_fast(m, ev_mode, te, sid_table, K, l1, l2, l3, niche, device, batch_size=256)
            pet_runs.append({"mode": mode, "seed": s, "train_sec": tr_s, "beam": ev})
            print(f"[amazon_pet | {mode:6s} s={s}] B1={ev['1']['recall_at_k']:.4f} B10={ev['10']['recall_at_k']:.4f} N@10={ev['10']['ndcg_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} ({tr_s}s)", flush=True)
    results["amazon_pet_k64"] = pet_runs

    OUT_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    for dname in ("ml1m", "amazon_pet_k64"):
        print(f"\n=== {dname} SMOOTH TROP SUMMARY ===")
        for mode in ("tau025", "anneal"):
            sub = [r for r in results[dname] if r["mode"] == mode]
            b1 = np.mean([r["beam"]["1"]["recall_at_k"] for r in sub])
            b10 = np.mean([r["beam"]["10"]["recall_at_k"] for r in sub])
            n10 = np.mean([r["beam"]["10"]["ndcg_at_k"] for r in sub])
            ni = np.mean([r["beam"]["10"]["niche_recall"] for r in sub])
            print(f"  {mode:6s}: B1={b1:.4f} B10={b10:.4f} N@10={n10:.4f} Niche={ni:.4f}")


if __name__ == "__main__":
    main()
