# VeriLoop Stage-3 Micro-Pilot Kill-Switch Report: agent_swarm_evolution_gen1
- **Overall Status**: `draft` (Winner: `C3_RoLLA`)
- **Metric**: `post_shift_welfare` (higher is better) | **Seeds**: `[42, 102, 202, 302, 402]` (min wins `4/5`)
- **Baseline**: `0.343339` (0.245s) | **Cheapest Rival**: `0.305598` (0.323s)

| Candidate | Axis | Mean Metric | Gain vs Base | Gain vs Rival | Paired Wins (B/R) | Cost Ratio | Probe | Verdict | Failure Mode |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| `C1_FS_Niche` | `supervision_loss_rewrite` | 0.3546 | +0.0113 | +0.0490 | 3/5 / 4/5 | 1.75x | PASS | **REVISE_THEORY** | `probe_decoupled` |
| `C2_SOCU` | `representation_transform` | 0.3243 | -0.0191 | +0.0187 | 1/5 / 3/5 | 1.62x | FAIL | **KILL** | `lost_to_baseline` |
| `C3_RoLLA` | `problem_reduction_isomorphism` | 0.4535 | +0.1102 | +0.1479 | 5/5 / 5/5 | 1.51x | PASS | **PROMOTE** | `promoted` |
