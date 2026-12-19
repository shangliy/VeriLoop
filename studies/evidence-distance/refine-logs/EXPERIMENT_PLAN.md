# Experiment plan | QASPER v0.3
Internal freeze after the Phase 13 development pilot and before computing train/test outcomes. No external registration.

## Claim map and storyline
R0 Reproduce the development intervention before proceeding. Development informed the design.
R1 Does a six-paragraph context policy improve complete retrieval over six BM25 hits on unmodified test papers? Use Phase 13 body, annotation and alternative-set matching unchanged. Report paired wins, losses and net change, all eligible and all alternatives needing multiple paragraphs. Report words and a common 500-word prefix cap (stop before overflow). Include BM25 at three and a plain adjacent baseline (anchor order, next before previous, same section, lexical refill).
R2 Does the development proximity benefit replicate? One distinct usable set of size two within one section of length at least four. Run all Phase 13 paired starts at gaps 1 and 3. Freeze ranking and tie IDs in original document order. Primary contrast is the change in context minus BM25 completion from distant to adjacent. Expect positive. Require lower paired 95% bound above zero for directional support.
R3 Does lexical competition modify proximity sensitivity? Repeat R2 after suppressing up to the first three ranked non-gold IDs in the lexical list only, preserving all paragraphs for local expansion. Report full minus reduced proximity contrast, two-sided, no directional prediction. Diagnostic oracle only. Report anchor availability before and after. Repeat R1-R3 on train as secondary check. No pooling.
## Run order and budget
R0 then R1-R3 together on CPU. No fitting or external models. Equal weight per question after averaging starts. Resample paper clusters with replacement within each analysis, 10000 percentile draws, seed 1729. Secondary intervals descriptive. No optional stopping. Stop on archive mismatch or pilot replay failure.
## Risks
Small selected subset, incomplete annotations, changed discourse, and an oracle rank intervention restrict inference to retrieval. No reader claims. Save per-question receipts, scripts and vector figures. Check deterministic replay and PDF.
