# VeriLoop Deterministic Advisor Repair Brief
- Current Gate Status: inspect (1 finding(s))
- Declared Regime: training_free_whitebox
- Classified Operator: internal_operator

## Exact Findings to Resolve (Do NOT change the core research task)
1. [MEMORY_REPEATED_FAILURE_AXIS] Evolution memory shows (training_free_whitebox, representation, representation_transform) failed 3/3 verified episodes (modes={'wrapper_rejected': 1, 'lost_to_baseline': 1, 'lost_to_cheapest_rival': 1}). Pivot to an orthogonal operator axis or supply a substantive `prior_failure_override` (>=5 words) explaining the structural change.

## Surgical Repair Instructions
- Rewrite ONLY the fields required to eliminate every finding above.
- If `REGIME_TRAINING_VIOLATION` or `REGIME_WHITEBOX_VIOLATION` fired, redesign the operator strictly within the declared `deployment_regime` without hidden weight updates or forbidden internal access.
- If `EXTERNAL_WRAPPER_ONLY`, `HYBRID_WRAPPER_REQUIRES_JUSTIFICATION`, or `UNSPECIFIED_INTERNAL_OPERATOR` fired, replace the post-hoc filter/threshold/rule with a concrete internal rewrite (representation, compute placement, supervision/loss, or decoding/index operator).
- If `MEMORY_REPEATED_FAILURE_AXIS` or `MEMORY_REPEATED_FAILURE_INSIGHT` fired, pivot to an untried orthogonal operator axis / cross-domain insight OR add a substantive `prior_failure_override` (>=5 words) explaining the exact structural fix over past failed pilots.
- Re-run `./veriloop ideate workflow audit` until `status == 'draft'` and `findings == []`.
