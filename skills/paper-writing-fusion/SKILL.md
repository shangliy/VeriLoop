---
name: paper-writing-fusion
description: Unified academic paper writing router connecting writing skills (/paper-writing, /bestpaper-writing, /venue-polish, /paper-claim-audit, /rebuttal) with distilled top-ecosystem patterns (Peng Sida Reverse Outlining, PaperSpine Rationale Matrix, Nature precision prose, Personal Voice Calibration, Evidence-Locked separation, and Anti-Defensive framing) under deterministic hard gates. Use when user asks to write, restructure, reverse-outline, calibrate voice, de-AI-ify, or polish an academic manuscript (ML/CV/NLP/Systems/Nature/SSCI, EN & ZH).
argument-hint: "[manuscript-or-narrative-path] [--venue ICML|NeurIPS|ICLR|CVPR|Nature|SSCI] [--voice-ref prior1.tex]"
---

# Paper Writing Fusion: Unified Verifiable Academic Writing Pipeline

Connects common writing commands (`/paper-writing`, `/bestpaper-writing`, `/venue-polish`, `/paper-claim-audit`, `/writing-systems-papers`, `/rebuttal`) with the highest-signal patterns from leading open-source research writing suites (`Research-Paper-Writing-Skills`, `PaperSpine`, `nature-skills`, `academic-research-skills`, `academic-writing-skills`, `anti-defensive-writing-Skill`)—enforced by **deterministic zero-dependency VeriLoop gates**.

> `/paper-writing`, `/paper-claim-audit`, `/writing-systems-papers`, `/research-lit`, `/paper-figure`, `/rebuttal` and the other lifecycle commands named here belong to [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep), a separate project. Install it if you want them; the VeriLoop checks run without it.

## Quick Routing Matrix

| User Goal | Primary Workflow | Deterministic Check Command |
|---|---|---|
| End-to-end paper from narrative/experiments to PDF | `/paper-writing` + `/bestpaper-writing` | `./veriloop audit-paper` |
| Abstract / Intro / Method / Experiments in award style | `/bestpaper-writing` | `./veriloop lint-paper` |
| Structural diagnosis, topic-sentence flow, or author voice match | **Phase 1 & 3 below** | `./veriloop reverse-outline main.tex --strict` |
| Evidence-locked venue polish & de-AI-ification (EN/ZH) | `/venue-polish` (`veriloop_write`) | `./veriloop write --manifest verified_manifest.json` |
| Non-experimental synthesis / related work / position paper | `/research-lit` + Evidence Ledger | `./veriloop evidence check --ledger ...` |
| Figures (method overview / quantitative plots / Nature layout) | `/paper-figure` + PaperBanana `figure-forge` | `./veriloop audit-figures figures/*.pdf --profile ml_venue` |
| Peer-review rebuttal or post-rejection resubmission | `/rebuttal` / `/resubmit-pipeline` | `./veriloop verify-cites rebuttal.md --bib refs.bib` |

---

## Five-Phase Fused Workflow

### Gate 0: Pre-Writing Theory-Consistency & Superiority Check (No Premature Surrender)
**Before drafting a method paper:** verify that your method actually beats its strong baselines (`claims.py check` with `G4b`).
- If results are poor or fail to beat the baseline, **STOP drafting** — do **not** treat "honest disclosure of weak results" as a shortcut to finish the paper.
- Bounce back to `/research-loop` and run the **L1 (Implementation/Hyperparam Audit) → L2 (Intermediate Mechanism Verification) → L3 (Theory Revision & Re-Run)** loop (`claims.py diagnose`). If the theory is right, the experiment should work; if it still does not work after L1/L2 verification, the theory itself has a flaw that must be fixed first. Only write a negative-result/falsification paper when you have rigorously isolated and proven the exact broken theoretical assumption.

### Phase 0: Voice & Venue Calibration (Structural Only — Zero Prose Copying)
1. **Venue Style Card** (`veriloop_write/stages/s8_style_card.py` or `/paper-writing — style-ref:`): Extract section cadence, theorem density, and lexical register from target-venue exemplars.
2. **Author Personal Voice Calibration** (from `academic-research-skills`): If the author supplies 1–3 prior papers, compute a **structural cadence fingerprint** (sentence length mean/std, paragraph length, passive ratio, citation density) without copying prose:
   ```bash
   ./veriloop reverse-outline draft.tex --calibrate-voice prior_paper1.tex prior_paper2.tex
   ```

