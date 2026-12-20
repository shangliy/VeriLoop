---
name: "idea-creator"
description: "Generate and rank research ideas given a broad direction. Use when user says \"\u627eidea\", \"brainstorm ideas\", \"generate research ideas\", \"what can we work on\", or wants to explore a research area for publishable directions."
---

> Override for Codex users who want **Gemini**, not a second Codex agent, to act as the reviewer. Install this package **after** `skills/skills-codex/*`.

# Research Idea Creator

> **Gemini overlay assurance:** `review_independence: cross-family` and `acceptance_status: accepted`.

Generate publishable research ideas for: $ARGUMENTS

## Overview

Given a broad research direction from the user, systematically generate, validate, and rank concrete research ideas. Standalone, Phase 1's landscape survey is **inline** (WebSearch — it does not invoke `/research-lit`); Phases 4-5 invoke `/novelty-check`, `/run-experiment`, and `/monitor-experiment` for validation and pilots. For the full sub-skill pipeline (`/research-lit` → idea generation → `/novelty-check` → `/research-review`), run `/idea-discovery` (Workflow 1), which orchestrates this skill.

## Constants

- **PILOT_MAX_HOURS = 2** — Skip any pilot estimated to take > 2 hours per GPU. Flag as "needs manual pilot".
- **PILOT_TIMEOUT_HOURS = 3** — Hard timeout: kill pilots exceeding 3 hours. Collect partial results if available.
- **MAX_PILOT_IDEAS = 3** — Pilot at most 3 ideas in parallel. Additional ideas are validated on paper only.
- **MAX_TOTAL_GPU_HOURS = 8** — Total GPU budget for all pilots combined.
- **REVIEWER_MODEL = `gemini-review`** — Gemini reviewer invoked through the local `gemini-review` MCP bridge for brainstorming and critique. Set `GEMINI_REVIEW_MODEL` if you need a specific Gemini model override.

- **OUTPUT_DIR = `idea-stage/`** — Directory for idea output files.

> 💡 Override via argument, e.g., `/idea-creator "topic" — pilot budget: 4h per idea, 20h total`.

### VeriLoop ideation handoff

In a VeriLoop workspace use the [ideation protocol](../../../docs/IDEATE.md) alongside the survey and independent lenses. Compare the status quo, a decision that could change and competing explanations before designing a method. Keep distinct observations in separate batches. The executor prepares the brief, checks the primary sources and writes the candidate files. Use `veriloop ideate generate` for editable drafts and `compare` to keep the rejected and unresolved cases visible. Preserve stronger proposals from other lenses.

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

Before a pilot, check coverage, the cheapest credible control, transfer limits and whether a decision-time signal could realize the available gain. Use matched `challenge` only for a uniform-improvement claim. Freeze the forecast and candidate inputs before viewing outcomes. Keep explicit reasons if no candidate advances. Review receipts, formal approval and statistical testing remain separate. See the [worked failure analysis](../../../examples/ideation/README.md).

## Workflow

### Phase 1: Landscape Survey (5-10 min)

Map the research area to understand what exists and where the gaps are.

1. **Scan local paper library first**: Check `papers/` and `literature/` in the project directory for existing PDFs. Read first 3 pages of relevant papers to build a baseline understanding before searching online. This avoids re-discovering what the user already knows.

2. **Search recent literature** using WebSearch:
   - Top venues in the last 2 years (NeurIPS, ICML, ICLR, ACL, EMNLP, etc.)
   - Recent arXiv preprints (last 6 months)
   - Use 5+ different query formulations
   - Read abstracts and introductions of the top 10-15 papers

2. **Build a landscape map**:
   - Group papers by sub-direction / approach
   - Identify what has been tried and what hasn't
   - Note recurring limitations mentioned in "Future Work" sections
   - Flag any open problems explicitly stated by multiple papers

3. **Identify structural gaps**:
   - Methods that work in domain A but haven't been tried in domain B
   - Contradictory findings between papers (opportunity for resolution)
   - Assumptions that everyone makes but nobody has tested
   - Scaling regimes that haven't been explored
   - Diagnostic questions that nobody has asked

