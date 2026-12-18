# Context expansion on full papers

The 23 multi-sentence SciFact examples from Phase 12 informed this design and are development data. On those abstracts compare maximum budgets of three and six sentences. No generalization claim follows from that comparison.

## External protocol

Use all 1,005 questions on the 281 development papers in [QASPER v0.3](https://huggingface.co/datasets/allenai/qasper) by Dasigi et al. Use nonempty body paragraphs in supplied section order. Do not give the retriever answers, evidence indices, abstract, title or captions. The paper is given. Retrieval runs on a public development split, without an independent custodian. Commit the predictions before matching answers.

Compare three BM25 hits, six BM25 hits and a maximum of six paragraphs retaining the first three hits. Fill remaining places with immediate same-section neighbors, prioritizing gaps, qualification cues and anaphora, then lower ranked hits when needed. Ties use anchor rank, lexical rank and document order. Report total paragraphs and whitespace-separated words read. Equal caps do not imply equal cost. No tuning after scoring.

For each answer marked answerable, require every evidence string to map uniquely to a body paragraph after whitespace normalization, with case preserved. Drop an unmappable answer as a whole. A question qualifies with at least one nonempty valid evidence set. Report exclusions and keep no-match predictions. Primary outcome is full coverage of any valid evidence set. Also report any hit, additions and losses against six BM25 hits, and the subset where every valid answer needs multiple paragraphs. These outcomes assess navigation, not answer correctness or citation support. The CLI retrieves sentences, so this is a separate paragraph-level transfer test.
