# Local 2025-2026 InsightPro-Style Frontier Cards (30 papers)
- Source Frontier SHA-256: `8e85476cc3ecccf79713e493681b30ca2352d3b3187e1049bd467fd69d10a978` | Cards SHA-256: `e45078f116b1dc87ec7182d082a0f773f262c33d0989a23a4ca8298b38ae342b`

## Crowded 2025-2026 Axes (High Scoop Risk — Look for Hidden Assumptions & Contradictions)
- **parallel** (4 recent papers): arXiv:2612.27657, arXiv:2610.07402, arXiv:2607.28659, arXiv:2511.06254
- **autoregressive** (4 recent papers): arXiv:2612.21865, arXiv:2612.07775, arXiv:2612.01649, arXiv:2605.06331
- **diffusion** (3 recent papers): arXiv:2612.27657, arXiv:2612.08555, arXiv:2511.06254
- **temporal** (3 recent papers): arXiv:2607.21101, arXiv:2607.03918, arXiv:2606.14260

## Structured Problem / Mechanism / Hidden-Assumption Cards
1. **[arXiv:2612.28748] (2026-12-17) Generalize or Remember? Rethinking Generative Recommendation from a Data-Centric Perspective**
   - *Problem*: Yet generalization alone is insufficient for recommendation: when interaction patterns recur across users, effectively reusing such recurring knowledge is equally important.
   - *Mechanism*: To address this trade-off, we propose MemOPSD, a memory-driven on-policy self-distillation framework.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
2. **[arXiv:2612.27657] (2026-12-16) Phase-MoE: A Co-Design to Bound the Expert Explosion in Block Diffusion Language Models**
   - *Problem*: Block diffusion language models (BDLMs) generate blocks autoregressively and use bidirectional attention to denoise the tokens within each block in parallel.
   - *Mechanism*: During training, Phase-Constrained MoE restricts the experts available to the router by denoising phase, while keeping routing unrestricted during compute-bound prefill.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
3. **[arXiv:2612.21865] (2026-12-14) Enhancing Transition Pattern Memorization and Generalization in Generative Recommendation**
   - *Problem*: Autoregressive generative recommendation (AGR) based on semantic IDs (SIDs) promotes knowledge sharing and generalization via shared tokens but may hinder transition pattern memorization due to weaker item distinctions.
   - *Mechanism*: To this end, we propose TMGRec, comprising TMGRec-B and a collaborative retrieval-augmented generation module CRAG.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
4. **[arXiv:2612.21451] (2026-12-14) Latent Readouts for LLM-Based Recommendation**
   - *Problem*: Language-model recommenders form latent states by feeding back hidden states or generating preliminary recommendations.
   - *Mechanism*: The code is available at https://github.com/LIZESHENG13/ReadRec.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
5. **[arXiv:2612.20909] (2026-12-13) TopoSID: Topological Pairwise Alignment for Semantic ID in Generative Recommendation**
   - *Problem*: However, existing quantization methods optimize purely pointwise reconstruction objectives, entirely ignoring the pairwise relational topology between items that is fundamental to recommendation quality.
   - *Mechanism*: We propose TopoSID, a topological pairwise alignment framework for SID construction that explicitly injects inter-item relational structure into the discrete token space.
   - *Hidden Assumption(s)*: However, existing quantization methods optimize purely pointwise reconstruction objectives, entirely ignoring the pairwise relational topology between items that is fundamental to recommendation quality.
6. **[arXiv:2612.17611] (2026-12-10) Factorizing Sequences for Generative Recommendation**
   - *Problem*: A user who buys a camp stove often buys a pot next, yet a typical generative recommender trained on such purchases can still recommend other stoves.
   - *Mechanism*: On three datasets, PAIR improves NDCG@10 by 5.0% to 15.1% over the strongest baseline, with the largest gains on rare items.
   - *Hidden Assumption(s)*: The recommender fails because the semantic ID (SID) it generates for each item is fixed from that item's content before training, so items that could substitute for each other share an SID prefix.
