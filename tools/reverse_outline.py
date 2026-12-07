#!/usr/bin/env python3
"""Deterministic Reverse Outliner, PaperSpine Rationale Matrix & Voice Calibrator.

Turns signature structural-writing checks from top academic writing methodologies
into zero-dependency, deterministic, auditable verification:
  - Peng Sida (Research-Paper-Writing-Skills): One Paragraph One Message,
    Topic-Sentence Reverse Outlining, and Unanchored Pronoun Opener checks.
  - PaperSpine: Writing Rationale Matrix mapping every paragraph to its
    discourse role, topic sentence, and evidence anchors.
  - Nature-Skills & Best-Paper-Writing (60 award papers): Generic opening
    detection and trailing participial AI-habit density check (~8% award vs
    >=30% AI drafts).
  - Evidence-Locked Separation (WenyuChiou / VeriLoop): Flags quantitative
    result claims in Experiments/Results lacking Table/Figure/ref anchors.
  - Personal Voice Calibration (Academic-Research-Skills): Extracts pure
    structural cadence metrics (zero prose copying) from 1+ prior papers and
    measures structural drift against the author's own voice.

Exit codes:
  0  Clean (or non-strict report mode)
  2  Strict mode (--strict) found one or more structural errors
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

# Generic throat-clearing openings in Abstract / Introduction (EN & ZH)
GENERIC_OPENING_PATTERNS = [
    re.compile(r"^\s*in recent years\b", re.I),
    re.compile(r"\bhas\s+attracted\s+(?:increasing|growing|widespread)\s+attention\b", re.I),
    re.compile(r"\bhave\s+achieved\s+(?:remarkable|tremendous|unprecedented)\s+success\b", re.I),
    re.compile(r"\bplays?\s+(?:a\s+vital|an\s+important|a\s+crucial|a\s+key)\s+role\s+in\b", re.I),
    re.compile(r"\bhave\s+revolutionized\s+(?:the\s+field|many\s+fields|modern)\b", re.I),
    re.compile(r"^\s*(?:近年来|随着.{0,16}(?:快速发展|迅速发展|广泛应用|不断进步))"),
]

# Ambiguous/unanchored pronoun topic-sentence openers (Peng Sida rule):
# Flags bare "This is/shows/can..." or "It is/shows..." but allows "This mechanism..."
AMBIGUOUS_PRONOUN_EN_RE = re.compile(
    r"^\s*(?:This|That|It|They|These|Those)\s+"
    r"(?:is|are|was|were|has|have|had|can|could|may|might|will|would|should|"
    r"shows?|demonstrates?|indicates?|suggests?|proves?|leads?|causes?|makes?|"
    r"enables?|improves?|reduces?|achieves?|remains?|becomes?|allows?|means?)\b",
    re.I,
)
AMBIGUOUS_PRONOUN_ZH_RE = re.compile(
    r"^\s*(?:这|它|它们|这些|其)(?:表明|说明|显示|意味着|导致|使得|能够|可以|是|在)"
)

# Trailing participial AI habit (Best-Paper-Writing corpus: ~8% award vs >=30% AI)
TRAILING_PARTICIPIAL_RE = re.compile(
    r",\s+(?:making|enabling|allowing|leading\s+to|resulting\s+in|demonstrating|"
    r"highlighting|ensuring|facilitating|providing|yielding|achieving|offering|"
    r"paving\s+the\s+way|bridging|underscoring|showcasing)\b[^.!?]{3,160}[.!?]\s*$",
    re.I,
)

# Passive voice heuristic for structural voice calibration (EN)
PASSIVE_VOICE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+[a-z]+(?:ed|en|wn|ht|lt)\b",
    re.I,
)

# Quantitative result claim detectors for Results / Experiments sections
RESULT_CLAIM_RE = re.compile(
    r"(?:\b(?:outperforms?|surpasses?|beats?|improves?\s+(?:over|upon|by)|"
    r"reduces?\s+\w+(?:\s+\w+){0,3}\s+by|achieves?\s+(?:up\s+to\s+)?\d+(?:\.\d+)?%|"
    r"gains?\s+of\s+\+?\d|state-of-the-art|sota)\b|"
    r"(?:显著提升|优于基线|超越了|提升了\s*\d|降低了\s*\d))",
    re.I,
)
EVIDENCE_ANCHOR_RE = re.compile(
    r"(?:\\(?:ref|eqref|autoref|cref|Cref)\{[^}]+\}|"
    r"\b(?:Table|Tab\.|Figure|Fig\.|Section|Sec\.|Appendix|Algorithm|Alg\.)\s*[A-Z0-9]|"
    r"(?:表|图|附录)\s*[A-Z0-9一二三四五])",
    re.I,
)

SECTION_TEX_RE = re.compile(r"\\(section|subsection)\*?\{([^}]*)\}")
SECTION_MD_RE = re.compile(r"^(#{1,2})\s+(.+?)\s*$")
INPUT_TEX_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")


def _is_cjk_heavy(text: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return cjk > 0 and cjk * 2 >= max(1, latin)


def _expand_tex_inputs(path: Path, seen: set[Path] | None = None) -> str:
    """Recursively expand local \\input{...} / \\include{...} relative to main .tex."""
    seen = seen or set()
    resolved = path.resolve()
    if resolved in seen or not resolved.is_file():
        return ""
    seen.add(resolved)
    raw = resolved.read_text(encoding="utf-8", errors="ignore")
    if path.suffix.lower() != ".tex":
        return raw

    def _repl(match: re.Match[str]) -> str:
        rel = match.group(1).strip()
        cand = resolved.parent / rel
        if not cand.is_file() and not rel.endswith(".tex"):
            cand = resolved.parent / f"{rel}.tex"
        if cand.is_file():
            return "\n" + _expand_tex_inputs(cand, seen) + "\n"
        return match.group(0)

    return INPUT_TEX_RE.sub(_repl, raw)


def _clean_latex_inline(text: str) -> str:
    """Clean inline LaTeX commands while keeping readable words and anchors."""
    t = re.sub(r"(?<!\\)%.*", "", text)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    for env in (
        "table", "table*", "figure", "figure*", "tabular", "tabular*",
        "equation", "equation*", "align", "align*", "lstlisting", "verbatim",
        "algorithm", "algorithmic", "tikzpicture",
    ):
        t = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", "\n\n", t, flags=re.S)
    t = re.sub(r"\\(?:textbf|textit|emph|texttt|mathrm|text|underline)\{([^{}]*)\}", r"\1", t)
    t = re.sub(r"\\paragraph\*?\{([^}]*)\}", r"\1 ", t)
    t = re.sub(r"\\label\{[^}]*\}", "", t)
    return t


def _strip_commands_for_prose(text: str) -> str:
    t = re.sub(r"\\(?:cite[a-zA-Z*]*|ref|eqref|autoref|cref|Cref)\*?(?:\[[^\]]*\])*\{[^}]*\}", " [REF] ", text)
    t = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", t)
    t = t.replace("{", "").replace("}", "").replace("$", "")
    return re.sub(r"\s+", " ", t).strip()


def _split_sentences(para: str, is_zh: bool) -> list[str]:
    if is_zh:
        parts = re.split(r"(?<=[。！？!?])\s*", para)
        return [s.strip() for s in parts if len(s.strip()) >= 4]
    prot = para
    for abbr in (
        r"\be\.g\.", r"\bi\.e\.", r"\bet al\.",
        r"\b(?:Fig|Tab|Sec|Eq|Alg|App|vs|cf|approx|No)\.",
        r"(?<=\d)\.(?=\d)",
    ):
        prot = re.sub(abbr, lambda m: m.group(0).replace(".", "\uE000"), prot, flags=re.I)
    out: list[str] = []
    start = 0
    for m in re.finditer(r"[.!?][\"'\)\]]*(?=\s|$)", prot):
        seg = para[start:m.end()].strip()
        if seg:
            out.append(seg)
        start = m.end()
    if para[start:].strip():
        out.append(para[start:].strip())
    return out


def _word_count(text: str, is_zh: bool) -> int:
    if is_zh:
        return len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9]+", text))
    return len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", text))


def _infer_paragraph_role(section_name: str, topic_sent: str, para_idx_in_sec: int, cites: int, anchors: int) -> str:
    sec_l = section_name.lower()
    ts_l = topic_sent.lower()
    if "abstract" in sec_l:
        return "abstract_pitch"
    if "related" in sec_l or "background" in sec_l:
        return "literature_positioning"
    if "limit" in sec_l or "ethic" in sec_l or "broader" in sec_l or "impact" in sec_l:
        return "scope_or_ethics"
    if "conclu" in sec_l:
        return "conclusion_takeaway"
    if any(k in sec_l for k in ("exp", "eval", "result", "bench", "ablat", "empirical")):
        if "ablat" in ts_l or "消融" in ts_l:
            return "ablation_analysis"
        if any(k in ts_l for k in ("setup", "dataset", "metric", "baseline", "implementation", "设置", "数据集")):
            return "experimental_setup"
        return "empirical_evidence" if anchors > 0 else "result_claim"
    if any(k in sec_l for k in ("method", "approach", "arch", "system", "design", "framework", "formulat", "方法")):
        return "mechanism_design"
    if any(k in sec_l for k in ("intro", "引言")):
        if para_idx_in_sec == 1:
            return "problem_context"
        if any(k in ts_l for k in ("however", "yet", "despite", "fails", "gap", "challenge", "bottleneck", "然而", "但是", "痛点")):
            return "gap_or_tension"
        if any(k in ts_l for k in ("we propose", "we introduce", "we present", "our ", "in this paper", "本文提出")):
            return "core_contribution"
        if cites > 0:
            return "prior_credit_or_positioning"
    return "body_argument"


def extract_sections_and_paragraphs(raw_text: str, *, is_tex: bool) -> list[dict[str, Any]]:
    """Split a LaTeX or Markdown manuscript into ordered sections and paragraphs."""
    body = raw_text
    if is_tex:
        if "\\begin{document}" in body:
            body = body.split("\\begin{document}", 1)[1]
        if "\\end{document}" in body:
            body = body.split("\\end{document}", 1)[0]
        # Convert \begin{abstract}...\end{abstract} into an explicit section marker
        body = body.replace("\\begin{abstract}", "\n\n\\section*{Abstract}\n\n")
        body = body.replace("\\end{abstract}", "\n\n")
        body = _clean_latex_inline(body)

    sections: list[dict[str, Any]] = []
    current_name = "Preamble/Opening"
    current_lines: list[str] = []

    def _flush() -> None:
        chunk = "\n".join(current_lines).strip()
        if not chunk:
            return
        raw_paras = [p.strip() for p in re.split(r"\n\s*\n", chunk) if p.strip()]
        paras_out: list[dict[str, Any]] = []
        for raw_p in raw_paras:
            # Skip standalone structural directives or pure bullet lists
            if is_tex and re.match(r"^\\(?:maketitle|tableofcontents|bibliographystyle|bibliography|clearpage|newpage|appendix|input|include|vspace|hspace|noindent)\b", raw_p):
                continue
            if re.match(r"^(?:[-*•]\s+|\\begin\{(?:itemize|enumerate)\})", raw_p):
                continue
            cites = len(re.findall(r"\\cite[a-zA-Z*]*\*?(?:\[[^\]]*\])*\{[^}]+\}", raw_p))
            anchors = len(EVIDENCE_ANCHOR_RE.findall(raw_p))
            clean_p = _strip_commands_for_prose(raw_p) if is_tex else re.sub(r"\s+", " ", raw_p).strip()
            if len(clean_p) < 25:
                continue
            paras_out.append(
                {
                    "raw": raw_p,
                    "text": clean_p,
                    "cite_count": cites,
                    "anchor_count": anchors,
                }
            )
        if paras_out:
            sections.append({"section": current_name, "paragraphs": paras_out})

    for line in body.splitlines():
        if is_tex:
            m = SECTION_TEX_RE.search(line)
            if m:
                _flush()
                current_name = _strip_commands_for_prose(m.group(2)) or m.group(2).strip()
                current_lines = []
                continue
        else:
            m = SECTION_MD_RE.match(line)
            if m:
                _flush()
                current_name = m.group(2).strip()
                current_lines = []
                continue
        current_lines.append(line)
    _flush()
    return sections


def compute_voice_profile(texts: list[tuple[str, bool]]) -> dict[str, Any]:
    """Extract pure structural cadence metrics from manuscript text(s) (zero prose copying)."""
    sent_lens: list[int] = []
    para_lens: list[int] = []
    trailing_hits = 0
    passive_hits = 0
    colon_semicolon = 0
    total_cites = 0
    total_words = 0
    is_zh_votes = 0

    for raw_text, is_tex in texts:
        secs = extract_sections_and_paragraphs(raw_text, is_tex=is_tex)
        for sec in secs:
            for p in sec["paragraphs"]:
                txt = p["text"]
                zh = _is_cjk_heavy(txt)
                if zh:
                    is_zh_votes += 1
                wc = _word_count(txt, zh)
                para_lens.append(wc)
                total_words += wc
                total_cites += p["cite_count"]
                colon_semicolon += len(re.findall(r"[:;：；]", txt))
                sents = _split_sentences(txt, zh)
                for s in sents:
                    sent_lens.append(_word_count(s, zh))
                    if not zh and TRAILING_PARTICIPIAL_RE.search(s):
                        trailing_hits += 1
                    if not zh and PASSIVE_VOICE_RE.search(s):
                        passive_hits += 1

    n_sents = max(1, len(sent_lens))
    return {
        "language": "zh" if is_zh_votes > len(para_lens) / 2 else "en",
        "paragraph_count": len(para_lens),
        "sentence_count": len(sent_lens),
        "word_count": total_words,
        "mean_sentence_len": round(statistics.mean(sent_lens), 2) if sent_lens else 0.0,
        "std_sentence_len": round(statistics.pstdev(sent_lens), 2) if len(sent_lens) >= 2 else 0.0,
        "mean_paragraph_len": round(statistics.mean(para_lens), 2) if para_lens else 0.0,
        "trailing_participial_ratio": round(trailing_hits / n_sents, 4),
        "passive_sentence_ratio": round(passive_hits / n_sents, 4),
        "colon_semicolon_per_100w": round(colon_semicolon / max(1, total_words) * 100.0, 3),
        "citations_per_100w": round(total_cites / max(1, total_words) * 100.0, 3),
    }


def analyze_manuscript(
    paths: list[Path],
    *,
    voice_refs: list[Path] | None = None,
    max_para_words_en: int = 240,
    max_para_chars_zh: int = 450,
    max_trailing_participial_ratio: float = 0.18,
    min_trailing_participial_hits: int = 3,
) -> dict[str, Any]:
    """Run full reverse outline + PaperSpine rationale matrix + structural diagnostics."""
    loaded_texts: list[tuple[str, bool]] = []
    all_sections: list[dict[str, Any]] = []
    for p in paths:
        is_tex = p.suffix.lower() == ".tex"
        expanded = _expand_tex_inputs(p) if is_tex else p.read_text(encoding="utf-8", errors="ignore")
        loaded_texts.append((expanded, is_tex))
        all_sections.extend(extract_sections_and_paragraphs(expanded, is_tex=is_tex))

    outline_rows: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    total_en_sents = 0
    trailing_hits_detail: list[dict[str, Any]] = []

    for sec in all_sections:
        sec_name = sec["section"]
        sec_l = sec_name.lower()
        is_opening_sec = any(k in sec_l for k in ("abstract", "intro", "preamble", "摘要", "引言"))
        is_results_sec = any(k in sec_l for k in ("exp", "eval", "result", "bench", "ablat", "实验", "结果"))
        is_exempt_len = any(k in sec_l for k in ("abstract", "conclu", "statement", "ethic", "acknow", "摘要", "结论"))

        for idx, p in enumerate(sec["paragraphs"], 1):
            txt = p["text"]
            zh = _is_cjk_heavy(txt)
            sents = _split_sentences(txt, zh)
            topic = sents[0] if sents else txt[:140]
            wc = _word_count(txt, zh)
            role = _infer_paragraph_role(sec_name, topic, idx, p["cite_count"], p["anchor_count"])
            para_flags: list[str] = []

            # 1. Generic throat-clearing opening in Abstract / Intro
            if is_opening_sec and idx == 1:
                for pat in GENERIC_OPENING_PATTERNS:
                    m = pat.search(topic)
                    if m:
                        para_flags.append("GENERIC_OPENING_CLICHE")
                        findings.append(
                            {
                                "code": "GENERIC_OPENING_CLICHE",
                                "severity": "ERROR",
                                "section": sec_name,
                                "paragraph": idx,
                                "matched": m.group(0),
                                "topic_sentence": topic[:180],
                                "fix_hint": "Delete the generic field-level opener and start directly with the concrete problem, tension, or contribution.",
                            }
                        )
                        break

            # 2. Ambiguous / unanchored pronoun opening a paragraph (Peng Sida rule)
            if (AMBIGUOUS_PRONOUN_ZH_RE.match(topic) if zh else AMBIGUOUS_PRONOUN_EN_RE.match(topic)):
                para_flags.append("AMBIGUOUS_PRONOUN_TOPIC_OPENER")
                findings.append(
                    {
                        "code": "AMBIGUOUS_PRONOUN_TOPIC_OPENER",
                        "severity": "WARN",
                        "section": sec_name,
                        "paragraph": idx,
                        "topic_sentence": topic[:180],
                        "fix_hint": "Replace the bare pronoun opener ('This shows...' / 'It is...') with a self-contained head noun naming the exact concept or mechanism.",
                    }
                )

            # 3. Trailing participial AI habit (Best-Paper-Writing 60-paper corpus rule)
            if not zh:
                for s in sents:
                    total_en_sents += 1
                    m_tp = TRAILING_PARTICIPIAL_RE.search(s)
                    if m_tp:
                        trailing_hits_detail.append(
                            {
                                "section": sec_name,
                                "paragraph": idx,
                                "snippet": s[-120:],
                            }
                        )

            # 4. Quantitative result claim without Table/Figure/ref anchor (Evidence-Locked rule)
            if is_results_sec and p["anchor_count"] == 0 and RESULT_CLAIM_RE.search(txt):
                para_flags.append("RESULT_CLAIM_WITHOUT_ANCHOR")
                findings.append(
                    {
                        "code": "RESULT_CLAIM_WITHOUT_ANCHOR",
                        "severity": "WARN",
                        "section": sec_name,
                        "paragraph": idx,
                        "topic_sentence": topic[:180],
                        "fix_hint": "Bind quantitative result claims in Experiments/Results to an explicit Table/Figure/\\ref{...} or Appendix anchor.",
                    }
                )

            # 5. Wall-of-text paragraph outlier (One Paragraph One Message)
            limit = max_para_chars_zh if zh else max_para_words_en
            if not is_exempt_len and wc > limit:
                para_flags.append("PARAGRAPH_LENGTH_OUTLIER")
                findings.append(
                    {
                        "code": "PARAGRAPH_LENGTH_OUTLIER",
                        "severity": "WARN",
                        "section": sec_name,
                        "paragraph": idx,
                        "length": wc,
                        "limit": limit,
                        "topic_sentence": topic[:180],
                        "fix_hint": f"Split bloated paragraph ({wc} > {limit}) so each paragraph carries exactly one clear message.",
                    }
                )

            outline_rows.append(
                {
                    "section": sec_name,
                    "paragraph": idx,
                    "role": role,
                    "words_or_chars": wc,
                    "sentences": len(sents),
                    "cites": p["cite_count"],
                    "anchors": p["anchor_count"],
                    "topic_sentence": topic[:220],
                    "flags": para_flags,
                }
            )

    trailing_ratio = len(trailing_hits_detail) / max(1, total_en_sents)
    if len(trailing_hits_detail) >= min_trailing_participial_hits and trailing_ratio > max_trailing_participial_ratio:
        findings.append(
            {
                "code": "TRAILING_PARTICIPIAL_EXCESS",
                "severity": "ERROR",
                "count": len(trailing_hits_detail),
                "total_en_sentences": total_en_sents,
                "ratio": round(trailing_ratio, 4),
                "examples": trailing_hits_detail[:5],
                "fix_hint": (
                    f"Trailing participial clauses (', making/enabling/leading to...') appear in {trailing_ratio:.1%} "
                    f"of sentences ({len(trailing_hits_detail)}/{total_en_sents}); award papers average ~8%. "
                    "Convert trailing participials into direct causal or finite clauses."
                ),
            }
        )

    draft_profile = compute_voice_profile(loaded_texts)
    voice_comparison: dict[str, Any] | None = None
    if voice_refs:
        ref_texts = [
            (_expand_tex_inputs(rp) if rp.suffix.lower() == ".tex" else rp.read_text(encoding="utf-8", errors="ignore"),
             rp.suffix.lower() == ".tex")
            for rp in voice_refs
            if rp.is_file()
        ]
        if ref_texts:
            ref_profile = compute_voice_profile(ref_texts)
            drifts: list[str] = []
            if ref_profile["mean_sentence_len"] > 0:
                s_delta = abs(draft_profile["mean_sentence_len"] - ref_profile["mean_sentence_len"]) / ref_profile["mean_sentence_len"]
                if s_delta > 0.35:
                    drifts.append(
                        f"mean_sentence_len drifted {s_delta:.0%} (draft={draft_profile['mean_sentence_len']} vs author={ref_profile['mean_sentence_len']})"
                    )
            if ref_profile["mean_paragraph_len"] > 0:
                p_delta = abs(draft_profile["mean_paragraph_len"] - ref_profile["mean_paragraph_len"]) / ref_profile["mean_paragraph_len"]
                if p_delta > 0.45:
                    drifts.append(
                        f"mean_paragraph_len drifted {p_delta:.0%} (draft={draft_profile['mean_paragraph_len']} vs author={ref_profile['mean_paragraph_len']})"
                    )
            voice_comparison = {
                "reference_files": [str(r) for r in voice_refs],
                "author_profile": ref_profile,
                "draft_profile": draft_profile,
                "cadence_drifts": drifts,
            }
            if drifts:
                findings.append(
                    {
                        "code": "VOICE_CADENCE_DRIFT",
                        "severity": "WARN",
                        "drifts": drifts,
                        "fix_hint": "Adjust sentence/paragraph rhythm to align with your calibrated structural cadence profile (never copy prose).",
                    }
                )

    errors = [f for f in findings if f.get("severity") == "ERROR"]
    warns = [f for f in findings if f.get("severity") == "WARN"]
    return {
        "status": "PASSED" if not errors else "BLOCKED",
        "files": [str(p) for p in paths],
        "summary": {
            "sections": len(all_sections),
            "paragraphs": len(outline_rows),
            "errors": len(errors),
            "warnings": len(warns),
            "trailing_participial_hits": len(trailing_hits_detail),
            "trailing_participial_ratio": round(trailing_ratio, 4),
        },
        "voice_profile": draft_profile,
        "voice_calibration": voice_comparison,
        "findings": findings,
        "reverse_outline": outline_rows,
    }


def render_markdown_report(report: dict[str, Any]) -> str:
    s = report["summary"]
    vp = report["voice_profile"]
    lines = [
        "# Reverse Outline & PaperSpine Rationale Matrix",
        "",
        f"- **Status:** `{report['status']}` (`errors={s['errors']}`, `warnings={s['warnings']}`)",
        f"- **Coverage:** `{s['sections']}` sections, `{s['paragraphs']}` paragraphs, `{vp['word_count']}` words/chars",
        f"- **Cadence Profile:** mean sentence = `{vp['mean_sentence_len']}` (std `{vp['std_sentence_len']}`), mean paragraph = `{vp['mean_paragraph_len']}`, trailing participials = `{s['trailing_participial_ratio']:.1%}` (`{s['trailing_participial_hits']}` hits)",
        "",
        "## Paragraph-Level Reverse Outline",
        "",
        "| Section | ¶ | Role | Len | Refs | Cites | Topic Sentence (Sentence #1) | Flags |",
        "|---|---:|---|---:|---:|---:|---|---|",
    ]
    for row in report["reverse_outline"]:
        ts = row["topic_sentence"].replace("|", "\\|").replace("\n", " ")
        if len(ts) > 120:
            ts = ts[:117] + "..."
        flags = ", ".join(row["flags"]) if row["flags"] else "OK"
        lines.append(
            f"| {row['section']} | {row['paragraph']} | `{row['role']}` | {row['words_or_chars']} | {row['anchors']} | {row['cites']} | {ts} | `{flags}` |"
        )
    if report["findings"]:
        lines.extend(["", "## Structural & Discourse Diagnostics", ""])
        for f in report["findings"]:
            loc = f" ({f['section']} ¶{f['paragraph']})" if "section" in f else ""
            lines.append(f"- **[{f['severity']}] `{f['code']}`**{loc}: {f['fix_hint']}")
    if report.get("voice_calibration"):
        vc = report["voice_calibration"]
        ap = vc["author_profile"]
        lines.extend(
            [
                "",
                "## Personal Voice Calibration (Structural Cadence Only)",
                f"- **Author baseline:** mean sentence `{ap['mean_sentence_len']}` (std `{ap['std_sentence_len']}`), mean paragraph `{ap['mean_paragraph_len']}`, passive ratio `{ap['passive_sentence_ratio']:.1%}`, citations/100w `{ap['citations_per_100w']}`",
                f"- **Cadence drifts:** `{vc['cadence_drifts'] or ['None — within author cadence band']}`",
            ]
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Deterministic Reverse Outline, PaperSpine Rationale Matrix & Voice Calibrator"
    )
    ap.add_argument("files", nargs="+", help="Manuscript .tex or .md file(s) (expands \\input{} for .tex)")
    ap.add_argument(
        "--calibrate-voice",
        nargs="+",
        default=None,
        help="Optional prior author paper(s) (.tex/.md) for structural cadence calibration (zero prose copying)",
    )
    ap.add_argument("--out-md", default=None, help="Optional path to write Markdown Reverse Outline table")
    ap.add_argument("--out-json", default=None, help="Optional path to write structured JSON report")
    ap.add_argument("--strict", action="store_true", help="Exit 2 if any ERROR-level structural diagnostic is found")
    args = ap.parse_args(argv)

    paths = [Path(f) for f in args.files]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        print(f"ERROR: file(s) not found: {missing}", file=sys.stderr)
        return 2

    voice_refs = [Path(v) for v in args.calibrate_voice] if args.calibrate_voice else None
    rep = analyze_manuscript(paths, voice_refs=voice_refs)
    md = render_markdown_report(rep)

    if args.out_md:
        Path(args.out_md).write_text(md, encoding="utf-8")
    if args.out_json:
        Path(args.out_json).write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    s = rep["summary"]
    print(
        f"REVERSE_OUTLINE: {rep['status']} | sections={s['sections']} paras={s['paragraphs']} "
        f"| errors={s['errors']} warnings={s['warnings']} "
        f"| trailing_part={s['trailing_participial_ratio']:.1%} ({s['trailing_participial_hits']})"
    )
    if not args.out_md and not args.out_json:
        print()
        print(md)
    if args.strict and s["errors"] > 0:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
