# VeriLoop Diverge-Kill Tournament Summary (GR)
- Candidates: 5 | Killed: 4 (80%) | Winner: `S5_tropgr`
- Tournament SHA-256: `8b4774b8daedcb1316d6a1b66ff14d9ea81bfd2b821b2fc04dfa2e96e56af940`

| ID | Title | Comps | Scoop% | N/S/Sig | Verdict | Kill Codes |
|---|---|---:|---:|---|---|---|
| `S1_sc_msl` | SC-MSL: MSL plus moment-matched two-tower leaf scorer for cold SIDs | 2 | 70% | 4.0/4.0/5.0 | **KILL** | ANTI_FRANKENSTEIN_COMBO, CROSS_FIELD_SCOOP_KILL, TRIVIAL_BASELINE_KILL, ALGEBRAIC_DEGENERACY |
| `S2_backtracking_beam` | Adaptive Backtracking & Lookahead Pruning for SID Beam Search | 1 | 85% | 2.5/5.0/4.5 | **KILL** | CROSS_FIELD_SCOOP_KILL, TRIVIAL_BASELINE_KILL |
| `S3_adaptive_tree_sid` | Prefix-Conditioned Adaptive Codebook Branching for Semantic IDs | 1 | 88% | 2.0/5.5/4.5 | **KILL** | CROSS_FIELD_SCOOP_KILL |
| `S4_mem_gen_distill` | Dual-Route Transition Memory Distillation for Recurring vs Unseen SIDs | 2 | 92% | 1.5/4.5/5.0 | **KILL** | ANTI_FRANKENSTEIN_COMBO, CROSS_FIELD_SCOOP_KILL, TRIVIAL_BASELINE_KILL |
| `S5_tropgr` | TropGR: Tropical Max-Heap Autoregressive Factorization for Zero-Pruning Semantic-ID Beam Search | 1 | 25% | 7.5/7.0/7.5 | **ADVANCE_TO_REDESIGN** | — |

## Same-Idea Deep Redesign Trajectory
- **v1**: Initial Sum-vs-Max intuition risked colliding with TDM (KDD 2018) max-heap binary trees and inference-only heuristic logit shifts. -> Derived the exact Tropical Telescoping Product Identity (z_l - max z_l) + item-level log-q-corrected softmax training, proving exact Top-M beam optimality for ALL theta with ZERO extra parameters/latency and proving inference-only z - max(z) on LML actively corrupts leaf rankings.
- **v2**: Checked gradient vanishing when positive c*_l == argmax c_l and negative sampling popularity bias in item-level softmax. -> Verified negative items y^- != argmax(y) maintain non-zero subgradients at every diverging level, included log-q correction for unbiased Theorem 3 recovery, and designed exact matched GPU verification against LML, MSL, LML+InfMax, and 5x-wider-beam (B=50) + Exact Global Top-10 oracle.
