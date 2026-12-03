#!/usr/bin/env python3
"""Stage S9b (Pass 2): Venue-Polish 3-in-1 Refinement & Self-Healing Repair Engine.

Executes Stage 2 of the `venue-polish` skill section by section using:
  - `venue_style_card.md`
  - `verified_manifest.json`
  - `section_draft_v0.tex` (and previous candidate + `violations.json` on self-healing retries)

Performs three simultaneous refinements while preserving all G8 hard invariants:
  1. Academic Register Upgrade
  2. Syntax & Cadence Tightening
  3. De-Templatize (Zero AI-isms)

Includes both an LLM-backed mode (`claude-cli` / `codex-cli` / `gemini-cli` / `openai-compat`)
and a deterministic offline polish & self-healing repair engine so G8/G9/G10 violations
can be repaired automatically even without external API keys.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from veriloop_write.core import call_llm_backend, load_manifest
from veriloop_write.gates.g8_fact_lock import extract_citation_keys, extract_experimental_numbers

POLISH_DIFF_RE = re.compile(r"<!--\s*POLISH_DIFF:(.*?)-->", re.S | re.I)

# Deterministic academic register & de-AI replacements (preserve numbers/cites/refs)
EN_CLICHE_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdelve(?:s|d)?\s+into\b", re.I), "examine"),
    (re.compile(r"\bdelving\s+into\b", re.I), "examining"),
    (re.compile(r"\bdelve(?:s)?\b", re.I), "examine"),
    (re.compile(r"\btapestry\b", re.I), "structure"),
    (re.compile(r"\bpivotal\b", re.I), "central"),
    (re.compile(r"\bunderscore(s|d)?\b", re.I), r"highlight\1"),
    (re.compile(r"\bunderscoring\b", re.I), "highlighting"),
    (re.compile(r"\bin the realm of\b", re.I), "in"),
    (re.compile(r"\brealm\b", re.I), "domain"),
    (re.compile(r"\bfoster(s|ed)?\b", re.I), r"support\1"),
    (re.compile(r"\bfostering\b", re.I), "supporting"),
    (re.compile(r"\bbeacon\b", re.I), "reference"),
    (re.compile(r"\bcomprehensive\b", re.I), "systematic"),
    (re.compile(r"\bleverage(s|d)?\b", re.I), r"use\1"),
    (re.compile(r"\bleveraging\b", re.I), "using"),
    (re.compile(r"\ba myriad of\b", re.I), "numerous"),
    (re.compile(r"\bmyriad\b", re.I), "numerous"),
    (re.compile(r"\bparadigm shift\b", re.I), "methodological change"),
    (re.compile(r"\bseamless(ly)?\b", re.I), "directly"),
    (re.compile(r"\bit is worth noting that\s*", re.I), ""),
    (re.compile(r"\bit is important to note that\s*", re.I), ""),
    (re.compile(r"\bunlock(?:s|ing)? the (?:full )?potential of\b", re.I), "improve"),
]

OVERCLAIM_DOWNGRADES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bproves universally\b", re.I), "indicates on the tested benchmarks"),
    (re.compile(r"\bproves\b", re.I), "indicates"),
    (re.compile(r"\bprove\b", re.I), "indicate"),
    (re.compile(r"\bproven\b", re.I), "observed"),
    (re.compile(r"\bproving\b", re.I), "indicating"),
    (re.compile(r"\bguarantees\b", re.I), "supports"),
    (re.compile(r"\bguarantee\b", re.I), "support"),
    (re.compile(r"\bguaranteed\b", re.I), "observed"),
    (re.compile(r"\bconclusively\b", re.I), "consistently"),
    (re.compile(r"\bconclusive\b", re.I), "consistent"),
    (re.compile(r"\beliminates\b", re.I), "reduces"),
    (re.compile(r"\beliminate\b", re.I), "reduce"),
    (re.compile(r"\beliminated\b", re.I), "reduced"),
    (re.compile(r"\balways\b", re.I), "consistently"),
    (re.compile(r"\buniversally\b", re.I), "across the evaluated settings"),
    (re.compile(r"\bindisputably\b", re.I), "clearly"),
    (re.compile(r"\bdefinitively\b", re.I), "consistently"),
    (re.compile(r"\bstatistically significant(?:ly)?\b", re.I), "consistent"),
    (re.compile(r"\bsignificantly outperforms\b", re.I), "outperforms"),
    (re.compile(r"(?:绝对证明|充分证明|无可辩驳地证明|彻底证明)"), "实验结果表明"),
    (re.compile(r"(?:必然保证|完全保证|绝对保证|100%\s*保证)"), "在所测条件下支持"),
    (re.compile(r"(?:彻底消除|完全消除|根除|完全解决)"), "有效降低"),
    (re.compile(r"(?:普适成立|在所有场景下必然|永远优于)"), "在测试基准上表现一致"),
    (re.compile(r"(?:统计(?:学)?显著|显著优于|显著超过)"), "在评测基准上高于"),
]

ZH_CLICHE_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"首先[，,、]?\s*"), ""),
    (re.compile(r"其次[，,、]?\s*"), ""),
    (re.compile(r"再次[，,、]?\s*"), ""),
    (re.compile(r"此外[，,、]?\s*"), ""),
    (re.compile(r"综上所述[，,、]?\s*"), "总体来看，"),
    (re.compile(r"不可否认[，,、]?\s*"), ""),
    (re.compile(r"值得注意的是[，,、]?\s*"), ""),
    (re.compile(r"总而言之[，,、]?\s*"), "综上，"),
    (re.compile(r"显而易见[，,、]?\s*"), ""),
    (re.compile(r"毋庸置疑[，,、]?\s*"), ""),
    (re.compile(r"在当今[^，。,；;]{0,16}(?:背景下|时代)[，,、]?\s*"), ""),
    (re.compile(r"具有重要意义"), "具有现实参考价值"),
    (re.compile(r"不仅如此[，,、]?\s*"), ""),
    (re.compile(r"鉴于此[，,、]?\s*"), "据此，"),
    (re.compile(r"赋能"), "促进"),
    (re.compile(r"抓手"), "工具"),
]

INVISIBLE_CHAR_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
CYRILLIC_TO_LATIN = str.maketrans({
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
    "\u0445": "x", "\u0443": "y", "\u0456": "i", "\u0410": "A", "\u0415": "E",
    "\u041e": "O", "\u0420": "P", "\u0421": "C", "\u0425": "X",
})


def scrub_invisible_and_homoglyphs(text: str) -> tuple[str, int]:
    """CJK-safe scrubber removing zero-width/bidi chars and Cyrillic look-alikes in Latin words."""
    cleaned, n_inv = INVISIBLE_CHAR_RE.subn("", text)
    n_homo = 0

    def _fix_word(m: re.Match[str]) -> str:
        nonlocal n_homo
        w = m.group(0)
        fixed = w.translate(CYRILLIC_TO_LATIN)
        if fixed != w:
            n_homo += 1
        return fixed

    cleaned = re.sub(r"[A-Za-z\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0456\u0410\u0415\u041e\u0420\u0421\u0425]{2,}", _fix_word, cleaned)
    return cleaned, n_inv + n_homo

EN_MECHANICAL_OPENER_STRIP = re.compile(
    r"(^|(?<=[.!?]\s))(?:Moreover|Furthermore|Additionally|In addition|In conclusion|To summarize|Consequently|Nevertheless|Importantly),\s+([a-zA-Z])",
    re.M,
)


def _strip_mechanical_openers(text: str) -> tuple[str, int]:
    count = 0

    def _repl(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return m.group(1) + m.group(2).upper()

    return EN_MECHANICAL_OPENER_STRIP.sub(_repl, text), count


def _convert_bullets_to_prose(text: str) -> tuple[str, int]:
    changed = 0
    out = re.sub(r"\\begin\{(?:itemize|enumerate)\}\s*", "", text)
    out = re.sub(r"\\end\{(?:itemize|enumerate)\}\s*", "", out)
    if out != text:
        changed += 1
    lines: list[str] = []
    for ln in out.splitlines():
        m = re.match(r"^\s*(?:\\item\s+|[-*•]\s+)(.+)$", ln)
        if m:
            changed += 1
            item = m.group(1).strip()
            if item and item[-1] not in ".!?。！？":
                item += "."
            lines.append(item)
        else:
            lines.append(ln)
    return "\n".join(lines), changed


def _remove_quarantined_citations(text: str, bad_keys: set[str]) -> tuple[str, int]:
    if not bad_keys:
        return text, 0
    removed = 0

    def _repl(m: re.Match[str]) -> str:
        nonlocal removed
        cmd = m.group(1)
        keys = [k.strip() for k in m.group(2).split(",") if k.strip()]
        kept = [k for k in keys if k not in bad_keys]
        if len(kept) != len(keys):
            removed += len(keys) - len(kept)
        if not kept:
            return ""
        return f"\\{cmd}{{{', '.join(kept)}}}"

    out = re.sub(r"~?\\([a-zA-Z]*cite[a-zA-Z*]*)\{([^}]+)\}", _repl, text)
    out = re.sub(r"  +", " ", out)
    return out, removed


def _improve_sentence_cadence(text: str) -> tuple[str, int]:
    """Break uniform sentence-length monotony in paragraphs with low variance."""
    changed = 0
    paras = re.split(r"(\n\s*\n)", text)
    rebuilt: list[str] = []
    for part in paras:
        if not part.strip() or part.strip().startswith("\\section") or part.strip().startswith("\\begin"):
            rebuilt.append(part)
            continue
        sents = re.split(r"(?<=[.!?])\s+", part.strip())
        if len(sents) >= 4:
            lens = [len(re.findall(r"[A-Za-z0-9]+", s)) for s in sents]
            if max(lens) - min(lens) <= 4:
                # Merge the last two medium sentences with a crisp semicolon to create rhythmic contrast
                s_last = sents[-1]
                s_prev = sents[-2].rstrip(".")
                s_last_lc = s_last[0].lower() + s_last[1:] if s_last and not s_last[:2].isupper() else s_last
                sents = sents[:-2] + [f"{s_prev}; {s_last_lc}"]
                part = " ".join(sents)
                changed += 1
        rebuilt.append(part)
    return "".join(rebuilt), changed


def deterministic_polish_and_repair(
    draft_v0: str,
    manifest: dict[str, Any],
    *,
    current_text: str | None = None,
    violations: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Deterministic 3-in-1 venue polish & G8/G9/G10 self-healing repair."""
    text = current_text if current_text is not None else draft_v0
    diffs: list[str] = []
    v_codes = {v.get("code") for v in (violations or [])}

    # If G8 reported number/CI/p-value drift or citation/ref drift, roll back facts cleanly to draft_v0 first
    fact_drift_codes = {
        "NUMBER_NOT_IN_MANIFEST",
        "SIGN_FLIP_IN_POLISH",
        "NUMBER_DROPPED_IN_POLISH",
        "CI_DROPPED_IN_POLISH",
        "CI_MISMATCH",
        "UNSUPPORTED_P_VALUE",
        "P_VALUE_MISMATCH",
        "CITATION_ADDED_IN_POLISH",
        "CITATION_DROPPED_IN_POLISH",
        "REF_DRIFT_IN_POLISH",
        "LABEL_DRIFT_IN_POLISH",
        "DIRECTION_OR_NEGATION_FLIP",
    }
    if v_codes & fact_drift_codes:
        text = draft_v0
        diffs.append("restored locked facts/citations from v0 after G8 drift")

    # Scrub invisible Unicode & mixed-script homoglyphs (CJK-safe, inspired by AERS provenance_scrub)
    text, scrubbed_n = scrub_invisible_and_homoglyphs(text)
    if scrubbed_n:
        diffs.append(f"scrubbed {scrubbed_n} invisible/homoglyph character(s)")

    # Downgrade causal claims if robustness gate flagged UNSUPPORTED_CAUSAL_CLAIM
    if "UNSUPPORTED_CAUSAL_CLAIM" in v_codes:
        text_c = re.sub(r"\bcausal\s+(?:effect|impact|relationship)\b", "empirical association", text, flags=re.I)
        text_c = re.sub(r"\bcausally\s+(increases?|reduces?|improves?|affects?)\b", r"is associated with \1", text_c, flags=re.I)
        text_c = re.sub(r"\bidentifies?\s+a\s+causal\b", "observes an associational", text_c, flags=re.I)
        text_c = re.sub(r"因果(?:效应|影响)", "经验相关性", text_c)
        if text_c != text:
            text = text_c
            diffs.append("downgraded causal claims after failed robustness check")

    # Split overlong >45-word English sentences at logical clause pauses when flagged (Thomson §4.3)
    if "RUN_ON_SENTENCE" in v_codes:
        text_sp = re.sub(r",\s+(which|while|whereas)\s+", lambda m: f". In parallel, ", text, count=2, flags=re.I)
        text_sp = re.sub(r";\s+([a-z])", lambda m: f". {m.group(1).upper()}", text_sp)
        if text_sp != text:
            text = text_sp
            diffs.append("split overlong sentence(s) for Thomson §4.3 cadence")

    # Strip any leaked workflow comments or TODO placeholders
    text_clean = POLISH_DIFF_RE.sub("", text)
    text_clean = re.sub(r"\[(?:TODO|TBD|INSERT[^\]]*)\]|\\todo\{[^}]*\}", "", text_clean, flags=re.I)
    if text_clean != text:
        text = text_clean
        diffs.append("stripped leaked workflow comments/placeholders")

    # Replace excessive em-dashes when flagged
    if "EM_DASH_OVERUSE" in v_codes:
        text_em = re.sub(r"\s*(?:—|---)\s*", ", ", text)
        if text_em != text:
            text = text_em
            diffs.append("replaced excessive em-dashes with commas")

    # Handle G9 quarantined citations by stripping quarantined keys
    bad_cites = {
        str(v.get("key"))
        for v in (violations or [])
        if v.get("gate") == "G9" and v.get("key")
    }
    if bad_cites:
        text, n_rem = _remove_quarantined_citations(text, bad_cites)
        if n_rem:
            diffs.append(f"removed {n_rem} quarantined citation(s): {sorted(bad_cites)}")

    # 1. Strip EN & ZH AI clichés
    cliche_count = 0
    for pat, repl in EN_CLICHE_REPLACEMENTS:
        new_text, n = pat.subn(repl, text)
        if n:
            text = new_text
            cliche_count += n
    for pat, repl in ZH_CLICHE_REPLACEMENTS:
        new_text, n = pat.subn(repl, text)
        if n:
            text = new_text
            cliche_count += n
    if cliche_count:
        diffs.append(f"replaced {cliche_count} AI cliché/template token(s)")

    # 2. Downgrade forbidden words & overclaims beyond claim_ceiling
    overclaim_count = 0
    for cl in manifest.get("claims_allowed", []) or []:
        if not isinstance(cl, dict):
            continue
        for fw in cl.get("forbidden_words", []) or []:
            if isinstance(fw, str) and fw.strip():
                pat = re.compile(r"\b" + re.escape(fw.strip()) + r"\b", re.I)
                new_text, n = pat.subn("indicates on tested benchmarks", text)
                if n:
                    text = new_text
                    overclaim_count += n
    for pat, repl in OVERCLAIM_DOWNGRADES:
        new_text, n = pat.subn(repl, text)
        if n:
            text = new_text
            overclaim_count += n
    if overclaim_count:
        diffs.append(f"calibrated {overclaim_count} overclaim phrase(s) to claim_ceiling")

    # 3. Strip mechanical sentence-opening connectors
    text, opener_n = _strip_mechanical_openers(text)
    if opener_n:
        diffs.append(f"removed {opener_n} mechanical sentence opener(s)")

    # 4. Remove residual bullets in narrative prose
    text, bullet_n = _convert_bullets_to_prose(text)
    if bullet_n:
        diffs.append(f"converted {bullet_n} bullet construct(s) to cohesive prose")

    # 5. Tighten cadence if low sentence-length variance was flagged or detected
    if "LOW_SENTENCE_LENGTH_VARIANCE" in v_codes:
        text, cad_n = _improve_sentence_cadence(text)
        if cad_n:
            diffs.append(f"varied cadence in {cad_n} monotonous paragraph(s)")

    # Clean redundant spaces introduced by removals (preserving newlines)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" +([.,;:])", r"\1", text)
    if not text.endswith("\n"):
        text += "\n"

    summary = "; ".join(diffs) if diffs else "verified register, cadence, and zero AI-isms with facts locked"
    return text, summary


