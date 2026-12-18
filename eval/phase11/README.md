# Citation triage on a second external collection

Use [SciFact](https://github.com/allenai/scifact) development claims from the [release archive](https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz). See [Wadden et al., 2020](https://aclanthology.org/2020.emnlp-main.609/). This is a public development benchmark of expert-written claims. It is not a natural citation-error study or a private test. Model training overlap is unknown.

Before inspecting individual labels, freeze both screens and protocol. All 209 annotated claim-document pairs from 188 of 300 claims enter. The other 112 have no labeled evidence document. Each pair counts once. Repeated claims and documents are dependent. No evidence retrieval is tested. Score each support or contradiction group separately, keeping all records. Check exact normalized input overlap against Phase 10.

* Compare the Phase 10 wording simulation and candidate on full abstracts. Report referrals, transitions in both directions, localization and metadata removal. Lower support referrals are useful only if contradiction referrals do not fall. Keep the primary gate unchanged regardless of outcome.
* Separately, run the Phase 10 frozen DeBERTa classifier on the concatenation of all annotated evidence sentences in document order, deduplicated by sentence index. Distinguish contradiction alerts, neutral results requiring verification and entailment. Tied scores count as neutral. Inputs over 512 tokens remain unresolved without truncation. Report all four counts for each class. Compare the number of alerts with sending both neutral and contradictory outputs to review. Do not rank full-abstract screeners against a model given annotated rationales.
* Commit predictions before joining row labels. Reject conflicting labels or missing receipts. Do not tune on this release. The local process reads a public archive containing labels. No independent custodian enforces separation.

## Decision

The localized wording screen failed the predeclared retention criterion. Keep the original gate. The [optional triage command](../../docs/RESEARCH_HANDOFF.md#optional-local-triage) supplies additional signals and never clears a required review.

| SciFact annotation | Pairs | Original referrals | Candidate referrals | Added | Removed |
|---|---:|---:|---:|---:|---:|
| Support | 138 | 69 (50.0%) | 54 (39.1%) | 2 | 17 |
| Contradiction | 71 | 52 (73.2%) | 40 (56.3%) | 0 | 12 |

The candidate localized 43 support pairs and 21 contradiction pairs. It removed citation metadata in zero pairs. Only targeted regression tests cover this behavior here. Dropping a flag cannot establish that a claim is safe. A referral also does not show that the detector found the annotated issue.

| Annotated evidence | Entailment | Neutral | Contradiction | Over length |
|---|---:|---:|---:|---:|
| Support | 44 | 87 | 7 | 0 |
| Contradiction | 3 | 25 | 43 | 0 |

Treating every non-entailment as an alert would flag 94/138 support pairs and 68/71 contradiction pairs. Reserving priority for explicit contradictions produces 7/138 and 43/71, respectively. The neutral queue includes 25 contradictions and still needs review. This model received selected rationale sentences, which users of the live command must supply themselves.

## Evidence and replay

* `004387e` fixed the procedure. `5af6921` fixed the [predictions](predictions.jsonl) before the [labels](labels.json) were joined. [Summary](summary.json) includes zero exact field matches between 562 distinct normalized inputs and 1,328 Phase 10 fields. Case and whitespace were normalized. This check cannot detect partial matches or shared papers.
* The score replay uses only the standard library. Set ARCHIVE to SciFact data.tar.gz and DATA to the [Phase 10 TSV](../phase10/README.md#replay). The scripts check both digests. The [offline tests](../../tests/verifiable/test_phase11.py) need neither file.
* To repeat inference set MODEL to the same pinned snapshot as Phase 10. The original run used the same local runtime, including the optional NumPy extension warnings and ignored position_ids buffer described there. All classifier outputs were finite. Minor numeric drift across installations is possible.

```sh
out=$(mktemp -d)
python eval/phase11/score.py "$ARCHIVE" "$DATA" --labels "$out/labels.json" > "$out/summary.json"
cmp "$out/labels.json" eval/phase11/labels.json
cmp "$out/summary.json" eval/phase11/summary.json
HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=5 \
  python eval/phase11/predict.py "$ARCHIVE" "$MODEL" "$out/predictions.jsonl"
cmp "$out/predictions.jsonl" eval/phase11/predictions.jsonl
```
