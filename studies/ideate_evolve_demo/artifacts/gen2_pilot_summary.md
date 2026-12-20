# VeriLoop Stage-3 Micro-Pilot Kill-Switch Report: hybrid_retrieval_gen2
- **Overall Status**: `draft` (Winner: `G2_snr_precision_fusion`)
- **Metric**: `ndcg10` (higher is better) | **Seeds**: `[42, 102, 202, 302, 402]` (min wins `4/5`)
- **Baseline**: `0.692005` (0.197s) | **Cheapest Rival**: `0.868151` (0.199s)

| Candidate | Axis | Mean Metric | Gain vs Base | Gain vs Rival | Paired Wins (B/R) | Cost Ratio | Probe | Verdict | Failure Mode |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| `G2_snr_precision_fusion` | `decoding_index_rewrite` | 0.9340 | +0.2420 | +0.0658 | 5/5 / 5/5 | 1.23x | PASS | **PROMOTE** | `promoted` |
