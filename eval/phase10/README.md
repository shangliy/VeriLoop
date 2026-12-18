# External citation screening protocol

Use all 1,034 rows of [SciCiteVal](https://huggingface.co/datasets/birdie0111/SciCiteVal/tree/d0bcba167856c634237ee87afc564085ae3417b1) by Qinyue Liu, Yongxin Zhou and Cyril Labbe ([paper](https://aclanthology.org/2026.lrec-1.125/), CC BY 4.0 dataset). Collapse whitespace and use only cited content and citation context as input. Evaluate once per unique normalized pair in length batches, then restore row multiplicity. Label names and aggregate frequencies on the data card are known. Freeze predictions before reading row labels for scoring. This is procedural separation on a public labeled file, without independent custody.

Compare the frozen VeriLoop source-audit wording checks under assumed support, [cross-encoder/nli-deberta-v3-base](https://huggingface.co/cross-encoder/nli-deberta-v3-base/tree/6c749ce3425cd33b46d187e45b92bbf96ee12ec7) with non-entailment referred by argmax, and their union. No fitting, threshold selection or model calls outside this machine. Use CPU, a maximum of 512 tokens and longest-first truncation. Keep truncated rows and report their counts. Use no publication text in committed receipts.

Report referral counts separately for Correct (unwanted referral), Incorrect (manually distorted) and Unrelated (collected citations to unrelated papers). Within each class report both the per-row fraction and the unweighted mean of per-source referral fractions using normalized exact source text. Report numbers of distinct sources. No pooling into a single accuracy or inference of independent trials. Check for verbatim overlap with previous project evaluation files and disclose scope. Public pretraining overlap and paraphrase overlap cannot be ruled out. Treat results as diagnostics for manual review.

### Secondary analysis added during unlabeled inference

After counting repeated passages, before joining labels, add a paired diagnostic. Keep a passage only if it occurs exactly once in Correct and exactly once in Incorrect. For each screen report referrals of the distorted variant alone, the correct variant alone, both, or neither. This identifies whether a screen distinguishes the two inputs sharing the same passage. Matching by text does not prove a common original QASA ID. Exclude ambiguous matches from this analysis alone.

The [published description](https://aclanthology.org/2026.lrec-1.125/) states that Unrelated uses article abstracts, while the other groups use selected evidence. A screen can respond to this difference. A normalized passage is a text unit and may be shared across documents or differ within one document.

### Overlap check

[Overlap results](overlap.json) cover the 318 non-PDF, non-PNG files in the earlier eval tree and all 113 PDF text extractions from Phase 9. Neither a full citation context nor a full source passage matched after case folding and whitespace normalization. This is a substring scan of stored text, without decoding document-specific markup. It does not cover external files absent from those inputs.
