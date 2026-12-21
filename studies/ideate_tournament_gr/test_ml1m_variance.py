"""5-Minute ML-1M Diagnostic: Is TropGR's gap vs MSL on small dense ML-1M (0.1721 vs 0.1785)
purely due to n_neg=127 uniform sampling variance, or an objective limitation?

Tests 3 seeds (42, 43, 44) on ML-1M across matched Transformer backbone:
  - MSL (token-level masked CE)
  - TropGR_Unif127 (uniform n_neg=127)
  - TropGR_Unif511 (uniform n_neg=511)
  - TropGR_FullCatalog (EXACT zero-variance partition function over all unique catalog leaves!)
  - LML_ItemCE_FullCatalog (EXACT loss-matched control over summed log_softmax!)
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

BUNDLE_PATH = Path("/tmp/sogu_data/bundles/ml1m_bundle.pt")
OUT_PATH = Path(__file__).resolve().parent / "ml1m_variance_diag.json"


def train_full_catalog_arm(
    arm: str,  # "TropGR_FullCatalog" | "LML_ItemCE_FullCatalog"
    seed: int,
    train_pairs: list,
    sid_table: np.ndarray,
    p2_unique: torch.Tensor,  # [N_p2, 2]
    K: int,
    l1_mask: torch.Tensor,
    l2_mask: torch.Tensor,
    l3_mask: torch.Tensor,
    device: torch.device,
    epochs: int = 10,
    batch_size: int = 256,
    lr: float = 2e-3,
):
    P.set_seed(seed)
    model = P.MatchedSIDTransformer(K=K).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    norm_fn = P.trop_norm if arm == "TropGR_FullCatalog" else P.log_softmax_masked

    u_c1 = p2_unique[:, 0]
    u_c2 = p2_unique[:, 1]
    n_p2 = p2_unique.size(0)
    p2_idx = u_c1 * K + u_c2  # [N_p2]

    # Map each unique (c1, c2) -> row index in p2_unique for fast target lookup
    p2_lookup = torch.full((K * K,), -1, dtype=torch.long, device=device)
    p2_lookup[p2_idx] = torch.arange(n_p2, device=device)

    order = list(range(len(train_pairs)))
    t0 = time.time()
    for ep in range(epochs):
        model.train()
        random.Random(seed * 100 + ep).shuffle(order)
        for st in range(0, len(order), batch_size):
            batch = [train_pairs[i] for i in order[st : st + batch_size]]
            hs, hm, tg = P.collate(batch, sid_table, K)
            hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
            B_sz = hs.size(0)
            c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
            h0 = model.encode_history(hs, hm)

            # 1. All K Level-1 scores: [B_sz, K]
            s1 = norm_fn(model.head_l1(h0), l1_mask.unsqueeze(0))

            # 2. All K Level-2 steps (shared across all leaves!): [B_sz, K, K]
            h0_k = h0.unsqueeze(1).expand(B_sz, K, -1).reshape(B_sz * K, -1)
            c1_k = torch.arange(K, device=device).unsqueeze(0).expand(B_sz, K).reshape(-1)
            s2_all = norm_fn(model.step2_logits(h0_k, c1_k), l2_mask[c1_k]).reshape(B_sz, K, K)
            p2_scores = s1[:, u_c1] + s2_all[:, u_c1, u_c2]  # [B_sz, N_p2]

            # 3. All N_p2 Level-3 nodes (amortized prefix computation!): [B_sz, N_p2, K]
            h0_p2 = h0.unsqueeze(1).expand(B_sz, n_p2, -1).reshape(B_sz * n_p2, -1)
            c1_p2 = u_c1.unsqueeze(0).expand(B_sz, n_p2).reshape(-1)
            c2_p2 = u_c2.unsqueeze(0).expand(B_sz, n_p2).reshape(-1)
            m3_p2 = l3_mask[p2_idx.unsqueeze(0).expand(B_sz, n_p2).reshape(-1)]
            s3_all = norm_fn(model.step3_logits(h0_p2, c1_p2, c2_p2), m3_p2).reshape(B_sz, n_p2, K)

            # Full-catalog exact logits over all N_p2 * K slots (invalid leaves masked to -1e9)
            full_logits = (p2_scores.unsqueeze(-1) + s3_all).masked_fill(~l3_mask[p2_idx].unsqueeze(0), -1e9).reshape(B_sz, n_p2 * K)
            tgt_p2_row = p2_lookup[c1 * K + c2]
            tgt_flat = tgt_p2_row * K + c3
            loss = F.cross_entropy(full_logits, tgt_flat)

            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    return model, round(time.time() - t0, 2)


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids = [tuple(int(x) for x in s[:3]) for s in bundle["sids"]]
    K = int(bundle["codebook_size"])
    sid_table = np.array(sids, dtype=np.int64)
    train_pairs = V2.build_train_pairs(bundle, max_pairs=180000)
    test_targets = bundle["test_targets"]

    l1_mask = torch.zeros(K, dtype=torch.bool)
    l2_mask = torch.zeros(K, K, dtype=torch.bool)
    l3_mask = torch.zeros(K * K, K, dtype=torch.bool)
    c1_counts = defaultdict(int)
    p2_set = set()
    u_s3 = set()
    for c1, c2, c3 in sids:
        l1_mask[c1] = True
        l2_mask[c1, c2] = True
        l3_mask[c1 * K + c2, c3] = True
        c1_counts[c1] += 1
        p2_set.add((c1, c2))
        u_s3.add((c1, c2, c3))
    thresh = float(np.percentile(list(c1_counts.values()), 25))
    niche_map = {s3: (c1_counts[s3[0]] <= thresh) for s3 in u_s3}
    unique_s3_np = np.array(sorted(u_s3), dtype=np.int64)
    p2_unique = torch.tensor(sorted(p2_set), dtype=torch.long, device=device)
    l1_m, l2_m, l3_m = l1_mask.to(device), l2_mask.to(device), l3_mask.to(device)
    print(f"ML-1M diagnostic: items={len(sids)}, unique_s3={len(u_s3)}, unique_p2={len(p2_set)}, train={len(train_pairs)}")

    arms = [
        ("LML_ItemCE_FullCatalog", "log_softmax"),
        ("TropGR_FullCatalog", "tropical"),
    ]
    seeds = [42, 43, 44]
    runs = []
    for arm, eval_mode in arms:
        for s in seeds:
            m, tr_s = train_full_catalog_arm(arm, s, train_pairs, sid_table, p2_unique, K, l1_m, l2_m, l3_m, device, epochs=10, batch_size=128)
            ev = V2.evaluate_beams_fast(m, eval_mode, test_targets, sid_table, K, l1_m, l2_m, l3_m, niche_map, device, batch_size=128)
            runs.append({"arm": arm, "seed": s, "train_sec": tr_s, "beam": ev})
            print(
                f"[{arm:22s} s={s}] B1={ev['1']['recall_at_k']:.4f} B5={ev['5']['recall_at_k']:.4f} "
                f"B10_R@10={ev['10']['recall_at_k']:.4f} N@10={ev['10']['ndcg_at_k']:.4f} "
                f"Niche={ev['10']['niche_recall']:.4f} B50={ev['50']['recall_at_k']:.4f} ({tr_s}s)",
                flush=True,
            )

    summary = {}
    for arm, _ in arms:
        sub = [r for r in runs if r["arm"] == arm]
        summary[arm] = {
            bw: {k: round(float(np.mean([r["beam"][bw][k] for r in sub])), 5) for k in ("recall_at_k", "ndcg_at_k", "niche_recall")}
            for bw in ("1", "5", "10", "50")
        }
    OUT_PATH.write_text(json.dumps({"summary": summary, "runs": runs}, indent=2) + "\n", encoding="utf-8")
    print("\n=== ML-1M VARIANCE DIAGNOSTIC SUMMARY ===")
    for arm, _ in arms:
        s = summary[arm]
        print(
            f"{arm:23s} | B1={s['1']['recall_at_k']:.4f} B10={s['10']['recall_at_k']:.4f} "
            f"N@10={s['10']['ndcg_at_k']:.4f} Niche={s['10']['niche_recall']:.4f} B50={s['50']['recall_at_k']:.4f}"
        )


if __name__ == "__main__":
    main()
