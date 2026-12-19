# Literature screening and research handoff

Use [ASReview](https://github.com/asreview/asreview) to order reading, [PaperDoctor](PAPERDOCTOR.md) to inspect manuscript claims, and [RW Research Passport](https://github.com/ozrwayne/rw-research-skill/tree/d9222371749d3785e22d3d2784316f15f1914c74/skills/rw-research-passport) to hand an open question to the next research stage. These are local file exchanges. No service receives your project and no additional skills are installed.

## Prepare a candidate pool

~~~sh
dir=$(mktemp -d)
./veriloop lit-search search --query "agent experience reuse" --limit 100 > "$dir/search.json"
./veriloop screen prepare "$dir/search.json" --out "$dir/pool.csv"
~~~

Alternatively start with an object containing a results array, one title per record. Abstract, authors, year, DOI, URL and arXiv ID are optional. The pool includes a stable vl_id derived from the exported metadata. Reconcile against the original JSON. Retain the identifiers in any exported CSV. Resolve duplicate normalized titles, DOIs or URLs before export. This checks the supplied result set only. Query limits, earlier deduplication, missing databases and unpublished studies affect coverage. Check source_errors. Keep a separate search log for a systematic review.

## Screen and reconcile

Write eligibility criteria, stopping rule and reviewer protocol before screening. Import the CSV in ASReview LAB, export labeled data as CSV, and keep earlier rounds. See the [export fields](https://asreview.readthedocs.io/en/stable/lab/progress.html). Use one consolidated decision per vl_id. The bridge expects vl_id, title and asreview_label. A 1 means relevant to screening, a 0 means irrelevant, and absent or blank labels remain pending. It preserves supplied notes, timestamps and reviewer names. Treat these files as private. Disagreements need separate adjudication. A label, reviewer name or model ranking cannot certify independent review.

Reproduce a small example without network access or optional dependencies.

~~~sh
d=studies/agent-failure-memory/screening
tmp=$(mktemp -d)
./veriloop screen prepare "$d/search.json" --out "$tmp/pool.csv"
./veriloop screen reconcile "$d/search.json" --labels "$d/seeds.csv" \
  --protocol "$d/protocol.md" --origin ai --out "$tmp/ledger.json"
~~~

To rank the remaining queue, install the optional Python engine in an isolated environment and invoke the CLI with that interpreter. ASReview 3.2 was tested with Python 3.12.

~~~sh
python3.12 -m venv "$tmp/env"
"$tmp/env/bin/python" -m pip install 'asreview==3.2'
"$tmp/env/bin/python" veriloop screen reconcile "$d/search.json" --labels "$d/seeds.csv" \
  --protocol "$d/protocol.md" --origin ai --rank --out "$tmp/ranked.json"
~~~

The optional engine fits TF-IDF on title and abstract and trains naive Bayes on labeled records only. Max orders the remaining records. A nonempty queue needs both positive and negative examples to rank. Without --rank the queue keeps source order. Each round accepts a cumulative CSV. Do not silently reuse old labels after changing criteria. The output is a fresh file. Neither path assigns unseen labels or estimates recall. This is a single screening round, with no automatic stopping, full-text eligibility or study-level deduplication.

## Hand off the evidence

Read the [case assessment](../studies/agent-failure-memory/referee.md), [pending queue](../studies/agent-failure-memory/screening/round1.json) and [RW snapshot](../studies/agent-failure-memory/rw-passport.json). The [follow-up screen](../studies/agent-failure-memory/screening/round2.json) and [recovery snapshot](../studies/agent-failure-memory/rw-recovery.json) supersede the first round for the current head. The source manifest and commands are in [handoff.sh](../studies/agent-failure-memory/handoff.sh).

~~~sh
bash studies/agent-failure-memory/handoff.sh --check
~~~

For a new project, use [passport record](RESEARCH_HANDOFF.md) with optional attachments. Supply paths relative to the workspace. Explicitly repeat all materials and attachments for every new record. Use --previous for later records.

- With --screen, register the search JSON, protocol and decision CSV as materials. The bridge checks their hashes, recounts decisions and compares the pending set without rerunning the ranker.
- With --doctor, pass VeriLoop's merged review.json containing a PaperDoctor import. Register all imported check files and the UTF-8 manuscript text matching its recorded digest. For an expanded TeX file or parsed PDF, register the extracted text bytes as well. Register raw logs and code independently. Fingerprints check input correspondence only.
- Source audit, if configured, keeps its existing checks. A stale snapshot or blocked source audit prevents export. A failed manuscript review can still be handed back to design with open issues.

~~~sh
./veriloop passport export-rw -w "$ws" --project-id my-study --title 'Study title' \
  --stage review --to-stage design --out rw-passport.json
~~~

Repeat the same arguments with --check for a read-only byte comparison. Choose a new output filename for each version. To validate the schema independently, run the following from your own trusted RW checkout, using an absolute path to the exported file.

~~~sh
python skills/rw-research-passport/scripts/passport.py validate "$absolute_snapshot"
~~~

The export is a single immutable view of the latest VeriLoop record. Pointers are relative to its workspace. It contains no source file contents, but question text, paths and decisions may be private. Stable material IDs depend on path and digest. The original passport.json retains the history. The snapshot uses raw materials, proposed decisions, open unknowns and prepared handoffs. No credentials, author acceptance or release permissions are generated. Structure validation and snapshot integrity are separate from scientific verification. This integration does not import arbitrary RW histories or update them in place.
