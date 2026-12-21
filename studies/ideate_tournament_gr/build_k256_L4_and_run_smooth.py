"""Build standard TIGER-scale Amazon-Pet K=256, L=4 RQ-VAE bundle and complete 5-seed SmoothTrop_Anneal
runs on Amazon-MI (5 seeds) and Amazon-Pet K=64 (remaining seeds 45, 46).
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

sys.path.insert(0, "/home/shawnyang/Documents/VeriLoop/studies/sogu-sid-unlearning/code")
from prepare_data import train_rqvae_sids  # noqa: E402
sys.path.insert(0, "/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr")
import run_tropgr_v2_controls as V2  # noqa: E402
import test_smooth_tropgr as ST  # noqa: E402

K256_BUNDLE = Path("/tmp/sogu_data/bundles/amazon_pet_k256_L4_bundle.pt")
SMOOTH_5SEED_OUT = Path("/home/shawnyang/Documents/VeriLoop/studies/ideate_tournament_gr/smooth_tropgr_5seed.json")


def build_k256_bundle():
    if K256_BUNDLE.exists():
        print(f"Found existing {K256_BUNDLE}")
        return
    src_dir = Path("/home/shawnyang/Documents/Sigir/exp_resid/data/amz23/pet_proc")
    pack = torch.load(src_dir / "pet_pack.pt", map_location="cpu", weights_only=False)
    emb_all = torch.load(src_dir / "pet_emb_fp16.pt", map_location="cpu", weights_only=False).float().numpy()
    keep_old = np.where(pack["cnt"] >= 40)[0].tolist()
    old2new = {old: i for i, old in enumerate(keep_old)}
    embs = emb_all[keep_old]
    embs = (embs / np.linalg.norm(embs, axis=1, keepdims=True).clip(min=1e-8)).astype(np.float32)

    def remap_pairs(pairs, max_keep=None):
        out = []
        for h, y in pairs:
            if y not in old2new:
                continue
            nh = [old2new[x] for x in h if x in old2new]
            if nh:
                out.append((nh[-16:], old2new[y]))
        if max_keep is not None and len(out) > max_keep:
            out = random.Random(42).sample(out, max_keep)
        return out

    train_pairs = remap_pairs(pack["tr"], max_keep=250000)
    val_targets = remap_pairs(pack["va"])
    test_targets = remap_pairs(pack["te"])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    sids, rq_stats = train_rqvae_sids(embs, codebook_size=256, seed=42, device=device)
    torch.save(
        {
            "name": "amazon_pet_k256_L4",
            "train_pairs": train_pairs,
            "val_targets": val_targets,
            "test_targets": test_targets,
            "sids": sids,
            "codebook_size": 256,
            "rqvae": rq_stats,
        },
        K256_BUNDLE,
    )
    print(f"Built {K256_BUNDLE}: items={len(sids)}, K=256, max_c4={rq_stats['max_c4']}, unique_p2={rq_stats['num_p2_prefixes']}")


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    build_k256_bundle()

    # Load existing 3-seed SmoothTrop results for amazon_pet_k64
    prev = json.loads(ST.OUT_PATH.read_text()) if ST.OUT_PATH.exists() else {}
    pet_anneal_prev = [r for r in prev.get("amazon_pet_k64", []) if r["mode"] == "anneal"]

    out = {"amazon_mi": [], "amazon_pet_k64": list(pet_anneal_prev)}

    # 1. Amazon-MI: 5 seeds SmoothTrop_Anneal (n_neg=127)
    K, sid_table, tr, te, l1, l2, l3, niche, u_s3, _ = ST.prep_dataset(V2.BUNDLES["amazon_mi"])
    l1, l2, l3 = l1.to(device), l2.to(device), l3.to(device)
    for s in [42, 43, 44, 45, 46]:
        m, tr_s = ST.train_pet_smooth("anneal", s, tr, sid_table, u_s3, K, l1, l2, l3, device, epochs=8, batch_size=256, n_neg=127)
        ev = V2.evaluate_beams_fast(m, "tropical", te, sid_table, K, l1, l2, l3, niche, device, batch_size=256)
        out["amazon_mi"].append({"mode": "anneal", "seed": s, "train_sec": tr_s, "beam": ev})
        print(f"[amazon_mi  | anneal s={s}] B1={ev['1']['recall_at_k']:.4f} B10={ev['10']['recall_at_k']:.4f} N@10={ev['10']['ndcg_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} ({tr_s}s)", flush=True)

    # 2. Amazon-Pet K=64: remaining seeds 45, 46
    K, sid_table, tr, te, l1, l2, l3, niche, u_s3, _ = ST.prep_dataset(V2.BUNDLES["amazon_pet_k64"])
    l1, l2, l3 = l1.to(device), l2.to(device), l3.to(device)
    for s in [45, 46]:
        m, tr_s = ST.train_pet_smooth("anneal", s, tr, sid_table, u_s3, K, l1, l2, l3, device, epochs=8, batch_size=256, n_neg=127)
        ev = V2.evaluate_beams_fast(m, "tropical", te, sid_table, K, l1, l2, l3, niche, device, batch_size=256)
        out["amazon_pet_k64"].append({"mode": "anneal", "seed": s, "train_sec": tr_s, "beam": ev})
        print(f"[amazon_pet | anneal s={s}] B1={ev['1']['recall_at_k']:.4f} B10={ev['10']['recall_at_k']:.4f} N@10={ev['10']['ndcg_at_k']:.4f} Niche={ev['10']['niche_recall']:.4f} ({tr_s}s)", flush=True)

    SMOOTH_5SEED_OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for dname in ("amazon_mi", "amazon_pet_k64"):
        sub = out[dname]
        print(
            f"=== {dname} 5-SEED SMOOTH ANNEAL === "
            f"B1={np.mean([r['beam']['1']['recall_at_k'] for r in sub]):.4f}±{np.std([r['beam']['1']['recall_at_k'] for r in sub]):.4f} "
            f"B10={np.mean([r['beam']['10']['recall_at_k'] for r in sub]):.4f}±{np.std([r['beam']['10']['recall_at_k'] for r in sub]):.4f} "
            f"N@10={np.mean([r['beam']['10']['ndcg_at_k'] for r in sub]):.4f} "
            f"Niche={np.mean([r['beam']['10']['niche_recall'] for r in sub]):.4f}"
        )


if __name__ == "__main__":
    main()
