# Verification scope

The shipped local workflow operates at **T0**. Mechanical checks and model review refer to the two audit layers. The trust levels below describe who controls the evidence.

| Level | Controls | Limits |
|---|---|---|
| T0 · local | Compare file digests, check ledger transitions, replay frozen evaluations | The same user can replace the inputs and reports. Matching a number cannot establish its meaning. |
| T1 · isolated execution, proposed | Separate worker identity, read-only inputs, preregistered entry point, signed receipts covering source, environment, inputs and outputs | A valid receipt can still describe a flawed experiment. |
| T2 · independent replay, proposed | Independent runner and credentials, pinned inputs, fresh execution and external attestations | Replication does not establish scientific validity or statistical power. |

## Local gate and export

Run from a trusted checkout with a trusted workspace.

```bash
./veriloop gate -w "$WS" --report report/report.md --logs out --scripts code --out-json audits/veriloop_gate.json
./veriloop export-manifest -w "$WS" --require-passed -o artifacts/verified_manifest.json
```

The gate requires a nonempty native claims ledger. Proposed claims can remain in an exploratory run. A mechanical pass alone does not promote them. Unsupported, refuted, killed or currently waived entries block this gate. Use a separate active ledger for the study and preserve past experiments. A user waiver is a locally recorded assertion, with no independent identity check. Only a new method digest after a revision can satisfy the freshness check. This cannot prove that a new experiment ran.

Use `--allow-missing-claims` only for diagnostics on older workspaces. It permits a missing ledger, records the skip and cannot authorize a verified export. Empty or malformed ledgers still fail. Re-run the gate for old reports that lack hashes. An explicit gate path takes precedence, then `audits/veriloop_gate.json`, `out/gate_report.json` and `gate_report.json`.

Verified export requires a supported, unwaived claim, matching manuscript, ledger and metric input hashes, and intact supporting logs. A changed input requires a new gate run. Metric source hashes detect drift but cannot establish which metric supports a sentence. Bind headline values to explicit source keys and independently check split, unit and aggregation. Treat broad numerical matches as diagnostic. The write hook is advisory.

## Studio

Keep Studio private on a trusted machine. Check the installed version for authentication and execution controls before starting the server. Treat legacy builds as capable of running commands with your privileges. Static HTML exports contain workspace data and have no access controls.

## Keyed numerical evidence

Use [evidence binding](docs/EVIDENCE_BINDING.md) with `--require-bindings` in release automation. Only PASS permits the remaining export checks to proceed. REVIEW withholds delivery pending inspection. BLOCK requires fixing the evidence or manuscript. Review the spec separately because a local writer can change the key selection, source and lock together.

## Fixed baseline replay

The [Phase 5 replay](eval/phase5/README.md) separates fitting and prediction in offline Linux namespaces and checks their output against stored prediction digests. The parent, reference files and unsigned receipts remain under one local identity. This check stays at T0 and does not authorize general training provenance claims.

The optional [detached signature](eval/phase5/README.md) binds the frozen replay receipt and worker environment manifest. The bundled public key demonstrates local consistency at T0. An independent verifier needs its own trusted key distribution and a separately controlled signer before making stronger provenance claims.

## Research handoffs and independent execution

[Source audits and revisions](docs/RESEARCH_HANDOFF.md) are local declarations. An exact quotation checks fidelity. A recorded reviewer rationale is still a human or model judgment. Configure --require-source-audit to require a current review on gate and pipeline runs. Passport status reports snapshot freshness independently of release authorization.

The [hosted replay workflow](eval/independent/README.md) separates the read-only computation job from the signing job. A namespace-local UID, a successful dry run or a bundled public key alone cannot establish a hosted identity. Verify the actual downloaded artifact against a trusted commit and workflow before citing remote execution.
