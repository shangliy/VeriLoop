# VeriLoop Consolidated Evolution Memory Brief
- Verified Episodes: 4 total (3 micro-pilots; 1 PROMOTE, 3 KILL/REVISE)
- Priors SHA-256: `8103492ea0603870`

## Proven High-Signal Moves (Passed Micro-Pilot vs Baseline & Cheapest Rival)
- `training_free_whitebox` / `representation` -> `decoding_index_rewrite` (1/1 promoted, mean gain vs rival `+0.0658`)

## Verified Dead-End Patterns (Require Explicit `prior_failure_override` to Retry)
- AVOID `training_free_whitebox` / `representation` -> `representation_transform` (3/3 failed; modes: lost_to_baseline:1, lost_to_cheapest_rival:1, wrapper_rejected:1)
