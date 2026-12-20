"""Real executable hybrid-retrieval micro-pilot benchmark (300 queries x 50 docs per seed).

Models query-dependent SNR / scale heterogeneity between sparse (BM25) and dense retrievers:
  - Head paraphrase queries: dense retriever has crisp peak SNR, sparse has low SNR.
  - Tail entity / exact-code queries: sparse retriever has crisp peak SNR, dense suffers dispersion/collapse.
Evaluates NDCG@10 (primary metric) and tail_ndcg10 (mechanism probe on tail queries).
"""

from __future__ import annotations

import json
import os
import sys
import numpy as np


def ndcg_at_k(rels: np.ndarray, scores: np.ndarray, k: int = 10) -> float:
    order = np.argsort(-scores)[:k]
    gains = (2.0 ** rels[order] - 1.0) / np.log2(np.arange(2, k + 2))
    dcg = float(gains.sum())
    ideal = np.sort(rels)[::-1][:k]
    idcg = float(((2.0 ** ideal - 1.0) / np.log2(np.arange(2, k + 2))).sum())
    return dcg / idcg if idcg > 0 else 0.0


def generate_benchmark(seed: int, n_queries: int = 300, n_docs: int = 50):
    rng = np.random.default_rng(seed)
    rels = np.zeros((n_queries, n_docs), dtype=float)
    dense = np.zeros((n_queries, n_docs), dtype=float)
    sparse = np.zeros((n_queries, n_docs), dtype=float)
    is_tail = np.zeros(n_queries, dtype=bool)

    for q in range(n_queries):
        tail = (q % 2 == 1)
        is_tail[q] = tail
        # 5 relevant docs with graded relevance {1, 2, 3}
        rel_idx = rng.choice(n_docs, size=5, replace=False)
        rels[q, rel_idx] = rng.choice([1.0, 2.0, 3.0], size=5, p=[0.4, 0.35, 0.25])
        signal = rels[q]

        if tail:
            # Tail entity query: BM25 has strong signal + high scale; dense has high noise & low SNR
            bm25_scale = rng.uniform(6.0, 14.0)
            sparse[q] = bm25_scale * (0.9 * signal + rng.normal(0.0, 0.55, size=n_docs))
            dense[q] = 0.25 * signal + rng.normal(0.0, 0.85, size=n_docs)
        else:
            # Head paraphrase query: dense has strong signal; BM25 has noisy lexical overlap & varying scale
            bm25_scale = rng.uniform(5.0, 12.0)
            dense[q] = 1.05 * signal + rng.normal(0.0, 0.45, size=n_docs)
            sparse[q] = bm25_scale * (0.20 * signal + rng.normal(0.0, 0.90, size=n_docs))

    return rels, dense, sparse, is_tail


def zscore(x: np.ndarray) -> np.ndarray:
    return (x - x.mean()) / (x.std() + 1e-8)


def score_arm(mode: str, dense: np.ndarray, sparse: np.ndarray) -> np.ndarray:
    n_q, _ = dense.shape
    out = np.zeros_like(dense)

    if mode == "baseline":
        # Naive uncalibrated linear sum (sparse scale dominates)
        return dense + 0.5 * sparse

    if mode == "cheapest_rival":
        # Strong cheap baseline: per-query z-score normalization + equal fusion
        for q in range(n_q):
            out[q] = 0.5 * zscore(dense[q]) + 0.5 * zscore(sparse[q])
        return out

    if mode == "g1_global_temp":
        # Gen-1 Candidate A (representation_transform): global corpus-wide scale/temperature transform
        d_norm = (dense - dense.mean()) / (dense.std() + 1e-8)
        s_norm = (sparse - sparse.mean()) / (sparse.std() + 1e-8)
        return 0.55 * np.tanh(d_norm) + 0.45 * np.tanh(s_norm)

    if mode == "g1_l2_clip":
        # Gen-1 Candidate B (representation_transform): global clipping + fixed nonlinear compression
        d_c = np.clip(dense, np.percentile(dense, 5), np.percentile(dense, 95))
        s_c = np.clip(sparse, np.percentile(sparse, 5), np.percentile(sparse, 95))
        return 0.6 * (d_c / (np.linalg.norm(d_c, axis=1, keepdims=True) + 1e-8)) + 0.4 * (
            s_c / (np.linalg.norm(s_c, axis=1, keepdims=True) + 1e-8)
        )

    if mode == "g2_snr_precision_fusion":
        # Gen-2 Pivoted Candidate (decoding_index_rewrite):
        # Training-free query-adaptive peak-SNR precision weighting over standardized scores.
        # Estimates per-query retriever reliability from top-k excess kurtosis / peak-over-IQR SNR
        # directly inside the candidate scoring operator (zero training, O(K log K)).
        for q in range(n_q):
            zd = zscore(dense[q])
            zs = zscore(sparse[q])
            # Peak-to-background SNR proxy using top-3 mean minus median over IQR
            def snr(z: np.ndarray) -> float:
                top3 = float(np.sort(z)[-3:].mean())
                q25, med, q75 = np.percentile(z, [25, 50, 75])
                iqr = max(float(q75 - q25), 0.25)
                return max(0.05, (top3 - float(med)) / iqr)

            sd = snr(zd)
            ss = snr(zs)
            # Softmax precision weights with beta=1.8
            wd = np.exp(1.8 * sd)
            ws = np.exp(1.8 * ss)
            w_sum = wd + ws
            out[q] = (wd / w_sum) * zd + (ws / w_sum) * zs
        return out

    raise ValueError(f"Unknown mode: {mode}")


def main():
    mode = sys.argv[1]
    seed = int(os.environ.get("VERILOOP_SEED", sys.argv[2] if len(sys.argv) > 2 else "42"))
    rels, dense, sparse, is_tail = generate_benchmark(seed)
    fused = score_arm(mode, dense, sparse)
    all_ndcg = [ndcg_at_k(rels[q], fused[q], k=10) for q in range(len(rels))]
    tail_ndcg = [all_ndcg[q] for q in range(len(rels)) if is_tail[q]]
    head_ndcg = [all_ndcg[q] for q in range(len(rels)) if not is_tail[q]]
    tail_mean = float(np.mean(tail_ndcg))
    head_mean = float(np.mean(head_ndcg))
    print(
        json.dumps(
            {
                "mode": mode,
                "seed": seed,
                "ndcg10": round(float(np.mean(all_ndcg)), 6),
                "tail_ndcg10": round(tail_mean, 6),
                "head_ndcg10": round(head_mean, 6),
                "worst_slice_ndcg10": round(min(tail_mean, head_mean), 6),
            }
        )
    )


if __name__ == "__main__":
    main()
