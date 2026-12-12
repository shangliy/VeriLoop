#!/usr/bin/env python3
"""VeriLoop Paper Quality Evaluation Suite (ReferenceF1 + Blind Side-by-Side SxS Judge, stdlib-only).

Inspired by Google Research `PaperOrchestra` (`autoraters/citation_f1.py`, `sxs_paper_quality.py`,
and `sxs_lit_review_quality.py`) while maintaining VeriLoop's zero-dependency Python 3.10+ stdlib core:

  1. `citation-f1` : Computes canonical citation Precision, Recall, and F1 between a candidate
                     manuscript (`.bib` or `.tex` + `.bib`) and a ground-truth reference list
                     (`.bib` or `.json`), matching by DOI -> arXiv ID -> normalized title Jaccard.
                     Complements VeriLoop G9's anti-hallucination precision gate with recall/coverage.
  2. `sxs-prepare` : Builds a randomized, position-debiased blind A/B evaluation bundle (`paper_1` vs
                     `paper_2`) with a saved `blinding_key.json`, optional PDF page rendering via
                     `pdftoppm`, PaperOrchestra's 6-axis holistic (or 5-axis lit-review) rubric, and
                     an optional deterministic structural scorecard (`--deterministic`).
  3. `sxs-unblind` : Resolves blinded judge JSON results against `blinding_key.json` to compute
                     debiased win / tie / loss statistics for `paper_a` vs `paper_b`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.lit_search import normalize_arxiv, normalize_doi, normalize_title, title_jaccard


# ---------------------------------------------------------------------------
# BibTeX & Reference Parsing
# ---------------------------------------------------------------------------

_BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", re.S)
_CITE_RE = re.compile(r"\\(?:cite[a-zA-Z*]*|autocite|textcite|parencite)(?:\[[^\]]*\])*\{([^}]+)\}")


def _extract_bib_field(body: str, field: str) -> str:
    m = re.search(
        rf"\b{re.escape(field)}\s*=\s*(?:\{{((?:[^{{}}]|\{{[^{{}}]*\}})*)\}}|\"([^\"]*)\"|(\d+))",
        body,
        re.I | re.S,
    )
    if not m:
        return ""
    val = m.group(1) or m.group(2) or m.group(3) or ""
    val = re.sub(r"[{}]", "", val)
    return re.sub(r"\s+", " ", val).strip()


def parse_bib_entries(bib_text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    # Match entries robustly even if closing brace is at EOF without leading newline
    starts = list(re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", bib_text))
    for i, m in enumerate(starts):
        etype = m.group(1).lower()
        if etype in ("comment", "preamble", "string"):
            continue
        key = m.group(2).strip()
        end = starts[i + 1].start() if i + 1 < len(starts) else len(bib_text)
        body = bib_text[m.end():end]
        title = _extract_bib_field(body, "title")
        doi = normalize_doi(_extract_bib_field(body, "doi"))
        eprint = _extract_bib_field(body, "eprint") or _extract_bib_field(body, "url") or _extract_bib_field(body, "journal")
        arxiv_id = normalize_arxiv(eprint)
        year_s = _extract_bib_field(body, "year")
        year = int(year_s) if year_s.isdigit() else None
        entries.append({
            "key": key,
            "title": title,
            "doi": doi,
            "arxiv_id": arxiv_id,
            "year": year,
        })
    return entries


def extract_cited_keys_from_tex(tex_text: str) -> set[str]:
    no_comments = re.sub(r"(?<!\\)%.*$", "", tex_text, flags=re.M)
    keys: set[str] = set()
    for m in _CITE_RE.finditer(no_comments):
        for k in m.group(1).split(","):
            k = k.strip()
            if k:
                keys.add(k)
    return keys


def load_reference_list(path: Path, tex_path: Path | None = None) -> list[dict[str, Any]]:
    """Load references from a `.bib` or `.json` file, optionally restricting to keys cited in `tex_path`."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        items = data.get("references", data) if isinstance(data, dict) else data
        entries = []
        for idx, it in enumerate(items):
            if isinstance(it, str):
                entries.append({"key": f"ref_{idx}", "title": it, "doi": "", "arxiv_id": "", "year": None})
            elif isinstance(it, dict):
                entries.append({
                    "key": str(it.get("key") or it.get("id") or f"ref_{idx}"),
                    "title": str(it.get("title") or ""),
                    "doi": normalize_doi(it.get("doi")),
                    "arxiv_id": normalize_arxiv(it.get("arxiv_id") or it.get("eprint") or it.get("url")),
                    "year": it.get("year"),
                })
    else:
        entries = parse_bib_entries(raw)

    if tex_path and tex_path.is_file():
        cited = extract_cited_keys_from_tex(tex_path.read_text(encoding="utf-8", errors="replace"))
        entries = [e for e in entries if e["key"] in cited]
    return entries


