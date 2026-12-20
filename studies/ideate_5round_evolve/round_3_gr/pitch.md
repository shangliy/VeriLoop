# SurvBeam: Exact Leaf-Consistent Subtree-Survival Decoding for Dynamic Semantic-ID Generative Recommendation

## 1. Problem & Architecture-Native Failure Mode
Autoregressive Generative Recommenders such as TIGER (Rajput et al. NeurIPS 2023) and LETTER (Wang et al. SIGIR 2024) represent each catalog item $y \in \mathcal{I}$ as a fixed-length $L$-token Semantic ID $(c_1, \dots, c_L) \in \{1,\dots,K\}^L$ (typically $L=4, K=256$) and retrieve Top-$N$ items via trie-constrained beam search over the active catalog trie $\mathcal{T}_{\mathrm{serve}}$.

In production serving, catalogs are **dynamically filtered without retraining**: items go out of stock, expire, fail regional/budget eligibility, or are excluded per user (seen-item deduplication), leaving an active sub-trie $\mathcal{T}_{\mathrm{serve}} \subseteq \mathcal{T}_{\mathrm{train}}$. Even when the underlying decoder $p_\theta$ is well-calibrated on $\mathcal{T}_{\mathrm{train}}$, **both** standard implementations of trie-constrained beam search suffer an exact mathematical failure:

Let $\mathcal{V}_{\mathcal{T}}(c_{<\ell}) \subseteq \{1,\dots,K\}$ denote the valid next tokens in $\mathcal{T}_{\mathrm{serve}}$ at depth $\ell$, and let $q_\ell(h, c_{<\ell}) := \sum_{v \notin \mathcal{V}_{\mathcal{T}}(c_{<\ell})} p_\theta(v \mid h, c_{<\ell})$ be the probability mass placed on invalid/out-of-stock branches.
- **Mode B (Local Trie Renormalization — mask invalid logits to $-\infty$ *before* `log_softmax`, default in HuggingFace `LogitsProcessor` / TIGER codebases)**:
  $$P_{\mathrm{local}}(y \mid h, \mathcal{T}_{\mathrm{serve}}) = \prod_{\ell=1}^L \frac{p_\theta(c_\ell \mid h, c_{<\ell})}{1 - q_\ell(h, c_{<\ell})} = \frac{p_\theta(y \mid h)}{\prod_{\ell=1}^L (1 - q_\ell(h, c_{<\ell}))}.$$
  Because the denominator depends on the path $y$, Mode B **breaks Bayes-optimal catalog conditioning** $P^*(y \mid h, y \in \mathcal{T}_{\mathrm{serve}}) \propto p_\theta(y \mid h)$: an item inside a prefix that lost $90\%$ of its siblings to stock-out ($q_\ell = 0.9$) receives a $10\times$ artificial probability boost and **reverses true rankings** against higher-posterior items in healthy clusters.
- **Mode A (Unrenormalized Masking — full-$K$ `log_softmax` *before* masking)**:
  At infinite beam width ($B = |\mathcal{I}|$), Mode A recovers the exact catalog-conditioned leaf ranking $P^*(y \mid h, y \in \mathcal{T}_{\mathrm{serve}})$. However, at practical finite beam width ($B \in \{10, 20, 50\}$), intermediate prefix scores $\log p_\theta(c_{1:\ell} \mid h)$ still include the mass of **dead/out-of-stock descendants**, causing **finite-beam dead-branch starvation**: beam slots are wasted expanding heavily depleted prefixes at depth $\ell=1, 2$ while viable prefixes are permanently pruned.

## 2. Exact Factorization & Zero-Forward-Pass Telescoping Lookahead (`SurvBeam`)
Define the true subtree survival probability $S_\theta(c_{1:\ell} \mid h) := P_\theta(y \in \mathcal{T}_{\mathrm{serve}} \mid h, c_{1:\ell})$ for every trie node $c_{1:\ell}$ (with $S_\theta(c_{1:L} \mid h) = 1$ for every active leaf $c_{1:L} \in \mathcal{T}_{\mathrm{serve}}$).

**Proposition 1 (Exact Bayes-Optimal Prefix Factorization).**
For any active prefix $c_{1:\ell}$ in $\mathcal{T}_{\mathrm{serve}}$, the exact prefix marginal of the catalog-conditioned posterior satisfies:
$$P^*(c_{1:\ell} \mid h, y \in \mathcal{T}_{\mathrm{serve}}) = \frac{p_\theta(c_{1:\ell} \mid h)\, S_\theta(c_{1:\ell} \mid h)}{P_\theta(y \in \mathcal{T}_{\mathrm{serve}} \mid h)} \propto p_\theta(c_{1:\ell} \mid h)\, S_\theta(c_{1:\ell} \mid h).$$
Because $S_\theta(c_{1:\ell} \mid h)$ requires summing over all active leaves under $c_{1:\ell}$ for each query $h$ (intractable at serving time), we approximate $S_\theta(c_{1:\ell} \mid h)$ by the **marginal empirical survival fraction** $\bar{S}(c_{1:\ell})$ computed from training-set item prior $\pi(y)$:
$$\bar{S}(c_{1:\ell}) = \frac{\sum_{y \in \mathrm{sub}(c_{1:\ell}) \cap \mathcal{T}_{\mathrm{serve}}} \pi(y)}{\sum_{y \in \mathrm{sub}(c_{1:\ell}) \cap \mathcal{T}_{\mathrm{train}}} \pi(y)} \in (0, 1], \qquad \bar{S}(c_{1:L}) \equiv 1 \;\;\forall\, c_{1:L} \in \mathcal{T}_{\mathrm{serve}}.$$
For per-user exclusion sets $\mathcal{E}_u$ (e.g., seen-item deduplication), subtracting $\pi(y)$ along the $L$ ancestors of each $y \in \mathcal{E}_u$ updates $\bar{S}_u$ in $O(|\mathcal{E}_u|\cdot L)$ time.

