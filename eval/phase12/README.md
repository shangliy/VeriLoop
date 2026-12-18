# Finding supporting sentences in a known document

[Science claim verification data](https://github.com/allenai/scifact) from Wadden et al. Use the pinned Phase 11 archive and the public training partition, with no fitting. Exclude every development claim ID or normalized claim text and every development cited or evidence document ID or normalized full abstract. Normalize whitespace and case. Of 809 training claims, 505 have annotated evidence. This leaves 367 of 564 annotated pairs, spanning 330 claims and 241 documents. Results are descriptive. Public model training exposure and near duplicates are unknown.

## Protocol before scoring

Use the supplied abstract sentences from each known evidence document. Do not use annotated sentence indices or polarity until predictions are fixed. Compare the first three sentences, BM25 top one and BM25 top three. Rank sentences within the abstract with k1 1.2 and b 0.75, break ties in document order and exclude zero scores. Restore original order when joining. Report any annotated sentence found, complete coverage of at least one annotated rationale set (primary), and total sentences read. Report separately when every valid rationale requires multiple sentences. Repeated documents and claims are dependent.

On all pairs compare the original Phase 10 wording screen on the full abstract, single sentence and up to three retrieved sentences. With no match require review. Count referrals separately on support and contradiction, with gains and losses against the full abstract. Recommend no gate change unless support referrals decrease without reducing contradiction referrals.

For CPU inference use the first 64 pairs by ascending SHA-256 of the JSON array containing "phase12", claim ID and document ID, skipping repeated normalized claims and abstracts within the sample. This is an unstratified resource limit. Compare single and three-sentence inputs with the pinned Phase 11 classifier. Report contradiction alerts, neutral, entailment and unresolved for each annotation, plus total input tokens per arm counting reusable requests separately. No match and overlength inputs remain unresolved. Report both priority (explicit contradiction) and broad review (anything except entailment) costs as counts, without threshold tuning. This sample does not justify automated acceptance.

The raw archive contains labels. This local procedure separates inference and scoring by code and commit order. No third party enforces the separation. The online tool uses heuristic sentence splitting, while this replay uses supplied boundaries.

## Results

Protocol and retrieval code were fixed at `f7e94e8`, [predictions](predictions.jsonl) at `90ad9d1`, then joined with [rationale indices and polarity](labels.json). [Summary](summary.json) · [Vector chart](retrieval.pdf)

![Retrieval coverage in all abstracts and those requiring multiple sentences](retrieval.png)

| Selection | Any annotated sentence | A complete rationale | Sentences read | Complete when multiple sentences required |
|---|---:|---:|---:|---:|
| First three | 111/367 | 103/367 | 1,101 | 3/23 |
| Highest ranked | 190/367 | 175/367 | 365 | 0/23 |
| Up to three ranked | 318/367 | 305/367 | 1,090 | 7/23 |

Two pairs had no match and remain in each denominator. At roughly the same reading cost as taking the opening sentences, ranking recovered 202 more complete sets. Of 23 pairs requiring multiple sentences, 20 yielded at least one evidence sentence but only seven contained a complete annotated set. Candidate sentences are navigation aids. They do not prove support.

### Wording screen

| Annotation | Full abstract | Single | Up to three |
|---|---:|---:|---:|
| Support sent to review | 134/253 | 50/253 | 70/253 |
| Contradiction sent to review | 75/114 | 42/114 | 53/114 |

Using three sentences added five contradiction referrals and lost 27. The net loss of 22 fails the retention criterion. Keep the registered quotation and gate intact. The [optional locator](../../docs/RESEARCH_HANDOFF.md#find-candidate-evidence-in-the-registered-source) displays separate candidates.

### Offline model sample

| Class and input | Priority | Neutral | Entailment | Unresolved | Broad review | Input tokens |
|---|---:|---:|---:|---:|---:|---:|
| Support, single | 3 | 27 | 12 | 1 | 31/43 | 2,211 |
| Support, up to three | 2 | 28 | 12 | 1 | 31/43 | 5,285 |
| Contradiction, single | 14 | 6 | 1 | 0 | 20/21 | 1,220 |
| Contradiction, up to three | 16 | 5 | 0 | 0 | 21/21 | 3,050 |

Three sentences cost 8,335 versus 3,431 input tokens, with two additional priority alerts on contradictory claims. This is a small comparison on the public training partition. The neutral queue still contains five contradictions. Do not infer a deployment advantage or use entailment as an automatic release rule.

## Replay

Set ARCHIVE to [SciFact data.tar.gz](https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz) and MODEL to the [Phase 10 snapshot](../phase10/README.md#replay). The same model runtime emitted the previously documented optional NumPy extension and position_ids warnings. The score step reconstructs the input pairs and decisions without model inference. Fresh logits can differ across platforms.

```sh
out=$(mktemp -d)
python eval/phase12/score.py "$ARCHIVE" --save "$out/labels.json" > "$out/summary.json"
cmp "$out/labels.json" eval/phase12/labels.json
cmp "$out/summary.json" eval/phase12/summary.json
HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=5 \
  python eval/phase12/predict.py "$ARCHIVE" "$MODEL" "$out/predictions.jsonl"
cmp "$out/predictions.jsonl" eval/phase12/predictions.jsonl
```

Regenerate the plot with `python eval/phase12/plot.py` and [PaperDraw dependencies](../../tools/requirements-paperdraw.txt). Run `python -m pytest -q tests/verifiable/test_phase12.py` without model files or the archive.
