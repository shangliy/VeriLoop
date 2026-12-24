---
name: verifiable-ideation
description: Turn an open research problem into a testable proposal with `veriloop ideate`. Compares the status quo with competing explanations, derives a mechanism from a concrete failure, and fixes the decisive test before any method is named. Use when choosing a research question, stress-testing an idea, or planning the smallest experiment that could change the decision.
---

# Verifiable ideation

In a VeriLoop workspace use the [ideation protocol](../../docs/IDEATE.md) alongside the survey and independent lenses. Compare the status quo, a decision that could change and competing explanations before designing a method. Keep distinct observations in separate batches. The executor prepares the brief, checks the primary sources and writes the candidate files. Use `veriloop ideate generate` for editable drafts and `compare` to keep the rejected and unresolved cases visible. Preserve stronger proposals from other lenses.

For an open problem, write the unit, observable input, required output, and binding constraint first. In a VeriLoop checkout, try `python studies/sigir25/drill.py timing` (or `--help` for other topics). Select one relevant question, derive a rule and a counterexample, and save the proposal before adding `--reveal`. Challenge the rule with the strongest existing alternative. Keep revisions separate from first attempts. All SIGIR practice cases here are development material now. Avoid the exercise bank entirely when testing on those sources.

When prior work already supplies a working method, name the unresolved decision. Would measuring when its conclusion changes settle the question, or is a new operation needed? Keep both drafts if the available evidence cannot distinguish these goals. State which missing observation would decide. Hold the final decision fixed when comparing proxies.

Preserve the simplest first draft. Challenge it only where you can specify a failure. For practice, run `python studies/sigir25/challenge.py --help` and choose one relevant question. Predict both outcomes before using `--reveal`. Compare mechanisms at equal space and cost before assessing the proposed controls separately. Keep an unresolved comparison open if the predictions coincide or depend on missing facts. For each new label, model, or online call, test whether it could change the decision on existing examples first. Drop the dependency if the cheaper rule already covers those cases and no further distinguishing case is known. Flag comparisons where length alone identifies the source.

For a cost claim, hold the decision quality fixed. Separate per-action cost from setup and return visits. Compare individual and whole-group schedules, derive the cost ratio where the choice flips, and distinguish measured work from assumed prices. Practice with `python studies/sigir25/challenge.py setup`.

For constrained rediscovery, record which information was visible. Separate prior work alone, task metadata, and an author-supplied problem statement. Keep the proposed method, results and title out of all three. Freeze one first proposal per case before revealing the source. Report task drift, shared problem and shared mechanism separately. Count absent information and exposed answers. A match does not establish equal research quality.

Before running `derive_v2` on an unfamiliar or crowded research direction, optionally harvest real target-domain `problems` and strictly out-of-domain transferable `insights` from the public read-only InsightPro knowledge base (`veriloop ideate insightpro --query TOPIC --cross-query MECHANISM --output PACKET.json --brief BRIEF.md`, no API key required). Treat harvested entries strictly as upstream raw material (never as proof of novelty), cite real entry IDs + `packet_sha256` under `insightpro_provenance` in `mechanism_spec.json`, then run the full VeriLoop pipeline: `derive_v2` -> `veriloop ideate neighbors --after` -> `veriloop ideate derive` -> pre-registered G1-G7 claims and real-GPU verification.

After drafting a concrete mechanism, run a second dated prior-work search keyed on the drafted operation itself (`veriloop ideate neighbors --after TOPIC_JSON`) rather than relying only on topic keywords. When a close mechanism neighbor surfaces, identify what it already solves and state the remaining testable contribution before changing anything: preserve the first draft verbatim if it already carries a distinct mechanism and distinguishing prediction, and revise only when a genuine overlap or missing failure boundary calls for an irreducible new operation. Do not add modules or rename terms solely to look different.

Before settling on a mechanism, apply the anti-wrapper algorithmic derivation screen (`veriloop ideate derive --spec FILE --output NEW_FILE`): (1) pinpoint the failing internal object (representation geometry, compute placement, loss/logit normalization, or decoding/index operator); (2) construct a minimal counterexample where BOTH the baseline and any external filter/selector/reweighter wrapper fail; (3) explore at least three orthogonal internal operator rewrites (transforming representation domain/granularity, moving computation earlier or inside layers/training, rewriting loss/logits/supervision, or changing the decoding/index structure); and (4) reject wrapper-only patches whenever an equal- or lower-cost internal operator rewrite breaks the counterexample.

When the task and two manipulable conditions are clear, `veriloop ideate transfer --spec FILE --output NEW_FILE` retrieves analogous research moves from the development examples. Map only real conditions (see `examples/ideation/transfer.json`). Check whether the analogy holds, derive the smallest changed operation, then test against an explanation that would make it unnecessary. Never consult the target's card in a blind exercise.

Start from the task, prior methods, data access and resource limits known at the time. Hide the target paper's framing, mechanism and results when reconstructing a discovery. Preserve the first proposal before reading later work. Compare intellectual contributions even when the solutions differ.

Before ranking proposals, derive an alternative from the first decision that could destroy useful options. Construct two situations that look identical there but require different downstream actions. Identify the cheapest observation or change of timing that separates them. For small discrete examples, `veriloop ideate construct --spec FILE --output NEW_FILE` can find conflicts and derive a conditional rule (see `examples/ideation/commitment.json`). Treat the supplied action labels as design assumptions. Compare against the simplest fixed alternative at equal resources. Where actions are irrelevant, derive a pair of competing explanations and a measurement on which their predictions disagree.

