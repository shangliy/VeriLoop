# Follow-up plan · How much does a local retest buy?

Exploratory, specified after seeing full-panel policy totals in README.md and before computing split scores. Same frozen registry. No independent confirmation.

For each model and task, hold out one of three trials separately in each OpenHands condition. Train the local switch on the remaining two per condition. Train the transfer switch on two per native condition. Both enable on ties. Evaluate both on the same held-out OpenHands outcomes. Average exactly over uniform omissions independent across conditions and harnesses. This estimand ignores run order and any seed pairing. Reversing source and target is a sensitivity analysis only.

Primary contrast in percentage points is local minus transfer, averaged equally across 87 tasks. Also compare each to always on. Use 10,000 joint task bootstrap resamples (seed 4107), reporting marginal percentile intervals. They describe sensitivity to task mix, not rollout uncertainty. Never count splits as new trials. Advance to independent replication only if local beats both transfer and always on by at least one point for every model and both intervals exclude zero on the positive side in each model. Otherwise stop this line on this panel. A shortfall does not establish equivalence.