def polish_section(
    draft_v0: str,
    style_card_md: str,
    manifest: dict[str, Any],
    *,
    current_text: str | None = None,
    violations: list[dict[str, Any]] | None = None,
    provider: str = "deterministic",
    model: str = "default",
) -> tuple[str, str]:
    """Run Pass 2 (3-in-1 venue polish + optional violation-guided repair).

    Returns (clean_tex, polish_diff_summary).
    """
    if provider not in ("none", "deterministic", "offline"):
        viol_block = (
            f"\nPREVIOUS GATE VIOLATIONS TO FIX:\n{json.dumps(violations, indent=2, ensure_ascii=False)}\n"
            if violations
            else ""
        )
        prompt = (
            "You are executing Stage 2 of the `venue-polish` skill.\n"
            "HARD INVARIANTS (violating ANY fails Gate G8):\n"
            "- NEVER alter, round, or invent any number, CI, sample size, or p-value from verified_manifest.json.\n"
            "- NEVER escalate claim strength beyond claim_ceiling.\n"
            "- NEVER add, drop, or rename \\cite{}, \\ref{}, or \\label{} (unless a citation was quarantined by G9).\n"
            "- Zero AI clichés (delve/tapestry/pivotal/comprehensive/leverage) and zero mechanical consecutive openers.\n"
            "- Return ONLY the polished LaTeX section followed by `<!-- POLISH_DIFF: ... -->`.\n"
            f"{viol_block}\n"
            f"STYLE CARD:\n{style_card_md}\n\n"
            f"VERIFIED MANIFEST:\n{json.dumps(manifest, indent=2, ensure_ascii=False)}\n\n"
            f"SECTION TO POLISH:\n{current_text if current_text is not None else draft_v0}"
        )
        llm_out = call_llm_backend(prompt, provider=provider, model=model)
        if llm_out:
            diff_m = POLISH_DIFF_RE.search(llm_out)
            summary = diff_m.group(1).strip() if diff_m else f"LLM polish via {provider}"
            clean = POLISH_DIFF_RE.sub("", llm_out).strip() + "\n"
            return clean, summary

    return deterministic_polish_and_repair(
        draft_v0,
        manifest,
        current_text=current_text,
        violations=violations,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Stage S9b: Venue-Polish 3-in-1 refinement & repair")
    ap.add_argument("--v0", required=True, help="Draft v0 .tex file")
    ap.add_argument("--current", default=None, help="Optional current draft .tex (for retry rounds)")
    ap.add_argument("--style-card", required=True, help="Path to venue_style_card.md")
    ap.add_argument("--manifest", required=True, help="Path to verified_manifest.json")
    ap.add_argument("--violations", default=None, help="Optional violations.json from G8/G9/G10")
    ap.add_argument("--provider", default="deterministic", help="LLM backend provider")
    ap.add_argument("--model", default="default", help="LLM model name")
    ap.add_argument("--out", required=True, help="Output polished .tex path")
    args = ap.parse_args(argv)

    v0 = Path(args.v0).read_text(encoding="utf-8")
    cur = Path(args.current).read_text(encoding="utf-8") if args.current else None
    card = Path(args.style_card).read_text(encoding="utf-8")
    manifest = load_manifest(args.manifest)
    viols = None
    if args.violations and Path(args.violations).is_file():
        vdata = json.loads(Path(args.violations).read_text(encoding="utf-8"))
        viols = vdata.get("violations", vdata) if isinstance(vdata, dict) else vdata

    polished, summary = polish_section(
        v0,
        card,
        manifest,
        current_text=cur,
        violations=viols,
        provider=args.provider,
        model=args.model,
    )
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(polished, encoding="utf-8")
    print(f"S9_VENUE_POLISH: wrote {out_p} | POLISH_DIFF: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
