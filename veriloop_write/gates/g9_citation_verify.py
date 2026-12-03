#!/usr/bin/env python3
"""Hard Gate G9: 4-Layer Citation Verification & Auto-Quarantine Gate.

Verifies every cited BibTeX entry across 4 progressive authoritative layers
(reusing VeriLoop's stdlib-only citation_audit primitives + DataCite DOI support):
  Layer 1: arXiv ID online check
  Layer 2: CrossRef / DataCite DOI check
  Layer 3: Semantic Scholar title/author match (+ CrossRef search fallback)
  Layer 4: Abstract vs. citing-sentence relevance & polarity check

Any failing / fabricated / retracted / mismatched BibTeX entry is automatically
isolated into `quarantined.bib` (preserving clean entries in optional `verified.bib`)
and emitted as structured `violations.json` to trigger sentence rewrite or re-query.

Exit codes:
  0  G9 PASSED
  2  G9 BLOCKED (missing/unverified/quarantined citations)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

REPO_ROOT = Path(__file__).resolve().parents[2]
RL_SCRIPTS = REPO_ROOT / "skills/research-loop/scripts"
if str(RL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(RL_SCRIPTS))

import citation_audit as ca  # type: ignore  # noqa: E402

RAW_BIB_BLOCK_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,.*?\n\}", re.S)


def extract_raw_bib_blocks(bib_text: str) -> dict[str, str]:
    """Map BibTeX key -> verbatim raw @entry{...} block for exact quarantine extraction."""
    blocks: dict[str, str] = {}
    for m in RAW_BIB_BLOCK_RE.finditer(bib_text):
        key = m.group(2).strip()
        blocks[key] = m.group(0).strip()
    return blocks


def query_datacite_doi(doi: str) -> dict[str, Any]:
    """Layer-2 fallback: query DataCite REST API for DOIs not registered in CrossRef."""
    try:
        url = f"https://api.datacite.org/dois/{urllib.parse.quote(doi, safe='/')}"
        raw = ca._http_get_text(url, headers={"Accept": "application/vnd.api+json"}, timeout=15)
        payload = json.loads(raw)
        attrs = (payload.get("data") or {}).get("attributes") or {}
        titles = attrs.get("titles") or []
        title = (titles[0].get("title") if titles and isinstance(titles[0], dict) else "") or ""
        if not title:
            return {"exists": False, "source": "datacite_doi", "error": "empty datacite title"}
        creators = attrs.get("creators") or []
        authors = [
            (c.get("name") or f"{c.get('givenName', '')} {c.get('familyName', '')}").strip()
            for c in creators
            if isinstance(c, dict)
        ]
        descs = attrs.get("descriptions") or []
        abstract = ""
        for d in descs:
            if isinstance(d, dict) and d.get("description"):
                abstract = re.sub(r"\s+", " ", str(d["description"])).strip()
                break
        return {
            "exists": True,
            "source": "datacite_doi",
            "doi": doi,
            "title": re.sub(r"\s+", " ", title).strip(),
            "authors": [a for a in authors if a][:10],
            "year": str(attrs.get("publicationYear") or ""),
            "venue": str(attrs.get("publisher") or ""),
            "abstract": abstract,
            "url": attrs.get("url") or f"https://doi.org/{doi}",
            "retracted": False,
        }
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"exists": False, "source": "datacite_doi", "error": "DataCite 404"}
        return {"exists": None, "source": "datacite_doi", "error": f"HTTP {exc.code}"}
    except Exception as exc:
        return {"exists": None, "source": "datacite_doi", "error": str(exc)}


def resolve_reference_4layer(
    bib_entry: dict[str, Any],
    *,
    cache: dict[Any, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Run strict 4-layer metadata resolution (Layers 1-3 here; Layer 4 checks citing sentence).

    Returns (meta_dict, resolved_layer_tag).
    """
    cache = cache if cache is not None else {}
    raw_id_blob = " ".join(
        str(bib_entry.get(k, "")) for k in ("eprint", "doi", "url", "journal", "booktitle", "note")
    )
    title = ca._clean_latex(bib_entry.get("title", ""))
    author = ca._clean_latex(bib_entry.get("author", ""))

    aid_m = ca.ARXIV_RE.search(raw_id_blob)
    doi_m = ca.DOI_RE.search(str(bib_entry.get("doi", "")) + " " + str(bib_entry.get("url", "")))
    ckey = (aid_m.group(1) if aid_m else "", doi_m.group(1) if doi_m else "", title.lower())
    if ckey in cache:
        return cache[ckey]

    # Layer 1: arXiv ID
    if aid_m:
        aid = aid_m.group(1)
        m1 = ca.query_arxiv(aid)
        if m1.get("exists") is True:
            cache[ckey] = (m1, "L1_ARXIV")
            return cache[ckey]

    # Layer 2: CrossRef DOI -> DataCite DOI
    if doi_m:
        doi = doi_m.group(1)
        m2 = ca.query_crossref_doi(doi)
        if m2.get("exists") is True:
            if not m2.get("abstract"):
                s2 = ca.query_semantic_scholar(paper_id=f"DOI:{doi}")
                if s2.get("exists") is True and s2.get("abstract"):
                    m2["abstract"] = s2["abstract"]
            cache[ckey] = (m2, "L2_CROSSREF_DOI")
            return cache[ckey]
        dc = query_datacite_doi(doi)
        if dc.get("exists") is True:
            cache[ckey] = (dc, "L2_DATACITE_DOI")
            return cache[ckey]

    # Layer 3: Semantic Scholar title/author -> CrossRef bibliographic search
    if title:
        s2 = ca.query_semantic_scholar(title=title)
        if s2.get("exists") is True:
            cache[ckey] = (s2, "L3_SEMANTIC_SCHOLAR")
            return cache[ckey]
        cr_s = ca.query_crossref_search(title, author)
        if cr_s.get("exists") is True:
            cache[ckey] = (cr_s, "L3_CROSSREF_SEARCH")
            return cache[ckey]
        fail_meta = cr_s if cr_s.get("exists") is False else s2
        cache[ckey] = (fail_meta, "L3_UNRESOLVED")
        return cache[ckey]

    none_meta = {"exists": False, "source": "none", "error": "no arxiv/doi/title to verify"}
    cache[ckey] = (none_meta, "UNRESOLVED")
    return cache[ckey]


