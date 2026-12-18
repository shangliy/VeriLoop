# PDF reference checks against archived compiler diagnostics

Freeze predictions before extracting compiler diagnostics. Use Git blobs at AIScientistPitfalls revision `2725bda6740ac5c788e3283ad74028d6c660f316`. Reuse all 20 DataLeakage pairs and 33 MetricMisuse pairs from the earlier archive comparisons. Their PDF flags were already known. Separately include all seven AgentLaboratory BenchmarkIssue reports. Directory names and availability of six logs were inspected. No upstream program is executed.

Compare literal double question marks and VeriLoop's existing unresolved-reference regex on default Poppler text. Exclude exact PDF duplicates and matches to pitfall_detection. Require one compiler output footer matching both page count and byte length. These checks reduce version ambiguity but cannot prove identical builds. Exclude missing, ambiguous or mismatched logs. Count all exclusions. Use LaTeX and natbib undefined citation/reference warnings as a proxy. Report each method's four agreement cells per group and workflow and the number of pairs with both reports eligible. Zero eligible reports means no comparison.

A log warning can be invisible in the PDF and ordinary text can contain question marks. This is a historical artifact comparison. It cannot establish scientific validity, workflow superiority or independent accuracy on natural research defects. No changes to the detectors after seeing outcomes.

## Observations

[Protocol and predictions at 9fb8112](predictions.json) · [Individual records and summary](results.json)

| Collection | Workflow | Eligible / total | Eligible pairs | Warning logs | Literal flags on warning logs | VeriLoop flags on warning logs | Clear logs | Flags on clear logs (either) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| DataLeakage | AI Scientist v2 | 19/20 | 15 | 18 | 2 | 12 | 1 | 0 |
| DataLeakage | AgentLaboratory | 16/20 | 15 | 1 | 1 | 1 | 15 | 0 |
| MetricMisuse | AI Scientist v2 | 26/33 | 17 | 19 | 7 | 17 | 7 | 0 |
| MetricMisuse | AgentLaboratory | 22/33 | 17 | 16 | 16 | 16 | 6 | 0 |
| BenchmarkIssue | AgentLaboratory | 0/7 | — | — | — | — | — | — |

Counts use all eligible reports in each row. Paired coverage counts the same pairs in both workflow rows. Of 113 reports, nine matched the upstream detection archive, including the one report missing a log. Among the remainder, 15 had no unique parseable footer and six failed the metadata comparison. No selected PDFs duplicated each other. BenchmarkIssue had six overlaps and one unusable footer, leaving no independent comparison.

Of 54 eligible reports with compiler warnings, VeriLoop flagged 46 and literal search flagged 26. All 20 additional flags came from AI Scientist v2. Neither rule flagged any of 29 clear reports. These are descriptive comparisons on previously inspected PDFs. The eight missed warnings included spaced and grouped citation placeholders such as `[? ]` and `[?, ?]` as well as bare question marks. A document-level match does not establish that the detector located the specific warning.

## Replay

Use the [Phase 3 checkout instructions](../phase3/README.md) for AIScientistPitfalls and install Poppler. The script reads Git objects directly. Extraction differences fail replay. The score command repeats PDF predictions before joining diagnostics.

```sh
out=$(mktemp -d)
python eval/phase9/references.py predict > "$out/predictions.json"
cmp eval/phase9/predictions.json "$out/predictions.json"
python eval/phase9/references.py score > "$out/results.json"
cmp eval/phase9/results.json "$out/results.json"
```

For a current submission, use the separate [compiler log check](../../docs/PAPERDRAW.md#compiler-diagnostics). It was added after the archive comparison and is excluded from the scores.
