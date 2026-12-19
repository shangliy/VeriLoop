#!/usr/bin/env python3
r"""Hard Gate G10: Quantitative De-AI Prose Lint + LaTeX Compilation Self-Check.

Combines two deterministic verification passes:
  1. De-AI & Anti-Template Quantitative Prose Lint (EN & ZH):
     - EN AI-cliché blacklist density (delve, tapestry, pivotal, underscore, realm,
       foster, beacon, comprehensive, leverage, myriad, paradigm shift, seamless...)
     - EN consecutive mechanical sentence-opening connectors (Moreover, / Furthermore, /
       Additionally, / In conclusion, ...) and overall connector-start ratio
     - ZH mechanical cliché & enumeration blacklist (首先/其次/再次/此外/综上所述/不可否认/值得注意的是)
     - Paragraph sentence-length rhythm standard deviation (catches robotic uniform-length paragraphs)
     - Residual bullet points in narrative body prose (Markdown `- `/`• ` or `\begin{itemize}`)
  2. LaTeX Compilation Hard Check:
     - Runs `latexmk -pdf -interaction=nonstopmode` (or automatic `pdflatex` + `bibtex` fallback
       when `latexmk` is not installed)
     - Requires exit code 0, zero `Undefined reference` / `Citation ... undefined`,
       and zero severe `Overfull \hbox (>10pt)` warnings.

Exit codes:
  0  G10 PASSED
  2  G10 BLOCKED (prose lint or LaTeX compile failure)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

EN_AI_CLICHES = [
    "delve", "delves", "delving",
    "tapestry",
    "pivotal",
    "underscore", "underscores", "underscoring",
    "realm",
    "foster", "fosters", "fostering",
    "beacon",
    "comprehensive",
    "leverage", "leverages", "leveraging",
    "myriad",
    "paradigm shift",
    "seamless", "seamlessly",
    "it is worth noting",
    "it is important to note",
    "unlock the potential",
]

EN_MECHANICAL_OPENERS = [
    "moreover",
    "furthermore",
    "additionally",
    "in addition",
    "in conclusion",
    "to summarize",
    "consequently",
    "nevertheless",
    "importantly",
]

ZH_AI_CLICHES = [
    "首先",
    "其次",
    "再次",
    "此外",
    "综上所述",
    "不可否认",
    "值得注意的是",
    "总而言之",
    "显而易见",
    "毋庸置疑",
    "在当今",
    "具有重要意义",
    "不仅如此",
    "鉴于此",
    "赋能",
    "抓手",
]

ZH_MECHANICAL_OPENERS = [
    "首先",
    "其次",
    "再次",
    "此外",
    "综上所述",
    "不可否认",
    "值得注意的是",
    "总而言之",
]

EN_CLICHE_RE = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(w) for w in sorted(EN_AI_CLICHES, key=len, reverse=True)) + r")(?!\w)",
    re.I,
)
EN_OPENER_RE = re.compile(
    r"^\s*(" + "|".join(re.escape(w) for w in sorted(EN_MECHANICAL_OPENERS, key=len, reverse=True)) + r")\s*[,，]",
    re.I,
)
ZH_CLICHE_RE = re.compile(
    "(" + "|".join(re.escape(w) for w in sorted(ZH_AI_CLICHES, key=len, reverse=True)) + ")"
)
ZH_OPENER_RE = re.compile(
    r"^\s*(" + "|".join(re.escape(w) for w in sorted(ZH_MECHANICAL_OPENERS, key=len, reverse=True)) + r")[\s，,、:：]?"
)

# Anti-defensive writing patterns (inspired by anti-defensive-writing-Skill:
# flag self-undermining phrasing while preserving honest, neutral scope statements)
EN_DEFENSIVE_PHRASES = [
    "unfortunately",
    "still lags behind",
    "only achieves",
    "limited improvement",
    "modest improvement",
    "we must acknowledge that",
    "should be interpreted cautiously",
    "admittedly",
    "merely achieves",
    "although our method is simple",
    "falls short of",
    "we apologize",
]
ZH_DEFENSIVE_PHRASES = [
    "遗憾的是",
    "不幸的是",
    "仍然落后于",
    "仍落后于",
    "提升非常有限",
    "改进十分有限",
    "必须承认",
    "应谨慎解读",
    "仅仅达到了",
    "尽管我们的方法较为简单",
    "诚然存在不足",
]
DEFENSIVE_WRITING_RE = re.compile(
    r"(?:(?<!\w)(?:"
    + "|".join(re.escape(w) for w in sorted(EN_DEFENSIVE_PHRASES, key=len, reverse=True))
    + r")(?!\w)|(?:"
    + "|".join(re.escape(w) for w in sorted(ZH_DEFENSIVE_PHRASES, key=len, reverse=True))
    + r"))",
    re.I,
)
TRAILING_PARTICIPIAL_RE = re.compile(
    r",\s+(?:making|enabling|allowing|leading\s+to|resulting\s+in|demonstrating|"
    r"highlighting|ensuring|facilitating|providing|yielding|achieving|offering|"
    r"paving\s+the\s+way|bridging|underscoring|showcasing)\b[^.!?]{3,160}[.!?]\s*$",
    re.I,
)
GENERIC_OPENING_RE = re.compile(
    r"(?:^\s*in recent years\b|\bhas\s+attracted\s+(?:increasing|growing|widespread)\s+attention\b|"
    r"\bhave\s+achieved\s+(?:remarkable|tremendous|unprecedented)\s+success\b|"
    r"\bplays?\s+(?:a\s+vital|an\s+important|a\s+crucial|a\s+key)\s+role\s+in\b|"
    r"^\s*(?:近年来|随着.{0,16}(?:快速发展|迅速发展|广泛应用)))",
    re.I,
)

OVERFULL_HBOX_RE = re.compile(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)")
UNDEF_REF_RE = re.compile(
    r"(?:LaTeX Warning: Reference [`'][^'`]+['`] on page \d+ undefined|"
    r"There were undefined references|"
    r"Undefined reference)",
    re.I,
)
UNDEF_CITE_RE = re.compile(
    r"(?:LaTeX Warning: Citation [`'][^'`]+['`] on page \d+ undefined|"
    r"There were undefined citations|"
    r"Citation [`'][^'`]+['`] undefined)",
    re.I,
)
UNDEF_CTRL_RE = re.compile(r"!\s+Undefined control sequence\.[\s\S]{0,120}", re.M)
MISSING_DOLLAR_RE = re.compile(r"!\s+Missing \$ inserted\.[\s\S]{0,160}", re.M)

WORKFLOW_LEAK_RE = re.compile(
    r"(?:<!--\s*POLISH_DIFF:|verified_manifest\.json|venue_style_card\.md|\bAs an AI\b|"
    r"\b(?:the\s+)?supplied\s+(?:results|numbers|data|manifest)\b|"
    r"\bthe\s+provided\s+(?:numbers|manifest|draft)\b|"
    r"\[(?:TODO|TBD|INSERT[^\]]*)\]|\\todo\{)",
    re.I,
)
EM_DASH_RE = re.compile(r"(?:—|---)")
INVISIBLE_CHAR_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
# Cyrillic look-alikes (а, е, о, р, с, х, у, і) mixed inside Latin words (AERS provenance_scrub)
HOMOGLYPH_MIX_RE = re.compile(r"(?:[A-Za-z][\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0456\u0410\u0415\u041e\u0420\u0421\u0425]|[\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0456\u0410\u0415\u041e\u0420\u0421\u0425][A-Za-z])")


def _strip_latex_for_prose(tex: str) -> str:
    """Strip comments, non-prose environments (tables/figures/equations), and LaTeX markup."""
    text = re.sub(r"(?<!\\)%.*", "", tex)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    # Remove preamble if full document
    if "\\begin{document}" in text:
        text = text.split("\\begin{document}", 1)[1]
    if "\\end{document}" in text:
        text = text.split("\\end{document}", 1)[0]
    for env in ("table", "table*", "figure", "figure*", "tabular", "equation", "equation*", "align", "align*", "lstlisting", "verbatim", "algorithm", "algorithmic"):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", "\n\n", text, flags=re.S)
    text = re.sub(r"\\(?:section|subsection|subsubsection|paragraph|maketitle|title|author|date|bibliography|bibliographystyle|label|ref|eqref|cite[a-zA-Z*]*)\*?(?:\[[^\]]*\])*\{[^}]*\}", " ", text)
    text = re.sub(r"\\(?:begin|end)\{abstract\}", "\n\n", text)
    text = re.sub(r"\\(?:textbf|textit|emph|texttt|mathrm|text)\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", text)
    text = text.replace("{", "").replace("}", "").replace("$", "")
    return text


def _is_cjk_heavy(text: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return cjk > 0 and cjk * 2 >= max(1, latin)


def _split_paragraphs(prose: str) -> list[str]:
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", prose)]
    return [p for p in paras if len(p) >= 20]


def _split_sentences(para: str, is_zh: bool) -> list[str]:
    if is_zh:
        parts = re.split(r"(?<=[。！？!?])\s*", para)
        return [s.strip() for s in parts if len(s.strip()) >= 4]
    prot = para
    for abbr in (r"\be\.g\.", r"\bi\.e\.", r"\bet al\.", r"\b(?:Fig|Tab|Sec|Eq|vs|cf|approx)\.", r"(?<=\d)\.(?=\d)"):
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


def _sentence_length(sent: str, is_zh: bool) -> int:
    if is_zh:
        return len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9]+", sent))
    return len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", sent))


def lint_prose(
    tex_text: str,
    *,
    en_max_cliche_hits: int = 0,
    en_max_cliche_per_100w: float = 0.5,
    en_max_connector_start_ratio: float = 0.20,
    en_max_consecutive_connectors: int = 1,
    zh_max_cliche_hits: int = 0,
    zh_max_consecutive_connectors: int = 1,
    min_sentence_len_std_en: float = 2.5,
    min_sentence_len_std_zh: float = 4.0,
    min_sentences_for_variance: int = 4,
    max_sentence_words_en: int = 45,
    max_em_dashes: int = 2,
    forbid_prose_bullets: bool = True,
    forbid_workflow_leaks: bool = True,
    forbid_invisible_or_homoglyphs: bool = True,
    strict_anti_defensive: bool = False,
    strict_structure: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run quantitative de-AI prose lint and return (violations, metrics)."""
    violations: list[dict[str, Any]] = []

    if forbid_invisible_or_homoglyphs:
        inv_hits = INVISIBLE_CHAR_RE.findall(tex_text)
        homo_hits = HOMOGLYPH_MIX_RE.findall(tex_text)
        if inv_hits or homo_hits:
            violations.append(
                {
                    "gate": "G10",
                    "code": "INVISIBLE_OR_HOMOGLYPH_CHAR",
                    "severity": "ERROR",
                    "line": None,
                    "offending": {"invisible_count": len(inv_hits), "homoglyph_count": len(homo_hits)},
                    "message": (
                        f"Detected invisible Unicode ({len(inv_hits)}) or mixed-script homoglyph ({len(homo_hits)}) "
                        "character(s) in manuscript text."
                    ),
                    "fix_hint": "Scrub zero-width/bidi characters and replace Cyrillic look-alikes with ASCII Latin letters.",
                }
            )

    # 1. Residual bullet points & workflow trace leaks in raw body text (excluding preamble & comments)
    body_raw = tex_text.split("\\begin{document}", 1)[1] if "\\begin{document}" in tex_text else tex_text
    if "\\end{document}" in body_raw:
        body_raw = body_raw.split("\\end{document}", 1)[0]

    if forbid_workflow_leaks:
        for lineno, ln in enumerate(body_raw.splitlines(), 1):
            if ln.strip().startswith("%"):
                continue
            lm = WORKFLOW_LEAK_RE.search(ln)
            if lm:
                violations.append(
                    {
                        "gate": "G10",
                        "code": "WORKFLOW_TRACE_LEAK",
                        "severity": "ERROR",
                        "line": lineno,
                        "offending": lm.group(0),
                        "message": f"Workflow/draft artifact leaked into camera-ready text on line {lineno}: {lm.group(0)!r}.",
                        "fix_hint": "Remove internal comments, TODO placeholders, or references to manifest/pipeline files.",
                    }
                )

    if forbid_prose_bullets:
        for lineno, ln in enumerate(body_raw.splitlines(), 1):
            stripped = ln.strip()
            if stripped.startswith("%"):
                continue
            if re.match(r"^(?:[-*•]\s+\S|\\begin\{itemize\}|\\begin\{enumerate\})", stripped):
                violations.append(
                    {
                        "gate": "G10",
                        "code": "PROSE_BULLET_RESIDUAL",
                        "severity": "ERROR",
                        "line": lineno,
                        "offending": stripped[:80],
                        "message": f"Residual bullet/list construct found in narrative prose on line {lineno}: {stripped[:60]!r}.",
                        "fix_hint": "Convert bullet points into cohesive academic prose paragraphs with semantic transitions.",
                    }
                )
                break  # report once per section cleanly

    prose = _strip_latex_for_prose(tex_text)
    is_zh = _is_cjk_heavy(prose)
    paragraphs = _split_paragraphs(prose)
    all_sentences: list[str] = []
    para_stds: list[float] = []

    # 2. Blacklist checks (EN and ZH)
    en_words = re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", prose)
    en_cliche_hits = [m.group(1) for m in EN_CLICHE_RE.finditer(prose)]
    en_cliche_per_100w = (len(en_cliche_hits) / max(1, len(en_words))) * 100.0
    if len(en_cliche_hits) > en_max_cliche_hits or en_cliche_per_100w > en_max_cliche_per_100w:
        violations.append(
            {
                "gate": "G10",
                "code": "EN_AI_CLICHE_OVERUSE",
                "severity": "ERROR",
                "line": None,
                "offending": sorted(set(h.lower() for h in en_cliche_hits)),
                "message": (
                    f"English AI cliché hits={len(en_cliche_hits)} ({en_cliche_per_100w:.2f}/100w) "
                    f"exceed limit (max_hits={en_max_cliche_hits}, max_density={en_max_cliche_per_100w}/100w): "
                    f"{sorted(set(h.lower() for h in en_cliche_hits))}."
                ),
                "fix_hint": "Replace LLM clichés (delve/tapestry/pivotal/comprehensive/leverage/...) with crisp domain verbs.",
            }
        )

    zh_cliche_hits = [m.group(1) for m in ZH_CLICHE_RE.finditer(prose)]
    if len(zh_cliche_hits) > zh_max_cliche_hits:
        violations.append(
            {
                "gate": "G10",
                "code": "ZH_AI_CLICHE_OVERUSE",
                "severity": "ERROR",
                "line": None,
                "offending": sorted(set(zh_cliche_hits)),
                "message": (
                    f"Chinese mechanical/AI cliché hits={len(zh_cliche_hits)} exceed limit "
                    f"({zh_max_cliche_hits}): {sorted(set(zh_cliche_hits))}."
                ),
                "fix_hint": "Remove mechanical enumeration ('首先/其次/再次/此外/综上所述/不可否认/值得注意的是') and bridge logically.",
            }
        )

    # 3. Consecutive mechanical sentence-opening connectors & paragraph sentence-length std
    opener_hits = 0
    max_consec_openers = 0
    for pidx, para in enumerate(paragraphs, 1):
        sents = _split_sentences(para, is_zh=is_zh)
        all_sentences.extend(sents)
        consec = 0
        for s in sents:
            if not is_zh and max_sentence_words_en > 0:
                sw_len = _sentence_length(s, is_zh=False)
                if sw_len > max_sentence_words_en:
                    violations.append(
                        {
                            "gate": "G10",
                            "code": "RUN_ON_SENTENCE",
                            "severity": "ERROR",
                            "line": None,
                            "offending": {"paragraph_index": pidx, "words": sw_len, "snippet": s[:120]},
                            "message": f"Paragraph {pidx} has an overlong sentence ({sw_len} words > {max_sentence_words_en}; Thomson §4.3).",
                            "fix_hint": "Split the long sentence at a logical clause boundary to aim for 15-25 words.",
                        }
                    )
            matched_opener = bool(ZH_OPENER_RE.match(s) if is_zh else EN_OPENER_RE.match(s))
            if matched_opener:
                opener_hits += 1
                consec += 1
                max_consec_openers = max(max_consec_openers, consec)
            else:
                consec = 0

        if len(sents) >= min_sentences_for_variance:
            lens = [_sentence_length(s, is_zh=is_zh) for s in sents]
            std = statistics.pstdev(lens)
            para_stds.append(round(std, 3))
            min_std = min_sentence_len_std_zh if is_zh else min_sentence_len_std_en
            if std < min_std:
                violations.append(
                    {
                        "gate": "G10",
                        "code": "LOW_SENTENCE_LENGTH_VARIANCE",
                        "severity": "ERROR",
                        "line": None,
                        "offending": {"paragraph_index": pidx, "lengths": lens, "std": round(std, 3)},
                        "message": (
                            f"Paragraph {pidx} has monotonous sentence lengths (lengths={lens}, std={std:.2f} < {min_std:.2f})."
                        ),
                        "fix_hint": "Vary sentence cadence by mixing concise topic claims with longer analytical sentences.",
                    }
                )

    opener_ratio = opener_hits / max(1, len(all_sentences))
    consec_limit = zh_max_consecutive_connectors if is_zh else en_max_consecutive_connectors
    if max_consec_openers > consec_limit:
        violations.append(
            {
                "gate": "G10",
                "code": "CONSECUTIVE_MECHANICAL_CONNECTORS",
                "severity": "ERROR",
                "line": None,
                "offending": max_consec_openers,
                "message": (
                    f"Detected {max_consec_openers} consecutive sentences starting with mechanical connectors "
                    f"(limit={consec_limit})."
                ),
                "fix_hint": "Delete consecutive 'Moreover,/Furthermore,/Additionally,' or '首先/其次/此外' openers and connect via logical subject progression.",
            }
        )
    if not is_zh and opener_hits >= 2 and len(all_sentences) >= 3 and opener_ratio > en_max_connector_start_ratio:
        violations.append(
            {
                "gate": "G10",
                "code": "MECHANICAL_CONNECTOR_RATIO_HIGH",
                "severity": "ERROR",
                "line": None,
                "offending": round(opener_ratio, 3),
                "message": (
                    f"Mechanical connector sentence-start ratio {opener_ratio:.2%} exceeds "
                    f"{en_max_connector_start_ratio:.0%} ({opener_hits}/{len(all_sentences)} sentences)."
                ),
                "fix_hint": "Reduce sentence-initial transitional adverbs and use noun-phrase or causal bridging.",
            }
        )

    em_dash_count = len(EM_DASH_RE.findall(prose))
    if em_dash_count > max_em_dashes:
        violations.append(
            {
                "gate": "G10",
                "code": "EM_DASH_OVERUSE",
                "severity": "ERROR",
                "line": None,
                "offending": em_dash_count,
                "message": f"Em-dash count ({em_dash_count}) exceeds limit ({max_em_dashes}); excessive em-dashes are a strong LLM prose tell.",
                "fix_hint": "Replace parenthetical em-dashes with commas, parentheses, or separate sentences.",
            }
        )

    defensive_hits = [m.group(0) for m in DEFENSIVE_WRITING_RE.finditer(prose)]
    if strict_anti_defensive and defensive_hits:
        violations.append(
            {
                "gate": "G10",
                "code": "DEFENSIVE_SELF_UNDERMINING",
                "severity": "ERROR",
                "line": None,
                "offending": sorted(set(h.lower() for h in defensive_hits)),
                "message": (
                    f"Detected {len(defensive_hits)} defensive/self-undermining academic phrase(s): "
                    f"{sorted(set(h.lower() for h in defensive_hits))}."
                ),
                "fix_hint": "State scope boundaries neutrally and factually without self-undermining qualifiers ('unfortunately', 'still lags behind', '遗憾的是').",
            }
        )

    trailing_participial_hits = (
        sum(1 for s in all_sentences if TRAILING_PARTICIPIAL_RE.search(s)) if not is_zh else 0
    )
    trailing_participial_ratio = trailing_participial_hits / max(1, len(all_sentences))
    generic_opening_hits = (
        sum(1 for p in paragraphs[:2] if GENERIC_OPENING_RE.search(p)) if paragraphs else 0
    )
    if strict_structure:
        if generic_opening_hits > 0:
            violations.append(
                {
                    "gate": "G10",
                    "code": "GENERIC_OPENING_CLICHE",
                    "severity": "ERROR",
                    "line": None,
                    "offending": generic_opening_hits,
                    "message": f"Detected {generic_opening_hits} generic throat-clearing opening sentence(s) in leading paragraphs.",
                    "fix_hint": "Delete generic openings ('In recent years...', 'has attracted increasing attention', '近年来') and lead with the concrete problem or contribution.",
                }
            )
        if trailing_participial_hits >= 3 and trailing_participial_ratio > 0.18:
            violations.append(
                {
                    "gate": "G10",
                    "code": "TRAILING_PARTICIPIAL_EXCESS",
                    "severity": "ERROR",
                    "line": None,
                    "offending": round(trailing_participial_ratio, 3),
                    "message": (
                        f"Trailing participial clause ratio {trailing_participial_ratio:.1%} "
                        f"({trailing_participial_hits}/{len(all_sentences)}) exceeds 18% (award-paper norm ~8%)."
                    ),
                    "fix_hint": "Replace trailing ', making/enabling/leading to...' clauses with direct causal or finite clauses.",
                }
            )

    metrics = {
        "language": "zh" if is_zh else "en",
        "word_count": len(en_words),
        "paragraph_count": len(paragraphs),
        "sentence_count": len(all_sentences),
        "en_cliche_hits": len(en_cliche_hits),
        "en_cliche_per_100w": round(en_cliche_per_100w, 3),
        "zh_cliche_hits": len(zh_cliche_hits),
        "defensive_writing_hits": len(defensive_hits),
        "defensive_writing_phrases": sorted(set(h.lower() for h in defensive_hits)),
        "trailing_participial_hits": trailing_participial_hits,
        "trailing_participial_ratio": round(trailing_participial_ratio, 4),
        "generic_opening_hits": generic_opening_hits,
        "em_dash_count": em_dash_count,
        "mechanical_opener_ratio": round(opener_ratio, 3),
        "max_consecutive_openers": max_consec_openers,
        "paragraph_sentence_len_stds": para_stds,
    }
    return violations, metrics


