# Round 2 Reflection & Paradigm Optimization (`recommendation`: Overall 2.67/10, Novelty 3.33, Soundness 3.0, Significance 3.67)

## 1. Panel Consensus (Claude 3.0, Codex 2.0, Gemini 3.0 — 3/3 Clear Reject)
- **Why Round 2 Dropped Below Round 1 (3.33 -> 2.67)**:
  1. **Classic-Formula + Thin-Skin Trap (`SCOOPED_CLASSIC`, 78.3% scoop risk)**: Rederiving Owen (2013) / Tan (2006) / Peters & Schaal (2008) / Gupta et al. (RecSys 2024) `alpha* = -Cov/Var` and wrapping it in 4 heuristic popularity strata is immediately recognized as incremental.
  2. **Math Error & Theory-Algorithm Disconnect**: Proposition 2 mislabeled propensity-misspecification drift as imputation bias, depended on unknowable true biases `(b_IPS, b_imp)`, and was silently dropped for heuristic `clip(alpha_hat, 0, 1)`; `alpha* -> 1` does not follow from accurate head imputation; gradient-space shrinkage loses to loss-space item-stratum shrinkage at half the backward-pass cost.
  3. **Domain & Benchmark Sloppiness**: Paired sequential `SASRec` with non-sequential `Coat` / `Yahoo! R3`, used tiny 300-item matrices for a ">99% sparse power-law" claim, and claimed `<= 1.15x` cost for two backward passes.

## 2. Paradigm-Level Optimizations Enforced Starting in Round 3
1. **Architecture-Native Failure Mode First (Ban "Textbook Formula + Domain Skin")**: Never start by transplanting a 1965–2013 generic statistical formula (`ICC`, `Cov/Var`, `NK inverted-U`) onto a modern domain. Start strictly from an **irreducible failure mode native to the target modern architecture** (e.g., Semantic-ID trie decoding & codebook coupling in GR; verifiable multi-step tool/memory execution in LLM Agents).
2. **Pre-Pitch Exact Equation & Implementation Audit**: Verify every theorem/proposition has (a) exact, verifiable assumptions with zero unimplementable oracle terms, (b) exact 1-to-1 match between the theorem and the implemented algorithm, and (c) exact FLOPs/backward-pass accounting.
3. **Strict Dataset-Backbone Compatibility Check**: Verify every dataset has the exact required structure (timestamps for sequential models, realistic catalog scale for tail metrics, standard community splits) before pitching.
4. **Target-Mechanism Web Scoop Check**: Before writing `pitch.md`, run targeted web searches on the *exact proposed mechanism* (not just the broad topic) to confirm zero direct 2023–2026 scoop and to name the exact closest prior baselines honestly.
