# Replacement screen, fixed before reading 2023 outcomes

The first pilot failed. The new operational decision is how to spend a small retest budget when all prior tests for a system on a dataset passed. Inputs inspected before this plan include the 2021 outcomes and both archives' schemas, system names, versions, task overlap and key multiplicities. No score or failure summaries for 2023 have been computed. Use data/amlb_2023Q2.csv from the same commit, SHA-256 a2b2f50a9938d42819cadb8666932eea7191de2c22042499f4851c6d278a6622.

Take the shared 103-task grid from the first pilot. Evaluate overlapping AutoML systems at one hour. Exclude the two systems with duplicate keys in the new one-hour table (AutoGluon_benchmark and autosklearn), since retries might selectively hide failures. Exclude mlr3automl, absent in 2023. This leaves six systems. Preserve all eight historical peers per focal system. No 2023 data enters scoring or selects tasks. Treat task IDs as the same benchmark tests across time, with no claim of identical environments or causes.

Only test suites with ten old successful folds qualify. A new failure means at least one explicit missing result with recorded error across ten new folds. A selected suite costs ten nominal one-hour slots. Per focal system, inspect the ceiling of 10% of eligible suites. Compare expected hits under uniform tie breaking for:
- Peer errors: number of failed historical one-hour runs among the eight other systems on this task.
- Focal duration: maximum 2021 one-hour reported duration across folds.
- Four-hour errors: count of focal 2021 four-hour failures.
- Peer duration: mean one-hour duration across the 80 other framework runs.
- Uniform random allocation.

Primary screen uses absolute number of new failing suites caught. Require at least 10 failure-positive suites in total, at least two more expected hits for peer errors than the best comparator in aggregate and strict improvement over the best aggregate comparator within at least three systems. Otherwise stop this rule. No post-result threshold changes. A positive pilot warrants independent versions and a stronger prioritization baseline, never a novelty claim. This is an archival screen, not a reproduction of the original authors' software on new hardware.

Reviewer sensitivity amendment before evaluating 2023 outcomes. Also rank lexicographically by focal four-hour failures then focal maximum duration, and insert peer failures after four-hour failures and before duration in an augmented rule. Report both separately, without changing the original pass rule. If the augmented rule cannot outperform the unaugmented rule, do not attribute incremental value to the peer signal.
