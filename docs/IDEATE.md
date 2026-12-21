# Research ideation before a pilot

Run `./veriloop ideate` from VeriLoop. This offline helper uses Python 3.10+ and the existing research_question module. An author or agent supplies the literature, critique, independent-unit definition, data preprocessing and scientific assessment. The program checks the record and computes necessary data checks. It does not authenticate sources or establish novelty.

## Practice deriving mechanisms

Use the [SIGIR 2025 exercises](../studies/sigir25/README.md) on a new problem. Pick a bottleneck before looking at worked examples. Run `python studies/sigir25/drill.py --help` for topics. A question about timing might lead to earlier filtering, delayed compression or moving work from inference into training. Decide between them with one explicit counterexample, budget constraint and stopping rule. Save the idea before using `--reveal`. Treat all previously reviewed material as development data.

After drafting, use one [counterexample exercise](../studies/sigir25/paired/README.md) that matches your assumption. Try `python studies/sigir25/challenge.py margin` for retrieval shortcuts, `assignment` for experimental groups, `coordinates` for comparing representations or `cost` for fairness trade-offs. Predict both outcomes before repeating with `--reveal`. Keep the original draft when the new mechanism adds cost without a distinguishing prediction. Record an unresolved choice when the missing observation could change the decision.

For cost-sensitive proposals, run `python studies/sigir25/challenge.py setup`. Count actions, first visits and returns separately under a common success condition. Derive when each plan is cheapest and look for a whole-group baseline. The [retrieval pilot](../studies/sigir25/transfer/pilot/README.md) shows why a policy that labels more documents can still cost less, and how return visits can reverse that result.

If a background already describes a working system, ask which result is still in doubt. Compare measuring the boundary of a prior result with changing the method. Decide between them using the actual downstream question. See the [equal-length trial](../studies/sigir25/transfer/README.md) for cases where the two paths diverge. A mechanism match, a preference for a pilot and a verified original contribution are separate outcomes.

## Self-evolving ideation workflow (`prepare` -> `audit` -> `panel` -> `pilot` -> `evolve` -> `--memory` feedback)

Synthesizing 2026 agentic ideation & self-evolution architectures (`InsightPro`, `AgentIdeaBench`, `AlphaIdeaBench`, `IdeaScientist`, `IdeaTrail`, `Cogentic`, `RCI`, `Robota-RSI`, `MinRSI`) with VeriLoop's red-team-hardened deterministic gates (`tools/idea_mechanism.py`, `tools/idea_panel.py`, `tools/idea_evolve.py`), `./veriloop ideate workflow` closes the full self-evolving research loop from upstream ideation through clean cold-start multi-model peer review to micro-pilot falsification and cross-run failure-memory consolidation:

~~~sh
out=$(mktemp -d)
# Stage 0: Build & seal a Researcher-Grade Domain Knowledge Tree (lineage + transfer vs fundamental split)
./veriloop ideate workflow knowledge-tree \
  --spec examples/ideation/knowledge_tree.json \
  --frontier-packet "$out/frontier_papers.json" \
  --output "$out/knowledge_tree.json" \
  --brief "$out/knowledge_tree.md"

# Stage 1: Harvest InsightPro packet + live 2025-2026 arXiv/OpenAlex frontier radar (+ consolidated evolution memory)
./veriloop ideate workflow prepare \
  --query "semantic id generative recommendation unlearning shared prefix" \
  --cross-query "orthogonal gradient projection negative preference optimization" \
  --frontier-query '"generative recommendation" "semantic ID"' \
  --frontier-since-year 2025 \
  --frontier-limit 25 \
  --memory "$out/evolution_priors.json" \
  --workspace "$out"

# Stage 2a: Pre-commit cross-field & 2024-2026 mechanism scoop scan (before freezing spec/pitch)
./veriloop ideate workflow scoop \
  --query "trie masked softmax semantic id cold start" \
  --cross-field "generalized zero-shot calibrated stacking" \
  --output "$out/scoop_scan.json" \
  --brief "$out/scoop_brief.md"

# Stage 2b: Draft mechanism_spec.json & pitch.md, then run hardened gate (--strict-novelty + frontier & pitch grounding)
./veriloop ideate workflow audit \
  --spec "$out/mechanism_spec.json" \
  --insightpro-packet "$out/insightpro_packet.json" \
  --frontier-packet "$out/frontier_papers.json" \
  --pitch "$out/pitch.md" \
  --memory "$out/evolution_priors.json" \
  --strict-novelty \
  --output "$out/derived_gate.json" \
  --repair-brief "$out/repair_brief.md"

# Stage 2.5: Stateless Clean Cold-Start Multi-Model Area Chair Panel (Claude + Codex + optional isolated third-family JSON)
./veriloop ideate workflow panel \
  --pitch "$out/pitch.md" \
  --domain GR \
  --title "Candidate Idea Title" \
  --output "$out/panel_receipt.json" \
  --summary "$out/panel_summary.md"

# Stage 3: Executable paired multi-seed micro-pilot kill-switch (sanity_null + baseline + cheapest_rival + matched_control + LOO ablations)
./veriloop ideate workflow pilot \
  --config "$out/pilot_config.json" \
  --output "$out/pilot_receipt.json" \
  --summary "$out/pilot_summary.md"