def _author_surname_overlap(bib_author: str, meta_authors: list[str]) -> bool:
    if not bib_author or not meta_authors:
        return True
    bib_surnames = {
        tok.lower()
        for tok in re.findall(r"[A-Za-z]{3,}", ca._clean_latex(bib_author))
        if tok.lower() not in {"and", "others"}
    }
    meta_surnames = {
        tok.lower()
        for a in meta_authors
        for tok in re.findall(r"[A-Za-z]{3,}", str(a))
    }
    if not bib_surnames or not meta_surnames:
        return True
    return bool(bib_surnames & meta_surnames)


def _sentence_abstract_relevance(sentence: str, abstract: str) -> float:
    sent_clean = ca.CITE_RE.sub(" ", sentence)
    sw = {
        w
        for w in re.findall(r"[a-z]{4,}", ca._clean_latex(sent_clean).lower())
        if w not in ca.STOPWORDS
    }
    aw = {
        w
        for w in re.findall(r"[a-z]{4,}", ca._clean_latex(abstract).lower())
        if w not in ca.STOPWORDS
    }
    if not sw or not aw:
        return 1.0
    return len(sw & aw) / max(1, len(sw))


def _extract_citing_sentences(tex: str) -> dict[str, list[tuple[int, str]]]:
    by_key: dict[str, list[tuple[int, str]]] = {}
    for ln, sent in ca.split_sentences_with_lines(tex):
        for cm in ca.CITE_RE.finditer(sent):
            for raw_k in cm.group(1).split(","):
                k = raw_k.strip()
                if k:
                    by_key.setdefault(k, []).append((ln, sent))
    return by_key