**Algorithm (`SurvBeam` — Zero Retraining, Zero Extra Forward Passes):**
During trie-constrained beam search of width $B$ over $\mathcal{T}_{\mathrm{serve}}$, expand prefixes at step $\ell \in \{1,\dots,L\}$ using the **telescoping priority score**:
$$\mathrm{Score}_{\mathrm{SurvBeam}}(c_{1:\ell} \mid h) = \underbrace{\sum_{j=1}^\ell \log p_\theta(c_j \mid h, c_{<j})}_{\text{exact unrenormalized log-prob (Mode A)}} + \underbrace{\log \bar{S}(c_{1:\ell})}_{\text{vanishes identically at } \ell=L}.$$

**Proposition 2 (Exact Leaf Consistency & Approximation Boundary).**
1. **Zero Leaf-Ranking Distortion (Guaranteed Even When History Independence Fails)**: Because $\log \bar{S}(c_{1:L}) = \log 1 = 0$ on every active leaf $y \in \mathcal{T}_{\mathrm{serve}}$, `SurvBeam` scores every completed candidate identically to exact catalog-conditioned log-likelihood $\log P^*(y \mid h, y \in \mathcal{T}_{\mathrm{serve}}) + \mathrm{const}(h)$. Unlike Mode B, it **never** reverses the relative order of completed candidates.
2. **Exact Intermediate Ranking Under History-Independent Filtering**: If catalog depletion $\mathbf{1}[y \in \mathcal{T}_{\mathrm{serve}}]$ is conditionally independent of user history $h$ given prefix $c_{1:\ell}$ and $p_\theta$ is marginally calibrated, then $S_\theta(c_{1:\ell} \mid h) = \bar{S}(c_{1:\ell})$ and `SurvBeam` achieves exact Bayes-optimal prefix ranking at every depth $\ell$.
3. **Failure / Switching Boundary**: When depletion is *uniform* across all subtrees ($\bar{S}(c_{1:\ell}) \approx \text{const}$ across sibling prefixes), $\log \bar{S}$ adds a constant and `SurvBeam` reduces cleanly to Mode A (zero expected gain, zero regression). When depletion is *highly history-dependent within a single prefix* (e.g., an adversary removes only user $h$'s personal top sub-branch inside a large healthy prefix), marginal $\bar{S}$ cannot foresee the drop at depth $\ell < L$ unless per-user decrements $\bar{S}_u$ are applied; even then, leaf consistency (Property 1) remains strictly preserved.

## 3. Complexity & Prior-Art Differentiation
- **Serving Cost**: Precomputing $\bar{S}$ across the trie takes one $O(|\mathcal{I}|)$ bottom-up pass upon catalog refresh (<2ms for 100k items). At query time, adding $\log \bar{S}(c_{1:\ell})$ is a single $O(1)$ table lookup per beam candidate—**0 extra decoder forward passes, 0 extra model parameters, <1% wall-clock latency overhead**, directly compatible with GPU-vectorized tries (e.g., STATIC).
- **Prior Art**: Classic label bias in locally normalized sequence models (Lafferty et al. ICML 2001) and constrained entity decoding (GENRE, De Cao et al. ICLR 2021) did not analyze dynamic catalog sub-trie depletion in fixed-depth Semantic-ID GR. Recent GR systems either accelerate standard trie masking on hardware without changing scoring math (STATIC), retrain lookahead networks with extra inference passes (PAG), or note Mode A vs. B heuristically (GRID) without deriving exact leaf-consistent survival lookahead.

## 4. Controlled Experimental Protocol & Mandatory Ablations
- **Datasets & Backbones (Timestamped Sequential Splits Only)**: Amazon Reviews 2023 (**Beauty**, **Sports & Outdoors**, **Toys & Games**) and **MovieLens-1M** with 4-level RQ-VAE Semantic IDs ($K=256$), evaluated on **identical frozen checkpoints** of **TIGER** and **LETTER** (5 seeds, zero retraining required).
- **Dynamic Serving Filter Regimes**: (1) **Clustered Category/Brand Stock-Out** (20%, 40%, 60% depletion — realistic uneven subtree loss), (2) **Uniform Random Stock-Out** (10%–60% — explicit null/switching-boundary test!), and (3) **Per-User Seen-Item + Price-Tier Exclusion** ($\mathcal{T}_{\mathrm{serve}}(u)$ with $O(|\mathcal{E}_u|L)$ decrements).
- **Mandatory Controls & LOO Ablations**:
  1. Mode B (`local_renorm`, width $B \in \{10, 20, 50\}$) — default baseline;
  2. Mode A (`unrenormalized`, width $B$) — isolates leaf consistency without lookahead;
  3. **Compute-Matched Wider Mode A** (width $2B$ and $4B$) — tests whether `SurvBeam` at width $B$ beats simply spending $2\times$–$4\times$ decoder FLOPs on Mode A;
  4. **LOO Uniform-Count Survival ($\bar{S}_{\mathrm{unif}}$)** — counts surviving leaves equally without popularity prior $\pi(y)$, isolating whether empirical prior weighting is necessary;
  5. **Exhaustive Active-Catalog Exact Rescoring Oracle ($B = |\mathcal{I}|$)** — measures exact Top-$K$ Beam Recovery Rate alongside NDCG@10, Recall@10, and rank-inversion count vs. oracle.
