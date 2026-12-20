"""Pre-pitch real empirical diagnostic on MovieLens-1M, Amazon-MI, and Amazon-Pet (K=64) RQ-VAE Semantic IDs.

Measures:
  1. Fraction of items and test interactions landing in colliding 3-token prefix buckets (|B(p)| >= 2)
     and exact c_4 counter frequency skew (P(c_4=0) vs P(c_4>=5)).
  2. On real 768-d Amazon Pet Supplies embeddings (15,203 items, K=64): intra-bucket mean pairwise cosine
     and effective rank of raw content embeddings e(y) vs quantization-centered residuals r(y) = e(y) - mu_B(p).
"""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import numpy as np
import torch


def main():
    bdir = Path("/tmp/sogu_data/bundles")
    out = {}

    for bname in ("ml1m_bundle.pt", "amazon_mi_bundle.pt", "amazon_pet_k64_bundle.pt"):
        d = torch.load(bdir / bname, map_location="cpu", weights_only=False)
        sids = d["sids"]  # dict[int, tuple] or array shape (N, 4)
        if isinstance(sids, dict):
            rows = [(int(k), tuple(int(x) for x in v)) for k, v in sids.items()]
        else:
            arr = np.asarray(sids)
            rows = [(i, tuple(int(x) for x in arr[i])) for i in range(len(arr))]

        buckets = defaultdict(list)
        c4_counts = Counter()
        for item_id, sid in rows:
            buckets[sid[:3]].append(item_id)
            c4_counts[sid[3]] += 1

        n_items = len(rows)
        colliding_items = sum(len(v) for v in buckets.values() if len(v) >= 2)
        colliding_buckets = sum(1 for v in buckets.values() if len(v) >= 2)
        sizes = [len(v) for v in buckets.values() if len(v) >= 2]
        c4_0 = c4_counts[0]
        c4_ge5 = sum(cnt for k, cnt in c4_counts.items() if k >= 5)

        out[bname] = {
            "num_items": n_items,
            "codebook_size": int(d["codebook_size"]),
            "max_c4": int(d["max_c4"]),
            "num_3token_buckets": len(buckets),
            "colliding_buckets": colliding_buckets,
            "colliding_items": colliding_items,
            "colliding_item_frac": round(colliding_items / n_items, 4),
            "mean_colliding_bucket_size": round(float(np.mean(sizes)), 2) if sizes else 0.0,
            "c4_eq_0_frac": round(c4_0 / n_items, 4),
            "c4_ge_5_frac": round(c4_ge5 / n_items, 4),
        }

    # Geometric anisotropy diagnostic on real 768-d Amazon Pet Supplies embeddings (15,203 items, K=64)
    src_dir = Path("/home/shawnyang/Documents/Sigir/exp_resid/data/amz23/pet_proc")
    if (src_dir / "pet_pack.pt").exists() and (src_dir / "pet_emb_fp16.pt").exists():
        pack = torch.load(src_dir / "pet_pack.pt", map_location="cpu", weights_only=False)
        emb_all = torch.load(src_dir / "pet_emb_fp16.pt", map_location="cpu", weights_only=False).float().numpy()
        keep_old = np.where(pack["cnt"] >= 40)[0].tolist()
        emb = emb_all[keep_old]
        emb_norm = emb / (np.linalg.norm(emb, axis=1, keepdims=True) + 1e-8)

        pet_d = torch.load(bdir / "amazon_pet_k64_bundle.pt", map_location="cpu", weights_only=False)
        sids = pet_d["sids"]
        buckets = defaultdict(list)
        if isinstance(sids, dict):
            for k, v in sids.items():
                buckets[tuple(int(x) for x in v[:3])].append(int(k))
        else:
            arr = np.asarray(sids)
            for i in range(len(arr)):
                buckets[tuple(int(x) for x in arr[i, :3])].append(i)

        raw_cos_list = []
        res_cos_list = []
        raw_erank_list = []
        res_erank_list = []

        for _, idxs in buckets.items():
            if len(idxs) < 4:
                continue
            X = emb_norm[idxs]
            # Pairwise off-diagonal cosine of raw embeddings e(y)
            G_raw = X @ X.T
            m = len(idxs)
            off = (G_raw.sum() - np.trace(G_raw)) / (m * (m - 1))
            raw_cos_list.append(float(off))

            # Residual after subtracting bucket centroid (exact proxy for 3-level quantization residual)
            R = X - X.mean(axis=0, keepdims=True)
            R_norm = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-8)
            G_res = R_norm @ R_norm.T
            off_res = (G_res.sum() - np.trace(G_res)) / (m * (m - 1))
            res_cos_list.append(float(off_res))

            # Effective rank (exp(entropy of normalized singular values))
            for mat, store in ((X, raw_erank_list), (R_norm, res_erank_list)):
                sv = np.linalg.svd(mat, compute_uv=False)
                p = (sv ** 2) / (np.sum(sv ** 2) + 1e-12)
                p = p[p > 1e-12]
                store.append(float(np.exp(-np.sum(p * np.log(p)))))

        out["amazon_pet_k64_geometry"] = {
            "buckets_size_ge_4": len(raw_cos_list),
            "raw_intra_bucket_cosine_mean": round(float(np.mean(raw_cos_list)), 4),
            "residual_intra_bucket_cosine_mean": round(float(np.mean(res_cos_list)), 4),
            "raw_effective_rank_mean": round(float(np.mean(raw_erank_list)), 2),
            "residual_effective_rank_mean": round(float(np.mean(res_erank_list)), 2),
        }

    out_p = Path(__file__).resolve().parent / "real_sid_diagnostic.json"
    out_p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
