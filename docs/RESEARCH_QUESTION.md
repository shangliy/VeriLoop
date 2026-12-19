# Deciding whether to run a full study

A research question should survive comparison with alternatives before a full experiment consumes compute. The decision is recorded in the workspace. The [retrospective case](../eval/question_review/README.md) explains why a working manuscript may still be retired.

## Record a decision

From the repository root, create a review before the full run.

~~~sh
python veriloop research -w ./study --init-question --idea "State the primary hypothesis here"
python veriloop research -w ./study --check-question --json
~~~

The first command creates a blank question.json and refuses to overwrite a file. The second performs a local check with no model call or experiment. It exits 2 until the record supports proceeding. Inspect the generated template or the [revise example](../eval/question_review/question.json).

1. Compare the proposed study with at least one distinct alternative. Explain what each would cost and what could be learned. Give the closest work's URL, overlap and remaining gap. Search the literature and read the papers before relying on a gap.
2. Answer all six questions below. State the strongest argument against the project and a result that would end it.
3. Register a small pilot separately before running it. Freeze the endpoint, comparator, budget and stop rule. Use a separate pilot workspace or the relevant benchmark runner. Save a nonempty result inside the study workspace. Use a relative path, record its SHA-256 with `sha256sum`, and explain the outcome. Keep inspected data out of confirmatory claims.
4. Record the decision and reason. A review can stop early with just version 1, question, decision and reason. A positive decision requires the complete record, including pilot outcome `pass`. A scientist must judge whether the evidence warrants that outcome.

| Field | Question |
| --- | --- |
| importance | Who is making a consequential decision? |
| novelty | Which part remains unsolved after the closest study? |
| surprise | What plausible result would change a prior belief? |
| generality | Which other setting should expose a failure? |
| mechanism | What controlled change distinguishes competing explanations? |
| impact | What will someone do differently given either outcome? |

## Decisions and scope

| Decision | Effect |
| --- | --- |
| go | Continue to full registration using the reviewed question and kill criterion. |
| revise | Stop and identify the cheapest observation that would resolve uncertainty. |
| drop | Stop this direction. Keep the data, code and reason. |
| blocked | Repair missing, malformed, contradictory or changed records. |

Both levels of `veriloop research` check the record after ingestion and before registration or training, even with implicit training scripts or `--resume`. The record is pinned in state.json at registration. A changed approved question requires a new workspace. An explicit existing `--report` with no training command, no auto-detected script and no review history remains auditable. For a standalone audit use `veriloop gate`. Dry runs do not authorize execution. The record does not govern direct calls to training scripts or other standalone tools.

The check verifies structure, consistency and the pilot digest. It cannot authenticate the reviewer, verify scientific novelty, establish a prospective timestamp or interpret the results. Existing Idea Discovery phase receipts remain separate. A successful check does not confer peer review or authorize submission.