7. **[arXiv:2612.08555] (2026-12-05) Representing Text for Continuous Diffusion Language Models**
   - *Problem*: Continuous diffusion language models (DLMs) generate text by updating continuous states and recovering discrete tokens from them.
   - *Mechanism*: We conclude with recommendations and research directions
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
8. **[arXiv:2612.07775] (2026-12-04) BAD: Backtracking Autoregressive Decoding in Generative Recommendation**
   - *Problem*: However, because standard autoregressive decoding is strictly forward-only, once an incorrect token is selected, the generation is irreversibly trapped in an erroneous branch, rendering the target item permanently unreachable.
   - *Mechanism*: To overcome these challenges, we propose \textbf{BAD} (\underline{\textbf{B}}acktracking \underline{\textbf{A}}utoregressive \underline{\textbf{D}}ecoding), a plug-and-play and inference-efficient decoding framework.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
9. **[arXiv:2612.03251] (2026-12-02) Hierarchical Conditional Transition Memory for Generative Recommendation**
   - *Problem*: Our empirical investigation reveals that existing GR models fail to fully exploit such reusable transitions, hindering their representational capacity.
   - *Mechanism*: To address this, we propose Hierarchical Conditional Transition Memory (HCTM), which decouples generation into retrieval-augmented transition lookup and context-dependent preference inference.
   - *Hidden Assumption(s)*: Standard dense Transformers entangle both roles within uniform computations, lacking an explicit retrieval pathway for recurrent structural patterns.
10. **[arXiv:2612.01649] (2026-12-01) Aligning Where It Matters: Critical-Branch Preference Optimization for LLM-based Generative Recommendation**
   - *Problem*: However, we show that standard Direct Preference Optimization (DPO) is mismatched with autoregressive SID generation: suffix tokens introduce both margin-scale and gradient-direction interference, such that improvement of the critical decision cannot be guaranteed.
   - *Mechanism*: To address this issue, we propose Critical-Branch Direct Preference Optimization (CB-DPO), which applies preference supervision directly at t
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
11. **[arXiv:2611.11549] (2026-11-08) Not All Branches Are Equal: Adaptive Semantic ID Construction for Generative Recommendation**
   - *Problem*: This highlights a mismatch between conventional fixed-codebook quantization and the hierarchical structure implicitly learned by generative recommenders.
   - *Mechanism*: Motivated by this insight, we propose Adaptive Silhouette Tree (AST), a top-down divisive clustering method that constructs semantic IDs as paths within a tree structure.
   - *Hidden Assumption(s)*: Existing approaches derive these identifiers using residual or hierarchical vector quantization, assuming that tokens carry independent semantic meaning across quantization levels.; This highlights a mismatch between conventional fixed-codebook quantization and the hierarchical structure implicitly learned by generative recommenders.
12. **[arXiv:2611.04715] (2026-11-03) ZeroGR: Filtering-First Constrained Decoding for Generative Recommendation**
   - *Problem*: Generative recommendation is gaining traction in production, retrieving items by generating their identifiers one token at a time.
   - *Mechanism*: We present ZeroGR, a filtering-first constrained decoding system for generative recommendation.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
13. **[arXiv:2610.07402] (2026-10-05) Rethinking Semantic ID Construction for Generative Recommendation: SimHash with Parallel Decoding and Semantic Alignment**
   - *Problem*: A critical challenge is constructing semantic IDs that are both semantically expressive and computationally efficient.
   - *Mechanism*: Based on this insight, we propose FLASH, a two-stage framework that revitalizes training-free SimHash tokenization through parallel decoding and explicit semantic alignment.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
14. **[arXiv:2609.24430] (2026-09-21) What Makes a Good Semantic ID for Generative Recommendation? A Reproducibility Study**
   - *Problem*: Generative recommendation has emerged as an active research direction, where items are commonly represented by semantic IDs (SIDs): discrete codes generated token by token.
   - *Mechanism*: Through a unified evaluation and additional cross-dataset controlled analyses, we find that the effects of SID design are largely non-monotonic: no single SID design is universally best, and commonly used RQ-VAE- and OPQ-based designs can behave inconsistently across
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
15. **[arXiv:2607.25216] (2026-07-28) TopoGR: Revealing and Preserving Latent Structure of Semantic ID in Generative Recommendation**
   - *Problem*: However, existing methods typically regard SIDs as independent discrete symbols, while often overlooking the topology of the learned semantic ID space.
   - *Mechanism*: To address this issue, we propose TopoGR, a topology-preserving generative recommendation framework based on Bit-decomposable Semantic ID(Binary SID).
   - *Hidden Assumption(s)*: However, existing methods typically regard SIDs as independent discrete symbols, while often overlooking the topology of the learned semantic ID space.; We identify a structural mismatch between tokenization and generation: the tokenizer learns a structured code space with semantic neighborhood relations, whereas the generator consumes semantic ID tokens as independent categorical symbols.
