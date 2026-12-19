# PaperDoctor report import

Use the [PaperDoctor workflow](https://github.com/QinghongLin/paperdoctor/tree/b44221d35b4cfd1d99baf2256ffebb1d7b45effd) to produce a reports directory, or supply reviewer-authored JSON in the same format. The optional bridge imports verdicts and preserves local diagnostics. It needs no upstream installation, API key or network access.

~~~sh
./veriloop doctor paper/main.tex --code src \
  --paperdoctor-reports papers/example/reports --out-dir audits/example --strict
~~~

- Supply check_claim.json with a nonempty results array. Use unique integer IDs, source, quote, claim and evidence_type. The quote must occur in the extracted manuscript after whitespace normalization. For PDFs check the extracted text. A normalized or implicit paraphrase needs an actual passage as its anchor.
- Provide verdicts in check_code.json for code, check_theory.json for theoretical, check_exp.json for experiment and check_prior.json for related_work. All requested types need results. Unknown or duplicate IDs, unknown statuses and changed claim text are rejected. A plan without a verdict blocks the corresponding claim. Optional check_txt.json, check_bib.json and check_vis.json contribute independent findings.
- The combined review.json and paper_doctor.html include external results. The output check files record the local pass only. The ID map separates identically numbered local and external claims. The review records input hashes for comparison, without authenticating the authors or proving that an unchanged quote still has the same meaning in a new draft. Recheck surrounding context after edits. Never run imported commands without reviewing them.
- No claims, errors, blocked verdicts and missing quotations prevent a pass. Strict mode also rejects warnings and unverifiable verdicts. Grounding measures presence of locators, not accuracy or completeness. A successful import does not invoke upstream agents or validate their judgments.

## Worked example

[Read the review](../studies/agent-failure-memory/paperdoctor/review/paper_doctor.html). This case uses six selected claims. The local study script verifies the stored outputs and recomputes table cells. Methodology and literature assessments are authored judgments. The upstream merge script was separately checked on a copy of the same files. No external reviewer receipt is implied.

~~~sh
w=studies/agent-failure-memory
python "$w/audit_paper.py"
./veriloop doctor "$w/README.md" --paperdoctor-reports "$w/paperdoctor/reports" \
  --out-dir "$w/paperdoctor/review" --strict
~~~

Expect exit 2. Four imported claims pass. One exploratory comparison needs qualification and the multiround feedback hypothesis remains unverified. The local prose checks add separate warnings. The study script is specific to this snapshot and requires review before adapting to new data.

[Hand unresolved claims back to research design with the RW passport](SCREENING_HANDOFF.md).
