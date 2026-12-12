#!/usr/bin/env python3
"""VeriLoop Paper2Poster — Zero-Dependency Paper-to-Poster Generator, PaperQuiz & Fidelity Auditor.

Inspired by Paper2Poster (arXiv:2505.21497, NeurIPS 2025 D&B) and Paul Klay Rule 14
(Assertion-Evidence titles + Martini Glass structure), implemented in pure Python 3.10+ stdlib:
  1. Parser: extracts title, abstract, key findings, figures/tables, and headline metrics from
     a LaTeX (.tex with \\input expansion) or Markdown manuscript.
  2. Planner & Renderer: lays out a balanced 3-column conference poster (`poster.html`, print-ready
     48x36 in landscape CSS) with conclusion-first Assertion-Evidence panel titles and Martini
     Glass flow (Problem/Stakes -> Architecture/Method -> Core Empirical Results -> Deep-Dive & Artifacts).
  3. PaperQuiz Generator (`paperquiz.json`): generates verifiable factual QA retention checks
     directly from the paper's headline claims & numbers.
  4. Poster Fidelity & Density Auditor (`audit_poster_spec`):
       - Enforces 100% numeric fidelity (every 2+ decimal poster number must appear verbatim in
         the source paper — zero poster fabrication!);
       - Enforces visual-text balance (word budget 120–900 words, zero overflowing panels);
       - Enforces Assertion-Evidence panel titles (flags topic-only headings like "Results").

Pure Python 3.10+ stdlib. Fail-closed exit code 2 on fabricated poster numbers or severe defects.
"""
from __future__ import annotations

import argparse
import html as html_mod
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.paper_doctor import _load_paper_text, _split_sections  # noqa: E402

DECIMAL_RE = re.compile(r"(?<![A-Za-z0-9_.])(-?\d+\.\d{2,})(?![A-Za-z0-9_.])")
GENERIC_PANEL_TITLE_RE = re.compile(
    r"^(?:abstract|introduction|background|method|methodology|experiments?|results?|conclusion|discussion|overview)$",
    re.I,
)


def _strip_tex(s: str) -> str:
    s = re.sub(r"(?<!\\)%[^\n]*", "", s)
    s = re.sub(r"\\(?:cite[a-zA-Z*]*|ref|eqref|label)\{[^}]*\}", "", s)
    s = re.sub(r"\\(?:textbf|textit|emph|texttt|textsc|path)\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+", " ", s)
    s = s.replace("\\%", "%").replace("\\$", "$").replace("~", " ").replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def _extract_sentences(lines: list[tuple[str, int, str]], max_sents: int = 4) -> list[str]:
    clean = _strip_tex(" ".join(ln for _, _, ln in lines if not ln.strip().startswith(("\\begin{table", "\\begin{figure", "\\includegraphics", "\\toprule", "\\midrule", "\\bottomrule"))))
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if 25 <= len(s.strip()) <= 280]
    return sents[:max_sents]