16. **[arXiv:2607.21101] (2026-07-23) Can Generative Recommendation Reach Cold Items? A Temporal Perspective on Semantic-ID Generation**
   - *Problem*: However, closed-world recombination does not necessarily imply temporal open-token cold-start induction, where new items enter the item catalog with unseen atomic tokens or weakly supported SID paths.
   - *Mechanism*: These findings show that SID generation is compositional but not fully open-ended, and suggest future directions in more independent SID spaces, scoring-based interfaces, and dynamic tex
   - *Hidden Assumption(s)*: However, closed-world recombination does not necessarily imply temporal open-token cold-start induction, where new items enter the item catalog with unseen atomic tokens or weakly supported SID paths.; These findings show that SID generation is compositional but not fully open-ended, and suggest future directions in more independent SID spaces, scoring-based interfaces, and dynamic tex
17. **[arXiv:2607.28659] (2026-07-21) Empowering Cross-Domain Sequential Recommendation with Hybrid Tokenization and Serial-Parallel Decoding**
   - *Problem*: However, existing methods face two critical issues: (1) they ignore collaborative correlations across domains during tokenization, and (2) they adopt inefficient decoding strategies, such as beam search, during generation, which hinders real-time deployment.
   - *Mechanism*: To address these limitations, we propose GenCDSR, an effective and efficient generative framework for CDSR.
   - *Hidden Assumption(s)*: Implicitly relies on fixed catalog/training-time distribution alignment.
18. **[arXiv:2607.12425] (2026-07-14) Where Reasoning Matters: Rethinking Latent Reasoning in Semantic ID-based Generative Recommendation**
   - *Problem*: Semantic ID-based generative recommendation predicts an item by generating a short sequence of semantic ID tokens, where each token is produced autoregressively.
   - *Mechanism*: Based on this observation, we propose IBA, an Information-Gain Budget Allocation framework for semantic ID-based generative recommendation.
   - *Hidden Assumption(s)*: This raises a practical question: when one item is represented by a sequence of semantic ID tokens, should each token receive the same fixed number of latent refinement steps, or should these steps be allocated more effectively across positions?
19. **[arXiv:2607.03918] (2026-07-04) Beyond Item Order: Temporal Gap Tokenization for Generative Recommendation with Semantic IDs**
   - *Problem*: Existing methods, however, typically construct user histories as sequences of static item identifiers, leaving the elapsed time between consecutive interactions outside the generative input.
   - *Mechanism*: In this paper, we propose ChronoSID, a lightweight temporal augmentation framework for semantic-ID-based generative recommendation.
   - *Hidden Assumption(s)*: Existing methods, however, typically construct user histories as sequences of static item identifiers, leaving the elapsed time between consecutive interactions outside the generative input.; Second, we discretize historical interaction intervals into fixed log-scale gap tokens and interleave them with semantic ID tuples as the encoder input of the sequence-to sequence generator.
20. **[arXiv:2606.14260] (2026-06-12) ChronoID: Infusing Explicit Temporal Signals into Semantic IDs for Generative Recommendation**
   - *Problem*: Semantic IDs are crucial in generative recommendation, but with a fundamental limitation: temporal information is not well incorporated into semantic IDs.
   - *Mechanism*: Then, by contributing a new time-explicit generation recommendation benchmark, ChronoID answers the questions: what is the effective way of infusing time, how to design the arch
   - *Hidden Assumption(s)*: This design conflates interactions occurring under distinct temporal contexts into identical semantic representations, implicitly assuming that item semantics and user intent are temporally stationary.
