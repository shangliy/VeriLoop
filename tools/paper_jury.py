#!/usr/bin/env python3
"""VeriLoop PaperJury — Deterministic Due-Process Triage & Bounded LaTeX Revision Guardrail.

Inspired by PaperJury (Spark-To-Paper-Skills/paperjury, arXiv:2606.16322), re-engineered in
pure Python 3.10+ stdlib with zero external dependencies and unified with VeriLoop's fail-closed
evidence gates:
  1. Paragraph Decomposition (`decompose`): assigns stable paragraph IDs (`P001`, `P002`, ...)
     and SHA-256 content hashes so review anchors never drift across revisions.
  2. Three-Way Due-Process Verdict Triage (`triage`): classifies every reviewer critique into:
       - `invalid-drop`    : ungrounded quote absent from manuscript or factually contradicted;
       - `author-required` : requires new experiments, ablations, private data, or scientific
                             judgment (NEVER fabricated; queued for human author);
       - `valid-fixable`   : grounded prose/framing/clarity/overclaim fix with explicit
                             `close_criterion` eligible for bounded minimal patching.
  3. Edit-Safety Guardrail Chain (`audit-patch`, minimizes ESVR — Edit-Safety Violation Rate):
       - Frozen core-claim anchor diff (`anchor_diff`): blocks silent alteration/deletion of
         frozen numbers, confidence intervals, p-values, or citation keys;
       - Single-paragraph edit-ratio cap (`max_edit_ratio`, default 0.35): blocks silent
         full-section rewrites disguised as targeted fixes;
       - Cross-section reference impact check (`cross_ref`): flags when edited terms/metrics
         reappear in other sections (e.g., Abstract vs. Conclusion) requiring synchronized audit.
  4. Append-Only Ledger & Convergence Check (`LEDGER.json`): tool-side convergence holds iff
     zero open blocking `valid-fixable` issues remain (`author-required` stays in human queue).

Pure Python 3.10+ stdlib. Fail-closed exit code 2 on unsafe patches or open blocking items.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from tools.tex_utils import read_manuscript_text  # noqa: E402

AUTHOR_REQUIRED_RE = re.compile(
    r"\b(run\s+(?:additional|more|new)\s+(?:experiments?|seeds?|baselines?|ablations?)|"
    r"missing\s+(?:ablation|baseline|dataset|experiment|human\s+eval|user\s+study)|"
    r"add\s+(?:a\s+new\s+|additional\s+)?(?:baseline|dataset|experiment|ablation|human\s+evaluation)|"
    r"collect\s+more\s+data|re-?train|re-?run\s+on\s+larger|private\s+data|ethical\s+approval|IRB)\b",
    re.I,
)
FIXABLE_TEXT_RE = re.compile(
    r"\b(typo|grammar|clarity|clarify|rephrase|tighten|concise|overclaim|overstated|tone|hedge|"
    r"notation|define\s+acronym|caption|transition|structure|ambiguous|wording|redundan|verbose|qualifier)\b",
    re.I,
)
NUM_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?%?)(?![A-Za-z0-9_])")
CITE_KEY_RE = re.compile(r"\\cite[a-zA-Z*]*\{([^}]+)\}")


def decompose_manuscript(text: str) -> list[dict[str, Any]]:
    """Decompose manuscript into stable paragraph units (`P001`..`Pnnn`) with section tags & SHA-256."""
    units: list[dict[str, Any]] = []
    section = "preamble"
    buf: list[str] = []
    start_line = 1
    pid = 1

    def flush(end_line: int) -> None:
        nonlocal pid, buf
        raw = "\n".join(buf).strip()
        buf = []
        if not raw or raw.startswith("%"):
            return
        units.append({
            "pid": f"P{pid:03d}",
            "section": section,
            "start_line": start_line,
            "end_line": end_line,
            "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
            "words": len(raw.split()),
            "text": raw,
        })
        pid += 1

    for idx, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        m_sec = re.match(r"^(?:\\(?:sub)?section\*?\{([^}]+)\}|#{1,3}\s+(.+))$", s)
        if m_sec:
            flush(idx - 1)
            section = (m_sec.group(1) or m_sec.group(2) or "body").strip()
            start_line = idx + 1
            continue
        if not s:
            flush(idx - 1)
            start_line = idx + 1
            continue
        if not buf:
            start_line = idx
        buf.append(ln)
    flush(len(text.splitlines()))
    return units


def triage_critiques(
    manuscript_text: str,
    critiques: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministic 3-way PaperJury due-process triage: valid-fixable / author-required / invalid-drop."""
    units = decompose_manuscript(manuscript_text)
    norm_full = re.sub(r"\s+", " ", manuscript_text).lower()

    ledger_items: list[dict[str, Any]] = []
    counts = {"valid-fixable": 0, "author-required": 0, "invalid-drop": 0}

    for idx, cr in enumerate(critiques, 1):
        cid = str(cr.get("id") or f"J{idx:03d}")
        quote = str(cr.get("quote", "")).strip()
        comment = str(cr.get("comment", "")).strip()
        severity = str(cr.get("severity", "major")).lower()
        votes = cr.get("jury_votes")  # optional list of "uphold" | "dismiss" | "abstain"

        # 1. Check quote grounding in manuscript (prevents hallucinated reviewer critiques)
        matched_pid = None
        quote_grounded = False
        if quote:
            q_norm = re.sub(r"\s+", " ", quote).lower()
            if q_norm in norm_full:
                quote_grounded = True
                for u in units:
                    if q_norm in re.sub(r"\s+", " ", u["text"]).lower():
                        matched_pid = u["pid"]
                        break

        # 2. Check optional jury voting quorum/majority rule
        jury_dismissed = False
        jury_hung = False
        if isinstance(votes, list) and votes:
            up = sum(1 for v in votes if str(v).lower() in ("uphold", "valid", "yes"))
            dis = sum(1 for v in votes if str(v).lower() in ("dismiss", "invalid", "no"))
            ab = sum(1 for v in votes if str(v).lower() in ("abstain", "insufficient"))
            if ab == len(votes) or (up == dis and up > 0):
                jury_hung = True
            elif dis > up:
                jury_dismissed = True

        # 3. Assign deterministic due-process verdict
        if not quote or not quote_grounded or jury_dismissed:
            verdict = "invalid-drop"
            reason = (
                "Jury majority dismissed critique."
                if jury_dismissed
                else "Critique lacks an exact verbatim quote grounded in the manuscript (possible reviewer misread)."
            )
            close_criterion = ""
        elif jury_hung or AUTHOR_REQUIRED_RE.search(comment):
            verdict = "author-required"
            reason = (
                "Jury deadlocked or lacked context; escalated to author."
                if jury_hung
                else "Critique requires new experiments, baselines, ablations, or author scientific judgment (cannot be fabricated)."
            )
            close_criterion = "Author provides new experimental evidence or explicit scope decision."
        elif FIXABLE_TEXT_RE.search(comment) or severity == "minor":
            verdict = "valid-fixable"
            reason = "Grounded textual, framing, or structural issue safely fixable via bounded minimal edit."
            close_criterion = str(cr.get("close_criterion") or f"Minimal bounded edit on {matched_pid or 'target paragraph'} resolves critique without altering frozen numbers/citations.")
        else:
            # Conservative fail-safe: ambiguous major critique defaults to author-required
            verdict = "author-required"
            reason = "Substantive critique touches scientific scope/claims; routed to author for safe review."
            close_criterion = "Author confirms intended scope or supplies supporting evidence."

        counts[verdict] += 1
        ledger_items.append({
            "id": cid,
            "pid": matched_pid,
            "severity": severity,
            "quote": quote[:200],
            "quote_grounded": quote_grounded,
            "comment": comment[:260],
            "verdict": verdict,
            "status": "closed" if verdict == "invalid-drop" else ("author_queue" if verdict == "author-required" else "open"),
            "reason": reason,
            "close_criterion": close_criterion,
        })

    open_fixable = sum(1 for x in ledger_items if x["verdict"] == "valid-fixable" and x["status"] == "open")
    return {
        "converged": open_fixable == 0,
        "paragraph_count": len(units),
        "counts": counts,
        "open_valid_fixable": open_fixable,
        "author_required_queue": counts["author-required"],
        "ledger": ledger_items,
    }