def run_g9_citation_verify(
    tex_text: str,
    bib_path: str | Path | None = None,
    *,
    online: bool = False,
    min_title_overlap: float = 0.60,
    min_relevance_overlap: float = 0.08,
    quarantine_out: str | Path | None = None,
    clean_bib_out: str | Path | None = None,
    resolver: Callable[[dict[str, Any]], tuple[dict[str, Any], str]] | None = None,
) -> dict[str, Any]:
    """Run Hard Gate G9 4-layer citation verification and quarantine failed BibTeX entries."""
    violations: list[dict[str, Any]] = []
    citing_map = _extract_citing_sentences(tex_text)
    cited_keys = sorted(citing_map.keys())

    bib_entries: dict[str, dict[str, Any]] = {}
    raw_blocks: dict[str, str] = {}
    if bib_path and Path(bib_path).is_file():
        bib_raw = Path(bib_path).read_text(encoding="utf-8", errors="replace")
        bib_entries = ca.parse_bib(str(bib_path))
        raw_blocks = extract_raw_bib_blocks(bib_raw)

    quarantined: dict[str, str] = {}
    verified_details: dict[str, dict[str, Any]] = {}
    cache: dict[Any, Any] = {}
    resolve_fn = resolver or (lambda entry: resolve_reference_4layer(entry, cache=cache))

    for key in cited_keys:
        lines = [ln for ln, _ in citing_map[key]]
        if key not in bib_entries:
            violations.append(
                {
                    "gate": "G9",
                    "code": "MISSING_BIB_ENTRY",
                    "severity": "ERROR",
                    "layer": "L0_LOCAL_BIB",
                    "key": key,
                    "line": lines[0] if lines else None,
                    "offending": key,
                    "message": f"Cited key {key!r} is missing from bibliography.",
                    "fix_hint": f"Remove \\cite{{{key}}} or fetch verified BibTeX via `./veriloop fetch-bib`.",
                }
            )
            continue

        entry = bib_entries[key]
        title = ca._clean_latex(entry.get("title", ""))
        author = ca._clean_latex(entry.get("author", ""))
        year = str(entry.get("year", "")).strip()

        # Offline completeness sanity check
        missing_fields = [f for f in ("title", "author", "year") if not entry.get(f)]
        if missing_fields:
            reason = f"Incomplete BibTeX entry missing required fields: {missing_fields}"
            quarantined[key] = reason
            violations.append(
                {
                    "gate": "G9",
                    "code": "INCOMPLETE_BIB_ENTRY",
                    "severity": "ERROR",
                    "layer": "L0_LOCAL_BIB",
                    "key": key,
                    "line": lines[0] if lines else None,
                    "offending": missing_fields,
                    "message": f"BibTeX key {key!r}: {reason}.",
                    "fix_hint": f"Quarantined {key!r}; replace with complete verified metadata or rewrite sentence.",
                }
            )
            continue

        if not online and resolver is None:
            verified_details[key] = {"status": "LOCAL_OK", "layer": "L0_LOCAL_BIB"}
            continue

        # Layers 1-3: authoritative metadata resolution
        meta, layer_tag = resolve_fn(entry)
        exists = meta.get("exists")
        if exists is not True:
            reason = f"Unverified across arXiv/DOI/S2 ({layer_tag}: {meta.get('error', 'not found')})"
            quarantined[key] = reason
            violations.append(
                {
                    "gate": "G9",
                    "code": "UNVERIFIED_CITATION",
                    "severity": "ERROR",
                    "layer": layer_tag,
                    "key": key,
                    "line": lines[0] if lines else None,
                    "offending": key,
                    "message": f"BibTeX key {key!r} failed online existence check: {reason}.",
                    "fix_hint": f"Entry isolated to quarantined.bib; rewrite sentence without {key!r} or re-query real paper.",
                }
            )
            continue

        if meta.get("retracted"):
            reason = f"Retracted publication flagged by {meta.get('source', layer_tag)}"
            quarantined[key] = reason
            violations.append(
                {
                    "gate": "G9",
                    "code": "RETRACTED_CITATION",
                    "severity": "ERROR",
                    "layer": layer_tag,
                    "key": key,
                    "line": lines[0] if lines else None,
                    "offending": key,
                    "message": f"BibTeX key {key!r} is RETRACTED ({reason}).",
                    "fix_hint": "Remove citation to retracted paper immediately.",
                }
            )
            continue

        # Metadata consistency check (title & author)
        overlap = ca._title_overlap(title, meta.get("title", ""))
        if overlap < min_title_overlap:
            reason = f"Title mismatch (overlap={overlap:.2f} < {min_title_overlap:.2f}): bib={title!r} vs api={meta.get('title')!r}"
            quarantined[key] = reason
            violations.append(
                {
                    "gate": "G9",
                    "code": "TITLE_MISMATCH",
                    "severity": "ERROR",
                    "layer": layer_tag,
                    "key": key,
                    "line": lines[0] if lines else None,
                    "offending": title,
                    "message": f"BibTeX key {key!r}: {reason}.",
                    "fix_hint": "Entry quarantined; fix corrupted title/DOI or replace citation.",
                }
            )
            continue

        if not _author_surname_overlap(author, meta.get("authors") or []):
            reason = f"Author mismatch: bib={author!r} vs api={meta.get('authors')}"
            quarantined[key] = reason
            violations.append(
                {
                    "gate": "G9",
                    "code": "AUTHOR_MISMATCH",
                    "severity": "ERROR",
                    "layer": layer_tag,
                    "key": key,
                    "line": lines[0] if lines else None,
                    "offending": author,
                    "message": f"BibTeX key {key!r}: {reason}.",
                    "fix_hint": "Entry quarantined; verify true authorship before citing.",
                }
            )
            continue

        # Layer 4: Abstract vs. citing-sentence relevance & polarity check
        abstract = str(meta.get("abstract") or "").strip()
        ref_blob = f"{meta.get('title', '')} {abstract}".strip()
        l4_failed = False
        if abstract:
            for ln, sent in citing_map[key]:
                rel = _sentence_abstract_relevance(sent, ref_blob)
                claim_check = ca.check_claim_vs_abstract(sent, meta)
                if isinstance(claim_check, dict) and claim_check.get("polarity_conflict"):
                    l4_failed = True
                    reason = (
                        f"Layer-4 polarity conflict on line {ln} "
                        f"(status={claim_check.get('status')}, overlap={claim_check.get('overlap')})"
                    )
                    quarantined[key] = reason
                    violations.append(
                        {
                            "gate": "G9",
                            "code": "CITATION_POLARITY_CONFLICT",
                            "severity": "ERROR",
                            "layer": "L4_RELEVANCE",
                            "key": key,
                            "line": ln,
                            "offending": sent[:160],
                            "message": f"BibTeX key {key!r}: {reason}.",
                            "fix_hint": "Rewrite citing sentence to match the cited paper's actual finding.",
                        }
                    )
                elif rel < min_relevance_overlap:
                    l4_failed = True
                    reason = f"Layer-4 low relevance (lexical overlap={rel:.2f} < {min_relevance_overlap:.2f}) on line {ln}"
                    quarantined[key] = reason
                    violations.append(
                        {
                            "gate": "G9",
                            "code": "CITATION_LOW_RELEVANCE",
                            "severity": "ERROR",
                            "layer": "L4_RELEVANCE",
                            "key": key,
                            "line": ln,
                            "offending": sent[:160],
                            "message": f"BibTeX key {key!r}: {reason}.",
                            "fix_hint": "Verify this citation is genuinely relevant to the sentence or replace it.",
                        }
                    )

        if not l4_failed:
            verified_details[key] = {
                "status": "VERIFIED",
                "layer": layer_tag,
                "title": meta.get("title", title),
                "year": meta.get("year", year),
            }

    # Write quarantined.bib if requested and any entries were quarantined
    if quarantine_out and quarantined:
        qp = Path(quarantine_out)
        qp.parent.mkdir(parents=True, exist_ok=True)
        q_chunks = ["% VeriLoop-Write G9 Auto-Quarantined BibTeX Entries\n"]
        for key, reason in quarantined.items():
            q_chunks.append(f"% QUARANTINED_KEY: {key}\n% QUARANTINED_REASON: {reason}\n")
            block = raw_blocks.get(key)
            if block:
                q_chunks.append(block + "\n")
        qp.write_text("\n".join(q_chunks), encoding="utf-8")

    if clean_bib_out and raw_blocks:
        cp = Path(clean_bib_out)
        cp.parent.mkdir(parents=True, exist_ok=True)
        clean_chunks = [blk for k, blk in raw_blocks.items() if k not in quarantined]
        cp.write_text("\n\n".join(clean_chunks) + ("\n" if clean_chunks else ""), encoding="utf-8")

    return {
        "gate": "G9",
        "passed": len(violations) == 0,
        "violations": violations,
        "quarantined_keys": sorted(quarantined.keys()),
        "quarantined_reasons": quarantined,
        "verified": verified_details,
        "metrics": {
            "cited_keys_count": len(cited_keys),
            "verified_count": len(verified_details),
            "quarantined_count": len(quarantined),
            "online_enabled": bool(online or resolver is not None),
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hard Gate G9: 4-Layer Citation Verification & Auto-Quarantine")
    ap.add_argument("--tex", required=True, help="Input .tex or .md file containing citations")
    ap.add_argument("--bib", default=None, help="Path to .bib bibliography file")
    ap.add_argument("--online", action="store_true", help="Enable online 4-layer verification (arXiv/DOI/S2/relevance)")
    ap.add_argument("--quarantine-bib", default=None, help="Path to write quarantined.bib")
    ap.add_argument("--clean-bib", default=None, help="Optional path to write verified clean .bib")
    ap.add_argument("--out-json", default=None, help="Optional path to save structured JSON report")
    args = ap.parse_args(argv)

    tex = Path(args.tex).read_text(encoding="utf-8")
    res = run_g9_citation_verify(
        tex,
        bib_path=args.bib,
        online=args.online,
        quarantine_out=args.quarantine_bib,
        clean_bib_out=args.clean_bib,
    )
    if args.out_json:
        op = Path(args.out_json)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    status = "PASSED" if res["passed"] else "BLOCKED"
    print(f"GATE_G9: {status} (violations={len(res['violations'])}, quarantined={len(res['quarantined_keys'])})")
    for v in res["violations"]:
        print(f"  - [{v['code']}] {v['message']}")
    return 0 if res["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