# Stage 4: Cryptographically verify receipts -> record into evolution_ledger.jsonl -> consolidate bounded priors & brief
./veriloop ideate workflow evolve-record \
  --ledger "$out/evolution_ledger.jsonl" \
  --spec "$out/mechanism_spec.json" \
  --gate "$out/derived_gate.json" \
  --pilot "$out/pilot_receipt.json" \
  --candidate-id C1
# (Or record a Stage-2.5 panel rejection directly with --panel "$out/panel_receipt.json" before spending coding/GPU budget)

./veriloop ideate workflow evolve-consolidate \
  --ledger "$out/evolution_ledger.jsonl" \
  --output "$out/evolution_priors.json" \
  --brief "$out/evolution_brief.md"
~~~

- **Stage 1 (`prepare` & `frontier`)** pins `insightpro_packet.json`, `insightpro_brief.md`, optional live 2025–2026 arXiv+OpenAlex `frontier_papers.json` / `frontier_brief.md` (`--frontier-query`, powered by `tools/idea_frontier.py`), optional `topic_neighbors.json`, and optional `evolution_brief.md` inside `workflow_bundle.json` by SHA-256.
- **Stage 2 (`scoop` & `audit`)** runs a pre-commit cross-field & 2024–2026 mechanism scoop scan (`workflow scoop`) plus all hardened `idea_mechanism` checks and deterministic memory guards (`MEMORY_REPEATED_FAILURE_AXIS`, `MEMORY_REPEATED_FAILURE_INSIGHT`). Passing `--strict-novelty` enforces `domain_physics_gap`, dual-channel `prior_art_audit`, `matched_control_plan`, and `UNVERIFIED_LAW_CLAIM`; passing `--frontier-packet` and `--pitch` cryptographically verifies `frontier_papers.json` SHA-256, requires citing `>= 2` real `>= 2025` papers in BOTH `spec.json` and `pitch.md` (`UNVERIFIED_FRONTIER_CITATION`, `PITCH_MISSING_FRONTIER_GROUNDING`), and enforces `algebraic_invariance_check`.
- **Stage 2.5 (`panel`)** dispatches a stateless, clean cold-start multi-model Area Chair review (`claude -p --tools ""` + `codex exec --skip-git-repo-check`, plus optional `--extra-review` JSON for an isolated third model family) with zero conversation history or round numbers, sealing individual scores, scoop-risk %, and structured `failure_tags` in a SHA-256-verified `panel_receipt.json`.
- **Stage 3 (`pilot`)** refuses unaudited candidates, optionally runs a `sanity_null` benchmark-leak guard (`invalid_benchmark` / `SANITY_NULL_LEAKED`), evaluates paired multi-seed commands (`>= 3` seeds) against `baseline`, mandatory `cheapest_rival`, optional `matched_control` (`lost_to_matched_control`), and optional `loo_ablations` (flagging redundant components as `REVISE_THEORY` / `redundant_component`), and emits `PROMOTE`, `REVISE_THEORY`, or `KILL` in a SHA-256-sealed `pilot_receipt.json` (exiting `2` when zero candidates survive).
- **Stage 4 (`evolve-record` & `evolve-consolidate`)** cryptographically verifies every spec/gate/panel/pilot hash (rejecting tampered or duplicate episodes), consolidates empirical axis survival tables, verified anti-patterns, and `recurring_panel_failure_tags` into a bounded `evolution_priors.json` + lean `<= 450`-word `evolution_brief.md` (Robota-RSI anti-bloat consolidation), and activates a `MinRSI`-style stagnation pivot trigger when recent pilots stall.
- See the [50-paper SIGIR 2026 multi-family dual-order blind evaluation](../studies/sigir26_50/README.md), the [2-generation executable self-evolution validation study](../studies/ideate_evolve_demo/README.md), the [5-round cold-start cross-domain (`agent` / `recommendation` / `GR`) multi-model evolution benchmark](../studies/ideate_5round_evolve/README.md), and the [live 2025–2026 frontier-grounded GR validation study](../studies/ideate_frontier_gr/README.md).

## Upstream cross-domain problem & insight harvesting (InsightPro public API -> `derive_v2`)

Before running `derive_v2` on an unfamiliar or crowded research direction, harvest real domain `problems` and cross-domain transferable `insights` from the public read-only InsightPro knowledge base (`https://insightpro-api.einsia.ai`, no API key required):

~~~sh
out=$(mktemp -d)
./veriloop ideate insightpro \
  --query "semantic id generative recommendation unlearning shared prefix" \
  --cross-query "orthogonal gradient projection negative preference optimization" \
  --output "$out/insightpro_packet.json" \
  --brief "$out/insightpro_brief.md"
~~~

This produces a SHA-256-fingerprinted packet (`packet_sha256`), full `search_log` provenance (exact URLs, HTTP statuses, and resolved paper metadata/abstracts), target-domain `problems`, strictly out-of-domain `cross_domain_insights`, and a compact `derive_v2_brief` Markdown handoff. Treat harvested InsightPro entries strictly as upstream raw material (never as proof of novelty): pass the real `problem_ids`, `insight_ids`, and `packet_sha256` into `mechanism_spec.json` under `insightpro_provenance`, derive an internal-operator mechanism via `derive_v2`, run two-phase prior-neighbor screening (`./veriloop ideate neighbors --after`), pass `./veriloop ideate derive`, and then advance to pre-registered G1–G7 claims and real-GPU validation.