# ---------------------------------------------------------------------------
# ReferenceF1 Evaluator (PaperOrchestra `citation_f1.py` semantics)
# ---------------------------------------------------------------------------

def _entries_match(a: dict[str, Any], b: dict[str, Any], title_threshold: float = 0.85) -> tuple[bool, str]:
    if a.get("doi") and b.get("doi") and a["doi"] == b["doi"]:
        return True, "doi"
    if a.get("arxiv_id") and b.get("arxiv_id") and a["arxiv_id"] == b["arxiv_id"]:
        return True, "arxiv_id"
    ta, tb = normalize_title(a.get("title")), normalize_title(b.get("title"))
    if ta and tb and ta == tb:
        return True, "exact_title"
    if ta and tb and title_jaccard(ta, tb) >= title_threshold:
        return True, "title_jaccard"
    return False, ""


def compute_citation_f1(
    predicted: list[dict[str, Any]],
    ground_truth: list[dict[str, Any]],
    title_threshold: float = 0.85,
) -> dict[str, Any]:
    """Compute canonical Reference Precision, Recall, and F1 with greedy 1-to-1 matching."""
    matched_gt_indices: set[int] = set()
    matched_pairs: list[dict[str, Any]] = []
    extra_predicted: list[dict[str, Any]] = []

    for pred in predicted:
        best_idx = None
        best_how = ""
        best_sim = -1.0
        for gi, gt in enumerate(ground_truth):
            if gi in matched_gt_indices:
                continue
            ok, how = _entries_match(pred, gt, title_threshold=title_threshold)
            if ok:
                sim = 2.0 if how in ("doi", "arxiv_id", "exact_title") else title_jaccard(pred.get("title"), gt.get("title"))
                if sim > best_sim:
                    best_sim = sim
                    best_idx = gi
                    best_how = how
        if best_idx is not None:
            matched_gt_indices.add(best_idx)
            matched_pairs.append({
                "predicted_key": pred.get("key"),
                "predicted_title": pred.get("title"),
                "gt_key": ground_truth[best_idx].get("key"),
                "gt_title": ground_truth[best_idx].get("title"),
                "match_via": best_how,
            })
        else:
            extra_predicted.append({"key": pred.get("key"), "title": pred.get("title")})

    missing_gt = [
        {"key": gt.get("key"), "title": gt.get("title")}
        for gi, gt in enumerate(ground_truth)
        if gi not in matched_gt_indices
    ]

    tp = len(matched_pairs)
    precision = (tp / len(predicted)) if predicted else (1.0 if not ground_truth else 0.0)
    recall = (tp / len(ground_truth)) if ground_truth else (1.0 if not predicted else 0.0)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "predicted_count": len(predicted),
        "ground_truth_count": len(ground_truth),
        "matched_count": tp,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "matched": matched_pairs,
        "missing_ground_truth": missing_gt,
        "extra_predicted": extra_predicted,
    }


# ---------------------------------------------------------------------------
# Side-by-Side (SxS) Blind A/B Evaluation (PaperOrchestra `sxs_*` semantics)
# ---------------------------------------------------------------------------

