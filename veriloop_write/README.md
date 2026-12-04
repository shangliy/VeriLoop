# `veriloop_write` — Automated Top-Venue Writing & G8–G10 Hard-Gate Self-Healing Loop

Downstream of VeriLoop's **G1–G7** experiment gates, `veriloop_write` consumes an immutable, SHA-256-locked `verified_manifest.json` and runs an automated, self-healing academic drafting, polishing, citation-quarantine, figure-compliance, reporting-checklist, and LaTeX-compilation pipeline with **zero hard external Python dependencies**.

## Architecture

```text
veriloop_write/
├── config.yaml                  # Venue, template, retry limit, LLM/CLI backend, gate & notification settings
├── core.py                      # Manifest SHA-256 lock/export (VeriLoop paper_bind + AERS result.json), LLM adapter, hooks
├── export_manifest.py           # CLI: `./veriloop export-manifest` (G7 -> G8 bridge)
├── run_pipeline.py              # CLI: `./veriloop write` (full-auto | gate-outline | gate-draft + idempotent --resume)
├── stages/
│   ├── s8_exemplar_harvest.py   # OpenAlex / Semantic Scholar / arXiv 8-12 exemplar harvester (+ offline/fixture cache)
│   ├── s8_style_card.py         # Venue Style Card distillation & per-venue cache (`cache/style_cards/<venue>_<years>.md`)
│   ├── s8_figure_forge.py       # Two-stage FigureForge (8 visual modes -> figure_style_card.md -> editable WCAG SVG)
│   ├── s9_locked_draft.py       # Pass 1: Manifest-locked outline & section drafting
│   └── s9_venue_polish.py       # Pass 2: 3-in-1 `venue-polish` refinement + violations.json self-healing repair
├── gates/
│   ├── g8_fact_lock.py          # [G8] Bidirectional numeric/CI/p-value/sign-flip/polarity/cite/causal-robustness diff gate
│   ├── g9_citation_verify.py    # [G9] 4-layer citation verify (arXiv -> CrossRef/DataCite DOI -> S2 -> abstract) + quarantined.bib
│   ├── g10_prose_and_tex.py     # [G10] EN/ZH de-AIGC, invisible/homoglyph hygiene, Thomson >45w run-on, latexmk/pdflatex check
│   ├── figure_audit.py          # [Figure Gate] Stdlib PNG/JPEG/PDF/SVG DPI, border_ink clipping, aspect, Type-3, WCAG 2.2, C2PA & QA HTML
│   └── reporting_checklist.py   # [Checklist] 6 pluggable non-scoring packs (ml_venue, empirical_aer, consort, consort_ai, strobe, prisma)
├── skills/venue-polish/SKILL.md # Portable 2-stage writing skill for Claude Code / Codex / Cursor / Antigravity
└── cache/style_cards/           # Cached per-venue style cards (e.g., `sigir_2025_2026.md`)
```

## Quick Usage

```bash
# 1. Export SHA-256 manifest from a VeriLoop G7 (paper_bind.py) or AERS/StatsPAI (artifacts/result.json) workspace
./veriloop export-manifest -w ./my_study -o ./artifacts/verified_manifest.json --require-passed

# 2. Full unattended run -> Overleaf-ready `overleaf_bundle.zip` + `main.pdf` + `AUDIT_REPORT.md` + `orca_event.json`
./veriloop write \
  --manifest ./artifacts/verified_manifest.json \
  --venue SIGIR \
  --keywords "query routing, oracle headroom, conversational search" \
  --template sigir_sigconf \
  --mode full-auto \
  --max-retries 3

# 3. Human-in-the-loop Draft Quality Gate (pause after G8-G10, hand-edit any sections_v1/*.tex, then idempotently resume)
./veriloop write --manifest ./artifacts/verified_manifest.json --venue AER --template ssci_journal --mode gate-draft
./veriloop write --manifest ./artifacts/verified_manifest.json --venue AER --template ssci_journal --mode gate-draft --resume --approve-draft

# 4. Standalone hard gates (exit code 0 = PASS, exit code 2 = BLOCKED)
python3 veriloop_write/gates/g8_fact_lock.py --manifest verified_manifest.json --v0 sec_v0.tex --v1 sec_v1.tex
python3 veriloop_write/gates/g9_citation_verify.py --tex sec_v1.tex --bib refs.bib --online --quarantine-bib quarantined.bib
python3 veriloop_write/gates/g10_prose_and_tex.py --tex sec_v1.tex --compile overleaf_bundle/main.tex
./veriloop audit-figures figures/fig1.pdf --profile nature --check-anonymity
./veriloop audit-figures --palette "#0072B2" "#D55E00" "#1F2937" --role graphical
./veriloop checklist --tex overleaf_bundle/main.tex --pack ml_venue --strict
```

## Supported Templates & Profiles

- **LaTeX templates (`--template`):** `sigir_sigconf`, `acl`, `neurips`, `icml`, `ssci_journal`, `cssci_zh`, `article`
- **Figure compliance profiles (`--figure-profile`):** `ml_venue`, `nature`, `science`, `cell`, `plos`, `ssci_aer`
- **Reporting-guideline packs (`--checklist`):** `ml_venue`, `empirical_aer`, `consort`, `consort_ai`, `strobe`, `prisma`
- **LLM backends (`--provider`):** `deterministic` (offline), `claude-cli`, `codex-cli`, `gemini-cli`, `openai-compat`
