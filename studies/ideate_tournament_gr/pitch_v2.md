# Smooth-TropGR: Parameter-Free Autoregressive OTM Calibration via Temperature-Annealed Tropical Factorization for Semantic-ID Generative Recommendation

## 1. Positioning & Core Problem: Extending OTM (ICML 2020) to Autoregressive Semantic-ID Recommendation
Autoregressive generative recommenders—from **TIGER** (NeurIPS 2023) and **LETTER** (SIGIR 2024) to **MSL** (`arXiv:2504.04178`), **ZeroGR** (`arXiv:2611.04715`), and **BAD** (`arXiv:2612.07775`)—map each item to a length-$L$ discrete Semantic ID $(c_1, \dots, c_L)$ and train with step-wise **LogSumExp** cross-entropy, retrieving Top-$M$ items via finite-width constrained beam search ($B$).

In classic tree-based retrieval, **TDM** (Zhu et al., KDD 2018) and **OTM** (Zhuo et al., ICML 2020, *"Learning Optimal Tree Models under Beam Search"*) proved that sum-marginal tree training is not Bayes-optimal under finite-beam search and proposed **explicit max-heap Bellman calibration** over independent per-node classifiers. In generative retrieval, **RIPOR** (Zeng et al., WWW 2024), **PAG** (Zeng et al., SIGIR 2024), and **BAD** (`arXiv:2612.07775`, Dec 2026) diagnose early beam pruning, reacting either with auxiliary look-ahead heads (`PAG`), backtracking heads (`BAD`), or abandoning discrete SIDs (`CQG`, `arXiv:2610.12977`).

**Why existing OTM / look-ahead fixes fail in autoregressive Semantic-ID Transformers:**
1. **Sum-vs-Max Pruning on Equal-Cardinality Clusters:** Even a zero-error Bayes-optimal MLE model assigns $P(A) = 0.60 > P(B) = 0.40$ when Cluster $A$ holds 100 mediocre items ($\pi^*=0.006$) and Cluster $B$ holds 1 sharp target ($\pi^*=0.40$) plus 99 zero-prob items—pruning the unique optimal item at Step 1 regardless of Sinkhorn balancing (`LETTER`).
2. **OTM's Explicit Max-Heap Regularization Destabilizes High-Branching Autoregressive Tries:** Directly porting OTM-style Bellman max-heap MSE (`OTM_MaxHeap`) to $K=256, L=4$ autoregressive Transformers destabilizes unnormalized logits across 4 coupled depths (`B10 R@10` drops to `0.0266` vs `MSL 0.0346`).
3. **Hard `max` Starves Dense Top-10 Sibling Gradients:** Conversely, replacing `log_softmax` directly with hard `z_l - max(z_l)` (`TropGR_Hard`) enforces exact max-heap telescoping by construction, yet backpropagates normalization gradients solely through the single `argmax` child—degrading dense Top-10 calibration on small-catalog `MovieLens-1M` (`0.1773` vs `LML_ItemCE_Full 0.1835`).

