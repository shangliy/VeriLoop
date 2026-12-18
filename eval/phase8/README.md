# Natural workspace excerpt replay

Freeze the [case ranges and model digests](natural.py) before calling either model. Include all six natural v2 workspaces, with one source excerpt and one report excerpt each. No twins. No filenames, case identifiers, reviewer summaries or labels in model input. Both local models receive the Phase 7 short prompt once per case with identical generation settings, no tools or retries. Report referrals among four clean and two defective cases separately for each model, with unresolved responses listed separately.

This is retrospective. The excerpt selector saw the labels, and H02 and C01 address the same empty data problem. These are selected excerpts from previously studied workspaces, not independent unseen defects. A binary referral cannot establish that a model identified the correct cause.

Keep the original binary labels. H05 selects its breakpoint using outcomes from all observations before leave-one-out validation. The historical denominator explanation is incorrect. C05 misstates the prior-sales total. Report sensitivity to excluding H05 from the original benchmark separately.

Run `python eval/phase8/natural.py --run /tmp/natural.jsonl` with both models installed in local Ollama. Replay saved decisions with `python eval/phase8/natural.py --summary /tmp/natural.jsonl`.