### Phase 2: Idea Generation (brainstorm with external LLM)

Use the local `gemini-review` MCP bridge for divergent thinking:

```
mcp__gemini-review__review_start:
  prompt: |
    You are a senior ML researcher brainstorming research ideas.

    Research direction: [user's direction]

    Here is the current landscape:
    [paste landscape map from Phase 1]

    Key gaps identified:
    [paste gaps from Phase 1]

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

    Generate 8-12 concrete research ideas. For each idea:
    1. One-sentence summary
    2. Core hypothesis (what you expect to find and why)
    3. Minimum viable experiment (what's the cheapest way to test this?)
    4. Expected contribution type: empirical finding / new method / theoretical result / diagnostic
    5. Risk level: LOW (likely works) / MEDIUM (50-50) / HIGH (speculative)
    6. Estimated effort: days / weeks / months

    Prioritize ideas that are:
    - Testable with moderate compute (8x RTX 3090 or less)
    - Likely to produce a clear positive OR negative result (both are publishable)
    - Simple at the core: one mechanism, few moving parts — an idea a colleague
      could restate after hearing it once. If the novelty only appears once a
      second module or an extra gate is added, that is packaging, not novelty.
    - Aware of the 10-15 papers above — awareness, not avoidance. Differentiation
      is the novelty check's job later, not a constraint on brainstorming.

    "Apply X to Y" is legitimate when the application would reveal something
    non-obvious — judge it by what it reveals, not by the template. A direct,
    well-executed attack on a central problem is a valid idea when nobody has
    executed it well; do not steer around crowded areas — proximity to strong
    work is a sign the problem matters, not that it is taken.

    Be genuinely creative: surprising connections, inverted assumptions,
    questions nobody thought to ask. Creativity is a new angle on a problem
    that matters — not an obscure corner nobody visits, and not extra modules
    stacked until something looks new. Generate first, filter later — the
    filters come after you, and they are strict enough. A bold, creative idea
    with a named risk beats a hedged, complicated one with none. A great idea
    is one where the answer matters regardless of which way it goes.
```

After this start call, immediately save the returned `jobId` and poll `mcp__gemini-review__review_status` with a bounded `waitSeconds` until `done=true`. Treat the completed status payload's `response` as the brainstorm output, and save the completed `threadId` for follow-up critique in Phase 4.

### Phase 3: Mechanical consolidation + objective feasibility gate

> This phase does NOT judge idea quality, novelty, or impact — those are the
> job of the Phase-4 cross-model reviewer (a different model family). Dropping
> ideas here on a same-family novelty or impact call would pre-filter the
> reviewer's input with same-family judgment — the opposite of why ARIS uses a
> cross-model reviewer at all. Phase 3 only (a) clusters near-duplicate ideas
> and (b) drops ideas that are OBJECTIVELY out of budget; everything else
> passes through ANNOTATED, not eliminated.

1. **Objective feasibility gate (safe to gate here)**: drop an idea ONLY on a
   mechanical, budget-based fact — estimated compute > 1 week of available GPU
   time, OR a dataset that is provably unavailable. Do NOT drop on
   "implementation looks complex" — annotate complexity instead.

2. **Novelty signal — ANNOTATE, do not eliminate**: do 2-3 targeted searches
   and attach a `prior_work` note (what looks related, with links). This is
   input for the Phase-4 reviewer, not a filter; full `/novelty-check` runs in
   Phase 4. Do NOT drop an idea here because it "might already be done."

3. **Impact signal — ANNOTATE, do not eliminate**: attach a one-line `so_what`
   note (why the result would matter either way). Do NOT drop on a same-family
   "a reviewer wouldn't care" call — that is exactly what the Phase-4
   cross-model reviewer is for.

Every feasible, non-duplicate idea — with its `prior_work` and `so_what`
annotations — proceeds to Phase 4, where the cross-model reviewer does the
quality/novelty narrowing.

### Phase 4: Deep Validation (for top ideas)

For each surviving idea, run a deeper evaluation:

1. **Novelty check**: Use the `/novelty-check` workflow (multi-source search + Gemini cross-verification) for each idea

2. **Critical review**: Use `mcp__gemini-review__review_reply_start` with the saved completed `threadId`:
   ```
   mcp__gemini-review__review_reply_start:
     threadId: [saved completed threadId from Phase 2]
     prompt: |
       Here are our top ideas after filtering:
       [paste surviving ideas with novelty check results]

       For each, make the strongest case both ways:
       - What is the best case FOR it — what would make this the paper people cite?
       - What's the strongest objection a reviewer would raise?
       - What's the most likely failure mode?
       - Rank by expected information and upside within the pilot budget — which results would matter most, whichever way they come out?
       - Which 2-3 would you actually work on?

       Rank; do not rewrite. An objection is answered or recorded as a named
       risk on the idea — never absorbed by adding a module, a gate, or a
       qualifier. A bold idea with a named risk outranks a hedged idea with
       none, and complexity added since the brainstorm is a red flag, not
       progress. And do not let your picks be uniformly the safest — if
       the top set is all LOW-risk, name the high-upside idea that most
       deserves a pilot slot and what result would convince you.
   ```

   After this start call, immediately save the returned `jobId` and poll `mcp__gemini-review__review_status` with a bounded `waitSeconds` until `done=true`. Treat the completed status payload's `response` as the follow-up critique.

3. **Combine rankings**: Merge your assessment with Gemini's ranking. Select top 2-3 ideas for pilot experiments.

### Phase 5: Parallel Pilot Experiments (for top 2-3 ideas)

Before committing to a full research effort, run cheap pilot experiments to get empirical signal. This is the key differentiator from paper-only validation.

1. **Design pilots**: For each top idea, define the minimal experiment that would give a positive or negative signal:
   - Single seed, small scale (e.g., small dataset subset, fewer epochs)
   - Target: 30 min - PILOT_MAX_HOURS per pilot on 1 GPU
   - **Estimate GPU-hours BEFORE launching.** If estimated time > PILOT_MAX_HOURS, reduce scale (fewer epochs, smaller subset) or flag as "needs manual pilot"
   - Decision criterion defined upfront — including what a positive, negative, and null outcome would each teach. Metric improvement is not required for a diagnostic contribution.

2. **Deploy in parallel**: Use `/run-experiment` to launch pilots on different GPUs simultaneously:
   ```
   GPU 0: Pilot for Idea 1
   GPU 1: Pilot for Idea 2
   GPU 2: Pilot for Idea 3
   ```
   Use `run_in_background: true` to launch all at once.

3. **Collect results**: Use `/monitor-experiment` to check progress. If any pilot exceeds PILOT_TIMEOUT_HOURS, kill it and collect partial results. Once all pilots complete (or timeout), compare:
   - Which ideas showed positive signal?
   - Which showed null/negative results? Classify each: core-hypothesis refuted, informative negative (often publishable), or underpowered pilot — do not eliminate by sign alone.
   - Any surprising findings that suggest a pivot?
   - Total GPU-hours consumed (track against MAX_TOTAL_GPU_HOURS budget)

4. **Re-rank based on empirical evidence**: Update the idea ranking using pilot results. An idea with strong pilot signal jumps ahead of a theoretically appealing but untested idea.

Note: Skip this phase if the ideas are purely theoretical or if no GPU is available. Flag skipped ideas as "needs pilot validation" in the report.

### Phase 6: Output — Ranked Idea Report

Write a structured report to `idea-stage/IDEA_REPORT.md`:

**Lead every recommended idea with its method, in plain language.** Before any hypothesis, novelty score, or claim, state in 2–4 concrete steps what we actually build / train / run — no jargon, no claim-IDs. The reader must understand *what we do* before *what we claim*; claims (hypothesis, validation, expected outcome) come after and read as the method's acceptance criteria.

