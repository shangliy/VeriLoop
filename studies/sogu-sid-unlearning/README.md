# SOGU: Suffix-Focused Orthogonal-Gradient Unlearning for Semantic-ID Generative Recommendation

End-to-end verified research study demonstrating the complete five-stage VeriLoop autonomous research pipeline:

1. **Upstream Cross-Domain Harvesting (`./veriloop ideate insightpro`)**: Harvested real target-domain problem `[generative-llm-rec-P0084]` and cross-domain orthogonal-projection insight `[instruction-following-I0155]` from the public read-only InsightPro API into [`insightpro_packet.json`](insightpro_packet.json) (`packet_sha256: 593c6283...`) and [`insightpro_brief.md`](insightpro_brief.md).
2. **Algorithmic Derivation (`derive_v2`) & Two-Phase Prior-Art Check (`./veriloop ideate neighbors --after`)**: Derived SOGU's internal unlearning operator (subtree-proportional suffix NPO + per-token/layer-wise sibling-subspace orthogonal projection + exact subtree-survival masked branch KL) and verified novelty delta against 2026 prior art (`NAU` arXiv:2610.27232, `U-CAN` arXiv:2602.23400, `CURE` arXiv:2604.04982).
3. **Deterministic Anti-Wrapper & Provenance Gate (`./veriloop ideate derive`)**: [`mechanism_spec.json`](mechanism_spec.json) passed [`derived_gate.json`](derived_gate.json) (`status: "draft"`, `findings: []`, verified `insightpro_provenance`).
4. **Pre-Registered G1–G7 Claims & Multi-Seed Real-GPU Validation**: Strict `val`-only hyperparameter selection followed by 66 held-out `test` runs (3 seeds × 11 methods × 2 real public datasets: MovieLens-1M & Amazon Reviews 2023 Musical Instruments) on an NVIDIA RTX 3060 Ti, plus a 5-budget Pareto sweep (`steps ∈ {20, 40, 80, 120, 160}`). Both pre-registered claims in [`claims.json`](claims.json) pass **7/7 G1–G7 gates** with **0 revisions**.
5. **Submission-Ready Paper & Zero-Warning Gates**: Complete LaTeX manuscript [`paper/main.tex`](paper/main.tex), verified BibTeX [`paper/refs.bib`](paper/refs.bib), 4 `ml_venue`-compliant vector figures (`paper/figs/*.pdf`), and compiled PDF [`paper/main.pdf`](paper/main.pdf) passing:
   - `./veriloop gate`: **PASSED** (346+ traced numbers, 0 untraced, 0 sign errors, 0 AST HIGH/MEDIUM)
   - `./veriloop verify-cites`: **31 citation-sentence pairs, 0 issues, 0 warnings**
   - `./veriloop audit-figures`: **PASSED** (4/4 figures, `profile=ml_venue`)
   - `./veriloop audit-pdf`: **PASSED** (`pages=9, main_end=7, type3=0, issues=0, warnings=0`)

## Key 3-Seed Held-Out Test Results (`mean ± std`)

| Dataset | Method | Glob-R@10 (↑) | Sib-R@10 (↑) | Sib-NLL-Gap (↓) | FHit@10 (↓) | MIA-Gap (↓) | Oracle-Gap (↓) |
|---|---|---:|---:|---:|---:|---:|---:|
| **MovieLens-1M** | Retrain (Oracle) | `0.0893 ± 0.0009` | `0.1012 ± 0.0014` | `0.0000` | `0.0000` | `0.0000` | `0.0000` |
| | NPO | `0.0760 ± 0.0015` | `0.0799 ± 0.0036` | `1.0688 ± 0.0318` | `0.0000` | `0.0734 ± 0.0036` | `0.0346 ± 0.0036` |
| | GlobalOrtho | `0.0825 ± 0.0039` | `0.0848 ± 0.0072` | `0.9375 ± 0.0474` | `0.0000` | `0.0713 ± 0.0036` | `0.0232 ± 0.0105` |
| | NAU | `0.0813 ± 0.0027` | `0.0848 ± 0.0072` | `0.4410 ± 0.0205` | `0.0000` | `0.0085 ± 0.0043` | `0.0244 ± 0.0090` |
| | **SOGU (Ours)** | **`0.0828 ± 0.0031`** | **`0.1121 ± 0.0032`** | **`0.0872 ± 0.0271`** | **`0.0000`** | **`0.0056 ± 0.0021`** | **`0.0174 ± 0.0020`** |
| **Amazon-MI** | Retrain (Oracle) | `0.0465 ± 0.0018` | `0.0417 ± 0.0016` | `0.0000` | `0.0000` | `0.0000` | `0.0000` |
| | NPO | `0.0443 ± 0.0038` | `0.0383 ± 0.0003` | `0.7685 ± 0.0629` | `0.0000` | `0.1297 ± 0.0125` | `0.0065 ± 0.0014` |
| | GlobalOrtho | `0.0443 ± 0.0021` | `0.0377 ± 0.0009` | `0.7378 ± 0.0556` | `0.0000` | `0.1291 ± 0.0119` | `0.0062 ± 0.0021` |
| | NAU | `0.0453 ± 0.0012` | `0.0352 ± 0.0011` | `0.3333 ± 0.0085` | `0.0000` | `0.0430 ± 0.0108` | `0.0076 ± 0.0027` |
| | **SOGU (Ours)** | **`0.0460 ± 0.0024`** | **`0.0448 ± 0.0011`** | **`0.0615 ± 0.0101`** | **`0.0000`** | `0.0483 ± 0.0132` | **`0.0039 ± 0.0029`** |