For retrospective practice see `eval/idea_replay/README.md`. Keep prior exposure visible. Use `veriloop ideate replay --packet FILE --form --output NEW_FILE` for anonymous proposal forms from dated excerpts. Check overlooked earlier work before claiming novelty.

Before paired outcomes exist, use `veriloop ideate spark --structure FILE --output NEW_FILE` with documented dependencies or a justified resource threshold (see `examples/ideation/structure/`). Check missing paths, mutable state and alternative explanations. Never invent thresholds or infer signal use from reachability. Respect `inspect`, and complete the draft with independent evidence and a closest-work check before discovery.

With paired binary outcomes or a transition matrix, use `veriloop ideate spark --seed FILE --output NEW_FILE` for one diagnostic before proposing a method. Check the success definition, upstream prerequisites and minimum useful gain against the source. Reject a poor fit. For a batch of independently coded proposals, `veriloop ideate taste --corpus CSV` summarizes problem origins separately from contribution types. Inspect concentration after generation. Never use frequencies as quotas or quality scores.

For a focused inquiry, separate what made the problem visible from how you propose to solve it. State the strongest nearby result, the decision still unsettled and one result that could settle it. Search for prior work that would make this exact contribution redundant. If combining methods, explain why neither alone can resolve the observation. Park unrelated variants. For a within-source metric reversal, `veriloop ideate deepen` can draft a downstream comparison before mechanisms are supplied. Challenge its explanations before adopting them.

For searchable local papers, use `veriloop ideate papers --pdf FILE -w NEW_DIR` to locate tables and scope cues. Read the original captions and limitations before mapping comparable rows with `--mapping`. Verify the two numerical columns, contrast order, sample overlap and uncertainty. Keep inferred assumptions separate from author claims.

When comparing a premise across local papers, use `veriloop ideate synthesize --review FILE --pdf FILES...`. Distinguish explicit assumptions from shared measurements and your own inference. Check whether one study covers all required conditions and whether replications are independent. Leave unverified coverage unknown.

For archived JSON hit counts on matched units, use `veriloop ideate mine --table MAPPING -w NEW_DIR` to find candidate reversals before writing a brief. Verify denominators and metric direction. Keep the comparison count, check hidden differences and fill in the decision and rival predictions yourself. Treat shared observations as exploratory.

When comparing reported effects, run `veriloop ideate discover --brief FILE` before choosing a method. Record who would change what decision under opposite answers. Align the contrast, population, conditions, budget, metric and unit using the original tables. Investigate apparent conflicts for shared data, uncertainty and changed definitions. Choose a controlled intervention where rival explanations predict distinct outcomes. For mechanisms distinguished only by magnitude or timing, specify those predictions directly instead of inventing opposite signs.

When revisiting prior work, inspect the relevant evidence and reuse matching records with `veriloop ideate diagnose PATH.case.json` and `generate --case PATH.case.json`. Keep scientific value separate from pilot cost. For each candidate, state the observable, strongest supported claim even under ideal results, remaining gap and distinguishing control. If key observations are missing, plan collection. If the control fails, calibrate the measurement. Stop only the tested method or explanation unless the question itself has lost its value. Record the reopening condition and keep retrospective judgments out of forecast scoring.

Before a pilot, check coverage, the cheapest credible control, transfer limits and whether a decision-time signal could realize the available gain. Use matched `challenge` only for a uniform-improvement claim. Freeze the forecast and candidate inputs before viewing outcomes. Keep explicit reasons if no candidate advances. Review receipts, formal approval and statistical testing remain separate. See the [worked failure analysis](../../examples/ideation/README.md).

## Deriving a candidate

Derive a mechanism before naming a model. Write down the input unit, required
output, intervention time, and scarce resource. Flag missing constraints.
Trace one concrete failure through the baseline. Try changing what is represented
(object, relation, distribution), where the information lives (context, index,
parameters), and how supervision arises (pair, trajectory, counterfactual).
Compare a data or measurement contribution against an algorithmic one.
Choose the simplest operation that changes the failure and say which observable
outcome separates it from the strongest cheap alternative. Do not force a
training solution when only inference, evaluation or a guarantee is at issue.
If the background describes a working system, separate what is established
from what remains untested. When the gap concerns generalization, predict
a condition where the conclusion changes and a comparison that can detect
it. Retain a direct repair if the missing capability is already established.
Keep the first rule alongside any challenger. Change one assumption while
holding the task fixed. Check for a coordinate change preserving decisions,
a comparison group selected after treatment, an unseen input invalidating
a shortcut, or unequal marginal costs at equal starting gaps, as relevant.
Write the smallest distinguishing example. If a cheaper rule also handles
it, retain that rule and state what evidence would reverse the choice.

Before proposing solutions, describe one real decision people would change and
the strongest existing way to make it. Work out a small case where it fails.
Vary the unit of decision, the time a choice becomes irreversible, and the
information retained. Explore genuinely different explanations for the failure.
Derive at least one candidate from what a simpler alternative cannot observe.
Show a concrete input where the proposals disagree. For a method, give an
executable rule, its cost and what must stay invariant. For a scientific
finding, give a prediction, a competing prediction and a decisive intervention.
For a benchmark, show two systems the existing measure confuses and a real
downstream decision that separates them. State where the simple approach wins.
If a control wins, use the discrepancy to derive a different question before
adding machinery. A shared topic or similarity to a known solution earns no credit.

## Before planning experiments

For a new paper, distinguish a bounded feasibility pilot from a full study.
Read the [question decision](../../docs/RESEARCH_QUESTION.md) before committing
to full experiments. If unresolved, compare alternatives and plan only the
smallest test that can change the decision. Keep failed and retired questions
in the record even if a manuscript already exists.