## 2. Method: Smooth Temperature-Annealed Tropical Factorization (`Smooth-TropGR`)
We introduce a **zero-parameter, zero-latency-overhead** autoregressive parameterization that smoothly bridges LogSumExp training and exact OTM max-heap optimality:
$$\tilde{z}_\ell(c_\ell \mid u, c_{<\ell}; \tau) \;\triangleq\; z_\ell(c_\ell \mid u, c_{<\ell}) - \tau \cdot \operatorname{LogSumExp}_{c' \in V(c_{<\ell})}\!\left(\frac{z_\ell(c' \mid u, c_{<\ell})}{\tau}\right) \;\le\; 0, \qquad S_\theta(y \mid u; \tau) = \sum_{\ell=1}^{L} \tilde{z}_\ell(c_\ell \mid u, c_{<\ell}; \tau).$$
- **Optimization Dynamics ($\tau: 1.0 \to 0.08$ Cosine/Exponential Annealing):** Early epochs ($\tau \approx 1.0$) retain smooth, dense gradients across all $K$ sibling tokens inside each bucket (preventing the `max` subgradient bottleneck on dense Top-10 ranking); later epochs ($\tau \to 0.08$) anneal smoothly toward the tropical max-heap limit ($\tau \to 0^+$), where $\max_{c'} \tilde{z}_\ell(c') \to 0$ and the partial score $S_{\theta,\ell}(c_{1:\ell})$ converges to the exact subtree maximum with **0 extra parameters** and **0 extra inference passes**.
- **End-to-End Item-Level Training:** Trained with item-level sampled softmax (`n_neg = 127`) over $S_\theta(y \mid u; \tau)$, and directly compared against the **exact loss-matched `LML_ItemCE`** baseline (`log_softmax` at $\tau=1$ with identical `n_neg = 127` and compute).

## 3. Executed Multi-Dataset Empirical Evidence (Matched Backbones, 3–5 Seeds + Paired 95% Bootstrap CIs)
All models share the **exact same Transformer backbone**. We benchmark across **4 real RQ-VAE configurations**: `Amazon-MI` (`8,074` items, `K=16, L=3`, **5 seeds**), `Amazon-Pet` (`15,203` items, `K=64, L=3`, **5 seeds**), standard TIGER-scale **`Amazon-Pet K=256, L=4`** (`15,203` items, **3 seeds** + latency profiling), and dense **`MovieLens-1M`** (`3,416` items, `K=16, L=3`, **3 seeds** full-catalog exact softmax):

| Dataset / Scale | Method | B=1 R@1 | B=10 R@10 (Mean ± Std) | B=10 NDCG@10 | Niche (Bottom-25% Cluster) R@10 | B=50 R@10 | Lat@B10 (ms/1k) |
|---|---|---:|---:|---:|---:|---:|---:|
| **`Amazon-MI`** (5 seeds, $K=16, L=3$) | `MSL` (`arXiv:2504.04178`) | 0.0192 | 0.1290 ± 0.0018 | 0.0723 | 0.1580 | **0.1375** | — |
| | `LML_ItemCE` (Loss-Matched) | 0.0187 | 0.1283 ± 0.0021 | 0.0716 | 0.1611 | 0.1370 | — |
| | `OTM_MaxHeap` (ICML 2020) | 0.0242 | 0.1325 ± 0.0025 | **0.0736** | 0.1815 | 0.1365 | — |
| | `TropGR_Hard` ($\tau=0$) | **0.0276** | **0.1344 ± 0.0018** | 0.0734 | 0.1788 | 0.1344 | — |
| | **`SmoothTrop_Anneal` (Ours)** | **0.0274** | **0.1343 ± 0.0019** | 0.0732 | **0.1853** | 0.1343 | — |
| **`Amazon-Pet K=64`** (5 seeds, $K=64, L=3$) | `MSL` (`arXiv:2504.04178`) | 0.0088 | 0.0517 ± 0.0011 | 0.0278 | 0.0237 | **0.0542** | — |
| | `LML_ItemCE` (Loss-Matched) | 0.0086 | 0.0502 ± 0.0006 | 0.0272 | 0.0218 | 0.0532 | — |
| | `OTM_MaxHeap` (ICML 2020) | 0.0082 | 0.0512 ± 0.0009 | 0.0276 | **0.0295** | 0.0530 | — |
| | **`SmoothTrop_Anneal` (Ours)** | **0.0101** | **0.0537 ± 0.0008** | **0.0283** | 0.0287 | 0.0537 | — |
| **`Amazon-Pet K=256, L=4`** (3 seeds, TIGER Scale) | `MSL` (`arXiv:2504.04178`) | 0.0057 | 0.0346 ± 0.0003 | 0.0189 | 0.0263 | 0.0388 | **15.9 ms** |
| | `PAG_Lookahead` (SIGIR 2024) | 0.0054 | 0.0349 ± 0.0014 | **0.0194** | 0.0231 | **0.0391** | 28.8 ms (`1.8×`) |
| | `LML_ItemCE` (Loss-Matched) | 0.0056 | 0.0330 ± 0.0002 | 0.0181 | 0.0269 | 0.0375 | 16.4 ms |
| | `OTM_MaxHeap` (ICML 2020) | 0.0032 | 0.0266 ± 0.0003 | 0.0151 | 0.0365 | 0.0361 | 16.5 ms |
| | **`SmoothTrop_Anneal` (Ours)** | **0.0067** | **0.0371 ± 0.0013** | **0.0193** | **0.0538 (`+104%`)** | 0.0371 | 17.3 ms |
| **`MovieLens-1M`** (3 seeds, Full-Catalog) | `MSL` | 0.0294 | 0.1783 | 0.0965 | 0.2276 | 0.1858 | — |
| | `LML_ItemCE_Full` | 0.0310 | **0.1835** | **0.0986** | 0.2292 | **0.1889** | — |
| | `TropGR_Hard_Full` ($\tau=0$) | 0.0328 | 0.1773 | 0.0936 | 0.2417 | 0.1773 | — |
| | **`SmoothTrop_Anneal` (Ours)** | **0.0340** | 0.1804 | 0.0960 | **0.2380 / 0.2457 ($\tau=.25$)** | 0.1804 | — |

