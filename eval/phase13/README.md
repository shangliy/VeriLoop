# Context expansion on full papers

The 23 multi-sentence SciFact examples from Phase 12 informed this design and are development data. On those abstracts compare maximum budgets of three and six sentences. No generalization claim follows from that comparison.

## External protocol

Use all 1,005 questions on the 281 development papers in [QASPER v0.3](https://huggingface.co/datasets/allenai/qasper) by Dasigi et al. Use nonempty body paragraphs in supplied section order. Do not give the retriever answers, evidence indices, abstract, title or captions. The paper is given. Retrieval runs on a public development split, without an independent custodian. Commit the predictions before matching answers.

Compare three BM25 hits, six BM25 hits and a maximum of six paragraphs retaining the first three hits. Fill remaining places with immediate same-section neighbors, prioritizing gaps, qualification cues and anaphora, then lower ranked hits when needed. Ties use anchor rank, lexical rank and document order. Report total paragraphs and whitespace-separated words read. Equal caps do not imply equal cost. No tuning after scoring.

For each answer marked answerable, require every evidence string to map uniquely to a body paragraph after whitespace normalization, with case preserved. Drop an unmappable answer as a whole. A question qualifies with at least one nonempty valid evidence set. Report exclusions and keep no-match predictions. Primary outcome is full coverage of any valid evidence set. Also report any hit, additions and losses against six BM25 hits, and the subset where every valid answer needs multiple paragraphs. These outcomes assess navigation, not answer correctness or citation support. The CLI retrieves sentences, so this is a separate paragraph-level transfer test.

## Observations

[Predictions](predictions.jsonl) were frozen at `a2d5aec` after protocol commit `91b91e3`. [Mapped evidence](labels.json) contains derived paragraph indices and question identifiers from [QASPER](https://huggingface.co/datasets/allenai/qasper) by Dasigi et al. under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Summary](summary.json) · [Vector figure](coverage.pdf).

![Complete retrieval and the multiple paragraph subset](coverage.png)

Of 1,764 answer annotations, 1,283 mapped completely, 269 had unmappable or ambiguous evidence, 163 were unanswerable and 49 had empty evidence. The 207 questions without a qualifying set remain outside the denominator. Alternative evidence sets are counted separately during mapping. At scoring time one complete alternative suffices for the question.

| Method | Any hit / 798 | Complete / 798 | Complete / 158 multi-paragraph | Paragraphs | Words |
|---|---:|---:|---:|---:|---:|
| BM25 top 3 | 360 | 274 | 10 | 2,372 | 234,560 |
| BM25 top 6 | 508 | 393 | 20 | 4,662 | 472,494 |
| Top 3 with context | 443 | 354 | 19 | 4,731 | 449,750 |

Prioritizing neighbors recovered 44 complete sets and lost 83 relative to ranking six paragraphs. For the multi-paragraph subset it gained seven and lost eight. Across eligible questions, six ranked paragraphs cost about twice as many words as three. The [CLI](../../docs/RESEARCH_HANDOFF.md#cross-sentence-and-paragraph-context) retains six ranked results and shows nearby qualifications separately. Those extra hints were added after scoring. They are outside the measured retrieval budget. Their usefulness to a human reviewer is unmeasured.

### Development replay

On 367 previously inspected SciFact abstract pairs the top three, top six and context methods respectively found complete sets in 305, 349 and 335 cases. Among the 23 requiring multiple sentences, these counts were 7, 17 and 14. Increasing the reading budget explains part of the improvement. These results do not establish transfer to longer papers.

## Reproduce

Set QASPER to [qasper-train-dev-v0.3.tgz](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz) and SCIFACT to the [Phase 11 archive](../phase11/README.md). Scoring uses the standard library and verifies the input hashes and frozen retrieval outputs before joining annotations. No model or network calls are needed with local archives.

```sh
out=$(mktemp -d)
python eval/phase13/predict.py "$QASPER" > "$out/predictions.jsonl"
cmp "$out/predictions.jsonl" eval/phase13/predictions.jsonl
python eval/phase13/score.py "$QASPER" "$SCIFACT" --save "$out/labels.json" > "$out/summary.json"
cmp "$out/labels.json" eval/phase13/labels.json
cmp "$out/summary.json" eval/phase13/summary.json
```

Use `python eval/phase13/plot.py` with [plotting dependencies](../../tools/requirements-paperdraw.txt). The [offline tests](../../tests/verifiable/test_phase13.py) replay the committed QASPER counts without external files.
