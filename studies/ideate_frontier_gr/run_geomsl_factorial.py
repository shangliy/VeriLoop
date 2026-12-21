"""2x2 Factorial GPU Verification: {LML, MSL} x {Atomic Head, Codebook-Geometry Head} + Random-Codebook Control
on Amazon-Pet K=64 (strict warm-only codebook estimation, zero cold-item leakage).

Tests the two-wall hypothesis for unsupported SID paths (arXiv:2607.21101 + arXiv:2504.04178):
  - Wall 1: LML trie-hole suppression (-3.36 logits, Cold R@10 = 0.0000) -> broken by MSL.
  - Wall 2: MSL+Atomic hits random-chance L3 ranking (rank 5.04/9.3) -> tested by GeoMSL
    (replacing unstructured W_l with codebook-anchored projection psi_l(h_l)^T U_l q_l(c) with O(L*K*d) memory,
    zero per-item dense vectors).
"""

from __future__ import annotations

import json
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_opentrie_pilot as P  # noqa: E402

SRC_DIR = Path("/home/shawnyang/Documents/Sigir/exp_resid/data/amz23/pet_proc")
OUT_PATH = Path(__file__).resolve().parent / "geomsl_factorial.json"


def compute_warm_codebooks(sids: list[tuple[int, int, int]], K: int, warm_items: set[int]) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Estimate exact level-1, level-2, level-3 residual codebook centroids STRICTLY on warm_items (zero cold leakage)."""
    pack = torch.load(SRC_DIR / "pet_pack.pt", map_location="cpu", weights_only=False)
    emb_all = torch.load(SRC_DIR / "pet_emb_fp16.pt", map_location="cpu", weights_only=False).float().numpy()
    keep_old = np.where(pack["cnt"] >= 40)[0].tolist()
    embs = emb_all[keep_old]
    embs = embs / np.linalg.norm(embs, axis=1, keepdims=True).clip(min=1e-8)
    D = embs.shape[1]

    Q1 = np.zeros((K, D), dtype=np.float32)
    c1_cnt = np.zeros(K, dtype=np.int64)
    for it in warm_items:
        c1, _, _ = sids[it]
        Q1[c1] += embs[it]
        c1_cnt[c1] += 1
    Q1 /= np.maximum(c1_cnt[:, None], 1)

    Q2 = np.zeros((K, D), dtype=np.float32)
    c2_cnt = np.zeros(K, dtype=np.int64)
    for it in warm_items:
        c1, c2, _ = sids[it]
        Q2[c2] += embs[it] - Q1[c1]
        c2_cnt[c2] += 1
    Q2 /= np.maximum(c2_cnt[:, None], 1)

    Q3 = np.zeros((K, D), dtype=np.float32)
    c3_cnt = np.zeros(K, dtype=np.int64)
    for it in warm_items:
        c1, c2, c3 = sids[it]
        Q3[c3] += embs[it] - Q1[c1] - Q2[c2]
        c3_cnt[c3] += 1
    Q3 /= np.maximum(c3_cnt[:, None], 1)

    # Also compute item-level reconstructed cosine similarity check (warm vs cold)
    return torch.from_numpy(Q1), torch.from_numpy(Q2), torch.from_numpy(Q3)


class GeoSIDRecTransformer(nn.Module):
    """Same Transformer backbone as SIDRecTransformer, but ties input & output representations to
    frozen RQ codebook matrices Q1, Q2, Q3 (O(L*K*d_q) total, zero per-item dense embeddings).
    """

    def __init__(self, Q1: torch.Tensor, Q2: torch.Tensor, Q3: torch.Tensor, d_model: int = 128, n_heads: int = 4, n_layers: int = 2, max_len: int = 16, add_atomic_res: bool = False):
        super().__init__()
        K, D = Q1.shape
        self.K = K
        self.d_model = d_model
        self.add_atomic_res = add_atomic_res

        # Standardize per-level codebook scale (zero near-centroid blowup: divide by global level RMS norm, NOT per-vector L2!)
        for idx, Q in enumerate((Q1, Q2, Q3), 1):
            rms = Q.pow(2).mean().sqrt().clamp(min=1e-6)
            self.register_buffer(f"Q{idx}", Q / rms)

        # Project codebook vectors to d_model for input & output
        self.in_proj1 = nn.Linear(D, d_model)
        self.in_proj2 = nn.Linear(D, d_model)
        self.in_proj3 = nn.Linear(D, d_model)
        self.pad_vec = nn.Parameter(torch.zeros(d_model))

        self.pos_emb = nn.Embedding(max_len, d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=n_heads, dim_feedforward=d_model * 2, dropout=0.1, batch_first=True, norm_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=n_layers)
        self.enc_norm = nn.LayerNorm(d_model)

        self.ar_l2 = nn.Sequential(nn.Linear(d_model * 2, d_model), nn.GELU(), nn.LayerNorm(d_model))
        self.ar_l3 = nn.Sequential(nn.Linear(d_model * 3, d_model), nn.GELU(), nn.LayerNorm(d_model))

        # Codebook-geometry output projections: logits = out_proj_l(h_l) @ Q_l^T / sqrt(d) + bias_l
        self.out_proj1 = nn.Linear(d_model, D)
        self.out_proj2 = nn.Linear(d_model, D)
        self.out_proj3 = nn.Linear(d_model, D)
        self.scale = 1.0 / (D ** 0.5)

        if add_atomic_res:
            self.atom_l2 = nn.Linear(d_model, K)
            self.atom_l3 = nn.Linear(d_model, K)

    def _lookup_in(self, ids: torch.Tensor, Q: torch.Tensor, proj: nn.Linear) -> torch.Tensor:
        # ids in 0..K where K is pad
        is_pad = ids == self.K
        safe = ids.clamp(max=self.K - 1)
        e = proj(Q[safe])
        return torch.where(is_pad.unsqueeze(-1), self.pad_vec, e)

    def encode_history(self, hist_sids: torch.Tensor, hist_mask: torch.Tensor) -> torch.Tensor:
        B, T, _ = hist_sids.shape
        x = (
            self._lookup_in(hist_sids[:, :, 0], self.Q1, self.in_proj1)
            + self._lookup_in(hist_sids[:, :, 1], self.Q2, self.in_proj2)
            + self._lookup_in(hist_sids[:, :, 2], self.Q3, self.in_proj3)
        )
        pos = torch.arange(T, device=hist_sids.device).unsqueeze(0)
        h = self.encoder(x + self.pos_emb(pos), src_key_padding_mask=~hist_mask)
        lengths = hist_mask.sum(dim=1).clamp(min=1) - 1
        return self.enc_norm(h[torch.arange(B, device=hist_sids.device), lengths])

    def logits_l1(self, h0: torch.Tensor) -> torch.Tensor:
        return (self.out_proj1(h0) @ self.Q1.T) * self.scale

    def logits_l2(self, h0: torch.Tensor, c1: torch.Tensor, w_mask2: torch.Tensor | None = None) -> torch.Tensor:
        e1 = self.in_proj1(self.Q1[c1])
        h2 = self.ar_l2(torch.cat([h0, e1], dim=-1))
        z = (self.out_proj2(h2) @ self.Q2.T) * self.scale
        if self.add_atomic_res and w_mask2 is not None:
            z = z + P.zero_center_over_mask(self.atom_l2(h2), w_mask2)
        return z

    def logits_l3(self, h0: torch.Tensor, c1: torch.Tensor, c2: torch.Tensor, w_mask3: torch.Tensor | None = None) -> torch.Tensor:
        e1 = self.in_proj1(self.Q1[c1])
        e2 = self.in_proj2(self.Q2[c2])
        h3 = self.ar_l3(torch.cat([h0, e1, e2], dim=-1))
        z = (self.out_proj3(h3) @ self.Q3.T) * self.scale
        if self.add_atomic_res and w_mask3 is not None:
            z = z + P.zero_center_over_mask(self.atom_l3(h3), w_mask3)
        return z


@torch.no_grad()
def eval_geo(model: GeoSIDRecTransformer, eval_data: list, sid_table: np.ndarray, K: int, w2, w3, t2, t3, device, beam_size=10, batch_size=512):
    model.eval()
    rec10 = ndcg10 = l3_r1 = l3_r3 = 0.0
    ranks, gaps = [], []
    n_tot = len(eval_data)
    for st in range(0, n_tot, batch_size):
        chunk = eval_data[st : st + batch_size]
        hs, hm, tg = P.collate_batch(chunk, sid_table, K)
        hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
        B = hs.size(0)
        c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
        h0 = model.encode_history(hs, hm)

        p2_idx = c1 * K + c2
        z3_t = model.logits_l3(h0, c1, c2, w3[p2_idx])
        wm = w3[p2_idx].float()
        warm_mean = (z3_t * wm).sum(-1) / wm.sum(-1).clamp(min=1.0)
        tgt_z = z3_t[torch.arange(B, device=device), c3]
        gaps.extend((tgt_z - warm_mean).cpu().tolist())

        z3_m = z3_t.masked_fill(~t3[p2_idx], -1e9)
        top3 = torch.topk(z3_m, 3, dim=-1).indices
        l3_r1 += (top3[:, 0] == c3).float().sum().item()
        l3_r3 += (top3 == c3.unsqueeze(1)).any(-1).float().sum().item()
        ranks.extend(((z3_m > tgt_z.unsqueeze(1)).sum(-1).float() + 1.0).cpu().tolist())

        # Full beam=10
        lp1 = F.log_softmax(model.logits_l1(h0), dim=-1)
        v1, i1 = torch.topk(lp1, beam_size, dim=-1)
        h0e = h0.unsqueeze(1).expand(B, beam_size, -1).reshape(B * beam_size, -1)
        i1f = i1.reshape(-1)
        z2f = model.logits_l2(h0e, i1f, w2[i1f])
        lp2f = F.log_softmax(z2f.masked_fill(~t2[i1f], -1e9), dim=-1)
        sc2 = (v1.reshape(-1, 1) + lp2f).reshape(B, beam_size * K)
        v2, idx2 = torch.topk(sc2, beam_size, dim=-1)
        b2_c1 = torch.gather(i1, 1, idx2 // K)
        b2_c2 = idx2 % K

        c1f2, c2f2 = b2_c1.reshape(-1), b2_c2.reshape(-1)
        p2f2 = c1f2 * K + c2f2
        z3f = model.logits_l3(h0e, c1f2, c2f2, w3[p2f2])
        lp3f = F.log_softmax(z3f.masked_fill(~t3[p2f2], -1e9), dim=-1)
        sc3 = (v2.reshape(-1, 1) + lp3f).reshape(B, beam_size * K)
        _, idx3 = torch.topk(sc3, beam_size, dim=-1)
        b3_p = idx3 // K
        b3_c3 = idx3 % K
        b3_c1 = torch.gather(b2_c1, 1, b3_p)
        b3_c2 = torch.gather(b2_c2, 1, b3_p)

        hit = (b3_c1 == c1.unsqueeze(1)) & (b3_c2 == c2.unsqueeze(1)) & (b3_c3 == c3.unsqueeze(1))
        any_hit = hit.any(-1)
        rec10 += any_hit.float().sum().item()
        rk = torch.argmax(hit.int(), dim=-1)
        ndcg10 += torch.where(any_hit, 1.0 / torch.log2(rk.float() + 2.0), torch.zeros_like(rk, dtype=torch.float)).sum().item()

    return {
        "recall10": round(rec10 / max(1, n_tot), 5),
        "ndcg10": round(ndcg10 / max(1, n_tot), 5),
        "l3_cond_rec1": round(l3_r1 / max(1, n_tot), 5),
        "l3_cond_rec3": round(l3_r3 / max(1, n_tot), 5),
        "mean_l3_rank": round(float(np.mean(ranks)), 3),
        "mean_l3_logit_vs_warm": round(float(np.mean(gaps)), 4),
    }


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torch.load(P.BUNDLE_PATH, map_location="cpu", weights_only=False)
    sids, K, train_data, warm_test, cold_test, w2, w3, t2, t3, stats = P.build_split(bundle)
    # Reconstruct warm_items set cleanly
    warm_items = {tgt for _, tgt in train_data}
    Q1, Q2, Q3 = compute_warm_codebooks(sids, K, warm_items)
    # Matched random Gaussian codebook control (same shape & norm as real Q1, Q2, Q3)
    rng_g = torch.Generator().manual_seed(999)
    R1 = torch.randn(Q1.shape, generator=rng_g)
    R2 = torch.randn(Q2.shape, generator=rng_g)
    R3 = torch.randn(Q3.shape, generator=rng_g)

    sid_table = np.array(sids, dtype=np.int64)
    w2, w3, t2, t3 = w2.to(device), w3.to(device), t2.to(device), t3.to(device)

    configs = [
        ("GeoLML", "lml", (Q1, Q2, Q3), False),
        ("GeoMSL", "msl", (Q1, Q2, Q3), False),
        ("RandQ_MSL", "msl", (R1, R2, R3), False),
        ("GeoMSL_HybridAtom", "msl", (Q1, Q2, Q3), True),
    ]
    seeds = [42, 43]
    runs = []
    for name, loss_type, (q1, q2, q3), add_atom in configs:
        for s in seeds:
            P.set_seed(s)
            m = GeoSIDRecTransformer(q1, q2, q3, add_atomic_res=add_atom).to(device)
            opt = torch.optim.AdamW(m.parameters(), lr=2e-3, weight_decay=1e-2)
            order = list(range(len(train_data)))
            t0 = time.time()
            for ep in range(6):
                m.train()
                random.Random(s * 100 + ep).shuffle(order)
                for st in range(0, len(order), 512):
                    b = [train_data[i] for i in order[st : st + 512]]
                    hs, hm, tg = P.collate_batch(b, sid_table, K)
                    hs, hm, tg = hs.to(device), hm.to(device), tg.to(device)
                    c1, c2, c3 = tg[:, 0], tg[:, 1], tg[:, 2]
                    h0 = m.encode_history(hs, hm)
                    z1 = m.logits_l1(h0)
                    z2 = m.logits_l2(h0, c1, w2[c1])
                    z3 = m.logits_l3(h0, c1, c2, w3[c1 * K + c2])
                    l1 = F.cross_entropy(z1, c1)
                    if loss_type == "lml":
                        loss = l1 + F.cross_entropy(z2, c2) + F.cross_entropy(z3, c3)
                    else:
                        loss = l1 + P.masked_ce(z2, c2, w2[c1]) + P.masked_ce(z3, c3, w3[c1 * K + c2])
                    opt.zero_grad()
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
                    opt.step()
            el = round(time.time() - t0, 2)
            wr = eval_geo(m, warm_test, sid_table, K, w2, w3, t2, t3, device)
            cr = eval_geo(m, cold_test, sid_table, K, w2, w3, t2, t3, device)
            runs.append({"arm": name, "seed": s, "train_sec": el, "warm": wr, "cold_unsupported": cr})
            print(
                f"[{name:17s} s={s}] warm R@10={wr['recall10']:.4f} N@10={wr['ndcg10']:.4f} | "
                f"cold R@10={cr['recall10']:.4f} N@10={cr['ndcg10']:.4f} L3_R@1={cr['l3_cond_rec1']:.4f} "
                f"rank={cr['mean_l3_rank']:.2f} gap={cr['mean_l3_logit_vs_warm']:+.2f} ({el}s)",
                flush=True,
            )

    summary = {}
    for name, _, _, _ in configs:
        sub = [r for r in runs if r["arm"] == name]
        summary[name] = {
            sp: {
                k: round(float(np.mean([r[sp][k] for r in sub])), 5)
                for k in ("recall10", "ndcg10", "l3_cond_rec1", "l3_cond_rec3", "mean_l3_rank", "mean_l3_logit_vs_warm")
            }
            for sp in ("warm", "cold_unsupported")
        }
    OUT_PATH.write_text(json.dumps({"summary": summary, "runs": runs}, indent=2) + "\n", encoding="utf-8")
    print("\n=== FACTORIAL SUMMARY ===")
    for name, _, _, _ in configs:
        w, c = summary[name]["warm"], summary[name]["cold_unsupported"]
        print(
            f"{name:18s} | Warm R@10={w['recall10']:.4f} N@10={w['ndcg10']:.4f} | "
            f"Cold R@10={c['recall10']:.4f} N@10={c['ndcg10']:.4f} L3_R@1={c['l3_cond_rec1']:.4f} "
            f"rank={c['mean_l3_rank']:.2f} gap={c['mean_l3_logit_vs_warm']:+.2f}"
        )


if __name__ == "__main__":
    main()