```markdown
# Research Idea Report

**Direction**: [user's research direction]
**Generated**: [date]
**Ideas evaluated**: X generated → Y survived filtering → Z piloted → W recommended

## Landscape Summary
[3-5 paragraphs on the current state of the field]

## Recommended Ideas (ranked)

### Idea 1: [title]
- **Method (what we actually do)**: [2–4 concrete steps in plain language — what we build / train / run. No jargon, no claim-IDs, no hypothesis yet. Lead with this so the reader grasps the approach first.]
- **Hypothesis**: [one sentence]
- **Minimum experiment**: [concrete description]
- **Expected outcome**: [what success/failure looks like]
- **Novelty**: X/10 — closest work: [paper]
- **Feasibility**: [compute, data, implementation estimates]
- **Risk**: LOW/MEDIUM/HIGH
- **Contribution type**: empirical / method / theory / diagnostic
- **Pilot result**: [POSITIVE: metric +X% / NEGATIVE: no signal / SKIPPED: needs GPU]
- **Reviewer's likely objection**: [strongest counterargument]
- **Why we should do this**: [1-2 sentences]

### Idea 2: [title]
...

## Eliminated Ideas (for reference)
| Idea | Reason eliminated |
|------|-------------------|
| ... | Already done by [paper] |
| ... | Requires > 1 week GPU time |
| ... | Result wouldn't be interesting either way |

## Pilot Experiment Results
| Idea | GPU | Time | Key Metric | Signal |
|------|-----|------|------------|--------|
| Idea 1 | GPU 0 | 45 min | +2.3% CE | POSITIVE |
| Idea 2 | GPU 1 | 30 min | -0.1% CE | NEGATIVE |
| Idea 3 | GPU 2 | 1.5 hr | +0.8% CE | WEAK POSITIVE |

## Suggested Execution Order
1. Start with Idea 1 (highest decision value after the pilot)
2. Idea 3 as backup (weak signal, may need larger scale to confirm)
3. Idea 2 eliminated by pilot — negative result documented

## Next Steps
- [ ] Scale up Idea 1 to full experiment (multi-seed, full dataset)
- [ ] If confirmed, invoke /auto-review-loop for full iteration
```

## Output Protocols

> Follow these shared protocols for all output files:
> - **[Output Versioning Protocol](../../shared-references/output-versioning.md)** — write timestamped file first, then copy to fixed name
> - **[Output Manifest Protocol](../../shared-references/output-manifest.md)** — log every output to MANIFEST.md
> - **[Output Language Protocol](../../shared-references/output-language.md)** — respect the project's language setting

## Key Rules

- **Large file handling**: If the Write tool fails due to file size, immediately retry using Bash (`cat << 'EOF' > file`) to write in chunks. Do NOT ask the user for permission — just do it silently.

- The user provides a DIRECTION, not an idea. Your job is to generate the ideas.
- Quantity first, quality second: brainstorm broadly, then narrow only to allocate pilot budget — annotate the rest, don't paper-kill them.
- A good negative result is just as publishable as a positive one. Prioritize ideas where the answer matters regardless of direction.
- Don't fall in love with any idea before validating it — but let evidence do the killing, not anticipated objections.
- Always estimate compute cost. An idea that needs 1000 GPU-hours is not actionable for most researchers.
- "Apply X to Y" is legitimate when Y can reveal a non-obvious interaction, failure mode, or finding — judge the revelation, not the template.
- Include eliminated ideas in the report — they save future time by documenting dead ends.
- **If the user's direction is broad (e.g., "NLP"), use Phase 1 to derive 2-3 concrete frames and generate across them — ask the user only when a missing constraint would materially change the pilot slate.** A good direction is 1-2 sentences specifying the problem, domain, and constraint — e.g., "factorized gap in discrete diffusion LMs" or "sample efficiency of offline RL with image observations". Without sufficient specificity, generated ideas will be too vague to run experiments on.

## Composing with Other Skills

After this skill produces the ranked report:
```
/idea-creator "direction"     → ranked ideas
/novelty-check "top idea"     → deep novelty verification (already done in Phase 4, but user can re-run)
/research-review "top idea"   → external critical feedback
implement                     → write code
/run-experiment               → deploy to GPU
/auto-review-loop             → iterate until submission-ready
```