## Algorithmic mechanism derivation (anti-wrapper operator search)

Forensic review of 200 SIGIR 2025 development cases ([mechanism gap audit](../studies/sigir25/mechanism_gap_audit.md)) showed that unconstrained ideation frequently defaults to external wrappers (filters, selectors, gates, or post-hoc reweighters) while missing internal rewrites of representation geometry, compute placement, loss/logit normalization, or decoding structure. Audit a structured 5-stage derivation before committing to a mechanism:

~~~sh
out=$(mktemp -d)
./veriloop ideate derive --spec examples/ideation/mechanism.json --output "$out/derived.json"
~~~

Supply `task`, `bottleneck_object`, `baseline_operator`, an `anti_wrapper_counterexample` (showing why both the baseline and a naive external wrapper fail on the same minimal instance), and at least three orthogonal `operator_moves` across `representation_transform`, `compute_placement_shift`, `supervision_loss_rewrite`, and `decoding_index_rewrite`. Optional `deployment_regime` (`trainable`, `training_free_whitebox`, `training_free_blackbox`, `empirical_evaluation`) and `first_order_rewrite` / `second_order_bottleneck` enforce post-draft regime and second-order checks without overloading generation prompts. See the two independent 50-paper unseen 2026 cross-family blind evaluations: [Round 1 (`plain` vs `derive_v1` vs `derive_v2`)](../studies/unseen50/README.md) and [Round 2 (`plain` vs `derive_v2` vs reverted `derive_v3`)](../studies/unseen50_r2/README.md).

## Two-phase prior-neighbor retrieval before committing to a mechanism

Topic-level background search often misses prior work that already uses the exact mechanism you just drafted. Run a second dated search keyed on the drafted operation itself, excluding the initial topic sources:

~~~sh
out=$(mktemp -d)
./veriloop ideate neighbors --corpus /path/to/arxiv-2022-2024.jsonl \
  --query "language agents self improvement reasoning trajectories" \
  --cutoff 2024-06-30 --limit 2 --output "$out/topic.json"
./veriloop ideate neighbors --corpus /path/to/arxiv-2022-2024.jsonl \
  --query "language agents step level action preference optimization trajectories" \
  --cutoff 2024-06-30 --after "$out/topic.json" --limit 3 --output "$out/mechanism.json"
~~~

The second pass (`--after`) enforces the same cutoff date, hashes the first search record, and excludes already-seen topic neighbors so new mechanism neighbors surface cleanly. Inspect the nearest neighbor before changing anything: preserve the original draft verbatim when it already carries a distinct mechanism and testable prediction; revise only when a concrete overlap or missing failure condition demands an irreducible new operation, and record a distinguishing prediction against that nearest prior work. See the [50-paper historical-neighbor and post-draft revision study](../studies/sigir25/history/README.md).

## Transfer a research move

The [50 development examples](../studies/idea-origins/moves.tsv) join by source ID to the [background and technical step](../studies/idea-origins/taste.csv). Assumptions and principles are retrospective interpretations. Questions and controls are original practice exercises. The [worked audit](../studies/link-transfer/commitment/transfer.md) develops one into an executable test.

~~~sh
out=$(mktemp -d)
./veriloop ideate transfer --spec examples/ideation/transfer.json --output "$out/draft.json"
~~~

Provide a decision, baseline, outcome, budget and concrete objects under at least two roles. Choose roles using the observed task. Available roles cover sequence, state, order, conflict, budget, compression, ranking, partition, reuse, drift, proxy, sampling, choice, transfer, pruning and credit. Optional `exclude` takes source IDs from the TSV. The tool groups exact role pairs, adapts predefined interventions, and shows the motivating analogy. If no pair is present it returns `inspect`. It cannot infer novelty or whether both interventions are feasible. Check that they can be independently assigned, define the unit of analysis and preserve an unchanged baseline. An interaction hypothesis must lead to a new decision or an identifiable mechanism before advancing.

## Derive a method from a decision conflict

Before searching for a solution, freeze the background available to a researcher at that time. Document the task, observations, costs, baseline and downstream decision. Keep target paper summaries out of the prompt. See the [worked derivation](../studies/idea-origins/construct.md).

~~~sh
out=$(mktemp -d)
./veriloop ideate construct --spec examples/ideation/commitment.json --output "$out/policy.json"
python studies/idea-origins/quantization.py
~~~

Supply `decision`, `cost_unit`, a `costs` map of one to eight observable names to positive integer costs, and 2–512 equally weighted design cases. Each case has a unique string `id`, an existing discrete `state`, an `available` map with a string value per observable, and one required `action`. Construct cases from first principles or independently verified reference decisions. Exclude labels, hidden future information, identifiers and unpriced computation from observables.

