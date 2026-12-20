# Round 3 Reflection & Optimization (`GR`: Overall 3.33/10, Novelty 3.0, Soundness 4.0, Significance 4.0)

## 1. Panel Consensus (Claude 4.0, Gemini 4.0, Codex 2.0 — 2 Borderline Reject / 1 Clear Reject)
- **Progress vs Round 2 (2.67 -> 3.33)**: Soundness rose sharply (`3.0 -> 4.0`; Claude `5.0`, Gemini `4.0`), and 2/3 reviewers moved up from Clear Reject to Borderline Reject.
- **Why Still Capped Below Accept (3.33/10)**:
  1. **Cross-Field Scoop (`SCOOPED_CLASSIC` + `SCOOPED_2025_2026`, 75% risk)**: Telescoping bottom-up trie lookahead is classic WFST log-semiring weight pushing (Mohri 2002) and ASR lookahead (Ortmanns 1996), and `p(prefix)*P(constraint|prefix)` was formalized in Grammar-Aligned Decoding / ASAp (Park et al. NeurIPS 2024) and Twisted SMC (Loula et al. ICLR 2025).
  2. **Sum vs. Max Mismatch + Tautological Proposition**: Marginal sum `S_bar` is optimal for sampling, NOT Top-K MAP beam search (where max-leaf governs admissibility); Proposition 2(1) (`log(1)=0`) is tautological, and `O(|E_u|*L)` breaks GPU batching for predicate filters.
  3. **Missing Obvious Zero-Cost Control**: Omitted `Mode B proposal + Mode A exact leaf rescoring`, and used small 3.7k–40k catalogs where L=4, K=256 tries are too sparse to stress dead-branch starvation.

## 2. Structural Optimizations Enforced Starting in Round 4
1. **Ban 1-Line Reweighting / Plug-In Heuristics**: Stop pitching 1-equation scalar adjustments (`N_eff`, `alpha*g_CV`, `log S_bar`) that always map back to classic statistics/WFST/SMC formulas. Design a genuinely non-trivial **architecture/protocol primitive** native to modern LLM/GR systems.
2. **Cross-Field Pre-Pitch Scoop Check**: Explicitly search adjacent fields (PL/verification, compilers, WFST, SMC, RL, causal inference) on the EXACT proposed mechanism before drafting.
3. **Zero Tautologies & Exact Computational Complexity Audit**: Never claim trivial identities as theorems; verify GPU/wall-clock complexity under realistic scale (including worst-case per-user/per-query regimes).
4. **Always Include the Cheapest Free Rival**: Explicitly identify and compare against the strongest zero-extra-cost baseline (e.g., propose-with-B-score-with-A, naive rule filter, or exact oracle).
