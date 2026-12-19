---
name: paper-doctor
description: Claim-centric 3-tier diagnostic paper audit (L1 Surface -> L2 Typed Verifiers: Code, Theory, Experiments, Security, Citations -> L3 Reproduction Plan -> Worst-Case Merge + Where/Why/How triples + Interactive HTML). Inspired by PaperDoctor (QinghongLin/paperdoctor) and powered by VeriLoop's zero-dependency fail-closed kernel.
---

# VeriLoop PaperDoctor (`./veriloop doctor`)

Evidence-grounded, claim-centric diagnosis for scientific manuscripts in progress. Combines PaperDoctor's 3-tier typed-verifier paradigm (`Where / Why / How` triples, explicit coverage checks, worst-case severity merge, non-destructive interactive HTML review) with VeriLoop's zero-dependency deterministic fail-closed verification kernel (`G1–G10`, AST anti-fabrication, signed log provenance, reverse outlining, and indirect prompt-injection defense).

## When to Use

- Before submitting a manuscript or revision, to catch **paper-vs-code mismatches** (optimizer, learning rate, batch size, layer depth), **abstract-vs-table numeric contradictions**, **missing multi-run error bars/CIs**, **unablated proposed method components**, **dangling equation references / missing theorem proofs**, and **unqualified scope overclaims**.
- To generate a self-contained **interactive HTML report** (`paper_doctor.html`) linking every finding card directly to `file:line` code snippets with local non-destructive human annotation notes.

## Turnkey Command

```bash
./veriloop doctor paper/main.tex \
  --code src/ \
  --logs out/ \
  --bib paper/refs.bib \
  --out-dir audits/doctor
```

## 3-Tier Diagnostic Pipeline

1. **Phase 1 — Claim Extraction (`check_claim.json`):**
   - Extracts explicit & implicit verifiable claims across Abstract, Intro, Method, Experiments, and Appendix (headline numbers, code/config hyperparameters, multi-run averaging claims, proposed method components, scope claims, theorem blocks, equation references) tagged with `evidence_type` (`code`, `theoretical`, `experiment`, `related_work`).
2. **Phase 2 — Typed Specialist Verifiers (Coverage Checks):**
   - `check_code.json`: Zero-dependency Python AST + `.yaml`/`.json`/`.toml` config indexer verifying paper hyperparameter/optimizer claims with exact `path/to/file:LINE` locators + VeriLoop AST anti-fabrication checks (`audit_code.py`).
   - `check_theory.json`: Verifies equation reference resolution (`\eqref`/`\ref{eq:...}`), explicit theorem/lemma assumptions, and presence of proof environments.
   - `check_exp.json`: Verifies Abstract-vs-Body/Table headline number consistency, multi-run uncertainty/CI reporting, ablation coverage of proposed method components, scope-overclaim bounding, optional raw-log tracing (`trace_numbers.py`), and emits an L3 selective reproduction `plan`.
   - Surface & Security Specialists: Runs `reverse_outline.py`, `g10_prose_and_tex.py`, `citation_audit.py`, and `scan_prompt_injection`.
3. **Phase 3 — Worst-Case Severity Merge (`review.json`) + 3-Panel HTML (`paper_doctor.html`):**
   - Aggregates worst-case severity per claim (`error > blocked > warning > unverifiable > pass`), records `grounded_locus_rate`, and exits `2` (fail-closed) on zero claims, errors or blocked findings. Strict mode also blocks warnings and unverifiable findings.

## Upstream PaperDoctor reports

When upstream check files exist, pass their directory via `--paperdoctor-reports` and choose a separate output directory. Read [the import contract](../../docs/PAPERDOCTOR.md). Check quote anchors and verdict coverage for each requested evidence type. Keep imported plans as proposals. Distinguish authored judgments from independently reproduced measurements. Report missing evidence even when local checks pass.

## Attribution

Informed by the claim-centric L1→L2→L3 typed-verifier and `Where / Why / How` interactive report architecture of [PaperDoctor](https://github.com/QinghongLin/paperdoctor), re-engineered in pure Python 3.10+ stdlib with zero external dependencies and unified with VeriLoop's fail-closed verification gates.
