# Third-Party Attribution & Notice

**VeriLoop** is an end-to-end verifiable autonomous research pipeline combining original MIT-licensed verification infrastructure with the CC BY 4.0 **Best-Paper-Writing-Skill**.

## 1. VeriLoop Original Components (This Work)
- **Repository:** https://github.com/shangliy/VeriLoop
- **Paper:** *"VeriLoop: Deterministic Evidence Gates and Path-Isolated Cross-Model Auditing for Autonomous Research"* (`paper/main.pdf`, `paper/main_icml2027.pdf`).
- **License:** MIT License (`Copyright (c) 2026 The VeriLoop authors`).
- **Components:**
  - `veriloop` — unified zero-dependency CLI (`gate`, `claims`, `board`, `demo`, `live`, `install`, `test`, `lint-paper`, `audit-paper`, `milestone-audit`)
  - `tools/verifiable_gate.py` & `tools/install_veriloop.sh` — dual-layer hard-blocking gate engine and installer
  - `skills/research-loop/` — 5-step verifiable research loop, 38-item hostile checklist, path-only reviewer brief, and 8 stdlib-only scripts (`claims.py`, `trace_numbers.py`, `audit_code.py`, `run_audit.py`, `citation_audit.py`, `budget.py`, `run_seeds.py`, `render_board.py`)
  - `skills/verifiable-gate/` — hard-blocking verification gate skill bridging experiment and paper workflows
  - `skills/milestone-dual-audit/` — independent latest-Gemini + latest-Claude parallel milestone evaluator with SHA-256 freezing, conservative feedback merger, and prioritized next-action revision plan
  - `eval/` — controlled multi-system & ablation benchmark harness for `SciIntegrity-Bench` and `AIScientistPitfalls`
  - `examples/` (`veriloop-walkthrough/`, `mini-ml/`, `live-showcase/`), `paper/`, `docs/literature-audit.md`, `pilots/`, and `tests/verifiable/`

## 2. ARIS (`Auto-claude-code-research-in-sleep`), bundled in earlier versions
- **Repository:** https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep
- **Paper:** *"ARIS: Autonomous Research via Adversarial Multi-Agent Collaboration"*, arXiv:2605.03042 (2026).
- **Status:** versions of this repository up to and including v5.x bundled ARIS workflow skills, MCP servers, templates, helper scripts and tests. They have been removed from the current tree and remain in the Git history under their original license.
- **Still present:** `studies/decision-audit/idea-stage/IDEA_REPORT.html` was rendered with the ARIS `render-html` template.
- **License for that material:**

```text
MIT License

Copyright (c) 2026 wanshuiyin

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 3. Best-Paper-Writing-Skill (`skills/bestpaper-writing/`)
- **Integrated Repository:** https://github.com/shangliy/Best-Paper-Writing-Skill (forked from https://github.com/gulucaptain/Best-Paper-Writing-Skill)
- **License:** Creative Commons Attribution 4.0 International (**CC BY 4.0**), preserved verbatim in [skills/bestpaper-writing/LICENSE](skills/bestpaper-writing/LICENSE) and [skills/bestpaper-writing/NOTICE.md](skills/bestpaper-writing/NOTICE.md).
  - Base skill portions adapted from [Master-cai/Research-Paper-Writing-Skills](https://github.com/Master-cai/Research-Paper-Writing-Skills) (MIT License, preserved in [skills/bestpaper-writing/LICENSE-base-skill](skills/bestpaper-writing/LICENSE-base-skill)), drawing on Prof. Peng Sida's open study notes.
  - Short published-paper excerpts in `skills/bestpaper-writing/references/exemplars/` are quoted with attribution for commentary/education only (copyright remains with their respective authors; do not copy into new papers).
- **Included Components:** `skills/bestpaper-writing/` (`SKILL.md`, 60-paper references/exemplars, Okabe-Ito `assets/figures/bestpaper.mplstyle` & `plot_style.py`, `scripts/check_draft.py`, `scripts/check_figures.py`, `scripts/style_metrics.py`, `scripts/find_exemplars.py`, `scripts/intake_to_brief.py`), wired into `./veriloop lint-paper`, `./veriloop audit-paper`, `tools/skill-groups.tsv`, and `tools/install_veriloop.sh`.