SXS_HOLISTIC_PROMPT = """You are an expert AI researcher and area chair for top-tier conferences (ICML, NeurIPS, ICLR, SIGIR, ACL).
Perform a blind Side-by-Side (SxS) holistic comparison of two manuscripts (`paper_1` vs `paper_2`).
Ordering is randomized and carries no signal. Do NOT reward verbosity alone.

Evaluate both papers independently before choosing a winner across 6 criteria:
1. Scientific Depth & Soundness (rigor, ablations, evidence grounding)
2. Technical Execution (clarity of method, algorithmic precision)
3. Organization & Logical Flow (Abstract -> Intro -> Method -> Experiments -> Conclusion)
4. Clarity & Precision of Writing (concise, formal, zero AI fluff)
5. Presentation of Evidence & Formatting (figures/tables referenced, zero overflows, page compliance)
6. Professional Academic Style (consistent notation and domain terminology)

Return strictly valid JSON:
{
  "paper_1_holistic_analysis": "...",
  "paper_2_holistic_analysis": "...",
  "comparison_justification": "...",
  "winner": "paper_1" | "paper_2" | "tie"
}
"""

SXS_LIT_REVIEW_PROMPT = """You are an expert AI researcher reviewing Literature Review sections (Introduction + Related Work).
Perform a blind Side-by-Side (SxS) comparison of `paper_1` vs `paper_2` across 5 criteria:
1. Problem Framing & Motivation
2. Coverage of Prior Work
3. Organization & Synthesis (thematic synthesis vs laundry-list)
4. Positioning of the Contribution
5. Writing Quality & Readability

Return strictly valid JSON:
{
  "paper_1_analysis": "...",
  "paper_2_analysis": "...",
  "comparison_justification": "...",
  "winner": "paper_1" | "paper_2" | "tie"
}
"""


def _read_manuscript_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf" and shutil.which("pdftotext"):
        p = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout
    return path.read_text(encoding="utf-8", errors="replace")


def _deterministic_structural_profile(text: str) -> dict[str, Any]:
    """Compute a reproducible zero-API structural scorecard for baseline SxS comparison."""
    words = re.findall(r"[A-Za-z0-9]+", text)
    sections = len(re.findall(r"(?:\\section\*?\{|^#{1,2}\s+\S)", text, re.M))
    cites = len(extract_cited_keys_from_tex(text)) + len(re.findall(r"\[\d+(?:,\s*\d+)*\]", text))
    floats = len(re.findall(r"(?:\\begin\{(?:figure|table)\*?\}|\b(?:Figure|Table)\s+\d+)", text))
    unresolved = len(re.findall(r"(?:\[\?\]|\(\?\)|(?<![\w?])\?\?(?![\w?]))", text))
    ai_cliches = len(re.findall(
        r"\b(?:delve into|groundbreaking|revolutionary|paradigm shift|testament to|tapestry of|meticulously)\b",
        text,
        re.I,
    ))
    score = (
        min(3.0, sections * 0.5)
        + min(2.5, cites * 0.25)
        + min(2.0, floats * 0.5)
        + (1.5 if len(words) >= 300 else len(words) / 200.0)
        - 1.5 * unresolved
        - 0.5 * ai_cliches
    )
    return {
        "word_count": len(words),
        "sections": sections,
        "citations_detected": cites,
        "figures_or_tables": floats,
        "unresolved_markers": unresolved,
        "ai_cliches": ai_cliches,
        "structural_score": round(max(0.0, score), 3),
    }


