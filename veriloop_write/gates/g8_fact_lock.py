#!/usr/bin/env python3
r"""Hard Gate G8: Deterministic Fact, Citation-Key & Claim-Strength Diff Gate.

Enforces three zero-LLM deterministic invariants between draft v0, polished v1,
and the SHA-256-locked `verified_manifest.json` exported from VeriLoop G7:

  1. Bidirectional Numerical, CI & p-Value Lock:
     - Every experimental number, percentage, confidence interval [a, b], and p-value
       (including LaTeX scientific notation like `$p < 10^{-3}$`) in v1 must match
       `verified_manifest.json` (or an explicit section whitelist).
     - Detects sign flips (including Unicode minus `−`) as `SIGN_FLIP_IN_POLISH`.
     - Prevents silent omission/cherry-picking of v0 manifest numbers or CIs during polish
       (`NUMBER_DROPPED_IN_POLISH`, `CI_DROPPED_IN_POLISH`).
  2. Citation & Cross-Reference Conservation:
     `set(cites_v0) == set(cites_v1)` (and `\ref`/`\label` conservation when enabled).
  3. Bilingual (EN + ZH) Claim-Strength Ceiling Enforcement:
     - Blocks `claims_allowed[*].forbidden_words`.
     - Blocks strong causal/universal escalations (EN: `proves`, `guarantees`, `conclusively`,
       `always`, `eliminates`; ZH: `绝对证明`, `彻底消除`, `必然保证`, `普适成立`, ...)
       when `claim_ceiling` / `max_strength` does not authorize them.
     - Blocks `statistically significant` / `统计显著` claims when no manifest metric has `p_value < 0.05`.

Exit codes:
  0  G8 PASSED
  2  G8 BLOCKED (hard gate violation)
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from veriloop_write.core import (
    CLAIM_STRENGTH_ORDER,
    load_manifest,
    verify_manifest_integrity,
)

CITE_RE = re.compile(r"\\(?:[a-zA-Z]*cite[a-zA-Z*]*)\s*(?:\[[^\]]*\])*\s*\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eq|page|auto|c|C)?ref\*?\s*\{([^}]+)\}")
LABEL_RE = re.compile(r"\\label\s*\{([^}]+)\}")

# Match p-values including LaTeX scientific notation: p < 0.05, $p < 10^{-3}$, $p = 2.5 \times 10^{-4}$
P_VALUE_RE = re.compile(
    r"\$?\s*\bp(?:-?value)?\s*(<|>|=|\\le|\\leq|\\ge|\\geq|<=|>=)\s*"
    r"(?:(\d+(?:\.\d+)?)\s*(?:\\times|x|×)\s*10\^\{?([+-]?\d+)\}?|"
    r"10\^\{?([+-]?\d+)\}?|"
    r"(0?\.\d+(?:e[+-]?\d+)?|\d+(?:\.\d+)?e[+-]?\d+))\s*\$?",
    re.I,
)

# Match confidence intervals: [51.63, 71.99], (51.63, 71.99), [51.63\%, 71.99\%]
CI_RE = re.compile(
    r"[\[(]\s*([+-]?\d+(?:\.\d+)?)\s*(?:\\?%)?\s*,\s*([+-]?\d+(?:\.\d+)?)\s*(?:\\?%)?\s*[\])]"
)

# Structural / non-experimental numeric contexts to mask before extracting prose numbers
STRUCTURAL_REF_RE = re.compile(
    r"\b(?:Section|Sections|Sec\.|Secs\.|Figure|Figures|Fig\.|Figs\.|Table|Tables|Tab\.|Tabs\.|"
    r"Equation|Equations|Eq\.|Eqs\.|Algorithm|Alg\.|Appendix|App\.|Step|Stage|Phase|Pass|Round|Layer|Gate|"
    r"Theorem|Lemma|Proposition|Corollary|Definition|Claim|Hypothesis|RQ)\s*~?\(?\s*\d+(?:\.\d+)*\s*\)?",
    re.I,
)
LATEX_LEN_RE = re.compile(
    r"[+-]?\d+(?:\.\d+)?\s*(?:pt|bp|mm|cm|in|em|ex|px|\\textwidth|\\linewidth|\\columnwidth|\\baselineskip)\b",
    re.I,
)
ALPHANUM_ID_RE = re.compile(
    r"\b(?:[A-Za-z][A-Za-z0-9]*(?:[-_@/]\d+(?:\.\d+)?)+|[A-Za-z]+\d+[A-Za-z0-9]*|"
    r"\d+-(?:in-\d+|layer|stage|shot|fold|way|step|seed|bit|dim|gram|class|point|metric))\b",
    re.I,
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_.])([+-]?\d+(?:,\d{3})*(?:\.\d+)?)(?:\s*\\?%)?(?![A-Za-z0-9_])")

STRONG_ASSERTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("proves", re.compile(r"\b(?:prove|proves|proven|proving)\b", re.I)),
    ("guarantees", re.compile(r"\b(?:guarantee|guarantees|guaranteed|guaranteeing)\b", re.I)),
    ("conclusively", re.compile(r"\b(?:conclusive|conclusively)\b", re.I)),
    ("always", re.compile(r"\balways\b", re.I)),
    ("eliminates", re.compile(r"\b(?:eliminate|eliminates|eliminated|eliminating)\b", re.I)),
    ("universally", re.compile(r"\b(?:universal|universally)\b", re.I)),
    ("indisputably", re.compile(r"\b(?:indisputable|indisputably|irrefutable|irrefutably|definitively)\b", re.I)),
]

ZH_STRONG_ASSERTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("zh_proves", re.compile(r"(?:绝对证明|充分证明|无可辩驳地证明|彻底证明)")),
    ("zh_guarantees", re.compile(r"(?:必然保证|完全保证|绝对保证|100%\s*保证)")),
    ("zh_eliminates", re.compile(r"(?:彻底消除|完全消除|根除|完全解决)")),
    ("zh_universal", re.compile(r"(?:普适成立|在所有场景下必然|永远优于)")),
]

STAT_SIG_RE = re.compile(
    r"\b(?:statistically\s+significant(?:ly)?|significantly\s+(?:outperform\w*|improv\w*|exceed\w*|reduc\w*|better))\b",
    re.I,
)
ZH_STAT_SIG_RE = re.compile(r"(?:统计(?:学)?显著|显著优于|显著超过)")

HEDGE_RE = re.compile(
    r"\b(?:suggest|suggests|suggested|indicate|indicates|indicated|observe|observes|observed|appear|appears|may|might|could)\b",
    re.I,
)
CAUSAL_CLAIM_RE = re.compile(
    r"(?:\b(?:causal\s+(?:effect|impact|relationship|gain|benefit)|causally\s+(?:increases?|reduces?|improves?|affects?)|identifies?\s+a\s+causal)\b|因果效应|因果影响)",
    re.I,
)
POS_DIR_RE = re.compile(
    r"(?:\b(?:increas(?:e|es|ed|ing)|improv(?:e|es|ed|ing)|rais(?:e|es|ed|ing)|higher|"
    r"outperform(?:s|ed|ing)?|surpass(?:es|ed|ing)?|exceed(?:s|ed|ing)?|gain(?:s|ed|ing)?|"
    r"positive\s+(?:effect|gain|impact))\b|(?:提升|提高|增加|增长|优于|超越))",
    re.I,
)
NEG_DIR_RE = re.compile(
    r"(?:\b(?:decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing)|drop(?:s|ped|ping)?|vanish(?:es|ed)?|"
    r"lower(?:s|ed|ing)?|negative\s+(?:effect|impact)|degrad(?:e|es|ed|ing)|"
    r"underperform(?:s|ed|ing)?|worsen(?:s|ed|ing)?|declin(?:e|es|ed|ing))\b|(?:降低|下降|减少|劣于|退化))",
    re.I,
)
EXPLICIT_NEGATION_RE = re.compile(
    r"(?:\b(?:does\s+not|do\s+not|did\s+not|fails?\s+to|no\s+(?:statistically\s+)?significant|"
    r"no\s+evidence\s+of|insignificant)\b|(?:未发现显著|没有显著|并未提升|不显著))",
    re.I,
)
DIR_NEAR_NUM_RE = re.compile(
    r"(?P<dir>(?:increas(?:e|es|ed|ing)|improv(?:e|es|ed|ing)|rais(?:e|es|ed|ing)|higher|gain(?:s|ed|ing)?|"
    r"decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing)|drop(?:s|ped|ping)?|lower(?:s|ed|ing)?|degrad(?:e|es|ed|ing)|declin(?:e|es|ed|ing)|"
    r"提升|提高|增加|降低|下降|减少))\s*(?:by|of|to|in|了)?\s*(?:up\s+to\s+|about\s+|nearly\s+)?(?P<num>[+-]?\d+(?:\.\d+)?)",
    re.I,
)


def _split_audit_sentences(text: str) -> list[str]:
    """Split normalized prose into sentences while protecting decimals and common abbreviations."""
    flat = re.sub(r"\s+", " ", text).strip()
    if not flat:
        return []
    prot = flat
    for abbr in (r"\be\.g\.", r"\bi\.e\.", r"\bet al\.", r"\b(?:Fig|Tab|Sec|Eq|vs|cf|approx)\.", r"(?<=\d)\.(?=\d)"):
        prot = re.sub(abbr, lambda m: m.group(0).replace(".", "\uE000"), prot, flags=re.I)
    out: list[str] = []
    start = 0
    for m in re.finditer(r"[.!?。！？][\"'\)\]]*(?=\s|$)", prot):
        seg = flat[start:m.end()].strip()
        if seg:
            out.append(seg)
        start = m.end()
    if flat[start:].strip():
        out.append(flat[start:].strip())
    return out


def _sentence_polarity_sign(sent: str) -> int | None:
    """Return +1 if positive-only, -1 if negative-only, 0 if mixed, None if neutral."""
    has_pos = bool(POS_DIR_RE.search(sent))
    has_neg = bool(NEG_DIR_RE.search(sent))
    if has_pos and not has_neg:
        return 1
    if has_neg and not has_pos:
        return -1
    if has_pos and has_neg:
        return 0
    return None


def _num_direction_map(sent: str) -> dict[str, int]:
    """Map numeric tokens in a sentence to local directional polarity (+1/-1) right before the number."""
    out: dict[str, int] = {}
    for m in DIR_NEAR_NUM_RE.finditer(sent):
        d = m.group("dir")
        num = m.group("num")
        if POS_DIR_RE.search(d):
            out[num] = 1
        elif NEG_DIR_RE.search(d):
            out[num] = -1
    return out


def _align_sentence_pairs(sents_v0: list[str], sents_v1: list[str]) -> list[tuple[str, str]]:
    """Align sentences between v0 and v1 by lexical Jaccard + shared numeric anchors."""
    if not sents_v0 or not sents_v1:
        return []
    tok_v1 = [set(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", s.lower())) for s in sents_v1]
    num_v1 = [set(re.findall(r"\d+(?:\.\d+)?", s)) for s in sents_v1]
    pairs: list[tuple[str, str]] = []
    for s0 in sents_v0:
        t0 = set(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", s0.lower()))
        n0 = set(re.findall(r"\d+(?:\.\d+)?", s0))
        best_j = -1
        best_score = 0.0
        for j, (t1, n1) in enumerate(zip(tok_v1, num_v1)):
            union = len(t0 | t1)
            if union == 0:
                continue
            jacc = len(t0 & t1) / union
            shared_num = bool(n0 & n1)
            score = jacc + (0.20 if shared_num else 0.0)
            if score > best_score and (jacc >= 0.25 or (shared_num and jacc >= 0.12)):
                best_score = score
                best_j = j
        if best_j >= 0:
            pairs.append((s0, sents_v1[best_j]))
    return pairs


def _normalize_text_for_audit(tex: str) -> str:
    """Remove comments, non-prose commands, soft hyphens, and formatting wrappers (anti-evasion)."""
    out = re.sub(r"(?<!\\)%.*", "", tex)
    out = re.sub(r"<!--.*?-->", "", out, flags=re.S)
    # Normalize Unicode minus (U+2212) before digits to ASCII minus so sign flips are always detected
    out = re.sub(r"\u2212(?=\s*\d)", "-", out)
    # Strip LaTeX soft hyphens (\-) so split words like prov\-es cannot evade scanning
    out = out.replace("\\-", "")
    # Unwrap inline formatting commands (\textbf{...}, \emph{...}, \texttt{...}, \mathrm{...})
    for _ in range(3):
        out = re.sub(r"\\(?:textbf|textit|emph|texttt|text|mathrm|mathbf|mathit)\{([^{}]*)\}", r"\1", out)
    out = re.sub(
        r"\\(?:[a-zA-Z]*cite[a-zA-Z*]*|ref|eqref|pageref|autoref|cref|Cref|label|bibliography|bibliographystyle|includegraphics|input|include|url|href)\*?(?:\[[^\]]*\])*\{[^}]*\}",
        " ",
        out,
    )
    out = re.sub(r"\\(?:vspace|hspace|setlength|addtolength)\*?\{[^}]*\}(?:\{[^}]*\})?", " ", out)
    out = re.sub(r"\\begin\{(?:tabular|figure|table|equation|align)\*?\}(?:\[[^\]]*\])?(?:\{[^}]*\})?", " ", out)
    out = re.sub(r"\\end\{(?:tabular|figure|table|equation|align)\*?\}", " ", out)
    return out


def extract_citation_keys(tex: str) -> set[str]:
    clean = re.sub(r"(?<!\\)%.*", "", tex)
    keys: set[str] = set()
    for m in CITE_RE.finditer(clean):
        for raw_k in m.group(1).split(","):
            k = raw_k.strip()
            if k:
                keys.add(k)
    return keys


def extract_refs(tex: str) -> set[str]:
    clean = re.sub(r"(?<!\\)%.*", "", tex)
    return {m.group(1).strip() for m in REF_RE.finditer(clean) if m.group(1).strip()}


def extract_labels(tex: str) -> set[str]:
    clean = re.sub(r"(?<!\\)%.*", "", tex)
    return {m.group(1).strip() for m in LABEL_RE.finditer(clean) if m.group(1).strip()}


def _to_float(raw: str) -> float:
    return float(raw.replace(",", "").strip())


def build_manifest_numeric_whitelist(
    manifest: dict[str, Any],
    section_whitelist: list[float | int | str] | None = None,
) -> dict[str, Any]:
    """Collect all authorized numbers, CIs, and p-values from verified_manifest.json."""
    allowed_values: set[float] = set()
    allowed_cis: list[tuple[float, float]] = []
    allowed_p_values: list[float] = []
    has_ci_95 = False

    for metric in manifest.get("metrics", []) or []:
        if not isinstance(metric, dict):
            continue
        val = metric.get("value")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            allowed_values.add(float(val))
        ci = metric.get("ci_95")
        if isinstance(ci, list) and len(ci) == 2 and all(isinstance(x, (int, float)) for x in ci):
            lo, hi = float(ci[0]), float(ci[1])
            allowed_cis.append((lo, hi))
            allowed_values.add(lo)
            allowed_values.add(hi)
            has_ci_95 = True
        pv = metric.get("p_value")
        if isinstance(pv, (int, float)) and not isinstance(pv, bool):
            allowed_p_values.append(float(pv))
            allowed_values.add(float(pv))
        for fld in ("std_error", "se", "n_obs", "nobs", "first_stage_f", "r2"):
            fv = metric.get(fld)
            if isinstance(fv, (int, float)) and not isinstance(fv, bool):
                allowed_values.add(float(fv))
        for extra in metric.get("extra_numbers", []) or []:
            if isinstance(extra, (int, float)) and not isinstance(extra, bool):
                allowed_values.add(float(extra))

    for cl in manifest.get("claims_allowed", []) or []:
        if not isinstance(cl, dict):
            continue
        stmt = re.sub(r"(?<=\d)\s*[-–—]\s*(?=\d)", " ", str(cl.get("statement", "")))
        for m in re.finditer(r"[+-]?\d+(?:\.\d+)?", stmt):
            allowed_values.add(float(m.group(0)))

    for extra in manifest.get("allowed_numbers", []) or []:
        try:
            allowed_values.add(float(extra))
        except (TypeError, ValueError):
            pass

    if section_whitelist:
        for extra in section_whitelist:
            try:
                allowed_values.add(float(extra))
            except (TypeError, ValueError):
                pass

    if has_ci_95:
        allowed_values.add(95.0)

    return {
        "values": allowed_values,
        "cis": allowed_cis,
        "p_values": allowed_p_values,
    }


def _parse_pvalue_match(pm: re.Match[str]) -> float | None:
    if pm.group(2) and pm.group(3):
        return float(pm.group(2)) * (10.0 ** int(pm.group(3)))
    if pm.group(4):
        return 10.0 ** int(pm.group(4))
    if pm.group(5):
        return float(pm.group(5))
    return None


def extract_experimental_numbers(tex: str) -> dict[str, Any]:
    """Extract numeric tokens, CI pairs, and p-values with line numbers from LaTeX/text."""
    cleaned = _normalize_text_for_audit(tex)
    numbers: list[dict[str, Any]] = []
    cis: list[dict[str, Any]] = []
    p_values: list[dict[str, Any]] = []

    for lineno, line in enumerate(cleaned.splitlines(), 1):
        if not line.strip():
            continue

        # 1. Extract explicit p-values (including LaTeX scientific notation)
        for pm in P_VALUE_RE.finditer(line):
            val = _parse_pvalue_match(pm)
            if val is not None:
                p_values.append({"value": val, "op": pm.group(1), "raw": pm.group(0).strip(), "line": lineno})

        # 2. Extract explicit CI pairs [a, b]
        for cm in CI_RE.finditer(line):
            try:
                lo, hi = float(cm.group(1)), float(cm.group(2))
                cis.append({"low": lo, "high": hi, "raw": cm.group(0).strip(), "line": lineno})
            except ValueError:
                pass

        # 3. Mask structural/non-experimental numbers before scanning prose numbers
        masked = STRUCTURAL_REF_RE.sub(" ", line)
        masked = LATEX_LEN_RE.sub(" ", masked)
        masked = ALPHANUM_ID_RE.sub(" ", masked)
        masked = YEAR_RE.sub(" ", masked)
        masked = P_VALUE_RE.sub(" ", masked)
        # Split hyphenated positive numeric ranges like 37-38% (NOT signed negative numbers like -2.4)
        masked = re.sub(r"(?<=\d)\s*[-–—]\s*(?=\d)", " ", masked)

        for nm in NUMBER_TOKEN_RE.finditer(masked):
            raw = nm.group(1)
            try:
                val = _to_float(raw)
            except ValueError:
                continue
            numbers.append({"value": val, "raw": nm.group(0).strip(), "line": lineno})

    return {"numbers": numbers, "cis": cis, "p_values": p_values}


def _value_in_whitelist(val: float, whitelist: set[float], allow_rounding: bool = False, raw: str = "") -> bool:
    # Compare in displayed units. Integers, counts and scientific notation stay strict.
    token = raw.strip().rstrip("%").rstrip(chr(92)).strip().replace(",", "")
    displayed = Decimal(token) if allow_rounding and re.fullmatch(r"[+-]?\d*\.\d+", token) else None
    for w in whitelist:
        if math.isclose(val, w, rel_tol=0.0, abs_tol=1e-9):
            return True
        if displayed is not None and val * w > 0 and math.isfinite(w):
            try:
                if any(Decimal(str(w)).quantize(displayed, rounding=mode) == displayed
                       for mode in (ROUND_HALF_EVEN, ROUND_HALF_UP)):
                    return True
            except InvalidOperation:
                continue
    return False


def _is_sign_flip(val: float, whitelist: set[float]) -> bool:
    if val == 0.0:
        return False
    return any(math.isclose(-val, w, rel_tol=0.0, abs_tol=1e-9) for w in whitelist)


def _max_allowed_ceiling(manifest: dict[str, Any]) -> tuple[int, str]:
    best_rank = 1
    best_label = "empirical_observation"
    for m in manifest.get("metrics", []) or []:
        if isinstance(m, dict) and m.get("claim_ceiling"):
            lbl = str(m["claim_ceiling"])
            rank = CLAIM_STRENGTH_ORDER.get(lbl, 1)
            if rank > best_rank:
                best_rank, best_label = rank, lbl
    for cl in manifest.get("claims_allowed", []) or []:
        if isinstance(cl, dict) and cl.get("max_strength"):
            lbl = str(cl["max_strength"])
            rank = CLAIM_STRENGTH_ORDER.get(lbl, 1)
            if rank > best_rank:
                best_rank, best_label = rank, lbl
    return best_rank, best_label


def run_g8_fact_lock(
    manifest: dict[str, Any],
    v1_text: str,
    v0_text: str | None = None,
    *,
    section_whitelist: list[float | int | str] | None = None,
    require_manifest_passed: bool = True,
    verify_manifest_sha256: bool = True,
    strict_cite_conservation: bool = True,
    strict_ref_conservation: bool = True,
    strict_fact_retention: bool = True,
    check_polarity_flip: bool = True,
    check_robustness_gate: bool = True,
    max_edit_ratio: float | None = None,
    allow_rounding: bool = False,
) -> dict[str, Any]:
    """Run Hard Gate G8 and return structured gate result + violations list."""
    violations: list[dict[str, Any]] = []

    # 0. Manifest integrity (fail-closed)
    manifest_errors = verify_manifest_integrity(
        manifest,
        require_passed=require_manifest_passed,
        verify_sha256=verify_manifest_sha256,
    )
    for err in manifest_errors:
        violations.append(
            {
                "gate": "G8",
                "code": err["code"],
                "severity": "ERROR",
                "line": None,
                "offending": manifest.get("veriloop_gate"),
                "message": err["message"],
                "fix_hint": "Re-export verified_manifest.json from a PASSED VeriLoop G1-G7 workspace.",
            }
        )

    wl = build_manifest_numeric_whitelist(manifest, section_whitelist=section_whitelist)
    v1_ext = extract_experimental_numbers(v1_text)
    v0_ext = extract_experimental_numbers(v0_text) if v0_text is not None else None

    # 1. Numerical whitelist & sign-flip check
    for item in v1_ext["numbers"]:
        val = item["value"]
        if not _value_in_whitelist(val, wl["values"], allow_rounding=allow_rounding, raw=item["raw"]):
            if _is_sign_flip(val, wl["values"]):
                violations.append(
                    {
                        "gate": "G8",
                        "code": "SIGN_FLIP_IN_POLISH",
                        "severity": "ERROR",
                        "line": item["line"],
                        "offending": item["raw"],
                        "message": (
                            f"Sign flip detected on line {item['line']}: reported {item['raw']!r} has opposite "
                            f"sign to manifest value {-val}."
                        ),
                        "fix_hint": f"Restore exact sign ({-val}) from verified_manifest.json.",
                    }
                )
            else:
                violations.append(
                    {
                        "gate": "G8",
                        "code": "NUMBER_NOT_IN_MANIFEST",
                        "severity": "ERROR",
                        "line": item["line"],
                        "offending": item["raw"],
                        "message": (
                            f"Number {item['raw']!r} (line {item['line']}) is not in verified_manifest.json "
                            f"or section whitelist."
                        ),
                        "fix_hint": f"Restore exact manifest value; allowed values: {sorted(wl['values'])[:20]}.",
                    }
                )

    # 1b. Confidence interval exact-pair check
    for ci in v1_ext["cis"]:
        matched = any(
            math.isclose(ci["low"], alo, abs_tol=1e-9) and math.isclose(ci["high"], ahi, abs_tol=1e-9)
            for alo, ahi in wl["cis"]
        )
        if not matched:
            violations.append(
                {
                    "gate": "G8",
                    "code": "CI_MISMATCH",
                    "severity": "ERROR",
                    "line": ci["line"],
                    "offending": ci["raw"],
                    "message": f"Confidence interval {ci['raw']} does not match any ci_95 pair in verified_manifest.json.",
                    "fix_hint": f"Use exact ci_95 from verified_manifest.json: {wl['cis']}.",
                }
            )

    # 1c. Bidirectional fact retention (prevent silent omission of manifest numbers/CIs from v0)
    if v0_ext is not None and strict_fact_retention:
        v1_vals = {it["value"] for it in v1_ext["numbers"]}
        v0_manifest_vals = {
            it["value"] for it in v0_ext["numbers"] if _value_in_whitelist(it["value"], wl["values"])
        }
        dropped_vals = sorted(
            val for val in v0_manifest_vals if not any(math.isclose(val, x, abs_tol=1e-9) for x in v1_vals)
        )
        if dropped_vals:
            violations.append(
                {
                    "gate": "G8",
                    "code": "NUMBER_DROPPED_IN_POLISH",
                    "severity": "ERROR",
                    "line": None,
                    "offending": dropped_vals,
                    "message": f"Polish silently omitted manifest number(s) present in draft v0: {dropped_vals}.",
                    "fix_hint": f"Restore omitted verified number(s) from v0: {dropped_vals}.",
                }
            )

        v1_cis = [(c["low"], c["high"]) for c in v1_ext["cis"]]
        for c0 in v0_ext["cis"]:
            in_manifest = any(
                math.isclose(c0["low"], alo, abs_tol=1e-9) and math.isclose(c0["high"], ahi, abs_tol=1e-9)
                for alo, ahi in wl["cis"]
            )
            in_v1 = any(
                math.isclose(c0["low"], lo1, abs_tol=1e-9) and math.isclose(c0["high"], hi1, abs_tol=1e-9)
                for lo1, hi1 in v1_cis
            )
            if in_manifest and not in_v1:
                violations.append(
                    {
                        "gate": "G8",
                        "code": "CI_DROPPED_IN_POLISH",
                        "severity": "ERROR",
                        "line": None,
                        "offending": c0["raw"],
                        "message": f"Polish silently dropped confidence interval {c0['raw']} present in draft v0.",
                        "fix_hint": f"Preserve exact 95% CI {c0['raw']} from draft v0.",
                    }
                )

    # 1d. p-value whitelist check
    for pv in v1_ext["p_values"]:
        if not wl["p_values"]:
            violations.append(
                {
                    "gate": "G8",
                    "code": "UNSUPPORTED_P_VALUE",
                    "severity": "ERROR",
                    "line": pv["line"],
                    "offending": pv["raw"],
                    "message": f"Polished draft claims p-value {pv['raw']!r}, but verified_manifest.json contains no p_value.",
                    "fix_hint": "Remove fabricated p-value or report only intervals/metrics present in verified_manifest.json.",
                }
            )
        else:
            op = str(pv.get("op", "")).lower()
            if "<" in op or "\\le" in op:
                ok = any(mp <= pv["value"] + 1e-12 for mp in wl["p_values"])
            else:
                ok = any(math.isclose(mp, pv["value"], abs_tol=1e-9) for mp in wl["p_values"])
            if not ok:
                violations.append(
                    {
                        "gate": "G8",
                        "code": "P_VALUE_MISMATCH",
                        "severity": "ERROR",
                        "line": pv["line"],
                        "offending": pv["raw"],
                        "message": f"Reported {pv['raw']!r} is inconsistent with manifest p_values {wl['p_values']}.",
                        "fix_hint": f"Report only p-values supported by {wl['p_values']}.",
                    }
                )

    # 2. Citation & cross-reference conservation (v0 vs v1)
    cites_v0 = extract_citation_keys(v0_text) if v0_text is not None else None
    cites_v1 = extract_citation_keys(v1_text)
    if v0_text is not None and strict_cite_conservation and cites_v0 != cites_v1:
        added = sorted(cites_v1 - cites_v0)
        dropped = sorted(cites_v0 - cites_v1)
        if added:
            violations.append(
                {
                    "gate": "G8",
                    "code": "CITATION_ADDED_IN_POLISH",
                    "severity": "ERROR",
                    "line": None,
                    "offending": added,
                    "message": f"Polish introduced new citation key(s) absent from draft v0: {added}.",
                    "fix_hint": "Remove newly invented citations or add them via verified bibliography before polish.",
                }
            )
        if dropped:
            violations.append(
                {
                    "gate": "G8",
                    "code": "CITATION_DROPPED_IN_POLISH",
                    "severity": "ERROR",
                    "line": None,
                    "offending": dropped,
                    "message": f"Polish dropped citation key(s) present in draft v0: {dropped}.",
                    "fix_hint": f"Restore dropped citation key(s): {dropped}.",
                }
            )

    if v0_text is not None and strict_ref_conservation:
        refs_v0, refs_v1 = extract_refs(v0_text), extract_refs(v1_text)
        if refs_v0 != refs_v1:
            violations.append(
                {
                    "gate": "G8",
                    "code": "REF_DRIFT_IN_POLISH",
                    "severity": "ERROR",
                    "line": None,
                    "offending": {"added": sorted(refs_v1 - refs_v0), "dropped": sorted(refs_v0 - refs_v1)},
                    "message": f"\\ref{{}} set changed during polish (v0={sorted(refs_v0)}, v1={sorted(refs_v1)}).",
                    "fix_hint": "Preserve all \\ref{} keys verbatim from v0.",
                }
            )
        labels_v0, labels_v1 = extract_labels(v0_text), extract_labels(v1_text)
        if labels_v0 != labels_v1:
            violations.append(
                {
                    "gate": "G8",
                    "code": "LABEL_DRIFT_IN_POLISH",
                    "severity": "ERROR",
                    "line": None,
                    "offending": {"added": sorted(labels_v1 - labels_v0), "dropped": sorted(labels_v0 - labels_v1)},
                    "message": f"\\label{{}} set changed during polish (v0={sorted(labels_v0)}, v1={sorted(labels_v1)}).",
                    "fix_hint": "Preserve all \\label{} keys verbatim from v0.",
                }
            )

    # 3. Claim-strength ceiling & forbidden_words check (EN + ZH)
    max_rank, max_label = _max_allowed_ceiling(manifest)
    has_sig_p = any(pv < 0.05 for pv in wl["p_values"])
    clean_v1_lines = _normalize_text_for_audit(v1_text).splitlines()
    v0_lower = _normalize_text_for_audit(v0_text).lower() if v0_text else ""
    v0_had_hedge = bool(HEDGE_RE.search(v0_lower)) if v0_text else False

    forbidden_entries: list[tuple[str, str]] = []
    for cl in manifest.get("claims_allowed", []) or []:
        if not isinstance(cl, dict):
            continue
        cid = str(cl.get("id", "claim"))
        for fw in cl.get("forbidden_words", []) or []:
            if isinstance(fw, str) and fw.strip():
                forbidden_entries.append((cid, fw.strip()))

    for lineno, line in enumerate(clean_v1_lines, 1):
        if not line.strip():
            continue
        for cid, fw in forbidden_entries:
            is_cjk = bool(re.search(r"[\u4e00-\u9fff]", fw))
            pat = re.compile(re.escape(fw), re.I) if is_cjk else re.compile(r"\b" + re.escape(fw) + r"\b", re.I)
            if pat.search(line):
                violations.append(
                    {
                        "gate": "G8",
                        "code": "FORBIDDEN_CLAIM_PHRASE",
                        "severity": "ERROR",
                        "line": lineno,
                        "offending": fw,
                        "message": f"Phrase {fw!r} violates forbidden_words for claim {cid} on line {lineno}.",
                        "fix_hint": f"Replace {fw!r} with hedged phrasing consistent with {max_label}.",
                    }
                )

        if max_rank < 5:
            for _, pat in STRONG_ASSERTION_PATTERNS:
                m = pat.search(line)
                if m:
                    escalation_note = " (escalated from hedged v0)" if v0_had_hedge else ""
                    violations.append(
                        {
                            "gate": "G8",
                            "code": "CLAIM_STRENGTH_ESCALATION",
                            "severity": "ERROR",
                            "line": lineno,
                            "offending": m.group(0),
                            "message": (
                                f"Strong assertion {m.group(0)!r} on line {lineno} exceeds manifest "
                                f"claim_ceiling={max_label!r}{escalation_note}."
                            ),
                            "fix_hint": (
                                f"Downgrade {m.group(0)!r} to evidence-matched verbs (e.g., 'indicates', "
                                "'suggests', 'demonstrates on the evaluated benchmarks')."
                            ),
                        }
                    )
            for _, zpat in ZH_STRONG_ASSERTION_PATTERNS:
                zm = zpat.search(line)
                if zm:
                    violations.append(
                        {
                            "gate": "G8",
                            "code": "ZH_CLAIM_STRENGTH_ESCALATION",
                            "severity": "ERROR",
                            "line": lineno,
                            "offending": zm.group(0),
                            "message": (
                                f"Chinese strong assertion {zm.group(0)!r} on line {lineno} exceeds manifest "
                                f"claim_ceiling={max_label!r}."
                            ),
                            "fix_hint": f"Downgrade {zm.group(0)!r} to scoped empirical wording (e.g., '实验结果表明', '在所测基准上显示').",
                        }
                    )

        if not has_sig_p and max_rank < 4:
            sm = STAT_SIG_RE.search(line) or ZH_STAT_SIG_RE.search(line)
            if sm:
                violations.append(
                    {
                        "gate": "G8",
                        "code": "UNSUPPORTED_SIGNIFICANCE_CLAIM",
                        "severity": "ERROR",
                        "line": lineno,
                        "offending": sm.group(0),
                        "message": (
                            f"Phrase {sm.group(0)!r} on line {lineno} asserts statistical significance, "
                            "but verified_manifest.json has no p_value < 0.05."
                        ),
                        "fix_hint": "Report observed differences with confidence intervals instead of claiming statistical significance.",
                    }
                )

    # 4. Direction / negation polarity preservation (inspired by AERS aigc_audit compare)
    clean_v1_full = _normalize_text_for_audit(v1_text)
    clean_v0_full = _normalize_text_for_audit(v0_text) if v0_text is not None else None
    edit_ratio: float | None = None
    if clean_v0_full is not None:
        edit_ratio = round(1.0 - difflib.SequenceMatcher(None, clean_v0_full, clean_v1_full).ratio(), 4)
        if max_edit_ratio is not None and edit_ratio > max_edit_ratio:
            violations.append(
                {
                    "gate": "G8",
                    "code": "SECTION_EDIT_CAP_EXCEEDED",
                    "severity": "ERROR",
                    "line": None,
                    "offending": edit_ratio,
                    "message": f"Section edit ratio {edit_ratio:.2%} exceeds per-section cap {max_edit_ratio:.2%}.",
                    "fix_hint": "Keep polishing edits localized and preserve empirical framing from v0.",
                }
            )
        if check_polarity_flip:
            polarity_flagged = False
            v0_neg = bool(EXPLICIT_NEGATION_RE.search(clean_v0_full))
            v1_neg = bool(EXPLICIT_NEGATION_RE.search(clean_v1_full))
            if v0_neg and not v1_neg:
                polarity_flagged = True
                violations.append(
                    {
                        "gate": "G8",
                        "code": "DIRECTION_OR_NEGATION_FLIP",
                        "severity": "ERROR",
                        "line": None,
                        "offending": "negation_dropped",
                        "message": "Draft v0 contained an explicit negation/null-effect qualifier that disappeared in v1.",
                        "fix_hint": "Restore the original negation or null-finding qualifier from v0.",
                    }
                )

            # Sentence-aligned polarity & negation verification (handles multi-sentence sections with mixed directions)
            sents_v0 = _split_audit_sentences(clean_v0_full)
            sents_v1 = _split_audit_sentences(clean_v1_full)
            aligned_pairs = _align_sentence_pairs(sents_v0, sents_v1)
            for s0, s1 in aligned_pairs:
                if polarity_flagged:
                    break
                s0_neg = bool(EXPLICIT_NEGATION_RE.search(s0))
                s1_neg = bool(EXPLICIT_NEGATION_RE.search(s1))
                if s0_neg != s1_neg:
                    polarity_flagged = True
                    violations.append(
                        {
                            "gate": "G8",
                            "code": "DIRECTION_OR_NEGATION_FLIP",
                            "severity": "ERROR",
                            "line": None,
                            "offending": "sentence_negation_inverted",
                            "message": f"Negation polarity inverted in aligned sentence: v0={s0[:90]!r} vs v1={s1[:90]!r}.",
                            "fix_hint": "Preserve the exact negation/null-finding qualifier from v0.",
                        }
                    )
                    break
                p0 = _sentence_polarity_sign(s0)
                p1 = _sentence_polarity_sign(s1)
                if p0 in (-1, 1) and p1 in (-1, 1) and p0 != p1:
                    polarity_flagged = True
                    violations.append(
                        {
                            "gate": "G8",
                            "code": "DIRECTION_OR_NEGATION_FLIP",
                            "severity": "ERROR",
                            "line": None,
                            "offending": "sentence_direction_inverted",
                            "message": f"Empirical direction inverted in aligned sentence: v0={s0[:90]!r} vs v1={s1[:90]!r}.",
                            "fix_hint": "Restore the exact directional verb (increase vs decrease / improve vs degrade) from v0.",
                        }
                    )
                    break
                # Local verb-before-number polarity check (catches inversions inside mixed-direction sentences)
                nd0 = _num_direction_map(s0)
                nd1 = _num_direction_map(s1)
                for num_tok, d0 in nd0.items():
                    if num_tok in nd1 and nd1[num_tok] != d0:
                        polarity_flagged = True
                        violations.append(
                            {
                                "gate": "G8",
                                "code": "DIRECTION_OR_NEGATION_FLIP",
                                "severity": "ERROR",
                                "line": None,
                                "offending": f"numeric_direction_inverted:{num_tok}",
                                "message": f"Directional verb before metric {num_tok!r} inverted between v0 and v1.",
                                "fix_hint": f"Restore the original directional verb before {num_tok!r} from v0.",
                            }
                        )
                        break

            # Whole-section fallback when sentences couldn't be aligned
            if not polarity_flagged and not aligned_pairs:
                p0_all = _sentence_polarity_sign(clean_v0_full)
                p1_all = _sentence_polarity_sign(clean_v1_full)
                if p0_all in (-1, 1) and p1_all in (-1, 1) and p0_all != p1_all:
                    violations.append(
                        {
                            "gate": "G8",
                            "code": "DIRECTION_OR_NEGATION_FLIP",
                            "severity": "ERROR",
                            "line": None,
                            "offending": "direction_inverted",
                            "message": "Empirical effect direction inverted between draft v0 and polished v1.",
                            "fix_hint": "Restore the exact directional verb (increase vs decrease / drop) from v0.",
                        }
                    )

    # 5. Empirical / causal robustness gate (blocks causal claims if required robustness check failed)
    if check_robustness_gate:
        failed_checks = [
            str(rc.get("name") or rc.get("id") or "robustness_check")
            for rc in (manifest.get("robustness_checks") or [])
            if isinstance(rc, dict) and str(rc.get("status", "")).upper() in ("FAILED", "BLOCKED", "REJECTED")
        ]
        if failed_checks:
            for lineno, line in enumerate(clean_v1_lines, 1):
                cm = CAUSAL_CLAIM_RE.search(line)
                if cm:
                    violations.append(
                        {
                            "gate": "G8",
                            "code": "UNSUPPORTED_CAUSAL_CLAIM",
                            "severity": "ERROR",
                            "line": lineno,
                            "offending": cm.group(0),
                            "message": (
                                f"Causal claim {cm.group(0)!r} on line {lineno} is blocked because "
                                f"robustness check(s) failed in manifest: {failed_checks}."
                            ),
                            "fix_hint": "Downgrade to associational wording and report the failed robustness diagnostic explicitly.",
                        }
                    )

    return {
        "gate": "G8",
        "passed": len(violations) == 0,
        "violations": violations,
        "metrics": {
            "numbers_checked": len(v1_ext["numbers"]),
            "cis_checked": len(v1_ext["cis"]),
            "p_values_checked": len(v1_ext["p_values"]),
            "cites_v0_count": len(cites_v0) if cites_v0 is not None else None,
            "cites_v1_count": len(cites_v1),
            "edit_ratio": edit_ratio,
            "claim_ceiling": max_label,
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hard Gate G8: Fact, Citation-Key & Claim-Strength Diff Gate")
    ap.add_argument("--manifest", required=True, help="Path to verified_manifest.json")
    ap.add_argument("--v1", required=True, help="Polished section file (.tex/.md)")
    ap.add_argument("--v0", default=None, help="Optional pre-polish draft file (.tex/.md) for diff checks")
    ap.add_argument("--whitelist", nargs="*", default=[], help="Extra allowed numeric values for this section")
    ap.add_argument("--allow-rounding", action="store_true", help="Allow minor rounding tolerance (default: strict)")
    ap.add_argument("--allow-dropped-facts", action="store_true", help="Disable strict v0->v1 fact retention check")
    ap.add_argument("--skip-sha256", action="store_true", help="Skip manifest_sha256 check (not recommended)")
    ap.add_argument("--out-json", default=None, help="Optional path to save structured report JSON")
    args = ap.parse_args(argv)

    manifest = load_manifest(args.manifest)
    v1_text = Path(args.v1).read_text(encoding="utf-8")
    v0_text = Path(args.v0).read_text(encoding="utf-8") if args.v0 else None

    res = run_g8_fact_lock(
        manifest,
        v1_text,
        v0_text,
        section_whitelist=args.whitelist,
        verify_manifest_sha256=not args.skip_sha256,
        strict_fact_retention=not args.allow_dropped_facts,
        allow_rounding=args.allow_rounding,
    )
    if args.out_json:
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    status = "PASSED" if res["passed"] else "BLOCKED"
    print(f"GATE_G8: {status} (violations={len(res['violations'])})")
    for v in res["violations"]:
        print(f"  - [{v['code']}] {v['message']}")
    return 0 if res["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
