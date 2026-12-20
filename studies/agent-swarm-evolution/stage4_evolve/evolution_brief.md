# VeriLoop Consolidated Evolution Memory Brief
- Verified Episodes: 4 total (4 micro-pilots; 2 PROMOTE, 2 KILL/REVISE)
- Priors SHA-256: `afe9452367d91baf`

## Proven High-Signal Moves (Passed Micro-Pilot vs Baseline & Cheapest Rival)
- `training_free_whitebox` / `supervision_loss` -> `problem_reduction_isomorphism` (2/2 promoted, mean gain vs rival `+0.2174`)

## Verified Dead-End Patterns (Require Explicit `prior_failure_override` to Retry)
- AVOID `training_free_whitebox` / `supervision_loss` -> `supervision_loss_rewrite` (1/1 failed; modes: probe_decoupled:1)
- AVOID `training_free_whitebox` / `representation` -> `representation_transform` (1/1 failed; modes: lost_to_baseline:1)

## Repeatedly Failing Cross-Domain Transfers
- AVOID InsightPro `learning-to-equilibrium-I0024` (1/1 failed)
