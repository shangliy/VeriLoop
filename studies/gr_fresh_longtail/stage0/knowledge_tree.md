# Stage 0 Domain Knowledge Tree: Fresh & Long-Tail Content in Generative Recommendation
- Scope: Full lineage from TIGER (2023) through LETTER/LIGER (2024), COBRA/DenseRec/MSL (2025), to GenRecEdit/Cold-SID/CQG/AST/MemOPSD (2026).
- Tree SHA-256: `22537bc377359fff7335e3f0539af067d420f906be0bb0a97d13f5c3233a425e` | Frontier SHA-256: `8e85476cc3ecccf79713e493681b30ca2352d3b3187e1049bd467fd69d10a978`

## I. Evolution Lineage (Limitation -> Solution -> New Limitation)
### 1. Gen 1 (2022-2023): Discrete Semantic IDs for Zero-Shot Content Transfer
- **Representative Papers**: DSI / SEAL (2022), TIGER (Rajput et al., NeurIPS 2023)
- **Prior Limitation Understood**: Atomic item ID embedding tables scale O(|I|*d) with catalog size and have zero representation for brand-new items.
- **Core Mechanism**: Quantize item content embeddings via RQ-VAE into discrete Semantic IDs (c_1..c_L) so new items share prefix tokens with warm items.
- **New Limitation Introduced**: Purely content-derived SIDs ignore collaborative topology, suffer severe collisions, and LML actively suppresses unoccupied cold trie slots.

### 2. Gen 2 (2024): Collaborative-Semantic Alignment & Balanced Codebooks
- **Representative Papers**: LC-Rec (ICDE 2024), LETTER (Wang et al., SIGIR 2024), EAGER (KDD 2024)
- **Prior Limitation Understood**: Content-only SIDs misalign with collaborative filtering signals and collapse into skewed head-dominated buckets.
- **Core Mechanism**: Injects collaborative contrastive alignment and Sinkhorn uniform-cluster regularization into discrete RQ-VAE tokenization.
- **New Limitation Introduced**: Collaborative alignment ties codebooks to warm interaction history, hurting fresh items without interactions and causing code churn on re-quantization.

### 3. Gen 3 (2024-2025): Sparse-Dense Hybrids & Masked Softmax
- **Representative Papers**: LIGER (Yang et al., 2024/2025), COBRA (Yang et al., 2025), DenseRec (arXiv:2508.18442), MSL (arXiv:2504.04178)
- **Prior Limitation Understood**: Discrete SIDs lose fine-grained intra-bucket precision on long-tail/cold items, while unconstrained LML penalizes invalid/unobserved tokens.
- **Core Mechanism**: Retreats to sparse-dense hybrid retrieval/reranking (LIGER, COBRA BeamFusion) or dual-path dense projection (DenseRec) and masked softmax (MSL).
- **New Limitation Introduced**: Re-introduces per-item dense vector tables and full-catalog ANN indices (losing GR's zero-item-table efficiency); MSL alone leaves cold leaves at random-chance rank.

### 4. Gen 4 (2026): Temporal Cold-Start Audits, Model Editing & Continuous Queries
- **Representative Papers**: Cold-SID (arXiv:2607.21101), GenRecEdit (arXiv:2603.14259), Beyond SIDs / CQG (arXiv:2610.12977), MemOPSD (arXiv:2612.28748)
- **Prior Limitation Understood**: Closed-world token recombination fails on unsupported temporal SID paths (Cold-SID), and frozen sequence models yield ~0 recall on fresh items without editing.
- **Core Mechanism**: Applies per-item weight editing (GenRecEdit), abandons discrete SIDs for continuous-query ANN (CQG), or distills memorization vs generalization (MemOPSD).
- **New Limitation Introduced**: Per-item editing/ANN scales poorly with streaming fresh arrivals; none resolves syntax-vs-semantics coupling inside a pure discrete GR interface.

## II. Remaining Limitations: (A) Cross-Domain Transferable
- **`[T1_gzsl_calibrated_stacking]`** Fresh items on unsupported trie leaves suffer systematic cross-prefix logit/entropy asymmetry against peaked warm siblings.
  - *External Technique*: Generalized Zero-Shot Learning (GZSL) Prior-Calibrated Odds / Calibrated Stacking (Chao et al., ECCV 2016) — Explicitly decouples seen-vs-unseen base-rate odds from intra-bucket semantic scoring without distorting partition functions.
- **`[T2_code_churn_ot]`** Refreshing codebooks to accommodate new catalog clusters invalidates downstream Transformer token embeddings.
  - *External Technique*: Continual Representation Alignment via Optimal Transport / Procrustes Anchoring — Maps updated discrete centroids onto existing token slots with minimal permutation drift.

## III. Remaining Limitations: (B) Fundamental Abstractions
- **`[F1_syntax_semantics_coupling]` Catalog Syntax vs. Open-World Semantic Factorizability Coupling**: Autoregressive GR couples catalog membership (which discrete SID paths exist at time t) with user preference semantics inside atomic K-way softmax weights W_l, so unobserved slots are either suppressed (LML) or unidentifiable (MSL/GeoMSL) on fresh arrivals.
  - *Why Incremental Patches Fail*: Cannot be solved by bolting on an external ANN two-tower index (COBRA/LIGER) or post-hoc per-item weight editing (GenRecEdit) without abandoning discrete GR's core O(LK) parameter-free catalog interface.
- **`[F2_longtail_beam_starvation]` Sum-Product Subtree Mass Bias Against Compact Long-Tail Clusters**: Standard autoregressive LogSumExp training scores prefixes by subtree probability sum, letting broad head-dominated clusters starve sharp low-entropy long-tail clusters in finite-beam decoding.
  - *Why Incremental Patches Fail*: Cannot be solved by Sinkhorn codebook balancing (LETTER) because equal-cardinality clusters with heterogeneous user-conditional entropies still exhibit identical subtree-sum inversion.