def prepare_sxs_bundle(
    paper_a: Path,
    paper_b: Path,
    out_dir: Path,
    *,
    mode: str = "holistic",
    seed: int = 42,
    render_pages: bool = True,
    deterministic_judge: bool = False,
) -> dict[str, Any]:
    """Create a position-debiased blind SxS evaluation bundle for two manuscripts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    swapped = bool(rng.randint(0, 1))
    slot1_path, slot2_path = (paper_b, paper_a) if swapped else (paper_a, paper_b)

    blinding_key = {
        "seed": seed,
        "swapped": swapped,
        "paper_1": "paper_b" if swapped else "paper_a",
        "paper_2": "paper_a" if swapped else "paper_b",
        "paper_a_path": str(paper_a),
        "paper_b_path": str(paper_b),
    }

    slot_images: dict[str, list[str]] = {"paper_1": [], "paper_2": []}
    if render_pages and shutil.which("pdftoppm"):
        for slot, pth in (("paper_1", slot1_path), ("paper_2", slot2_path)):
            if pth.suffix.lower() == ".pdf" and pth.is_file():
                sdir = out_dir / f"{slot}_pages"
                sdir.mkdir(parents=True, exist_ok=True)
                subprocess.run(["pdftoppm", "-png", "-r", "120", str(pth), str(sdir / slot)], capture_output=True)
                slot_images[slot] = [str(x) for x in sorted(sdir.glob(f"{slot}-*.png"))]

    text1 = _read_manuscript_text(slot1_path)
    text2 = _read_manuscript_text(slot2_path)
    prompt = SXS_LIT_REVIEW_PROMPT if mode == "lit-review" else SXS_HOLISTIC_PROMPT

    bundle = {
        "mode": mode,
        "system_prompt": prompt,
        "paper_1": {
            "sha256": hashlib.sha256(text1.encode("utf-8")).hexdigest()[:16],
            "char_count": len(text1),
            "page_images": slot_images["paper_1"],
            "text_excerpt": text1[:20000],
        },
        "paper_2": {
            "sha256": hashlib.sha256(text2.encode("utf-8")).hexdigest()[:16],
            "char_count": len(text2),
            "page_images": slot_images["paper_2"],
            "text_excerpt": text2[:20000],
        },
    }

    bundle_path = out_dir / "sxs_bundle.json"
    key_path = out_dir / "blinding_key.json"
    bundle_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    key_path.write_text(json.dumps(blinding_key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    result: dict[str, Any] = {
        "bundle_path": str(bundle_path),
        "blinding_key_path": str(key_path),
        "mode": mode,
        "paper_1_pages": len(slot_images["paper_1"]),
        "paper_2_pages": len(slot_images["paper_2"]),
    }

    if deterministic_judge:
        p1 = _deterministic_structural_profile(text1)
        p2 = _deterministic_structural_profile(text2)
        if abs(p1["structural_score"] - p2["structural_score"]) < 0.25:
            winner = "tie"
        elif p1["structural_score"] > p2["structural_score"]:
            winner = "paper_1"
        else:
            winner = "paper_2"
        judge_out = {
            "provider": "deterministic",
            "paper_1_metrics": p1,
            "paper_2_metrics": p2,
            "comparison_justification": (
                f"Deterministic structural score: paper_1={p1['structural_score']} vs paper_2={p2['structural_score']}"
            ),
            "winner": winner,
        }
        judge_path = out_dir / "sxs_judgment.json"
        judge_path.write_text(json.dumps(judge_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        result["judgment_path"] = str(judge_path)
        result["unblinded"] = unblind_sxs_results([judge_out], [blinding_key])

    return result


def unblind_sxs_results(
    judgments: list[dict[str, Any]],
    blinding_keys: list[dict[str, Any]],
) -> dict[str, Any]:
    """Unblind one or more SxS judgment payloads against their corresponding blinding keys."""
    if len(judgments) != len(blinding_keys):
        raise ValueError("judgments and blinding_keys must have identical length")
    counts = {"paper_a": 0, "paper_b": 0, "tie": 0, "invalid": 0}
    details: list[dict[str, Any]] = []
    for j, k in zip(judgments, blinding_keys):
        raw_w = str(j.get("winner", "")).strip().lower()
        if raw_w == "tie":
            resolved = "tie"
        elif raw_w in ("paper_1", "paper_2"):
            resolved = str(k.get(raw_w, "invalid"))
        else:
            resolved = "invalid"
        counts[resolved if resolved in counts else "invalid"] += 1
        details.append({"blind_winner": raw_w, "resolved_winner": resolved, "swapped": bool(k.get("swapped"))})
    valid_total = counts["paper_a"] + counts["paper_b"] + counts["tie"]
    return {
        "total": len(judgments),
        "counts": counts,
        "paper_a_win_rate": round(counts["paper_a"] / valid_total, 4) if valid_total else 0.0,
        "paper_b_win_rate": round(counts["paper_b"] / valid_total, 4) if valid_total else 0.0,
        "tie_rate": round(counts["tie"] / valid_total, 4) if valid_total else 0.0,
        "details": details,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def compute_alce_citation_scores(
    text: str,
    bib_entries: dict[str, dict[str, Any]],
    *,
    min_overlap: float = 0.12,
) -> dict[str, Any]:
    """EMNLP ALCE dual-axis citation audit (Paul Klay Rule 16).

    Computes two independent citation-grounding scores:
      - Citation Recall: fraction of empirical/prior-work claim sentences that carry >=1 citation.
      - Citation Precision: fraction of attached citations whose BibTeX title/keywords lexically
        align with the claim sentence (catches decorative/off-topic citations).
    """
    stop = {
        "the", "and", "for", "that", "with", "this", "from", "are", "was", "were", "have",
        "has", "had", "not", "but", "our", "their", "they", "into", "over", "such", "than",
        "using", "used", "can", "may", "will", "been", "paper", "study", "work", "method",
        "approach", "model", "results", "show", "shows", "report", "reports",
    }
    def _toks(s: str) -> set[str]:
        return {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", s) if w.lower() not in stop}

    cite_rx = re.compile(r"\\cite[a-zA-Z*]*\{([^}]+)\}")
    # Sentences that make verifiable external/empirical assertions requiring citation or own-table anchor
    prior_claim_rx = re.compile(
        r"\b(prior\s+work|previous\s+studies|existing\s+methods|literature\s+shows|"
        r"has\s+been\s+shown|studies\s+report|benchmarks?\s+report|et\s+al\.|"
        r"according\s+to|reported\s+\d+(?:\.\d+)?%|\d+(?:\.\d+)?%\s+(?:fabrication|failure|error)\s+rate)\b",
        re.I,
    )
    own_result_rx = re.compile(r"\b(Table~\ref|Figure~\ref|Appendix|our\s+evaluation|our\s+experiments|we\s+observe|we\s+measure)\b", re.I)

    body = re.sub(r"(?<!\\)%[^\n]*", "", text)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if len(s.strip()) >= 20]

    claim_sents = 0
    cited_claim_sents = 0
    uncited_examples: list[str] = []

    total_attached = 0
    supported_attached = 0
    unsupported_citations: list[dict[str, Any]] = []

    for sent in sentences:
        keys_raw = [k.strip() for grp in cite_rx.findall(sent) for k in grp.split(",") if k.strip()]
        is_prior_claim = bool(prior_claim_rx.search(sent) and not own_result_rx.search(sent))
        if is_prior_claim or keys_raw:
            claim_sents += 1
            if keys_raw:
                cited_claim_sents += 1
            else:
                uncited_examples.append(sent[:160])

        if keys_raw:
            sent_clean = cite_rx.sub("", sent)
            s_toks = _toks(sent_clean)
            for k in keys_raw:
                total_attached += 1
                entry = bib_entries.get(k)
                if not entry:
                    unsupported_citations.append({"key": k, "reason": "MISSING_IN_BIB", "sentence": sent[:140]})
                    continue
                ref_text = " ".join(str(entry.get(f, "")) for f in ("title", "author", "abstract", "venue", "journal", "booktitle"))
                r_toks = _toks(ref_text)
                if not s_toks or not r_toks:
                    supported_attached += 1
                    continue
                overlap = len(s_toks & r_toks) / max(1, min(len(s_toks), len(r_toks)))
                if overlap >= min_overlap or (k.lower() in sent_clean.lower()):
                    supported_attached += 1
                else:
                    unsupported_citations.append({
                        "key": k,
                        "reason": f"LOW_TOPICAL_OVERLAP({overlap:.2f}<{min_overlap})",
                        "title": str(entry.get("title", ""))[:100],
                        "sentence": sent[:140],
                    })

    recall = round(cited_claim_sents / claim_sents, 4) if claim_sents else 1.0
    precision = round(supported_attached / total_attached, 4) if total_attached else 1.0
    f1 = round(2 * precision * recall / (precision + recall), 4) if (precision + recall) else 0.0
    return {
        "alce_citation_recall": recall,
        "alce_citation_precision": precision,
        "alce_f1": f1,
        "claim_sentences": claim_sents,
        "cited_claim_sentences": cited_claim_sents,
        "total_attached_citations": total_attached,
        "supported_attached_citations": supported_attached,
        "uncited_claims": uncited_examples[:10],
        "weak_or_missing_citations": unsupported_citations[:15],
    }


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="veriloop eval-paper",
        description="Automated paper quality evaluation: ReferenceF1 citation coverage + blind Side-by-Side (SxS) judging.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_f1 = sub.add_parser("citation-f1", help="Compute canonical Reference Precision / Recall / F1 against ground-truth refs.")
    p_f1.add_argument("--pred-bib", required=True, help="Predicted .bib or .json references file.")
    p_f1.add_argument("--gt-bib", required=True, help="Ground-truth .bib or .json references file.")
    p_f1.add_argument("--pred-tex", default=None, help="Optional .tex file to restrict predicted refs to actually cited keys.")
    p_f1.add_argument("--title-threshold", type=float, default=0.85)
    p_f1.add_argument("--min-f1", type=float, default=None, help="Optional fail-closed minimum F1 threshold (exit 1 if below).")

    p_sxs = sub.add_parser("sxs-prepare", help="Create position-debiased blind A/B comparison bundle for two manuscripts.")
    p_sxs.add_argument("--paper-a", required=True, help="Baseline or version A manuscript (.pdf/.tex/.md).")
    p_sxs.add_argument("--paper-b", required=True, help="Candidate or version B manuscript (.pdf/.tex/.md).")
    p_sxs.add_argument("--out-dir", required=True, help="Output directory for sxs_bundle.json & blinding_key.json.")
    p_sxs.add_argument("--mode", choices=("holistic", "lit-review"), default="holistic")
    p_sxs.add_argument("--seed", type=int, default=42)
    p_sxs.add_argument("--no-render", action="store_true", help="Skip PDF page PNG rendering.")
    p_sxs.add_argument("--deterministic", action="store_true", help="Also run zero-API deterministic structural baseline judge.")

    p_unb = sub.add_parser("sxs-unblind", help="Unblind an SxS judge JSON against blinding_key.json.")
    p_unb.add_argument("--judgment", required=True, help="Path to judge output JSON containing `winner`.")
    p_unb.add_argument("--blinding-key", required=True, help="Path to blinding_key.json.")

    p_alce = sub.add_parser("alce", help="EMNLP ALCE dual-axis Citation Recall & Citation Precision audit.")
    p_alce.add_argument("--tex", required=True, help="Manuscript .tex or .md file.")
    p_alce.add_argument("--bib", required=True, help="BibTeX .bib file.")
    p_alce.add_argument("--min-overlap", type=float, default=0.12)
    p_alce.add_argument("--min-recall", type=float, default=None)
    p_alce.add_argument("--min-precision", type=float, default=None)

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "citation-f1":
        pred = load_reference_list(Path(args.pred_bib), Path(args.pred_tex) if args.pred_tex else None)
        gt = load_reference_list(Path(args.gt_bib))
        res = compute_citation_f1(pred, gt, title_threshold=args.title_threshold)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        if args.min_f1 is not None and res["f1"] < args.min_f1:
            return 1
        return 0

    if args.cmd == "sxs-prepare":
        res = prepare_sxs_bundle(
            Path(args.paper_a),
            Path(args.paper_b),
            Path(args.out_dir),
            mode=args.mode,
            seed=args.seed,
            render_pages=not args.no_render,
            deterministic_judge=args.deterministic,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "sxs-unblind":
        j = json.loads(Path(args.judgment).read_text(encoding="utf-8"))
        k = json.loads(Path(args.blinding_key).read_text(encoding="utf-8"))
        res = unblind_sxs_results([j], [k])
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "alce":
        txt = _read_manuscript_text(Path(args.tex))
        bib_list = load_reference_list(Path(args.bib))
        bib_map = {str(r.get("key", "")): r for r in bib_list if r.get("key")}
        res = compute_alce_citation_scores(txt, bib_map, min_overlap=args.min_overlap)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        if args.min_recall is not None and res["alce_citation_recall"] < args.min_recall:
            return 1
        if args.min_precision is not None and res["alce_citation_precision"] < args.min_precision:
            return 1
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