def parse_latex_log(log_text: str, *, max_overfull_hbox_pt: float = 10.0) -> list[dict[str, Any]]:
    """Parse LaTeX compiler log/stdout for undefined refs/citations and severe Overfull \\hbox."""
    violations: list[dict[str, Any]] = []

    undef_refs = UNDEF_REF_RE.findall(log_text)
    if undef_refs:
        violations.append(
            {
                "gate": "G10",
                "code": "LATEX_UNDEFINED_REFERENCE",
                "severity": "ERROR",
                "line": None,
                "offending": undef_refs[:5],
                "message": f"LaTeX log reports undefined reference(s): {undef_refs[:3]}.",
                "fix_hint": "Ensure every \\ref{...} matches a defined \\label{...}.",
            }
        )

    undef_cites = UNDEF_CITE_RE.findall(log_text)
    if undef_cites:
        violations.append(
            {
                "gate": "G10",
                "code": "LATEX_UNDEFINED_CITATION",
                "severity": "ERROR",
                "line": None,
                "offending": undef_cites[:5],
                "message": f"LaTeX log reports undefined citation(s): {undef_cites[:3]}.",
                "fix_hint": "Ensure every \\cite{...} exists in the active .bib file and run BibTeX.",
            }
        )

    severe_overfull = [
        float(m.group(1))
        for m in OVERFULL_HBOX_RE.finditer(log_text)
        if float(m.group(1)) > max_overfull_hbox_pt
    ]
    if severe_overfull:
        violations.append(
            {
                "gate": "G10",
                "code": "LATEX_SEVERE_OVERFULL_HBOX",
                "severity": "ERROR",
                "line": None,
                "offending": severe_overfull[:10],
                "message": (
                    f"LaTeX reported {len(severe_overfull)} severe Overfull \\hbox warning(s) "
                    f">{max_overfull_hbox_pt}pt (max={max(severe_overfull):.2f}pt)."
                ),
                "fix_hint": "Wrap long inline expressions/URLs or tighten table column widths so lines fit within margins.",
            }
        )

    undef_ctrl = UNDEF_CTRL_RE.findall(log_text)
    if undef_ctrl:
        violations.append(
            {
                "gate": "G10",
                "code": "LATEX_UNDEFINED_CONTROL_SEQ",
                "severity": "ERROR",
                "line": None,
                "offending": undef_ctrl[0].strip()[:140],
                "message": "LaTeX log reports an undefined control sequence.",
                "fix_hint": "Fix misspelled LaTeX command or add the required package in preamble.",
            }
        )

    missing_dollar = MISSING_DOLLAR_RE.findall(log_text)
    if missing_dollar:
        violations.append(
            {
                "gate": "G10",
                "code": "LATEX_MATH_MODE_ERROR",
                "severity": "ERROR",
                "line": None,
                "offending": missing_dollar[0].strip()[:160],
                "message": "LaTeX log reports 'Missing $ inserted' (typically an unescaped '_' in prose).",
                "fix_hint": "Escape literal underscores as '\\_' outside math mode or wrap identifiers in \\texttt{...}.",
            }
        )

    return violations