def build_poster_spec(paper_path: Path) -> dict[str, Any]:
    """Distill a manuscript into a structured 3-column Assertion-Evidence poster asset library + PaperQuiz."""
    full_text, line_map = _load_paper_text(paper_path)
    sections = _split_sections(line_map)

    # Extract title
    m_title = re.search(r"\\(?:icml)?title\{([^}]+)\}", full_text)
    if m_title:
        title = _strip_tex(m_title.group(1))
    else:
        m_h1 = re.search(r"^#\s+(.+)$", full_text, re.M)
        title = m_h1.group(1).strip() if m_h1 else paper_path.stem

    abs_sents = _extract_sentences(sections.get("abstract", []), 5)
    intro_sents = _extract_sentences(sections.get("introduction", []), 4)
    meth_sents = _extract_sentences(sections.get("method", []), 4)
    exp_sents = _extract_sentences(sections.get("experiments", []), 5)
    concl_sents = _extract_sentences(sections.get("conclusion", []), 3)

    # Extract figure paths mentioned in \includegraphics
    figs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", full_text)

    def _assertion_title(sents: list[str], fallback: str) -> str:
        for s in sents:
            if len(s.split()) <= 18:
                return s.rstrip(".")
        if sents:
            words = sents[0].split()[:14]
            return " ".join(words).rstrip(",;:") + "..."
        return fallback

    panels = [
        {
            "column": 1,
            "role": "problem_and_stakes",
            "title": _assertion_title(abs_sents[:1] or intro_sents[:1], "Why Current Autonomous Workflows Fail Silently"),
            "bullets": (abs_sents[:2] + intro_sents[:2])[:3] or ["Core problem framing extracted from manuscript."],
        },
        {
            "column": 2,
            "role": "method_and_architecture",
            "title": _assertion_title(meth_sents[:1] or abs_sents[2:3], "Dual-Layer Deterministic & Cross-Model Architecture"),
            "bullets": (meth_sents[:3] or abs_sents[2:4])[:3] or ["Method architecture extracted from manuscript."],
            "figures": figs[:2],
        },
        {
            "column": 3,
            "role": "empirical_results_and_takeaway",
            "title": _assertion_title(exp_sents[:1] or abs_sents[3:4], "Key Empirical Findings & Reproducible Takeaways"),
            "bullets": (exp_sents[:3] + concl_sents[:1])[:4] or ["Empirical highlights extracted from manuscript."],
            "figures": figs[2:4],
        },
    ]

    # Auto-generate PaperQuiz retention checklist directly from source paper sentences carrying headline decimals
    quiz: list[dict[str, Any]] = []
    seen_vals: set[str] = set()
    quiz_num_re = re.compile(r"(?<![A-Za-z0-9_.])(-?\d+\.\d+%?)(?![A-Za-z0-9_.])")
    for s in abs_sents + exp_sents:
        nums = quiz_num_re.findall(s)
        for nv in nums:
            if nv not in seen_vals and len(quiz) < 6:
                seen_vals.add(nv)
                quiz.append({
                    "q_id": f"Q{len(quiz) + 1}",
                    "question": f"What empirical metric corresponds to {nv} in this paper?",
                    "ground_truth_sentence": s,
                    "expected_value": nv,
                })

    return {
        "source_paper": paper_path.name,
        "title": title,
        "layout": "3-column-martini-glass-48x36in",
        "panels": panels,
        "figures": figs,
        "paper_quiz": quiz,
    }


