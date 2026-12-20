# VeriLoop Stage-3 Micro-Pilot Kill-Switch Report: agent_swarm_evolution_gen2_T150
- **Overall Status**: `draft` (Winner: `C3_v2_RoLLA`)
- **Metric**: `post_shift_welfare` (higher is better) | **Seeds**: `[42, 102, 202, 302, 402]` (min wins `4/5`)
- **Baseline**: `0.216922` (0.273s) | **Cheapest Rival**: `0.238908` (0.517s)

| Candidate | Axis | Mean Metric | Gain vs Base | Gain vs Rival | Paired Wins (B/R) | Cost Ratio | Probe | Verdict | Failure Mode |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| `C3_v1_RoLLA` | `problem_reduction_isomorphism` | 0.4882 | +0.2713 | +0.2493 | 5/5 / 5/5 | 2.20x | PASS | **PROMOTE** | `promoted` |
| `C3_v2_RoLLA` | `problem_reduction_isomorphism` | 0.5257 | +0.3088 | +0.2868 | 5/5 / 5/5 | 1.91x | PASS | **PROMOTE** | `promoted` |