def compile_latex_check(
    main_tex_path: str | Path,
    *,
    engine: str = "auto",
    max_overfull_hbox_pt: float = 10.0,
    timeout: int = 120,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compile a LaTeX entrypoint with latexmk (or pdflatex+bibtex fallback) and check log."""
    tex_p = Path(main_tex_path).resolve()
    cwd = tex_p.parent
    stem = tex_p.stem
    violations: list[dict[str, Any]] = []

    use_engine = engine
    if use_engine == "auto":
        if shutil.which("latexmk"):
            use_engine = "latexmk"
        elif shutil.which("pdflatex"):
            use_engine = "pdflatex"
        elif shutil.which("xelatex"):
            use_engine = "xelatex"
        else:
            violations.append(
                {
                    "gate": "G10",
                    "code": "LATEX_COMPILER_MISSING",
                    "severity": "ERROR",
                    "line": None,
                    "offending": None,
                    "message": "Neither latexmk nor pdflatex/xelatex is installed on PATH.",
                    "fix_hint": "Install TeX Live (latexmk / pdflatex) to run LaTeX compilation gate.",
                }
            )
            return violations, {"engine": None, "returncode": None, "pdf_path": None}

    combined_output = ""
    rc = 0
    if use_engine == "latexmk":
        cmd = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", tex_p.name]
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
        rc = p.returncode
        combined_output = p.stdout + "\n" + p.stderr
    else:
        cmd = [use_engine, "-interaction=nonstopmode", "-halt-on-error", tex_p.name]
        p1 = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
        rc = p1.returncode
        combined_output = p1.stdout + "\n" + p1.stderr
        aux_p = cwd / f"{stem}.aux"
        if rc == 0 and aux_p.is_file():
            aux_txt = aux_p.read_text(encoding="utf-8", errors="ignore")
            if ("\\citation{" in aux_txt or "\\bibdata{" in aux_txt) and shutil.which("bibtex"):
                pb = subprocess.run(["bibtex", stem], cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
                combined_output += "\n" + pb.stdout + "\n" + pb.stderr
            # Second & third passes to settle references and citations
            for _ in range(2):
                pn = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
                rc = pn.returncode
                combined_output = pn.stdout + "\n" + pn.stderr
                if rc != 0:
                    break

    log_p = cwd / f"{stem}.log"
    log_txt = log_p.read_text(encoding="utf-8", errors="ignore") if log_p.is_file() else ""
    audit_blob = combined_output + "\n" + log_txt

    if rc != 0:
        violations.append(
            {
                "gate": "G10",
                "code": "LATEX_COMPILE_ERROR",
                "severity": "ERROR",
                "line": None,
                "offending": audit_blob[-600:],
                "message": f"LaTeX compilation failed via {use_engine} (exit code {rc}).",
                "fix_hint": "Fix LaTeX syntax/package errors reported in the compiler log.",
            }
        )

    violations.extend(parse_latex_log(audit_blob, max_overfull_hbox_pt=max_overfull_hbox_pt))
    pdf_p = cwd / f"{stem}.pdf"
    return violations, {
        "engine": use_engine,
        "returncode": rc,
        "pdf_exists": pdf_p.is_file(),
        "pdf_path": str(pdf_p) if pdf_p.is_file() else None,
    }


def run_g10_prose_and_tex(
    tex_text: str,
    *,
    compile_tex_path: str | Path | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Hard Gate G10 (De-AI prose lint + optional LaTeX compile check)."""
    cfg = config or {}
    prose_violations, prose_metrics = lint_prose(
        tex_text,
        en_max_cliche_hits=int(cfg.get("en_max_cliche_hits", 0)),
        en_max_cliche_per_100w=float(cfg.get("en_max_cliche_per_100w", 0.5)),
        en_max_connector_start_ratio=float(cfg.get("en_max_connector_start_ratio", 0.20)),
        en_max_consecutive_connectors=int(cfg.get("en_max_consecutive_connectors", 1)),
        zh_max_cliche_hits=int(cfg.get("zh_max_cliche_hits", 0)),
        zh_max_consecutive_connectors=int(cfg.get("zh_max_consecutive_connectors", 1)),
        min_sentence_len_std_en=float(cfg.get("min_sentence_len_std_en", 2.5)),
        min_sentence_len_std_zh=float(cfg.get("min_sentence_len_std_zh", 4.0)),
        min_sentences_for_variance=int(cfg.get("min_sentences_for_variance", 4)),
        max_sentence_words_en=int(cfg.get("max_sentence_words_en", 45)),
        max_em_dashes=int(cfg.get("max_em_dashes", 2)),
        forbid_prose_bullets=bool(cfg.get("forbid_prose_bullets", True)),
        forbid_workflow_leaks=bool(cfg.get("forbid_workflow_leaks", True)),
        forbid_invisible_or_homoglyphs=bool(cfg.get("forbid_invisible_or_homoglyphs", True)),
        strict_anti_defensive=bool(cfg.get("strict_anti_defensive", False)),
    )
    violations = list(prose_violations)
    compile_info: dict[str, Any] | None = None
    if compile_tex_path:
        c_viol, compile_info = compile_latex_check(
            compile_tex_path,
            engine=str(cfg.get("latex_engine", "auto")),
            max_overfull_hbox_pt=float(cfg.get("max_overfull_hbox_pt", 10.0)),
        )
        violations.extend(c_viol)

    return {
        "gate": "G10",
        "passed": len(violations) == 0,
        "violations": violations,
        "metrics": {
            "prose": prose_metrics,
            "compile": compile_info,
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hard Gate G10: De-AI Prose Lint + LaTeX Compile Gate")
    ap.add_argument("--tex", required=True, help="Section or document .tex/.md file to lint")
    ap.add_argument("--compile", default=None, help="Optional main .tex file to compile via latexmk/pdflatex")
    ap.add_argument("--max-overfull-pt", type=float, default=10.0, help="Max allowed Overfull \\hbox pt")
    ap.add_argument("--allow-bullets", action="store_true", help="Do not fail on bullet lists in prose")
    ap.add_argument("--strict-anti-defensive", action="store_true", help="Flag self-undermining phrases in prose")
    ap.add_argument("--out-json", default=None, help="Optional path to save structured JSON report")
    args = ap.parse_args(argv)

    tex_text = Path(args.tex).read_text(encoding="utf-8")
    res = run_g10_prose_and_tex(
        tex_text,
        compile_tex_path=args.compile,
        config={
            "max_overfull_hbox_pt": args.max_overfull_pt,
            "forbid_prose_bullets": not args.allow_bullets,
            "strict_anti_defensive": args.strict_anti_defensive,
        },
    )
    if args.out_json:
        op = Path(args.out_json)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    status = "PASSED" if res["passed"] else "BLOCKED"
    print(f"GATE_G10: {status} (violations={len(res['violations'])})")
    for v in res["violations"]:
        print(f"  - [{v['code']}] {v['message']}")
    return 0 if res["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
