# When Retrieval Metrics Disagree

[Read the eight-page manuscript](main.pdf) · [Design record](refine-logs/EXPERIMENT_PLAN.md) · [Results](results.json) · [Exploratory checks](sensitivity.json)

This is a within-paper evidence retrieval study. A positive outcome requires every paragraph of at least one mapped rationale. The outcome measures coverage only. No reader, generation or citation correctness is evaluated.

[Framework](framework.pdf) · [Editable SVG](framework.svg) · [Transitions](transitions.json) · [Revision rationale](refine-logs/REVISION.md) · [Writing workflows](../../docs/WRITING_SKILLS_CN.md)

The revision adds an exploratory paired comparison of any support against complete support, a partial-credit decision rule and a section-matched sampling control. The question IDs must align exactly with the original receipts. The original planned distance experiment remains in the appendix.

## Replay inside VeriLoop

Tested with Python 3.12.7, NumPy 2.4.6, Matplotlib 3.10.9, the [PaperDraw dependencies](../../tools/requirements-paperdraw.txt), TeX Live with newtx, BibTeX and Poppler. Figure conversion uses /usr/bin/python3 with PyGObject, Cairo, librsvg and Lato fonts on Linux. From this directory, rebuild the article offline using the bundled question records.

~~~sh
bash build.sh
sha256sum -c receipts.sha256 revision.sha256
~~~

For a full archive replay, first download [QASPER v0.3 test](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz) and [train and development](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz). Credit goes to [Dasigi et al.](https://aclanthology.org/2021.naacl-main.365/). See the [dataset card](https://huggingface.co/datasets/allenai/qasper) for licensing. The scripts verify SHA-256 before reading JSON. They overwrite generated files in this directory.

~~~sh
python ../../eval/phase13/distance.py "$TRAIN_DEV_ARCHIVE" | cmp - ../../eval/phase13/distance.json
python run.py "$TEST_ARCHIVE" "$TRAIN_DEV_ARCHIVE"
python control.py "$TEST_ARCHIVE" "$TRAIN_DEV_ARCHIVE"
bash build.sh
sha256sum -c receipts.sha256 revision.sha256
~~~

The digests cover compact records and numerical summaries. TeX and plotting tools can embed variable timestamps. The compact records contain IDs, aggregate policy outcomes and intervention counts. Checking annotation alignment or individual paragraph selections requires replaying the archives.

## Design boundaries

The pilot used development. Test and train use identical policies. Each split has its own paper-cluster bootstrap. Rank suppression and pair placement require labels and are diagnostics. The primary lower bound reaches zero, so the directional criterion fails. The first-annotation check, mixture calculation, routing diagnostic and anchor-stratified decomposition are exploratory. No external peer review or registration is implied.

Use [expand_ranked](../../tools/evidence_sentences.py) to replay a rank order independently of text order. Supply distinct zero-based indices in current coordinates. When permuting paragraphs, map original ranked IDs to their new coordinates first. The [offline checks](../../tests/verifiable/test_evidence_distance.py) cover invalid ranks, paired counts and effects.
