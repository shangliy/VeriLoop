# Research handoff, source review and manuscript patches

The three commands use local files. They do not call a model, upload documents or install external skills. [Example study](../examples/research-handoff) contains a synthetic observation.

## Reproduce the handoff

```sh
ws=$(mktemp -d)
cp examples/research-handoff/* "$ws/"
./veriloop source-audit -w "$ws"
./veriloop passport record -w "$ws" --material report.md \
  --question "Did the median change?" --decision "Report the two observed medians." \
  --unknown "Causal mechanism" --next "Check the study design." \
  --stop "Stop if the underlying observations are unavailable."
./veriloop passport status -w "$ws"
```

The passport stores the question, decision, unknowns, next action, stopping condition, timestamp, parent digest and material digests. Repeat --material for every item in the new snapshot. Include --previous with the current head for later records. Preserve earlier snapshots. Each record inventories the visible claims ledger, gate report at audits/veriloop_gate.json, bindings, recomputation inputs and source audit with its referenced evidence. Changing or removing a registered file makes the last snapshot stale. A status PASS confirms handoff integrity and the configured source check. Run the release gate separately. The local history is unsigned. A trusted external copy of the head is needed to identify rollback.

## Verify claims

Start with [source-audit.json](../examples/research-handoff/source-audit.json). Use UTF-8 text, workspace-relative files, SHA-256 over raw bytes and one-based physical line numbers. A claim and excerpt must each match one whole trimmed line. The main manuscript and source must be distinct files. Hash the original source, not an extract that someone could silently change. Check the wider passage and study limitations separately.

| Relation | Required evidence and decision |
|---|---|
| verbatim | Exact text match. PASS checks quotation fidelity only. |
| supports | Require a recorded reviewer and rationale. Changed numbers, negation, causal or directional cues may trigger REVIEW. |
| uncertain | REVIEW until resolved |
| contradicts | BLOCK |

The lexical rules are conservative English and Chinese cues. A reviewer label is a local assertion. No automated entailment model verifies paraphrases, reviewer identity or undisclosed claims. If claims.json is present, every supported ID must occur in the audit with the same text. This version supports one anchor per claim. A standalone audit covers only the listed claims.

```sh
./veriloop gate -w "$WS" --report report.md --logs out --require-source-audit
```

Use a real study workspace with claims and logs for this command. The gate automatically checks a present source-audit.json. The flag requires the file even after removal. Pipeline resume retains this requirement. An unresolved or blocked claim withholds verified export. Changing the audit, source or manuscript requires a fresh review and gate run.

## Preview and apply one change

```sh
before=$(python -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$ws/report.md")
./veriloop revision-patch -w "$ws" --file report.md --sha256 "$before" \
  --old "Example study" --new "Median score study" --reason "Clarify the title"
```

Review the preview, then repeat with --apply. Only an unambiguous byte span in a Markdown, LaTeX or text file can be replaced. The receipt in .veriloop-revisions stores both text blocks, their location, reason, before and after file hashes and retained original byte fraction. Protect receipts as manuscript data. The replacement uses an atomic file rename. Use one editor at a time. A stale digest or duplicate target blocks the patch. Even a title edit invalidates the old report digest. Review the change, refresh affected anchors and decisions, rerun the gate and record a new handoff. Never refresh a recorded digest just to clear an error.

