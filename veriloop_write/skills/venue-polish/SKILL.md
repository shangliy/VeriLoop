---
name: venue-polish
description: Two-stage top-venue academic writing & locked-facts polishing (Style Card extraction + 3-in-1 de-AI polish under VeriLoop G8-G10 gates).
---

# Venue-Polish Skill

Two-stage evidence-locked academic writing and polishing workflow designed to run downstream of VeriLoop G1–G7 via `verified_manifest.json` and enforced by deterministic hard gates **G8**, **G9**, and **G10**.

## Stage 1: Venue Style Card Extraction (Run once per target venue)
Given 8–12 recent papers from the target venue (e.g., SIGIR / ACL / NeurIPS / ICML):
1. Do NOT draft the paper yet.
2. Output `venue_style_card.md` (cached under `veriloop_write/cache/style_cards/<venue>_<years>.md`) with:
   - **Lexical Register**: Preferred domain verbs, precise phrasing, and hedging conventions.
   - **Argumentation Cadence**: How Intro frames the gap, how Method justifies design choices, and how Experiments present ablations/negative results.
   - **Paragraph Transitions**: Semantic bridging patterns used instead of rigid connectors.
   - **Venue Anti-Patterns**: Clichés and over-claiming styles rejected by this venue's reviewers.

CLI automation:
```bash
python3 veriloop_write/stages/s8_exemplar_harvest.py --venue SIGIR --keywords "query routing, oracle headroom" --online
python3 veriloop_write/stages/s8_style_card.py --exemplars veriloop_write/cache/exemplars/sigir_2025_2026.json
```

## Stage 2: Evidence-Locked 3-in-1 Polish (Section by Section)
Inputs: `venue_style_card.md`, `verified_manifest.json`, and `section_draft_v0.tex` (plus `violations.json` on self-healing retry rounds).

### Hard Invariants (Violating ANY fails Gate G8)
- NEVER alter, round, or invent any number, confidence interval, sample size, or p-value from `verified_manifest.json`.
- NEVER escalate claim strength beyond `claim_ceiling` / `max_strength` (e.g., do not turn "suggests/indicates" into "proves/guarantees/conclusively/always/eliminates").
- NEVER add, drop, or rename `\cite{...}`, `\ref{...}`, `\label{...}`, or core section/paragraph structure (except removing entries explicitly quarantined by Gate G9).

### Three Simultaneous Refinements
1. **Academic Register Upgrade**: Replace colloquial or generic wording with crisp, venue-standard terminology matching `venue_style_card.md`.
2. **Syntax & Cadence Tightening**: Cut redundant modifiers and throat-clearing; vary sentence length (mix concise topic claims with structured analytical sentences); prefer active voice with strong verbs.
3. **De-Templatize (Zero AI-isms)**: Strip mechanical connectors ("Moreover/Furthermore/Additionally/In conclusion", "首先/其次/再次/此外/综上所述/不可否认/值得注意的是") and LLM clichés ("delve/tapestry/pivotal/underscore/realm/foster/beacon/comprehensive/leverage"); connect sentences via logical progression instead. Eliminate residual bullet lists from narrative body prose.

### Output Contract
Return ONLY the polished LaTeX section, followed by a concise `<!-- POLISH_DIFF: ... -->` comment summarizing stylistic changes.

## Hard Gate Verification & Self-Healing Loop (G8–G10)
After polishing each section, verify with deterministic hard gates (exit code `2` blocks delivery and emits `violations.json` for up to `N` automatic rewrite rounds):
```bash
# Export SHA-256 manifest from VeriLoop G7 (paper_bind.py) or AERS/StatsPAI Step 8.5 result.json
./veriloop export-manifest -w ./workspace -o ./artifacts/verified_manifest.json --require-passed

# Full automated loop (supports --mode full-auto | gate-outline | gate-draft and artifact-idempotent --resume)
./veriloop write --manifest ./artifacts/verified_manifest.json --venue SIGIR --template sigir_sigconf --mode full-auto --max-retries 3

# SSCI / CSSCI empirical paper with Draft Quality Gate + human-in-the-loop resume
./veriloop write --manifest ./artifacts/verified_manifest.json --venue AER --template ssci_journal --mode gate-draft
# (Inspect/edit any sections_v1/*.tex on disk, then resume idempotently:)
./veriloop write --manifest ./artifacts/verified_manifest.json --venue AER --template ssci_journal --mode gate-draft --resume --approve-draft

# Individual gates
python3 veriloop_write/gates/g8_fact_lock.py --manifest verified_manifest.json --v0 section_v0.tex --v1 section_v1.tex
python3 veriloop_write/gates/g9_citation_verify.py --tex section_v1.tex --bib refs.bib --online --quarantine-bib quarantined.bib
python3 veriloop_write/gates/g10_prose_and_tex.py --tex section_v1.tex --compile main.tex
./veriloop reverse-outline overleaf_bundle/main.tex --strict
./veriloop audit-figures figures/fig1.pdf --profile ml_venue --check-anonymity --qa-html figure_qa_sheet.html
./veriloop figure-forge --mode framework --title "Method Overview" --manifest ./artifacts/verified_manifest.json --out figures/fig1.svg
./veriloop checklist --tex overleaf_bundle/main.tex --pack ml_venue
./veriloop find-skill "降低中文论文 AIGC 顶刊润色" -k 5
```
