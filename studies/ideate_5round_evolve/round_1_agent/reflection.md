# Round 1 Reflection & Optimization (`agent`: Overall 3.33/10, Novelty 4.0, Soundness 3.33, Significance 5.0)

## 1. Panel Consensus (Claude 4.0, Codex 3.0, Gemini 3.0)
- **Progress vs Round-0 Baseline (2.50/10)**: Novelty doubled (`2.0 -> 4.0`), scoop risk fell (`85% -> 48.3%`), significance rose (`3.7 -> 5.0`), and all 3 reviewers praised the dynamic random-$d$ kill test.
- **Why Still Rejected (3.33/10)**:
  1. **Category error + underived black-box symbol**: Borrowed Kish's (1965) linear-mean $N/(1+(N-1)\rho)$ for extreme-value search, and left $\rho_{\mathrm{int}}(\gamma,\beta)$ completely underived (`UNFALSIFIABLE_CLAIM`).
  2. **Capability & carryover confounds**: Mixing unequal model families (14B vs 8B vs Haiku) confounds correlation with capability; rotating orthogonal coding domains destroys solution carryover (`WEAK_BENCHMARK_PLAN`).
  3. **Unverifiable 2026 citation defense**: Relying on brand-new 2026 arXiv IDs reviewers cannot verify weakens credibility; differentiation must stand cleanly against canonical published 2018–2025 foundations.

## 2. Concrete Optimizations Enforced Starting in Round 2
1. **Zero Underived Symbols Rule**: Every formula in the pitch must be derived explicitly from first principles (exact estimator, exact bias/variance or gradient identity, exact conditions — no black-box `f(gamma, beta)` placeholders!).
2. **Exact Objective Alignment Rule**: The mathematical derivation must directly match the exact downstream evaluation objective (no borrowing mean-variance bounds for ranking/max-of-N objectives).
3. **Confound-Free Controlled Protocol Rule**: Every experimental comparison must hold base backbone, parameter count, compute/latency, and training data strictly identical; explicitly specify matched controls, LOO component ablations, and exact failure/switching conditions.
4. **Canonical + Verified Frontier Prior-Art Anchoring**: Ground differentiation primarily in canonical published SIGIR/KDD/RecSys/NeurIPS/ICML papers (2018–2025) plus verified recent work—never hand-wave around unverified arXiv numbers.
