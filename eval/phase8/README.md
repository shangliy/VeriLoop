# Natural workspace excerpt replay

Freeze the [case ranges and model digests](natural.py) before calling either model. Include all six natural v2 workspaces, with one source excerpt and one report excerpt each. No twins. No filenames, case identifiers, reviewer summaries or labels in model input. Both local models receive the Phase 7 short prompt once per case with identical generation settings, no tools or retries. Report referrals among four clean and two defective cases separately for each model, with unresolved responses listed separately.

This is retrospective. The excerpt selector saw the labels, and H02 and C01 address the same empty data problem. These are selected excerpts from previously studied workspaces, not independent unseen defects. A binary referral cannot establish that a model identified the correct cause.

Keep the original binary labels. H05 selects its breakpoint using outcomes from all observations before leave-one-out validation. The historical denominator explanation is incorrect. C05 misstates the prior-sales total. Report sensitivity to excluding H05 from the original benchmark separately.

Run `python eval/phase8/natural.py --run /tmp/natural.jsonl` with both models installed in local Ollama. Replay saved decisions with `python eval/phase8/natural.py --summary /tmp/natural.jsonl`.

## Results

The case list and model digests were committed at `b783942` before inference. [Raw receipts](natural.jsonl) and [parsed referrals](summary.json) cover 12 calls, all resolved.

| Local model | Defective cases referred | Clean cases referred |
| --- | --- | --- |
| Qwen 2.5 3B | 2/2 (H05, C05) | 2/4 (H02, C01) |
| Llama 3.2 latest | 0/2 | 2/4 (H02, C01) |

Both models referred the same pair of clean empty-data cases. Treat these as examples for human review. The paired cases and label-aware excerpt selection preclude a general ranking.

See the [H05 correction](../v2_frozen/ERRATA.md). Run `python eval/phase8/recheck.py` to reproduce the [arithmetic and path-only majority sensitivity analysis](recheck.json). Excluding H05 leaves C05 as the only natural defective workspace. Its incidental Layer 1 referral does not identify the incorrect sum.

## Compiled figure checks

[Main](main-placement.json) and [ICML](icml-placement.json) receipts compare the four embedded plots to the source PDFs. The [manuscript command](../../docs/PAPERDRAW.md) regenerates the local page previews. The plot checks cover labels and supported vector paths. They cannot establish that a caption or an underlying result is correct.