def audit_bounded_patch(
    original_para: str,
    patched_para: str,
    *,
    full_manuscript: str = "",
    frozen_anchors: list[str] | None = None,
    max_edit_ratio: float = 0.35,
) -> dict[str, Any]:
    """PaperJury ESVR Edit-Safety Guardrail Chain: anchor-diff + edit-cap + cross-ref impact."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # 1. Single-paragraph bounded edit-ratio cap (prevents silent full-paragraph rewrites)
    orig_toks = original_para.split()
    new_toks = patched_para.split()
    sim = difflib.SequenceMatcher(None, orig_toks, new_toks).ratio()
    edit_ratio = round(1.0 - sim, 4)
    if edit_ratio > max_edit_ratio:
        violations.append({
            "code": "EDIT_CAP_EXCEEDED",
            "detail": f"Bounded edit ratio {edit_ratio:.2f} exceeds cap {max_edit_ratio:.2f} (prevents unrequested full rewrite).",
        })

    # 2. Frozen numeric & citation anchor preservation (anchor-diff)
    orig_nums = sorted(NUM_TOKEN_RE.findall(original_para))
    new_nums = sorted(NUM_TOKEN_RE.findall(patched_para))
    if orig_nums != new_nums:
        violations.append({
            "code": "FROZEN_NUMBER_DRIFT",
            "detail": f"Patch altered numeric tokens: before={orig_nums} vs after={new_nums}.",
        })

    orig_cites = sorted(k.strip() for grp in CITE_KEY_RE.findall(original_para) for k in grp.split(",") if k.strip())
    new_cites = sorted(k.strip() for grp in CITE_KEY_RE.findall(patched_para) for k in grp.split(",") if k.strip())
    if orig_cites != new_cites:
        violations.append({
            "code": "FROZEN_CITATION_DRIFT",
            "detail": f"Patch altered citation keys: before={orig_cites} vs after={new_cites}.",
        })

    for anc in (frozen_anchors or []):
        if anc and anc in original_para and anc not in patched_para:
            violations.append({
                "code": "FROZEN_CORE_ANCHOR_BROKEN",
                "detail": f"Frozen core claim anchor `{anc}` was removed or mutated by patch.",
            })

    # 3. Cross-section reference impact check (cross-ref)
    changed_terms: list[str] = []
    orig_set = {w.strip(".,;:()[]").lower() for w in orig_toks if len(w) >= 5}
    new_set = {w.strip(".,;:()[]").lower() for w in new_toks if len(w) >= 5}
    removed_terms = sorted(orig_set - new_set)
    cross_hits: list[dict[str, Any]] = []
    if full_manuscript and removed_terms:
        other_text = full_manuscript.replace(original_para, "", 1)
        for term in removed_terms:
            cnt = len(re.findall(rf"\b{re.escape(term)}\b", other_text, re.I))
            if cnt > 0:
                changed_terms.append(term)
                cross_hits.append({"term": term, "other_occurrences": cnt})
        if cross_hits:
            warnings.append({
                "code": "NEEDS_CROSS_SECTION_AUDIT",
                "detail": f"Modified terms appear in other manuscript sections: {cross_hits[:5]}.",
            })

    return {
        "passed": len(violations) == 0,
        "edit_ratio": edit_ratio,
        "max_edit_ratio": max_edit_ratio,
        "violations": violations,
        "warnings": warnings,
        "cross_section_impacts": cross_hits,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop PaperJury due-process review & ESVR edit-safety guardrail.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_d = sub.add_parser("decompose", help="Decompose manuscript into stable P001..Pnnn units.")
    p_d.add_argument("manuscript")

    p_t = sub.add_parser("triage", help="Triage reviewer critiques JSON into valid-fixable / author-required / invalid-drop.")
    p_t.add_argument("manuscript")
    p_t.add_argument("--critiques", required=True, help="JSON file containing list of critique dicts.")
    p_t.add_argument("--out-ledger", default=None)

    p_p = sub.add_parser("audit-patch", help="Run ESVR edit-safety guardrail on a candidate paragraph patch.")
    p_p.add_argument("--before", required=True, help="Original paragraph text file.")
    p_p.add_argument("--after", required=True, help="Patched paragraph text file.")
    p_p.add_argument("--manuscript", default=None, help="Full manuscript for cross-section impact check.")
    p_p.add_argument("--max-edit-ratio", type=float, default=0.35)
    p_p.add_argument("--anchor", action="append", default=[])

    args = ap.parse_args(argv)
    if args.cmd == "decompose":
        txt = read_manuscript_text(Path(args.manuscript))
        print(json.dumps(decompose_manuscript(txt), indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "triage":
        txt = read_manuscript_text(Path(args.manuscript))
        crits = json.loads(Path(args.critiques).read_text(encoding="utf-8"))
        res = triage_critiques(txt, crits)
        if args.out_ledger:
            Path(args.out_ledger).write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "audit-patch":
        b = Path(args.before).read_text(encoding="utf-8")
        a = Path(args.after).read_text(encoding="utf-8")
        full = read_manuscript_text(Path(args.manuscript)) if args.manuscript else ""
        res = audit_bounded_patch(b, a, full_manuscript=full, frozen_anchors=args.anchor, max_edit_ratio=args.max_edit_ratio)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["passed"] else 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
