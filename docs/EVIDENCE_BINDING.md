# Evidence binding

Use a reviewed template to tie a headline number to a particular experiment and statistic. Try the [worked example](../examples/evidence-binding/evidence.json) from the repository root.

```sh
./veriloop evidence verify -w examples/evidence-binding --report report.md
ws=$(mktemp -d)
cp examples/evidence-binding/{results.csv,evidence.json} "$ws/"
./veriloop evidence derive -w "$ws" --json
./veriloop evidence bind -w "$ws"
cp examples/evidence-binding/report.md "$ws/"
./veriloop evidence coverage -w "$ws" --report report.md --json
```

The three candidate observations give 84.00% mean accuracy and a two-sided 95% Student t interval of 81.52% to 86.48%. Against 80.00%, the difference is 4.00 percentage points and the relative change is 5.00%.

## Prepare the inputs

* Use workspace-relative regular files. CSV, TSV, JSON arrays and JSONL use one record per observation with fields `experiment_id,dataset,split,metric,unit,seed,value`. Optionally add `step`. Keys including seed and step must be unique. Provide the exact step in the metric rule when the source has one. There is no automatic best or last step.
* TensorBoard files named like `events.out.tfevents.run` use scalar tags such as `veriloop/candidate/toy/test/accuracy/fraction/1`. The six components after the prefix follow the same key order. Specify the event step in the rule. Ordinary tags are ignored. The reader uses the existing scalar decoder and does not validate TFRecord CRCs.
* In version 1 of `evidence.json`, each direct metric specifies its source, five text keys, distinct seeds, operation and decimal places (0–12). Fraction inputs must lie in [0, 1]. Set `display` to `percent` to scale fractions by 100. Rounding uses half up after computation.
* Use `value` for one observation, `mean` or `median` for aggregation, `std` or `se` for sample deviation or standard error, and `ci_low` and `ci_high` for the mean's 95% Student t limits (2–31 independent seeds). Check the statistical assumptions separately.
* Comparisons take `new` and `baseline` from distinct experiments with matching context, step, seed sets and operation (value, mean or median). Use `difference` for new minus baseline, `percentage_points` for 100 times a fraction difference, `relative_change` for percent change, `cost_reduction` for its negative or `speedup` for baseline duration divided by new duration. Check metric direction and units when reviewing the spec.
* Each entry in `lines` must match one entire report line after substitution of slots such as `{{gain}}`. Leading and trailing whitespace is ignored. Use `derive --tex` for escaped percentages. LaTeX includes are expanded for verification.

## Release workflow

Review the keys and template wording before locking. `derive` previews the result. `bind` creates `evidence.lock.json` containing input hashes, selected observations, computations and display values. It refuses to overwrite an existing lock. Archive the previous workspace and bind in a fresh copy after intentional changes. Review the diff under version control.

Both `verify` and `coverage` recompute from source. Use `--json` for matching line numbers and remaining literals.

| Result | Exit | Meaning |
|---|---|---|
| PASS | 0 | Every declared occurrence matched and no additional monitored literal was found |
| REVIEW | 1 | Unbound decimal, scientific notation or percentage needs inspection |
| BLOCK | 2 | Invalid input, drift, missing or repeated line, or mismatched rendering |

The full gate enables this check when either binding file exists. Add `--require-bindings` to gate or pipeline invocations in release CI so deleting both files cannot disable the check. Keep the normal claims ledger and logs. Other hard failures override REVIEW. Both REVIEW and BLOCK withhold verified export. Export rechecks the current inputs and records the lock digest. A standalone evidence PASS covers only this check.

## Limits and regression comparison

Coverage counts slots and detected literals. Bare integers, paraphrases and rendered PDF layout need separate review. Incidental percentages can trigger REVIEW. A misleading template or fabricated input can still pass. Local hashes detect drift under the [kernel trust model](../KERNEL.md). Preserve independent run receipts for stronger provenance.

Run `python eval/compare_evidence_binding.py` to compare with broad log matching. The eight synthetic cases cover a correct value, five wrong keys, an absent value and a wrong sign. These are development regressions. They provide no independent estimate of natural defect recall.

## Recompute classification metrics before release

Place [recompute.json](../examples/classification-gate/recompute.json) in the workspace. The gate detects this file automatically. Pass `--require-recompute` to the gate or pipeline in release automation to require the file and locked evidence even after deletion. A resumed pipeline remembers this requirement. In this mode the orchestrator leaves hard failures for inspection and skips automatic model repairs.

For a workspace with an active claims ledger, use

```sh
./veriloop gate -w "$WS" --require-recompute --report report.md \
  --logs results.csv --out-json audits/veriloop_gate.json
```

To try the [two-seed example](../examples/classification-gate) without a claims ledger, use the following diagnostic command. It cannot authorize verified export.

```sh
./veriloop gate -w examples/classification-gate --require-recompute \
  --allow-missing-claims --report report.md --logs results.csv \
  --out-json /tmp/veriloop-classification.json
```

Version 1 handles one classification dataset. Use the following workflow.

1. Prepare train, validation and test CSVs with globally unique sample IDs, labels and the same input columns. Name the ID and label columns `id` and `label`. Specify the input columns in `features`, the class order in `classes` and the binary positive label in `positive` (null when unused).
2. Provide one predictions CSV for every distinct experiment, seed and optional step in the evidence rules. Each needs `id,prediction` and the exact test ID set. For AUROC include `score_<positive>`. See [metric conventions](../eval/phase4/README.md).
3. Use test fractions for every direct observation, including operands of derived statistics. Use canonical names such as `accuracy`, `f1_macro` and `auroc`. Write each source fraction rounded half up to 12 decimal places. Trailing zeros may be omitted. Keep manuscript display rounding separate. Generate the evidence lock after reviewing these records.
4. Record SHA-256 digests keyed by relative path for the three splits, each predictions file and `evidence.lock.json`. Review the config and digests against independently saved inputs. Replacing a config and all its inputs together is possible with local write access.
5. Inspect `checks.recompute` in the gate JSON. Cross-split repeated inputs produce REVIEW. Reused IDs, invalid inputs, missing or extra runs, unknown or undefined metrics, mismatched observations and changed hashes produce BLOCK. Only a complete PASS can authorize verified export. Export checks the inputs again and stamps `recompute_sha256`.

The overlap section compares exact features with training rows. It cannot establish how the model was trained or whether test data influenced tuning. Keep data provenance and selection decisions under separate review.
