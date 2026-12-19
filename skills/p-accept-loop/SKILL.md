---
name: p-accept-loop
description: "Truth-Locked Peer-Anchored P(Accept) Calibrator & Anti-Goodhart Paper Compiler (./veriloop accept-cal). Fuses P-Accept v3.0 blind peer-anchored calibration, zero-leak sanitization, Somers' D evaluator sanity gating, and Arbuzov venue noise scaling with VeriLoop G8 numeric fact-lock, citation quarantine, PaperJury ESVR guardrails, and monotonic rollback so iterative P(Accept) climbing can never reward-hack or fabricate results."
---

# `p-accept-loop` — Truth-Locked Peer-Anchored Paper Compiler

Iterative "review → rewrite → re-review" paper loops can push predicted acceptance probability from single digits into the 90s—**but without deterministic truth locks, an LLM optimizer can trivially Goodhart the reviewer** by inflating metrics, hallucinating citations, escalating claims, or silently downgrading evaluation protocols.

This skill fuses **P-Accept v3.0**'s blind, peer-anchored calibration with **VeriLoop**'s fail-closed deterministic kernel (`./veriloop accept-cal`).

## 5-Step Truth-Locked Paper-Compiler Loop

1. **Zero-Leak Blinding & Equalization (`./veriloop accept-cal blind`)**
   - Strip venue banners/acronyms, copyrights/DOIs, award badges (`Best Paper`, `Oral`), arXiv stamps, emails, URLs, and terminal Acknowledgments/References before evaluator prompting.
   - Verify `leakage_audit.passed == true` (`0` leaks) across candidate and all $K \ge 10$ accepted peers.

2. **Pre-Flight Capability Gate & Runtime Peer-Tier Sanity (`./veriloop accept-cal sanity`)**
   - Pre-flight hard-block weak/distilled/`<30B` evaluators (`mini`, `nano`, `flash`, `haiku`, `lite`, `distill`).
   - Runtime **Somers' $D$ & Pairwise Tier Concordance ($C_{\text{tier}}$)** across known `Award > Oral > Spotlight > Poster` peers with exact permutation $p$-value: halt if $C_{\text{tier}} < 0.35$ ($\ge 6$ pairs), warn if $< 0.55$.

3. **Bayesian Prior-Odds & Arbuzov Oracle Calibration (`./veriloop accept-cal calibrate`)**
   - Map 6-aspect blind peer percentiles (`r_overall`, `r_novelty`, `r_methodology`, `r_experiments`, `r_clarity`, `r_veto_resistance`) + Plackett-Luce / bidirectional pairwise margins into calibrated conference & Oracle-deattenuated $P(\text{Accept})$ across 19 built-in venues (`ICLR`, `NeurIPS`, `ICML`, `CVPR`, `ACL`, `ISCA`, `ASPLOS`, `MICRO`, `HPCA`, `OSDI`, `SOSP`, etc.) with forward-year recency-drift adjustment (`-0.45`), fatal-flaw veto caps, and Stage-2 `>50%` Strong Accept gate.

4. **Targeted Evidence-Grounded Revision (No Fabrication Allowed)**
   - Address technical clarity, baseline framing, ablation gaps, or theoretical exposition identified by peer comparison.
   - Any new empirical claim MUST come from a real executed run committed in the claim ledger (`G1--G7`).

5. **Fail-Closed Anti-Goodhart Commit/Revert Gate (`./veriloop accept-cal guard-step`)**
   - Every climbing round MUST pass ALL 6 deterministic invariants or automatically **`REVERT_STEP`**:
     - `FROZEN_NUMBER_DRIFT` / `FROZEN_CORE_ANCHOR_BROKEN`: zero unverified decimal mutation.
     - `CITATION_DROPPED_IN_CLIMB` / `HALLUCINATED_CITATION_IN_CLIMB`: zero dropped or unverified BibTeX keys.
     - `OVERCLAIM_ESCALATION`: blocks newly injected universal superlatives (`outperforms all existing`, `proves conclusively`, `solves completely`).
     - `PROTOCOL_NONSTANDARD`: refuses $K<10$, $M<3$, disabled A/B swap, or weak evaluator shortcuts (stamped with SHA-256 `receipt_sha256`).
     - `SANITY_HALT`: refuses scores from an inverted/collapsed evaluator ($C_{\text{tier}} < 0.35$).
     - `P_ACCEPT_REGRESSION`: monotonic rollback if calibrated $P(\text{Accept})$ drops (`delta < -0.005`).

## 6. Anti-Premature-Stop Completion Rule (`./veriloop submit-gate --require-blind-accept`)

**NEVER terminate a research or paper-polishing loop based on a context-aware or trajectory review** (a reviewer that saw V1→V2→V3 progress will systematically reward relative improvement and mask cold-start veto flaws). A manuscript may be declared ready/accepted **ONLY** when `./veriloop submit-gate --tex <main.tex> --require-blind-accept ...` exits `0` (`READY_TO_SUBMIT`):
- All `\input`/`\include` sections are recursively expanded and hash-locked (`source_sha256`).
- Deterministic gates pass (`verifiable_gate`, `paper_doctor`, `audit-pdf`, `audit-figures`, `research_rigor`, `reporting_checklist --strict`, `accept-cal blind` with `0` leaks).
- Cold zero-leak blind `accept-cal calibrate` matches the exact current `source_sha256`, reaches `p_accept_single_shot >= threshold`, and has zero unresolved `major`/`critical`/`fatal` flaws.
- `PaperJury` triage ledger has `0` open `critical`/`major` blockers and `0` open `valid-fixable` items.
- Any `CONTINUE_ITERATING` (exit `2`) verdict forces another remediation iteration rather than premature stop.
