# VeriLoop Stage-3 Micro-Pilot Kill-Switch Report: hybrid_retrieval_gen1
- **Overall Status**: `killed` (Winner: `NONE`)
- **Metric**: `ndcg10` (higher is better) | **Seeds**: `[42, 102, 202, 302, 402]` (min wins `4/5`)
- **Baseline**: `0.692005` (0.179s) | **Cheapest Rival**: `0.868151` (0.204s)

| Candidate | Axis | Mean Metric | Gain vs Base | Gain vs Rival | Paired Wins (B/R) | Cost Ratio | Probe | Verdict | Failure Mode |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| `G1_global_temp` | `representation_transform` | 0.6833 | -0.0088 | -0.1849 | 1/5 / 0/5 | 1.00x | FAIL | **KILL** | `lost_to_baseline` |
| `G1_l2_clip` | `representation_transform` | 0.7592 | +0.0672 | -0.1090 | 5/5 / 0/5 | 1.13x | FAIL | **KILL** | `lost_to_cheapest_rival` |