### Phase 1: Socratic Framing & PaperSpine Rationale Matrix
Before drafting prose, lock three artifacts:
1. **One-Sentence Contribution Test**: State `We show that [method] [achieves X] [under setting Y] because [mechanism Z].` If it cannot fit in one crisp sentence, narrow the framing first.
2. **Claim-Evidence & Confirmed-vs-Cited Separation** (from `Research-Paper-Writing-Skills` + `academic-writing-skills`):
   - **Confirmed Results**: Numbers traceable to your own logs (`verified_manifest.json` / `trace_numbers.py`).
   - **Cited Mechanisms**: External claims strictly attributed to verified BibTeX entries (`./veriloop verify-cites --online`). Never blend a cited mechanism into your own experimental claim.
   - For qualitative/theoretical claims, record stances & limits in `./veriloop evidence init`.
3. **PaperSpine Rationale Matrix**: Assign every planned paragraph **one message**, **one discourse role**, and its **required evidence anchor** (`Table`/`Figure`/proof/citation).

### Phase 2: Award-Grade Drafting Rules (Fused Checklist)
Apply these six non-negotiable prose rules while drafting via `/bestpaper-writing` or `/paper-write`:
1. **One Paragraph, One Message + Topic-Sentence First** (Peng Sida): Every paragraph opens with a self-contained claim sentence naming the concrete subject—never a dangling bare pronoun (*"This shows..."*, *"It is..."*, *"这表明..."*).
2. **Zero Generic Throat-Clearing** (Nature / Best-Paper): Delete *"In recent years..."*, *"has attracted increasing attention..."*, *"plays an important role..."*, *"近年来..."*. Open with the concrete problem or tension.
3. **Press Conference, Not Lab Log** (Anti-Defensive Writing): Lead Abstract and Introduction with verified strengths and headline numbers. State scope boundaries neutrally in *Limitations*—never undermine results with apologetic qualifiers (*"unfortunately"*, *"still lags behind"*, *"only achieves"*, *"遗憾的是"*).
4. **Kill AI Structural Tells** (Best-Paper 60-Paper Corpus + G10):
   - Keep trailing participial clauses (*"..., making/enabling/leading to..."*) below **18%** (award-paper norm: ~8%; AI drafts: ≥30%).
   - Zero AI clichés (*delve/tapestry/pivotal/comprehensive/leverage*, *首先/其次/此外/综上所述*), zero consecutive mechanical connectors, zero residual bullets in body prose, and natural sentence-length variance.
5. **Nature-Grade Visual & Table Clarity**: Opening sentence of every caption states the takeaway; Okabe-Ito colorblind-safe palettes (`skills/bestpaper-writing/assets/figures/bestpaper.mplstyle` or `./veriloop figure-forge`); vector PDF/SVG only.
6. **Monotonic Fact Lock**: Never alter a number, sample size, CI, or p-value during polishing (enforced by Gate G8).

### Phase 3: Deterministic Reverse-Outline & Multi-Gate Verification
Run these deterministic checks in order before any LLM review:
```bash
# 1. Reverse Outline + PaperSpine Rationale Matrix + structural diagnostics
./veriloop reverse-outline paper/main.tex --out-md paper/reverse_outline.md --strict

# 2. Best-Paper corpus prose & figure lint + 4-in-1 number/citation/figure audit
./veriloop audit-paper

# 3. Quantitative De-AI + Anti-Defensive + LaTeX compile gate (G10)
python3 veriloop_write/gates/g10_prose_and_tex.py --tex paper/main.tex --strict-anti-defensive

# 4. Compiled PDF layout, Type-3 font, anonymity & float placement audit
./veriloop audit-pdf paper/main.pdf --max-main-pages 8
```

### Phase 4: Adversarial Self-Review & Monotonic Non-Degradation Polish
1. Inspect `paper/reverse_outline.md` top-to-bottom: read ONLY the Topic Sentences column. If the story has a logical jump, orphan paragraph, or repeated claim, fix structure BEFORE polishing wording.
2. Run cross-model adversarial critique (`/kill-argument`, `/auto-paper-improvement-loop`, or `/milestone-dual-audit`).
3. Apply prose polish under **monotonic non-degradation rollback** (`veriloop_write/run_pipeline.py`): any revision that introduces a G8/G9/G10 regression is automatically reverted to the last clean checkpoint.