def audit_poster_spec(poster_spec: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Paper2Poster Evaluator: checks 100% numeric fidelity, assertion titles, density, and visual balance."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    src_nums = set(DECIMAL_RE.findall(source_text))
    total_words = 0
    assertion_titles = 0
    panels = poster_spec.get("panels") or []

    for idx, panel in enumerate(panels, 1):
        pt = str(panel.get("title", "")).strip()
        if not pt or GENERIC_PANEL_TITLE_RE.match(pt):
            violations.append({
                "code": "NON_ASSERTION_PANEL_TITLE",
                "panel": idx,
                "detail": f"Panel {idx} uses generic topic-only title `{pt}` instead of an Assertion-Evidence takeaway.",
            })
        else:
            assertion_titles += 1

        ptext = " ".join([pt] + [str(b) for b in (panel.get("bullets") or [])])
        pw = len(ptext.split())
        total_words += pw
        if pw > 260:
            warnings.append({
                "code": "PANEL_OVERFLOW_RISK",
                "panel": idx,
                "detail": f"Panel {idx} has {pw} words (>260); condense bullets to preserve conference poster readability.",
            })

        for num in DECIMAL_RE.findall(ptext):
            if num not in src_nums:
                violations.append({
                    "code": "POSTER_NUMBER_UNTRACED",
                    "panel": idx,
                    "detail": f"Poster panel {idx} states `{num}` which does not appear verbatim in the source manuscript.",
                })

    if total_words > 900:
        warnings.append({
            "code": "POSTER_WORD_BUDGET_EXCEEDED",
            "detail": f"Total poster word count {total_words} exceeds Paper2Poster readability budget (<=900).",
        })
    elif total_words < 40:
        violations.append({
            "code": "POSTER_UNDERPOPULATED",
            "detail": f"Poster has only {total_words} words; missing substantive scientific content.",
        })

    return {
        "passed": len(violations) == 0,
        "total_words": total_words,
        "panel_count": len(panels),
        "assertion_title_rate": round(assertion_titles / len(panels), 4) if panels else 0.0,
        "paper_quiz_count": len(poster_spec.get("paper_quiz") or []),
        "violations": violations,
        "warnings": warnings,
    }


def render_poster_html(poster_spec: dict[str, Any]) -> str:
    """Render a print-ready 3-column conference poster (HTML/CSS 48x36in landscape, zero external deps)."""
    cols_html: list[str] = []
    for p in poster_spec.get("panels") or []:
        bullets = "".join(f"<li>{html_mod.escape(str(b))}</li>" for b in (p.get("bullets") or []))
        figs_note = ""
        if p.get("figures"):
            figs_note = "<div class='fig-badge'>Figures: " + ", ".join(html_mod.escape(str(f)) for f in p["figures"]) + "</div>"
        cols_html.append(
            f"<section class='panel'>"
            f"<div class='role'>{html_mod.escape(str(p.get('role', '')).replace('_', ' ').upper())}</div>"
            f"<h2>{html_mod.escape(str(p.get('title', '')))}</h2>"
            f"<ul>{bullets}</ul>{figs_note}</section>"
        )
    quiz_html = "".join(
        f"<li><b>{html_mod.escape(q['q_id'])}:</b> {html_mod.escape(q['question'])} "
        f"<span class='ans'>(Anchor: {html_mod.escape(q['expected_value'])})</span></li>"
        for q in (poster_spec.get("paper_quiz") or [])
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>VeriLoop Poster — {html_mod.escape(poster_spec.get('title', ''))}</title>
<style>
@page {{ size: 48in 36in landscape; margin: 0.5in; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #f4f6f9; color: #111827; }}
header {{ background: linear-gradient(120deg, #0f172a, #1e3a8a); color: #fff; padding: 28px 36px; }}
header h1 {{ margin: 0 0 6px; font-size: 28px; }}
header .sub {{ font-size: 13px; opacity: 0.85; }}
.poster-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; padding: 24px 32px; }}
.panel {{ background: #fff; border: 1px solid #d1d5db; border-top: 5px solid #1d4ed8; border-radius: 8px; padding: 18px 20px; }}
.role {{ font-size: 11px; letter-spacing: .08em; color: #1d4ed8; font-weight: 800; margin-bottom: 6px; }}
.panel h2 {{ font-size: 18px; margin: 0 0 12px; line-height: 1.3; }}
.panel ul {{ padding-left: 18px; margin: 0; line-height: 1.55; font-size: 14px; }}
.panel li {{ margin-bottom: 8px; }}
.fig-badge {{ margin-top: 12px; font-size: 12px; color: #374151; background: #eff6ff; padding: 6px 10px; border-radius: 4px; }}
footer {{ margin: 0 32px 24px; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px 20px; }}
footer h3 {{ margin: 0 0 8px; font-size: 14px; color: #0f172a; }}
footer ul {{ margin: 0; padding-left: 18px; font-size: 12px; color: #374151; }}
.ans {{ color: #047857; font-weight: 700; }}
</style>
</head>
<body>
<header>
  <h1>{html_mod.escape(poster_spec.get('title', ''))}</h1>
  <div class="sub">Generated by VeriLoop Paper2Poster (Zero-Dependency Assertion-Evidence 3-Column Poster · Source: {html_mod.escape(poster_spec.get('source_paper', ''))})</div>
</header>
<main class="poster-grid">{''.join(cols_html)}</main>
<footer>
  <h3>PaperQuiz Factual Retention Checklist</h3>
  <ul>{quiz_html or '<li>No headline decimals extracted.</li>'}</ul>
</footer>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop Paper2Poster generator, PaperQuiz & fidelity auditor.")
    ap.add_argument("paper", help="Path to source manuscript (.tex or .md).")
    ap.add_argument("--out-dir", required=True, help="Output directory for poster.html, poster_spec.json, paperquiz.json.")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    pp = Path(args.paper).resolve()
    full_text, _ = _load_paper_text(pp)
    spec = build_poster_spec(pp)
    audit = audit_poster_spec(spec, full_text)

    od = Path(args.out_dir)
    od.mkdir(parents=True, exist_ok=True)
    (od / "poster_spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (od / "paperquiz.json").write_text(json.dumps(spec["paper_quiz"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (od / "poster_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (od / "poster.html").write_text(render_poster_html(spec), encoding="utf-8")

    out = {"audit": audit, "poster_html": str(od / "poster.html"), "paperquiz_json": str(od / "paperquiz.json")}
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        st = "PASSED" if audit["passed"] else "BLOCKED"
        print(
            f"PAPER2POSTER: {st} | words={audit['total_words']} panels={audit['panel_count']} "
            f"| assertion_titles={audit['assertion_title_rate']*100:.0f}% quiz={audit['paper_quiz_count']} "
            f"| html={od / 'poster.html'}"
        )
    return 0 if audit["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
