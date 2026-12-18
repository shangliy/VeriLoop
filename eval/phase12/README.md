# Finding supporting sentences in a known document

[Science claim verification data](https://github.com/allenai/scifact) from Wadden et al. Use the pinned Phase 11 archive and the public training partition, with no fitting. Exclude every development claim ID or normalized claim text and every development cited or evidence document ID or normalized full abstract. Normalize whitespace and case. Of 809 training claims, 505 have annotated evidence. This leaves 367 of 564 annotated pairs, spanning 330 claims and 241 documents. Results are descriptive. Public model training exposure and near duplicates are unknown.

## Protocol before scoring

Use the supplied abstract sentences from each known evidence document. Do not use annotated sentence indices or polarity until predictions are fixed. Compare the first three sentences, BM25 top one and BM25 top three. Rank sentences within the abstract with k1 1.2 and b 0.75, break ties in document order and exclude zero scores. Restore original order when joining. Report any annotated sentence found, complete coverage of at least one annotated rationale set (primary), and total sentences read. Report separately when every valid rationale requires multiple sentences. Repeated documents and claims are dependent.

On all pairs compare the original Phase 10 wording screen on the full abstract, single sentence and up to three retrieved sentences. With no match require review. Count referrals separately on support and contradiction, with gains and losses against the full abstract. Recommend no gate change unless support referrals decrease without reducing contradiction referrals.

For CPU inference use the first 64 pairs by ascending SHA-256 of the JSON array containing "phase12", claim ID and document ID, skipping repeated normalized claims and abstracts within the sample. This is an unstratified resource limit. Compare single and three-sentence inputs with the pinned Phase 11 classifier. Report contradiction alerts, neutral, entailment and unresolved for each annotation, plus total input tokens per arm counting reusable requests separately. No match and overlength inputs remain unresolved. Report both priority (explicit contradiction) and broad review (anything except entailment) costs as counts, without threshold tuning. This sample does not justify automated acceptance.

The raw archive contains labels. This local procedure separates inference and scoring by code and commit order. No third party enforces the separation. The online tool uses heuristic sentence splitting, while this replay uses supplied boundaries.
