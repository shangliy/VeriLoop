# External citation screening protocol

Use all 1,034 rows of [SciCiteVal](https://huggingface.co/datasets/birdie0111/SciCiteVal/tree/d0bcba167856c634237ee87afc564085ae3417b1) by Qinyue Liu, Yongxin Zhou and Cyril Labbe ([paper](https://aclanthology.org/2026.lrec-1.125/), CC BY 4.0 dataset). Collapse whitespace and use only cited content and citation context as input. Evaluate once per unique normalized pair in length batches, then restore row multiplicity. Label names and aggregate frequencies on the data card are known. Freeze predictions before reading row labels for scoring. This is procedural separation on a public labeled file, without independent custody.

Compare the frozen VeriLoop source-audit wording checks under assumed support, [cross-encoder/nli-deberta-v3-base](https://huggingface.co/cross-encoder/nli-deberta-v3-base/tree/6c749ce3425cd33b46d187e45b92bbf96ee12ec7) with non-entailment referred by argmax, and their union. No fitting, threshold selection or model calls outside this machine. Use CPU, a maximum of 512 tokens and longest-first truncation. Keep truncated rows and report their counts. Use no publication text in committed receipts.

Report referral counts separately for Correct (unwanted referral), Incorrect (manually distorted) and Unrelated (collected citations to unrelated papers). Within each class report both the per-row fraction and the unweighted mean of per-source referral fractions using normalized exact source text. Report numbers of distinct sources. No pooling into a single accuracy or inference of independent trials. Check for verbatim overlap with previous project evaluation files and disclose scope. Public pretraining overlap and paraphrase overlap cannot be ruled out. Treat results as diagnostics for manual review.

### Secondary analysis added during unlabeled inference

After counting repeated passages, before joining labels, add a paired diagnostic. Keep a passage only if it occurs exactly once in Correct and exactly once in Incorrect. For each screen report referrals of the distorted variant alone, the correct variant alone, both, or neither. This identifies whether a screen distinguishes the two inputs sharing the same passage. Matching by text does not prove a common original QASA ID. Exclude ambiguous matches from this analysis alone.

The [published description](https://aclanthology.org/2026.lrec-1.125/) states that Unrelated uses article abstracts, while the other groups use selected evidence. A screen can respond to this difference. A normalized passage is a text unit and may be shared across documents or differ within one document.

### Overlap check

[Overlap results](overlap.json) cover the 318 non-PDF, non-PNG files in the earlier eval tree and all 113 PDF text extractions from Phase 9. Neither a full citation context nor a full source passage matched after case folding and whitespace normalization. This is a substring scan of stored text, without decoding document-specific markup. It does not cover external files absent from those inputs.

## Results

The plan and model files were pinned at `0501fe3`. The paired diagnostic and scoring code were fixed at `88a05ed`. All 1,029 distinct predictions were committed at `ea0a86d` before joining the per-row annotations. Labels were present in the original TSV, so this ordering is an auditable local procedure rather than a sequestered test. All three screens are advisory. The wording simulation supplies a hypothetical positive review to isolate the existing post-review checks. The natural language inference model (NLI) sends neutral and contradictory predictions to review. Either refers a citation when at least one screen flags it.

![Citation referral rates per row and per source](referrals.png)

[Vector figure](referrals.pdf) · [Counts and rates](summary.json)

| Annotation | Wording | NLI | Either | Distinct passages | Truncated model inputs |
|---|---:|---:|---:|---:|---:|
| Correct | 158/302 | 216/302 | 252/302 | 294 | 107 |
| Manually distorted | 177/302 | 265/302 | 278/302 | 294 | 107 |
| Unrelated | 427/430 | 430/430 | 430/430 | 5 | 3 |

Adding wording checks to NLI referred 13 more distorted citations and 36 more correct ones. Among 286 unambiguous source pairs, NLI referred only the distorted member in 49 cases, only the correct member in 2, both in 203 and neither in 32. The union referred both in 239 cases. The real unrelated group contains 347 rows citing the same normalized passage. Perfect referral on those 430 rows offers little evidence about new source documents. The correct controls and unrelated cases also come from different collection processes.

[Post-hoc diagnostics](diagnostics.json) show that the first wording check to flag 121 of the 158 referred correct rows was negation mismatch. All 427 wording referrals on unrelated citations arose at the numeric check. Numeric tokens may include citation metadata. A mismatch does not establish unrelatedness. Of 216 NLI referrals on correct rows, 196 were neutral. Of 107 truncated correct rows, 100 went to review. Length, domain and truncation are confounded. These findings do not justify automatic rejection, and we made no detector changes on this data.

Run `python eval/phase10/diagnostics.py "$DATA"` to reproduce the diagnostic breakdown. During local inference, optional pandas accelerators numexpr and bottleneck reported NumPy compatibility errors and the model loader ignored a position_ids buffer. All 1,029 classifier outputs were finite, the input key set matched, and model file digests passed before and after inference.
## Replay

The [predictions](predictions.jsonl) store pair hashes, rule decisions, original token lengths and raw model scores in contradiction, entailment and neutral order. The [scoring index](labels.jsonl) is derived from SciCiteVal under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It contains normalized class names and SHA-256 identifiers in the original row order. No article text is redistributed. [Summary](summary.json) includes all counts.

Run the offline receipt tests with `python -m pytest -q tests/verifiable/test_phase10.py`. To verify the join independently, download [experiment_dataset.tsv](https://huggingface.co/datasets/birdie0111/SciCiteVal/resolve/d0bcba167856c634237ee87afc564085ae3417b1/experiment_dataset.tsv) without changing line endings. Set DATA to that file and run from the repository root.

```sh
out=$(mktemp -d)
python eval/phase10/score.py "$DATA" --save-index "$out/labels.jsonl" > "$out/summary.json"
cmp "$out/labels.jsonl" eval/phase10/labels.jsonl
cmp "$out/summary.json" eval/phase10/summary.json
```

For fresh inference set MODEL to the local directory for the revision linked above. [File digests](model.sha256) are checked before and after inference. Use Python 3.12, PyTorch 2.9.1 and Transformers 5.3.0 with the fast tokenizer. The files must already be present. Inference uses five CPU threads. Library versions and hardware can affect floating point values.

```sh
HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=5 \
  python eval/phase10/predict.py "$DATA" "$MODEL" "$out/new.jsonl"
python eval/phase10/score.py "$DATA" --receipt "$out/new.jsonl" > "$out/new-summary.json"
diff -u eval/phase10/summary.json "$out/new-summary.json"
```

To repeat the overlap scan, use a full Git checkout containing commit 0311df9, Poppler and the [Phase 9 external archive](../phase9/README.md). Run `python eval/phase10/overlap.py "$DATA"` and compare with overlap.json. The figure can be regenerated from summary.json with `python eval/phase10/plot.py` and the [optional plotting dependencies](../../tools/requirements-paperdraw.txt).