Design references include [rw-research-passport](https://github.com/ozrwayne/rw-research-skill/blob/main/skills/rw-research-passport/SKILL.md), [rw-claim-audit](https://github.com/ozrwayne/rw-research-skill/blob/main/skills/rw-claim-audit/SKILL.md) and [rw-revision-patch](https://github.com/ozrwayne/rw-research-skill/blob/main/skills/rw-revision-patch/SKILL.md). This implementation uses VeriLoop's own schemas.

## Optional local second opinion

Run `python veriloop source-opinion -w "$ws" --model qwen2.5:3b` with a locally installed model served by Ollama on 127.0.0.1 port 11434. The command sends each registered excerpt and claim to that service. Use a trusted local model and server for private work. It refuses an already blocked audit and rechecks material freshness after generation.

The short prompt from the [ten-case comparison](../eval/phase7/README.md) produces an advisory JSON record. REVIEW asks for human inspection. UNRESOLVED indicates an unusable response. NO_OBJECTION only records that this model saw no conflict. The command never writes the ledger, changes a gate result or supplies the required reviewer rationale. Review the full original passage before accepting a paraphrase.

The opinion client connects directly to loopback, without HTTP proxies or redirects. It checks the requested model name in every completed response and compares the installed model digest before and after the batch. A changed digest or a response from another model stops the run. These checks detect local drift. They cannot authenticate the server or detect a temporary change reversed before the final check.

### External citation screening

The [SciCiteVal replay](../eval/phase10/README.md) tests wording rules and a separate offline DeBERTa classifier. It does not evaluate the Ollama prompt. On 302 correct citations, combining the two screens sent 252 to review. Read the cited sentence in context before escalating a negation mismatch. A neutral model response leaves support unresolved. The study changes no gate decisions.

### Optional local triage

```sh
python veriloop source-audit -w examples/research-handoff --triage
python veriloop source-audit -w examples/research-handoff --nli-dir "$MODEL"
```

The first command needs only the standard library. It attaches `triage.entries` to the existing audit. Flags describe numbers, causal language, negation and direction. The screen recognizes common author-year citations, explicit reference lists, TeX citation commands and a small set of bibliographic cues. It preserves bare years and ambiguous measurements. It selects a local clause for polarity and causal wording only when one clause matches at least two distinct English content terms, covers at least half the claim terms and scores strictly above all alternatives. Otherwise it compares the full passage. These are lexical heuristics. Inspect ambiguous years, bracketed values and compound sentences manually.

The second command also runs a trusted local [DeBERTa snapshot](https://huggingface.co/cross-encoder/nli-deberta-v3-base/tree/6c749ce3425cd33b46d187e45b92bbf96ee12ec7) matching the [pinned files](../eval/phase10/model.sha256). Set MODEL to its directory. Use PyTorch and Transformers as described in the [Phase 10 replay](../eval/phase10/README.md). No downloads are requested during classification. Each registered quote and claim is passed to the classifier. The score array uses contradiction, entailment, neutral order.

* CONTRADICTION calls for urgent human review.
* NEUTRAL leaves support unresolved. Inspect the complete paper and evidence context.
* ENTAILMENT indicates model agreement. The reviewer remains responsible for the citation.
* TRUNCATED indicates more than 512 tokens. Inference is skipped to avoid silently dropping evidence.

The original decision and exit code remain in force for successful triage. Blocked audits skip inference. Missing model files, mismatched digests and changed evidence make the requested run fail. No claim ledger or manuscript is edited. See [external validation](../eval/phase11/README.md).

### Find candidate evidence in the registered source

```sh
python veriloop source-audit -w examples/research-handoff --locate
python veriloop source-audit -w "$ws" --locate --nli-dir "$MODEL"
```

The first command ranks up to three sentences in each hash-checked source using BM25. Look under `triage.entries.<id>.retrieval.matches`. Line numbers and sentence positions within lines start at one. The list uses relevance order. The `registered_line` flag indicates a shared line with the registered quote. A matching line does not imply that the candidate covers the whole quote. NO_MATCH means there was no positive lexical match. Output includes source text, so keep it private for unpublished work.

With the model enabled, the original quote retains its own NLI result. The retrieval result adds a separate prediction for candidates joined in source order and a SHA-256 digest of the joined UTF-8 excerpt. Identical excerpt and claim pairs share a model call. Neither result changes the gate or replaces the registered evidence.

Inspect the surrounding paragraphs, especially for multiple premises or exclusions. The English-oriented splitter may break on abbreviations or miss unspaced boundaries. Rankings were [evaluated on pre-segmented abstracts](../eval/phase12/README.md), with no evidence of comparable accuracy on long documents.

### Cross-sentence and paragraph context

```sh
python veriloop source-audit -w "$ws" --context sentence
python veriloop source-audit -w "$ws" --context paragraph
```

Choose one context mode or the original three-sentence `--locate` mode. Both context modes list up to six positive-scoring matches under `triage.entries.<id>.retrieval`. Inspect `line`, `end_line` and the one-based sentence number when present. Paragraph mode merges consecutive nonempty lines. Blank lines separate paragraphs. Markdown headings separate sections and are omitted. Sentence mode treats blank lines as boundaries for neighbor hints. A source without paragraph breaks can yield one large paragraph.

The `cues` field highlights contrast, limited scope and uncertainty. Inspect `adjacent_cues` for immediately preceding or following unranked text and `near_ranks` for the relevant matches. These English and Chinese expressions are hints, and lexical matching is limited on unsegmented text. Review the original, especially for implicit conditions. The output includes source text. With `--nli-dir`, only the ranked matches in document order enter the additional model prediction. Hints remain separate. Overlength input is skipped. The registered quote, audit requirements and gate decision remain unchanged.

[Full-paper replay](../eval/phase13/README.md) measured paragraph retrieval with known papers and supplied paragraph boundaries. Reconstructing paragraphs from local text and displaying hints can change the user experience and review cost.

[ASReview screening, PaperDoctor attachments and RW v1 export](SCREENING_HANDOFF.md).