The tool groups by state, identifies conflicting decisions and recursively considers each measurement that splits a group. A split costs its price times group size plus the optimal child costs. Pure groups stop for free. It also enumerates fixed subsets read on every case. The minimum applies only to these finite cases and additive measurement costs. The tool returns `inspect` if no conflict exists or the full observations cannot resolve it. A missing branch yields no prediction. Even a familiar branch can hide a new failure. Check distribution shift and account for storage, batching and fallback before a real pilot.

## Replay dated material

[Development audit of 50 questions and four datasets](../eval/idea_replay/README.md). For a smaller retrospective transfer exercise, run the following commands from the repository root.

~~~sh
out=$(mktemp -d)
packet=studies/idea-origins/replay/early.json
./veriloop ideate replay --packet "$packet" --output "$out/run.json"
./veriloop ideate replay --packet "$packet" --form --output "$out/form.json"
./veriloop ideate spark --structure examples/ideation/structure/pipeline.json --pipeline examples/ideation/structure/pipeline.py --output "$out/graph.json"
~~~

Replay checks declared arXiv v1 dates against the cutoff and identifier month. Verify excerpts, dates and absence of later evidence independently. Two keyword rules for methods and two for tasks generate at most four distinct templates. The packet was hand-selected after seeing later papers. The [archived run](../studies/idea-origins/replay/run.json) tests wiring only. For example, [MaskDP](https://arxiv.org/abs/2211.12740) already studied reconstructing masked actions before this cutoff. Excluding relevant prior work can make a familiar idea look new.

Give independent reviewers only the form. Each fills a distinct reviewer ID, one reason per item and integer ratings from 1 (weak) to 5 (strong) for importance, novelty, mechanism and ability to distinguish explanations. Use 3 for partial support. Withhold ratings if evidence is unavailable. Use the same replay command with repeated `--review FILE` instead of `--form` and a fresh output. It preserves separate ratings and checks batch and proposal identity. It cannot authenticate reviewers or establish independence.

The optional pipeline reader parses a named Python function without executing it. Each operation must be a single assignment calling a named function on earlier names or constants. Return one operation. Declare parameter stability and inspect hidden dependencies inside calls manually. The structure digest covers the input JSON and the separate pipeline digest covers the Python file.

## Start from system structure

Use a documented dependency graph or a change in capacity to choose one diagnostic before collecting paired outcomes. Try the [worked examples](../studies/idea-origins/structure.md).

~~~sh
out=$(mktemp -d)
for case_name in feedback retrieval cache revival
do
  ./veriloop ideate spark --structure "examples/ideation/structure/$case_name.json" --output "$out/$case_name.json"
done
~~~

Supply `goal`, `observation`, `decision`, `metric` and `budget`. For graph inputs, label each input `stable` within a version or `request`. Map each operation to its direct dependencies, unroll loops by time step, and name a target operation. Include caches, versions and mutable state.

- `explain` takes an input `signal`. Check for missing routes, operations shared by all routes, or bypasses. Use a higher-is-better metric.
- `reuse` finds the last request-independent operations feeding request-dependent work. Use a lower-is-better cost metric and verify output equivalence.
- `revisit` takes a named classic method, baseline, reference, resource, invariant and positive capacities in one unit. Justify `old_capacity < required_capacity <= new_capacity` independently. Compare the change in the method gap using a higher-is-better metric.

The output preserves the input and its SHA-256. Facts are conditional on that input. For `inspect`, revisit the assumptions. For `draft`, specify the intervention, minimum useful effect and equivalence margin before measurement. Revise the competing predictions if the rival predicts harm. Complete the missing decision context, located findings and literature review in a separate brief before `discover`. Keep the original draft for comparison.

## Choose a question from paired outcomes

Use this path before writing any mechanism, rival or intervention. See the [worked interpretation](../studies/idea-origins/taste.md). Run from the repository root.

~~~sh
out=$(mktemp -d)
./veriloop ideate spark --seed studies/link-transfer/allocation/spark.json --output "$out/first.json"
./veriloop ideate spark --seed studies/evidence-distance/spark.json --output "$out/coverage.json"
~~~

The seed names a relative file inside its directory with its SHA-256, a group key, optional display label, decision, budget, metric, unit and two fixed policies. Set minimum_extra to the smallest useful number of extra successes over the better fixed policy on this sample. Keep the number separate from a claim of statistical power. Only use equally weighted paired units. Recompute the hash after reviewing changes.

* Binary JSONL uses site, unit and the first two entries of pairs in base then alternative order. Declare prerequisite as a shared binary field name with a stage label, or explicit null if none. A zero prerequisite means both policies fail on that unit. The denominator stays fixed. Other policy columns are excluded. A prerequisite intervention needs a downstream_metric scored independently of that prerequisite.
* Ordinal JSON uses group keys and a square matrix of integer counts per group. Rows are base outcomes and columns are alternative outcomes. Both use the same ordered states. Counts must sum to n. A zero-based state at or above success_from is a success.
* Set candidate_pool to true only if replacing a candidate at fixed cost is a meaningful diagnostic. When the switch bound falls short, no appropriate diagnostic yields an inspect record with a reason. Otherwise the tool writes a draft. A switch bound applies only to the two supplied actions.

Inspect the suggested route against the actual system. Check response stability and whether the intervention can be isolated. Complete the empty discovery and depth fields, including the closest result and contrary evidence, before running `./veriloop ideate discover --brief "$out/first.json"`. The command checks declarations. It does not verify novelty. The two counts from one study cannot serve as independent papers.

## Inspect a collection after generation

~~~sh
./veriloop ideate taste --corpus studies/idea-origins/taste.csv
~~~

Use the exact header id,opportunity,approach,why,how with one unique stable ID per proposal. Use independent judgments for the two labels, giving the rationale for each. The [codebook](../studies/idea-origins/taste.md) covers all labels. Optional `--reference OTHER.csv` returns total variation distance for both marginals and their joint distribution, from 0 for identical proportions to 1 for disjoint support. Match topics, information available to authors and labeling procedures before interpreting differences. Shared labels do not establish equivalent ideas.

## From a local paper to a replication question

Use searchable PDFs and Poppler's `pdftotext`. No network or model calls are involved. Review the original paper before interpreting extracted text.

~~~sh
out=$(mktemp -d)
study=studies/evidence-distance
./veriloop ideate papers --pdf "$study/main.pdf" -w "$out/inventory"
./veriloop ideate papers --pdf "$study/main.pdf" --mapping "$study/coverage.pdf-map.json" -w "$out/review"
~~~

The first command saves screen.json with document hashes, page numbers, layout-text line numbers, and nearby text for possible captions, numerical rows and assumptions or limitations. The cues are keyword matches. They can miss implicit assumptions or include unrelated prose. Inspect the caption, footnotes and methods to determine what each column measures. Scans without a text layer need separate OCR. Partially scanned pages can be missed.

The second command uses a [reviewed mapping](../studies/evidence-distance/coverage.pdf-map.json). The agent prepares this JSON list after inspecting the inventory. Each entry pins one PDF by SHA-256 and identifies a one-based page, a complete header line and a unique row label. Whitespace is collapsed for matching. Only map rows whose first two tokens after the label are plain decimal numbers or paired percentages, in baseline then alternative order. Remaining cells, including intervals, stay in the quote for manual review. Verify column alignment visually. Wrapped rows, grouped numbers, footnote markers and complex layouts need manual extraction. If a PDF is rebuilt, review and update the mapping for the new bytes.

Pass multiple paths after `--pdf` to compare papers. Map the same contrast in the same order and units, using canonical labels as in discover. Direction describes the printed numbers, so check metric orientation and rounding. Equal printed values are uncertain. Comparisons include every pair of mapped rows. Opposite signs with matching recorded fields prompt a replication check. Opposite signs with one changed metric, condition, population or budget prompt a boundary check. Source identity uses document paths after rejecting duplicate PDF bytes. Different versions of a paper may still share data. The draft assumptions come from the comparison design and must not be attributed to the authors.

For the archived example, Table 1 on page 4 compares BM25 with Context in only the first two rows of each split. The remaining rows change the comparison. The four mapped rows yield six comparisons and two metric reversals. Each lead-N.json retains the original quotes and locations. Read the limitations on page 6 before completing the mechanism and control fields for discover. The [worked downstream question](../examples/ideation/coverage.json) illustrates how to turn an observed reversal into a new test. Preserve screen.json and the original PDF for audit. A lead is exploratory and has no independent review status.

## Compare assumptions and replication coverage across papers

Use `synthesize` after reading the relevant methods and results. The [worked review](../studies/agent-failure-memory/screening/synthesis.json) and its [interpretation](../studies/agent-failure-memory/screening/synthesis.md) depend on three versioned PDFs. Keep downloads in a temporary directory. If you have the PDFs already, point `out` to their directory and skip the download loop.

~~~sh
out=$(mktemp -d)
for id in 2611.20922v1 2611.07554v1 2611.22525v1; do
  curl -fL "https://arxiv.org/pdf/$id" -o "$out/$id.pdf"
done
./veriloop ideate synthesize --review studies/agent-failure-memory/screening/synthesis.json \
  --pdf "$out/2611.20922v1.pdf" "$out/2611.07554v1.pdf" "$out/2611.22525v1.pdf"
~~~

The agent prepares a review for a single proposed assumption. Use one canonical work ID and URL per study, merge versions and flag shared datasets manually. Each excerpt must occur uniquely on one layout-text line of the stated PDF page after normalizing whitespace. Recheck original context, especially for two-column layouts. A digest or locator mismatch requires a new review. The source URL is a label and is never fetched by the command.

Assign each work one position. Use explicit_assumption only when the authors state the premise. Use related_observation for a measured phenomenon, inferred for a reviewer interpretation and counterexample for contrary evidence. Only two or more explicit annotations set shared_as_recorded. Inspect the counterexamples even then. The CLI checks location and structure. Semantic judgments remain with the reviewer.

Define concrete reproduction targets. Record direct for a matching measurement, partial for a related design and unknown where the evidence does not establish coverage. The matrix distinguishes targets covered separately from a single paper covering every target. A small set with no direct matches leaves both novelty and replication status unresolved. Compare estimands before pooling and check independence before counting replications. Specify one intervention with rival predictions, a calibration control and a response to results that support neither mechanism.

## Find reversals in archived count tables

Start with an archived result and a mapping of its cells. The two mappings here use already examined data. Results are exploratory.

~~~sh
out=$(mktemp -d)
./veriloop ideate mine --table studies/evidence-distance/coverage.table.json -w "$out/coverage"
./veriloop ideate mine --table studies/link-transfer/decomposition/ranking.table.json -w "$out/ranking"
~~~

The tool reads a local JSON object keyed by population. Use [the coverage mapping](../studies/evidence-distance/coverage.table.json) for a new table. Keep the source under the mapping directory, pin its bytes with SHA-256, and name every top-level population. Each row uses the same eligible units for base and alternative. Map the denominator and the two integer hit counts with dot-separated object keys. Align higher-is-better orientation, comparison order, definitions, unit and budget manually. Do not use rounded percentages, unequal trial sets or counts with different denominators. A digest cannot establish comparability. The tool reads structured data only.

The screen enumerates all pairs of mapped results and computes alternative minus base in percentage points. It keeps opposite signs only when exactly one declared dimension changes (metric, population or condition). An observed tie provides no directional evidence. The coverage example gives two metric leads in six comparisons. The ranking example gives two population and two condition leads in fifteen comparisons. These leads share observations. Report all comparisons and reserve fresh data for confirmation.

Without a workspace the command prints the screen only. A new workspace receives screen.json with counts, locators and hashes, plus a lead-N.json draft per retained comparison. Its question and stability assumption are prompts for review. Verify the mapping against the original source, replace the provisional decision with a real decision, supply competing mechanisms and complete the discovery fields before running discover. The extractor deliberately leaves these blank. A label change can conceal changes in sampling and annotation. Recheck hashes by rerunning mine if the archive changes.

## Follow one reversal to a decision

A [local QASPER case](../studies/idea-origins/depth.md) illustrates the scope. Starting from a single lead, the agent identifies a real decision and a downstream outcome. No mechanism, new method or pilot forecast is required.

~~~sh
out=$(mktemp -d)
./veriloop ideate mine --table studies/evidence-distance/coverage.table.json -w "$out/screen"
./veriloop ideate deepen --lead "$out/screen/lead-1.json" --decision '科研核查应使用哪种检索策略？' --outcome '限定条件回答正确率' --output "$out/depth.json"
~~~

Only use this when both metrics and the downstream outcome favor higher values. Check that the same units, contrast order, inclusion rules and costs apply. A common denominator cannot prove unit identity. The command checks recorded labels and signs, and for paired counts it checks the count arithmetic. Its optional sensitivity calculation assumes equal metric scales and a linear tradeoff. Lead files are editable. Rerun extraction against the source to verify them.

The generated comparison tests rival net benefits. Opposing endpoint predictions alone cannot explain the underlying process. Replace weak explanations with specific mechanisms and add a discriminating intervention. Read the closest result and search for evidence against the proposal. Document nearest_result, remaining_gap, contrary_evidence and stop_if_known under depth. Fill stakeholder, consequence and if_reversed under discovery. Run `./veriloop ideate discover --brief "$out/depth.json"` after that review. An unfilled draft cannot pass discovery. Do not claim novelty from a successful structural check.

## Review a discrepancy before proposing a method

Use [the coverage brief](../examples/ideation/coverage.json) for a pair of opposite directions drawn from the [same archived table](../studies/evidence-distance/transitions.json). Both results are descriptive. The proposed reader comparison uses gold labels to isolate a mechanism. This intervention cannot serve as a deployed retrieval policy. Set aside generated selection and deployment drafts until a label-free action is available.

~~~sh
./veriloop ideate discover --brief examples/ideation/coverage.json
out=$(mktemp -d)
./veriloop ideate generate --brief examples/ideation/coverage.json --case studies/evidence-distance/coverage.case.json -w "$out/batch"
~~~

For standalone discovery, supply the observation, decision, mechanism, rival, perturbation, both conditional predictions and the discovery object from the example. The method, pilot budget and data files can wait. Keep the historical budget attached to each finding. Name the stakeholder, assumption and consequences of opposite answers. Explain why a reversal matters even if the proposed method never wins.

For each finding record the primary source, exact locator and finding. Align the order of subtraction and metric orientation first. Reuse canonical labels for the same contrast, population, conditions, budget, metric and unit. Report up, down, flat or uncertain. Reserve flat for practical equivalence under a justified margin. A nonsignificant result alone is uncertain.

The report compares every pair by zero-based index. It normalizes only case and whitespace. A metric change can explain an apparent reversal. Other unmatched dimensions need a controlled comparison. Opposite signs on matched fields trigger a within-source flag or a cross-source review request. Verify uncertainty, shared datasets, source identity and definitions manually. The helper neither retrieves papers nor confirms contradictions, novelty or scientific value.

Choose one outcome and control for the same intervention. This optional screen requires different directional predictions (up, down or flat) and an interpretation if neither holds. For other designs, omit discovery and specify the rival predictions directly in the ordinary brief. Generation saves discovery.json, includes the review in each draft and requests a measurement review before freezing. The brief remains editable before starting a new batch.

## Generate competing questions before committing to a method

Start from an observed discrepancy, a decision with a cost or an assumption shared by several papers. Read the original results, corrections and available data. If the topic is broad, first generate independent observations across unrelated directions. Do not force a common explanation on those directions. Keep a candidate that changes no method. Compare a changed decision against the status quo.

Use [the worked example](../examples/ideation/README.md). An agent should prepare the brief from the evidence it can verify, including the strongest alternative explanation. Do not ask the user to fill out a questionnaire. A missing key observation belongs on a data collection list. Use a separate brief for each independent observation.

~~~sh
out=$(mktemp -d)
./veriloop ideate generate --brief examples/ideation/brief.json -w "$out/batch"
./veriloop ideate compare "$out"/batch/*/
~~~

The offline generator takes Chinese brief fields and produces an editable Chinese CANDIDATES.md and four ordinary idea.json workspaces. The four directions ask about a decision, a mechanism, transfer and selective adoption. The mechanism requires different predictions for the same intervention. Generated questions are drafts. Check that the rival prediction could really distinguish explanations and that every decision signal precedes the action. Merge duplicates, add independent ideas and retain reasons for dropping any. For another language, write cards directly with init or translate the drafts. No fabricated probabilities, paper references, data or review approvals are generated.

Add `--history path/to/old-a path/to/old-b` to generate to verify prior forecasts and surface lessons. Choose one relevant failed prediction, explain how it changes today's control and fill prior_lesson. The stored archive remains intact. Compare reads multiple candidate directories without modifying them. Its inventory includes incomplete candidates and reasons. An observed pass is a pilot outcome. Neither a high probability nor a favorable pilot establishes publication value. If none survives, stop.

### Compare with the simplest explanation

Require two primary sources with exact locators. Compare populations, candidate sets, labels, time, train/test overlap, and compute. Ask which change reconciles conflicting results. For a borrowed mechanism state its transfer assumption and how the cheapest baseline might reproduce the finding. Choose the independent unit and justify the sample and practical effect thresholds before checking data. Distinguish these cases:

- A switch between two actions can have ample oracle headroom yet no actionable signal. Test a selector using only decision-time features on held-out groups.
- An advantage over the original baseline can disappear against a simple control. Compare both on identical units.
- An average gain can hide a reversal. Where the claim requires improvement under every setting, check each setting separately.
- A diagnostic that predicts a reversal should be evaluated against its own predicted pattern. Do not impose uniform improvement on it.

For reranking studies, measure the best attainable score under the actual retrieval constraints. For example, when the first passage is fixed and the system must find both labeled passages, count questions where the first passage is correct and the other is in the pool. Report this ceiling alongside the full-sample result. Compare the same questions with supplied and retrieved pools. A change in the ceiling can explain why improving one stage has limited value. See the [two-corpus pilot and its failed forecast criterion](../studies/link-transfer/README.md).

For the second and third cases, prepare a development CSV with header `unit,condition,base,simple,alternative`, one row per unit per named setting. Utilities must lie in [0,1], higher is better. Missing units, extra settings, duplicate rows and non-finite scores are rejected. The comparison is an equally weighted point estimate. Statistical inference, equivalence and sample independence require separate checks.

~~~sh
./veriloop ideate challenge --csv contrast.csv --settings A B --minimum-units 50 --minimum-gain 0.01
~~~

To enforce this check in a candidate, add the following optional field to idea.json before freezing. Values here are illustrative. A failed challenge prevents freeze. Its hash is checked during handoff and history. Keep support.csv, contrast.csv and the pilot outcomes separate.

~~~json
{"challenge":{"file":"contrast.csv","settings":["A","B"],"minimum_units":50,"minimum_gain":0.01}}
~~~

An ideate handoff creates a revise record linked to the frozen forecast. After recording an outcome, use the same evidence path and SHA-256 in question.json. A linked go requires a passed prospective observation, the frozen question, objection, assessments, alternatives, sources and stopping criterion. Changes require a new candidate. Historical cases without prior forecasts can use audit or challenge alone. Do not retrofit approval.

## One fresh directory per candidate

~~~sh
w=./study-a
./veriloop ideate init -w "$w" --question "Which observation would separate the two explanations?"
# Complete idea.json and prepare support.csv using development evidence.
./veriloop ideate check -w "$w"
./veriloop ideate freeze -w "$w"
./veriloop ideate handoff -w "$w"
./veriloop research -w "$w" --check-question --json
~~~

The last command should exit 2 with revise. Follow [question review](RESEARCH_QUESTION.md) and the existing discovery evidence checks. Keep the pilot in its own workspace. When done, save a separate result inside the candidate directory and record an honest outcome.

~~~sh
./veriloop ideate record -w "$w" --outcome fail --evidence pilot/result.json --lesson "Describe the failed prediction here."
./veriloop ideate history ./study-a ./study-b
~~~

Choose pass, fail, or inconclusive against the fixed pilot criteria. History verifies the stored hashes before reporting mean squared probability error (Brier score, lower is better) for completed prospective pass/fail records only. Replays, pending and inconclusive records remain visible. Include all frozen candidates when reporting calibration. Selection of cases biases this estimate. Files and timestamps are local, editable and unauthenticated. Exclusive creation guards against accidental overwrites. Fork a new study for changes after freezing. The CLI never changes an approved question or issues a review receipt.

## What to supply

- Use scope prospective before seeing pilot results, replay for a simulation using a historically available forecast. Without a historical forecast, use audit alone. Set pass_probability between 0 and 1 for the pilot, independent of publication prospects.
- Fill the six assessment fields as in question review. Compare a distinct alternative. For each of two primary sources give a URL, locator, experimental condition, finding, overlap and outstanding gap. Explain comparability and rival predictions for the same probe. Include an abstract problem, transfer mechanism and limitation, strong baseline, prior lesson, objection, budget and kill criterion. Distinct links and prediction strings cannot ensure scientific independence.
- Give a reproducible data_origin and justify minimum_units before evaluating the pilot. Use relative support paths inside the workspace. CSVs should contain pseudonymous units after applying eligibility criteria. Store extraction scripts and input digests separately. Counts alone do not establish independence or statistical power.

| design | CSV header | Meaning |
|---|---|---|
| single | unit,condition | Count distinct units with at least one eligible condition |
| paired | unit,condition | Count units with at least two distinct eligible conditions. Prefilter to the exact pair if required |
| switch | unit,condition,base,alternative | One row per equally weighted unit. Binary hit outcomes on identical units. Set minimum_gain as an absolute fraction, e.g. 0.01 |

Other designs leave minimum_gain null. A repeated unit-condition key is rejected. In switch, only base misses recovered by the alternative can improve the mean. Their fraction bounds the gain from choosing one of these two actions per unit on this sample. It is not a population bound. It ignores budget constraints and cannot be used for a method that constructs a third ranking. For a different unit of inference, such as a user cluster or a macro average over unequal sites, compute an appropriate analysis separately.

Use `./veriloop ideate audit -w ./case --design paired --minimum-units 30` to inspect support.csv alone. Audit and check return exit code 2 for failed support or invalid inputs. An inspect result leaves scientific review open. Freeze pins the card and support CSV. Handoff only creates a pending draft for a frozen prospective study before observation. No external model calls, training or submissions occur.

[Screen candidate sources and preserve pending decisions](SCREENING_HANDOFF.md).

## Reuse a failed pilot without discarding its question

Review [the nine historical decisions](../studies/retrospective.md) before revisiting a line of work. The agent selects relevant cases. Scientific importance and the cost of obtaining evidence are separate decisions. Use a matching case with a brief about the new question. For example, the existing AutoML brief can reuse the earlier release screen.

~~~sh
casefile=studies/decision-audit/retest.case.json
./veriloop ideate diagnose "$casefile"
out=$(mktemp -d)
./veriloop ideate generate --brief examples/ideation/brief.json --case "$casefile" -w "$out/batch"
~~~

Repeat `--case` for independent lessons. The batch saves a snapshot in `retrospectives.json`, displays the stop scope and reopening condition in `CANDIDATES.md` and embeds the cases in each draft. The agent revises the questions after reading this context. The four deterministic prompts themselves still come from the brief. Historical cases have no forecast and never enter the Brier score.

For generated drafts with cases, fill in `measurement` before freezing. Existing cards can opt in by adding this object. Here is an unresolved example.

~~~json
{
  "measurement": {
    "observable": "Number of error reports in a release",
    "strongest_claim": "Reports cluster by framework",
    "unanswered": "Are the failures independent defects?",
    "control": "Compare root-cause deduplication with random merging of the same size",
    "readiness": "missing_data"
  }
}
~~~

Use `ready` only after reviewing the measurement. Other values such as `missing_data`, `unreviewed` and `calibrate` keep the draft open. The CLI checks completeness and the declared status. It cannot determine whether the control is adequate. Keep the pilot outcome against its original criterion even when subsequent analysis changes the interpretation.

To record a retrospective, copy the [recovery example](../studies/agent-failure-memory/recovery/recovery.case.json) beside the new evidence. Supply the original question, observable, finding, inference limit, narrowest stop scope and reopening condition. Use a relative evidence path inside the case directory and SHA-256 of the source bytes. Check the source before updating an obsolete case. Diagnosis verifies the digest at import time and routes the author's classification. The local record is unsigned. Frozen cards retain a snapshot, with no live link to the original case.

| stop_level | Follow-up |
|---|---|
| method | Replace the tested method or action set |
| hypothesis | Reconsider the explanation and design a discriminating intervention |
| measurement | Calibrate the control before interpreting the effect |
| data | Obtain the missing observation |
| question | Archive only with a separate `value_rationale` explaining why even a conclusive answer has little value |

## Check replication coverage claim by claim

~~~sh
./veriloop ideate replicate --review examples/ideation/react.replication.json --minimum-citations 1000
~~~

The illustrative floor applies only to a dated [OpenAlex work](https://openalex.org/W4304195432) snapshot. The example stores a selected metadata subset with a local digest. Counts change and can differ by work version. For new papers leave citation volume out of the scientific judgment. Compare task, model, contrast, protocol and metric separately. Check author overlap and merge teams and multiple reports of one run manually. The command counts independent teams as coded, including unsuccessful direct replications. It cannot verify team identity, the literature search or the reported results. Zero matching teams in this convenience sample leaves the wider replication count unknown.