### Key Verified Findings (Paired 95% Bootstrap CIs & Honest Boundaries)
1. **Unconfounded Gain Over Loss-Matched `LML_ItemCE` & `OTM_MaxHeap`:** Across all 5 paired seeds on **both** `Amazon-MI` and `Amazon-Pet K=64`, `SmoothTrop_Anneal` wins **5/5 seeds** over `LML_ItemCE` (`+0.00607`, 95% CI `[+0.00486, +0.00742]` on MI; `+0.00349`, 95% CI `[+0.00299, +0.00394]` on Pet), **5/5 seeds** over `MSL` (95% CI `[+0.00302, +0.00775]` on MI; `[+0.00064, +0.00334]` on Pet), and **5/5 seeds** over `OTM_MaxHeap` (95% CI `[+0.00099, +0.00303]` on MI; `[+0.00171, +0.00309]` on Pet).
2. **Standard `K=256, L=4` Pareto Win:** On `K=256, L=4`, `SmoothTrop_Anneal` achieves the highest `B=10 R@10` (`0.0371` vs `PAG 0.0349` and `MSL 0.0346`) at **`1.67×` lower inference latency than `PAG_Lookahead`** (`17.3ms` vs `28.8ms`), while more than **doubling Niche Cluster Recall@10** (`0.0538` vs `0.0263` MSL / `0.0231` PAG).
3. **Honest Boundary on Dense Small-Catalog `ML-1M`:** Annealing $\tau: 1.0 \to 0.08$ repairs `TropGR_Hard`'s dense-ranking deficit (`0.1773 -> 0.1804`, beating `MSL 0.1783`, `B1 +15.8%`, `Niche +4.6%`), though `LML_ItemCE_Full` (`0.1835`) retains a slight edge at `B=10` on this `3,416`-item dense benchmark—confirming that smooth tropical calibration helps most in sparse, high-branching catalogs (`K=64/256`, `L=4`).

## 4. Remaining Full-Paper Scope (Before Venue Submission)
- Expand `K=256, L=4` to **3 additional standard public benchmarks** (`Amazon-Beauty`, `Amazon-Sports`, `Amazon-Toys`) with **5 seeds** and **Sinkhorn `LETTER` codebooks**, add **amortized in-batch / prefix-shared negatives** to cut item-level training overhead from `~2×` to `< 1.2×`, and compare directly against **`RIPOR` (WWW 2024)** and **`BAD` (`arXiv:2612.07775`)**.
