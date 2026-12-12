---
name: paper-jury
description: PaperJury due-process bounded LaTeX revision (`./veriloop jury`): stable paragraph decomposition, 3-way verdict triage (valid-fixable / author-required / invalid-drop), and ESVR edit-safety guardrail chain (frozen anchors, single-paragraph edit cap, cross-section impact audit).
---

# VeriLoop PaperJury (`./veriloop jury`)

Implements bounded, due-process pre-submission manuscript revision inspired by [PaperJury](https://github.com/Spark-To-Paper-Skills/paperjury) (`arXiv:2606.16322`, MIT) in pure Python 3.10+ stdlib:

1. **Decompose (`./veriloop jury decompose paper.tex`):** Assign stable `P001..Pnnn` IDs and SHA-256 hashes so anchors never drift across edit rounds.
2. **3-Way Due-Process Triage (`./veriloop jury triage paper.tex --critiques reviews.json`):**
   - `invalid-drop`: ungrounded quote or jury-dismissed critique (recorded and closed).
   - `author-required`: demands new experiments, ablations, private data, or scientific scope judgment (NEVER fabricated; queued for author).
   - `valid-fixable`: grounded prose/clarity/overclaim fix with an explicit `close_criterion`.
3. **ESVR Edit-Safety Guardrail (`./veriloop jury audit-patch --before a.txt --after b.txt`):**
   - Blocks single-paragraph edit ratio `> 0.35`, numeric drift, citation-key drift, and broken frozen core-claim anchors (`exit code 2`), and warns when edited terms impact other manuscript sections (`NEEDS_CROSS_SECTION_AUDIT`).
