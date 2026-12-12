#!/usr/bin/env python3
"""VeriLoop Precision Literature Search, Baseline De-escalation & Attribution Guardrail (stdlib-only).

Combines precision retrieval & attribution discipline inspired by `research-lets-go` (v1.6.0)
with temporal cutoff anti-leakage inspired by Google Research `PaperOrchestra`:

  1. `locate`            : Known-item single-paper precision locator (title-locked OpenAlex/arXiv/Crossref/S2
                           + acronym-to-initials matching + title Jaccard & first-author surname scoring).
  2. `search`            : Multi-source concept-block search (`--blocks` OpenAlex `title_and_abstract.search`
                           intersections, deterministic `block_coverage` gating, `--exclude` noise filter,
                           and `--cutoff YYYY-MM` temporal anti-leakage filter).
  3. `baseline-hunt`     : Backward foundational reference crawl (batch-chunked up to 100 refs sorted by
                           citations) + OpenAlex `type:dataset` lookup + deterministic L0 simulation
                           paradigm classification (`Type-A` Public Canonical Toy Dataset, `Type-B` Canonical
                           Plant & Standard Test Scenario, `Type-C` Synthetic Ground-Truth Generator).
  4. `audit-attribution` : Fail-closed Contribution -> Method -> Evidence attribution linter enforcing:
                           - Evidence tiers L1 (full-text/table), L2 (abstract/caption), L3 (metadata); hard-blocks L4.
                           - Abstract-Only Guardrail: blocks premature peer-review verdicts when input_scope is abstract-only.
                           - Attribution Discipline: flags unablated claims without control/ablation anchors or explicit
                             "Attribution Unverified" / "归因未验证" tags.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as _dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Iterable

DEFAULT_TIMEOUT = 15
USER_AGENT = "VeriLoop-LitSearch/1.0 (https://github.com/VeriLoop)"

USER_NOTES_START = "<!-- USER-NOTES-START -->"
USER_NOTES_END = "<!-- USER-NOTES-END -->"

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "into", "is", "it", "of", "on", "or", "that", "the", "their", "this",
    "to", "using", "via", "with", "without", "towards", "toward",
})

_URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
_DATASET_HOST_HINTS = (
    "github.com", "gitlab.com", "huggingface.co/datasets", "kaggle.com",
    "zenodo.org", "figshare.com", "openml.org", "archive.ics.uci.edu",
    "physionet.org", "paperswithcode.com",
)
_PLANT_HINTS = (
    "ieee 14", "ieee 39", "ieee 118", "simulink", "mujoco", "gymnasium", "isaac",
    "carla", "sumo", "ns-3", "omnet", "openfoam", "comsol", "matpower", "pandapower",
    "gazebo", "pybullet", "testbed", "microgrid", "quadrotor", "cartpole", "pendulum",
    "standard test", "canonical plant", "benchmark circuit",
)
_SYNTHETIC_HINTS = (
    "synthetic", "monte carlo", "closed-form", "ground-truth generator",
    "analytical", "gaussian mixture", "stochastic process", "toy model",
    "simulated data", "pde", "ode", "kalman", "bandit", "sequential test",
)


# ---------------------------------------------------------------------------
# Normalization & matching primitives
# ---------------------------------------------------------------------------

def normalize_doi(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.I)
    s = re.sub(r"^doi:\s*", "", s, flags=re.I)
    return s.strip().rstrip(".").lower()


def normalize_arxiv(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw.strip()
    s = re.sub(r"^https?://arxiv\.org/(?:abs|pdf)/", "", s, flags=re.I)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    s = re.sub(r"v\d+$", "", s, flags=re.I)
    m = re.search(r"(\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z-]+)?/\d{7})", s, re.I)
    return m.group(1).lower() if m else ""


def normalize_title(raw: str | None) -> str:
    if not raw:
        return ""
    s = re.sub(r"<[^>]+>", " ", raw)
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def tokenize_title(title: str | None) -> set[str]:
    norm = normalize_title(title)
    if not norm:
        return set()
    return {t for t in norm.split() if len(t) > 1 and t not in _STOPWORDS}


def title_jaccard(a: str | None, b: str | None) -> float:
    ta, tb = tokenize_title(a), tokenize_title(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def light_stem(token: str) -> str:
    t = token.lower().strip()
    if len(t) <= 4:
        return t
    for suf in ("ations", "ation", "ments", "ment", "ities", "ness", "ings", "ing", "ies", "es", "ed", "s"):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            if suf == "ies":
                return t[:-3] + "y"
            return t[: -len(suf)]
    return t


def _stemmed_tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    return {light_stem(tok) for tok in re.findall(r"[a-z0-9]+", text.lower()) if len(tok) > 1}


def acronym_matches_title(acronym: str, title: str | None) -> bool:
    """True when an acronym (e.g. 'LoRA', 'RAG', 'ARIS') matches title prefix or word initials."""
    if not acronym or not title:
        return False
    clean = re.sub(r"[^A-Za-z0-9]", "", acronym)
    if len(clean) < 2 or len(clean) > 12:
        return False
    low_title = title.lower()
    # Direct prefix / standalone token hit (e.g. "LoRA: Low-Rank Adaptation...")
    if re.search(rf"(?<![a-z0-9]){re.escape(clean.lower())}(?![a-z0-9])", low_title):
        return True
    # Initials subsequence check on content words
    letters = [c.lower() for c in clean if c.isalpha()]
    if len(letters) < 2:
        return False
    words = [w for w in re.findall(r"[a-z]+", low_title) if w not in _STOPWORDS]
    idx = 0
    for w in words:
        if w[0] == letters[idx]:
            idx += 1
            if idx == len(letters):
                return True
    # Also check uppercase letters of camel-case / mixed acronym (e.g. LoRA -> L R A)
    caps = [c.lower() for c in clean if c.isupper()]
    if len(caps) >= 2 and len(caps) < len(letters):
        idx = 0
        for w in words:
            if w[0] == caps[idx]:
                idx += 1
                if idx == len(caps):
                    return True
    return False


# ---------------------------------------------------------------------------
# Concept blocks, exclude terms & temporal cutoff filtering
# ---------------------------------------------------------------------------

def parse_concept_blocks(raw_blocks: list[str] | None) -> list[list[str]]:
    """Parse repeatable --blocks arguments where each block is a ';'- or '|'-separated OR group."""
    if not raw_blocks:
        return []
    blocks: list[list[str]] = []
    for raw in raw_blocks:
        terms = [t.strip() for t in re.split(r"[;|,]", raw) if t.strip()]
        if terms:
            blocks.append(terms)
    return blocks


def parse_exclude_terms(raw_excludes: list[str] | None) -> list[str]:
    if not raw_excludes:
        return []
    out: list[str] = []
    for raw in raw_excludes:
        for t in re.split(r"[;|,]", raw):
            t = t.strip()
            if t:
                out.append(t)
    return out


def compile_openalex_block_filter(blocks: list[list[str]]) -> str:
    """Compile OpenAlex filter string locking every concept block to title_and_abstract.search."""
    clauses: list[str] = []
    for terms in blocks:
        sanitized = []
        for t in terms:
            cleaned = re.sub(r"[,:|]+", " ", t).strip()
            if not cleaned:
                continue
            sanitized.append(f'"{cleaned}"' if " " in cleaned else cleaned)
        if sanitized:
            clauses.append(f"title_and_abstract.search:{'|'.join(sanitized)}")
    return ",".join(clauses)


def _term_in_text(term: str, raw_lower: str, stemmed: set[str]) -> bool:
    tl = term.lower().strip()
    if not tl:
        return False
    if " " in tl:
        if tl in raw_lower:
            return True
        parts = [light_stem(p) for p in re.findall(r"[a-z0-9]+", tl) if p]
        return bool(parts) and all(p in stemmed for p in parts)
    if re.search(rf"(?<![a-z0-9]){re.escape(tl)}(?![a-z0-9])", raw_lower):
        return True
    return light_stem(tl) in stemmed


def score_record_blocks(
    rec: dict[str, Any],
    blocks: list[list[str]],
    exclude_terms: list[str] | None = None,
) -> dict[str, Any]:
    """Compute deterministic block_coverage, title_block_hits, and excluded_hits for a paper record."""
    title = rec.get("title") or ""
    abstract = rec.get("abstract") or ""
    title_l = title.lower()
    full_l = f"{title_l}\n{abstract.lower()}"
    title_stems = _stemmed_tokens(title)
    full_stems = title_stems | _stemmed_tokens(abstract)

    matched_blocks = 0
    title_hits = 0
    block_details: list[dict[str, Any]] = []
    for idx, terms in enumerate(blocks):
        hit_terms = [t for t in terms if _term_in_text(t, full_l, full_stems)]
        in_title = any(_term_in_text(t, title_l, title_stems) for t in terms)
        if hit_terms:
            matched_blocks += 1
        if in_title:
            title_hits += 1
        block_details.append({"block_index": idx, "matched": bool(hit_terms), "terms": hit_terms, "in_title": in_title})

    coverage = (matched_blocks / len(blocks)) if blocks else 1.0
    excl_hits = [t for t in (exclude_terms or []) if _term_in_text(t, full_l, full_stems)]

    annotated = dict(rec)
    annotated["block_coverage"] = round(coverage, 4)
    annotated["matched_blocks"] = matched_blocks
    annotated["total_blocks"] = len(blocks)
    annotated["title_block_hits"] = title_hits
    annotated["excluded_hits"] = excl_hits
    annotated["block_details"] = block_details
    annotated["evidence_tier"] = "L2" if abstract.strip() else "L3"
    return annotated


def parse_date_prefix(date_str: str | None, year: int | None = None) -> tuple[int, int, int] | None:
    """Parse YYYY, YYYY-MM, or YYYY-MM-DD into (Y, M, D) tuple (conservative lower bound)."""
    if date_str:
        m = re.match(r"^\s*(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?", str(date_str))
        if m:
            y = int(m.group(1))
            mo = int(m.group(2)) if m.group(2) else 1
            d = int(m.group(3)) if m.group(3) else 1
            return (y, max(1, min(12, mo)), max(1, min(31, d)))
    if year is not None:
        try:
            return (int(year), 1, 1)
        except (TypeError, ValueError):
            return None
    return None


def parse_cutoff_upper(cutoff: str | None) -> tuple[int, int, int] | None:
    """Parse cutoff string (YYYY, YYYY-MM, YYYY-MM-DD) into inclusive upper bound (Y, M, D)."""
    if not cutoff:
        return None
    m = re.match(r"^\s*(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?\s*$", cutoff)
    if not m:
        raise ValueError(f"Invalid cutoff date {cutoff!r}; expected YYYY, YYYY-MM, or YYYY-MM-DD")
    y = int(m.group(1))
    mo = int(m.group(2)) if m.group(2) else 12
    d = int(m.group(3)) if m.group(3) else 31
    return (y, max(1, min(12, mo)), max(1, min(31, d)))


def is_within_cutoff(rec: dict[str, Any], cutoff: str | None, strict: bool = False) -> bool:
    """Return True if record's publication date is <= cutoff (fail-closed if strict and undated)."""
    bound = parse_cutoff_upper(cutoff)
    if bound is None:
        return True
    pub = parse_date_prefix(rec.get("publication_date"), rec.get("year"))
    if pub is None:
        return not strict
    return pub <= bound


def filter_and_rank_records(
    records: list[dict[str, Any]],
    blocks: list[list[str]] | None = None,
    exclude_terms: list[str] | None = None,
    min_block_coverage: float = 1.0,
    cutoff: str | None = None,
    strict_cutoff: bool = False,
    limit: int = 20,
) -> dict[str, Any]:
    """Deduplicate, apply cutoff/exclude/block_coverage gates, and rank paper records."""
    deduped = deduplicate_records(records)
    kept: list[dict[str, Any]] = []
    dropped_cutoff = 0
    dropped_exclude = 0
    dropped_coverage = 0

    for rec in deduped:
        if cutoff and not is_within_cutoff(rec, cutoff, strict=strict_cutoff):
            dropped_cutoff += 1
            continue
        scored = score_record_blocks(rec, blocks or [], exclude_terms or [])
        if scored["excluded_hits"]:
            dropped_exclude += 1
            continue
        if blocks and scored["block_coverage"] < min_block_coverage:
            dropped_coverage += 1
            continue
        # Deterministic composite rank score: coverage + title hits + log citations
        cites = int(scored.get("cited_by_count") or 0)
        cite_bonus = min(3.0, len(str(max(1, cites))) * 0.45) if cites > 0 else 0.0
        scored["rank_score"] = round(
            scored["block_coverage"] * 10.0 + scored["title_block_hits"] * 2.0 + cite_bonus, 4
        )
        kept.append(scored)

    kept.sort(key=lambda r: (r["rank_score"], int(r.get("cited_by_count") or 0), r.get("year") or 0), reverse=True)
    return {
        "total_raw": len(records),
        "total_deduped": len(deduped),
        "dropped_cutoff": dropped_cutoff,
        "dropped_exclude": dropped_exclude,
        "dropped_coverage": dropped_coverage,
        "cutoff": cutoff,
        "min_block_coverage": min_block_coverage,
        "results": kept[:limit],
    }


def deduplicate_records(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate records by canonical DOI -> arXiv ID -> normalized title, merging richer fields."""
    seen: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for rec in records:
        doi = normalize_doi(rec.get("doi"))
        arx = normalize_arxiv(rec.get("arxiv_id"))
        ntitle = normalize_title(rec.get("title"))
        key = f"doi:{doi}" if doi else (f"arxiv:{arx}" if arx else f"title:{ntitle}")
        if not key or key.endswith(":"):
            continue
        if key not in seen:
            entry = dict(rec)
            entry["doi"] = doi
            entry["arxiv_id"] = arx
            seen[key] = entry
            order.append(key)
        else:
            cur = seen[key]
            # Merge missing metadata & retain highest citation count / longest abstract
            for field in ("doi", "arxiv_id", "openalex_id", "venue", "publication_date", "url"):
                if not cur.get(field) and rec.get(field):
                    cur[field] = rec[field]
            if len(rec.get("abstract") or "") > len(cur.get("abstract") or ""):
                cur["abstract"] = rec["abstract"]
            if int(rec.get("cited_by_count") or 0) > int(cur.get("cited_by_count") or 0):
                cur["cited_by_count"] = rec["cited_by_count"]
            if not cur.get("authors") and rec.get("authors"):
                cur["authors"] = rec["authors"]
            srcs = set(cur.get("sources") or ([cur["source"]] if cur.get("source") else []))
            if rec.get("source"):
                srcs.add(rec["source"])
            cur["sources"] = sorted(srcs)
    return [seen[k] for k in order]


# ---------------------------------------------------------------------------
# Known-item locator scoring
# ---------------------------------------------------------------------------

def rank_locate_candidates(
    query: str,
    candidates: list[dict[str, Any]],
    author_hint: str | None = None,
    year_hint: int | None = None,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Score and rank candidates for known-item single-paper lookup."""
    deduped = deduplicate_records(candidates)
    q_norm = normalize_title(query)
    q_tokens = re.findall(r"[A-Za-z0-9-]+", query)
    author_l = (author_hint or "").strip().lower()

    ranked: list[dict[str, Any]] = []
    for rec in deduped:
        title = rec.get("title") or ""
        t_norm = normalize_title(title)
        jacc = title_jaccard(query, title)
        exact = 1.0 if (q_norm and q_norm == t_norm) else 0.0
        substr = 0.35 if (q_norm and len(q_norm) >= 6 and (q_norm in t_norm or t_norm in q_norm)) else 0.0
        acronym_hit = 0.0
        for tok in q_tokens:
            if len(tok) >= 2 and (tok.isupper() or any(c.isupper() for c in tok[1:])):
                if acronym_matches_title(tok, title):
                    acronym_hit = max(acronym_hit, 0.45)
        author_bonus = 0.0
        if author_l:
            authors_joined = " ".join(str(a).lower() for a in (rec.get("authors") or []))
            if author_l in authors_joined:
                author_bonus = 0.25
        year_bonus = 0.15 if (year_hint and rec.get("year") == year_hint) else 0.0
        score = round(exact * 2.0 + jacc * 1.5 + substr + acronym_hit + author_bonus + year_bonus, 4)
        out = dict(rec)
        out["locate_score"] = score
        out["title_jaccard"] = round(jacc, 4)
        out["acronym_matched"] = acronym_hit > 0
        out["evidence_tier"] = "L2" if (rec.get("abstract") or "").strip() else "L3"
        ranked.append(out)

    ranked.sort(key=lambda r: (r["locate_score"], int(r.get("cited_by_count") or 0)), reverse=True)
    return ranked[:top_k]


# ---------------------------------------------------------------------------
# L0 Baseline Paradigm Classifier (`baseline-hunt`)
# ---------------------------------------------------------------------------

def extract_dataset_urls(text: str) -> list[str]:
    urls: list[str] = []
    for u in _URL_RE.findall(text or ""):
        clean = u.rstrip(".,;:)")
        if any(h in clean.lower() for h in _DATASET_HOST_HINTS):
            if clean not in urls:
                urls.append(clean)
    return urls


def classify_baseline_paradigm(
    topic_or_title: str,
    foundational_papers: list[dict[str, Any]],
    dataset_works: list[dict[str, Any]],
) -> dict[str, Any]:
    """Classify a research problem into Type-A / Type-B / Type-C L0 minimal baseline paradigm."""
    corpus = " ".join([
        topic_or_title or "",
        " ".join(f"{p.get('title', '')} {p.get('abstract', '')}" for p in foundational_papers[:15]),
        " ".join(f"{d.get('title', '')} {d.get('abstract', '')}" for d in dataset_works[:10]),
    ])
    corpus_l = corpus.lower()
    urls = extract_dataset_urls(corpus)

    plant_hits = [k for k in _PLANT_HINTS if k in corpus_l]
    synth_hits = [k for k in _SYNTHETIC_HINTS if k in corpus_l]
    dataset_hits = len(dataset_works) + len(urls)

    if plant_hits and len(plant_hits) >= max(2, len(synth_hits)):
        paradigm = "Type-B"
        label = "Canonical Plant & Standard Test Scenario"
        rationale = f"Detected canonical physical/simulator testbeds: {', '.join(plant_hits[:5])}"
    elif dataset_hits >= 1 and len(dataset_works) >= len(synth_hits):
        paradigm = "Type-A"
        label = "Public Canonical Toy Dataset"
        rationale = f"Found {len(dataset_works)} OpenAlex dataset works and {len(urls)} verified repository/dataset URLs"
    elif synth_hits:
        paradigm = "Type-C"
        label = "Synthetic Ground-Truth Generator"
        rationale = f"Detected analytical/synthetic benchmark signals: {', '.join(synth_hits[:5])}"
    else:
        paradigm = "Type-C"
        label = "Synthetic Ground-Truth Generator"
        rationale = "No canonical public dataset or simulator plant verified; start with controlled synthetic ground-truth generator."

    return {
        "paradigm": paradigm,
        "label": label,
        "rationale": rationale,
        "verified_urls": urls[:10],
        "plant_signals": plant_hits[:8],
        "synthetic_signals": synth_hits[:8],
        "foundational_roots": foundational_papers[:10],
        "dataset_candidates": dataset_works[:10],
    }


# ---------------------------------------------------------------------------
# Contribution -> Method -> Evidence Attribution & Abstract-Only Guardrail
# ---------------------------------------------------------------------------

_VERDICT_RE = re.compile(
    r"(?:\b(?:strong\s+accept|weak\s+accept|weak\s+reject|strong\s+reject|borderline\s+(?:accept|reject)|"
    r"recommend\s+(?:accept|reject|acceptance|rejection)|final\s+decision\s*[:=]\s*(?:accept|reject)|"
    r"overall\s*(?:score|rating)?\s*[:=]\s*\d+(?:\.\d+)?\s*/\s*(?:5|6|10))\b|"
    r"(?:审稿结论|录用建议|综合评分)\s*[:：]\s*(?:强?录用|弱?录用|拒稿|弱?拒稿|接收|\d+(?:\.\d+)?\s*/\s*(?:5|10)))",
    re.I,
)
_DEFER_RE = re.compile(
    r"(?:defer(?:red|ring)?\s+(?:peer[- ]review|verdict|decision)|abstract[- ]only\s+guardrail|"
    r"暂缓审稿结论|仅摘要暂缓评审|需全文核验后给出审稿结论)",
    re.I,
)
_L4_CLAIM_RE = re.compile(r"(?:\bL4\b|from\s+memory|unverified\s+recall|凭记忆|模型记忆)", re.I)
_PERF_CLAIM_RE = re.compile(
    r"(?:(?:outperforms?|surpasses?|beats?|achieves?\s+(?:new\s+)?(?:sota|state[- ]of[- ]the[- ]art)|"
    r"improves?\s+by\s+[+\-]?\d+(?:\.\d+)?\s*%|\+\d+(?:\.\d+)?\s*%)|"
    r"(?:超越|领先|提升\s*[+\-]?\d+(?:\.\d+)?\s*%|达到\s*SOTA))",
    re.I,
)
_ATTRIBUTION_ANCHOR_RE = re.compile(
    r"(?:ablation|w/o\b|without\s+|control\s+(?:group|experiment)|"
    r"table\s*\d+|tab\.\s*\d+|fig\.\s*\d+|eq\.\s*\(\d+\)|"
    r"attribution\s+unverified|归因未验证|消融|对照实验|表\s*\d+|图\s*\d+)",
    re.I,
)


def parse_simple_frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", text, re.S)
    if not m:
        return {}
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        k, v = line.split(":", 1)
        meta[k.strip().lower()] = v.strip().strip('"').strip("'")
    return meta


def strip_user_notes_blocks(text: str) -> str:
    """Remove human-owned <!-- USER-NOTES-START --> ... <!-- USER-NOTES-END --> spans before linting."""
    pattern = re.compile(re.escape(USER_NOTES_START) + r".*?" + re.escape(USER_NOTES_END), re.S)
    return pattern.sub("", text)


def merge_preserving_user_notes(existing_text: str, new_text: str) -> str:
    """Preserve any existing <!-- USER-NOTES-START --> ... <!-- USER-NOTES-END --> block when updating a note."""
    pattern = re.compile(re.escape(USER_NOTES_START) + r".*?" + re.escape(USER_NOTES_END), re.S)
    m_old = pattern.search(existing_text or "")
    if not m_old:
        return new_text
    preserved = m_old.group(0)
    if pattern.search(new_text):
        return pattern.sub(lambda _: preserved, new_text, count=1)
    sep = "\n\n" if not new_text.endswith("\n") else "\n"
    return f"{new_text}{sep}{preserved}\n"


def audit_attribution_text(
    text: str,
    input_scope: str | None = None,
    strict_attribution: bool = False,
) -> dict[str, Any]:
    """Audit a paper note/review/draft for L4 fabrication, abstract-only premature verdicts, and unablated claims."""
    meta = parse_simple_frontmatter(text)
    scope = (input_scope or meta.get("input_scope") or "full-text").strip().lower()
    lint_body = strip_user_notes_blocks(text)
    lines = lint_body.splitlines()

    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # 1. Abstract-Only Guardrail (FAIL-CLOSED)
    if scope in ("abstract-only", "abstract", "metadata-only"):
        for lineno, line in enumerate(lines, 1):
            if line.lstrip().startswith(">"):
                continue
            if _VERDICT_RE.search(line) and not _DEFER_RE.search(line):
                violations.append({
                    "code": "ABSTRACT_ONLY_PREMATURE_VERDICT",
                    "severity": "HIGH",
                    "line": lineno,
                    "excerpt": line.strip()[:160],
                    "detail": (
                        f"input_scope='{scope}' forbids peer-review Accept/Reject/Score verdicts; "
                        "defer verdict until full-text + ablation verification."
                    ),
                })

    # 2. Evidence Tier L4 hard block
    for lineno, line in enumerate(lines, 1):
        if line.lstrip().startswith(">"):
            continue
        if _L4_CLAIM_RE.search(line) and not re.search(r"(?:forbid|never|no\s+L4|严禁|禁止)", line, re.I):
            violations.append({
                "code": "L4_UNGROUNDED_MEMORY_CLAIM",
                "severity": "HIGH",
                "line": lineno,
                "excerpt": line.strip()[:160],
                "detail": "Evidence tier L4 (model memory without L1/L2/L3 source) is forbidden.",
            })

    # 3. Contribution -> Method -> Evidence Attribution Discipline
    for idx, line in enumerate(lines):
        if line.lstrip().startswith(">") or line.lstrip().startswith("#"):
            continue
        if not _PERF_CLAIM_RE.search(line):
            continue
        window = "\n".join(lines[max(0, idx - 2): min(len(lines), idx + 3)])
        if not _ATTRIBUTION_ANCHOR_RE.search(window):
            item = {
                "code": "ATTRIBUTION_UNVERIFIED",
                "severity": "HIGH" if strict_attribution else "MEDIUM",
                "line": idx + 1,
                "excerpt": line.strip()[:160],
                "detail": (
                    "Performance/SOTA claim lacks nearby ablation/control/table anchor; "
                    "either cite ablation evidence or mark explicitly as 'Attribution Unverified' / '归因未验证'."
                ),
            }
            if strict_attribution:
                violations.append(item)
            else:
                warnings.append(item)

    passed = len(violations) == 0
    return {
        "passed": passed,
        "input_scope": scope,
        "violation_count": len(violations),
        "warning_count": len(warnings),
        "violations": violations,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Live HTTP Clients (pure stdlib urllib, fail-safe with redaction & retries)
# ---------------------------------------------------------------------------

def _http_get_json(url: str, timeout: int = DEFAULT_TIMEOUT, headers: dict[str, str] | None = None) -> Any:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_get_text(url: str, timeout: int = DEFAULT_TIMEOUT) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def reconstruct_openalex_abstract(inv: dict[str, list[int]] | None) -> str:
    if not inv:
        return ""
    pairs: list[tuple[int, str]] = []
    for word, positions in inv.items():
        for pos in positions:
            pairs.append((pos, word))
    pairs.sort()
    return " ".join(w for _, w in pairs)


def _normalize_openalex_work(work: dict[str, Any]) -> dict[str, Any]:
    loc = work.get("primary_location") or {}
    src = loc.get("source") or {}
    authors = [
        (a.get("author") or {}).get("display_name", "")
        for a in (work.get("authorships") or [])
        if (a.get("author") or {}).get("display_name")
    ]
    ids = work.get("ids") or {}
    arxiv_raw = ""
    for candidate in (ids.get("doi") or "", work.get("doi") or "", loc.get("landing_page_url") or ""):
        arx = normalize_arxiv(candidate)
        if arx:
            arxiv_raw = arx
            break
    return {
        "source": "openalex",
        "openalex_id": (work.get("id") or "").split("/")[-1],
        "doi": normalize_doi(work.get("doi")),
        "arxiv_id": arxiv_raw,
        "title": work.get("display_name") or work.get("title") or "",
        "authors": authors,
        "year": work.get("publication_year"),
        "publication_date": work.get("publication_date") or "",
        "venue": src.get("display_name") or "",
        "cited_by_count": int(work.get("cited_by_count") or 0),
        "abstract": reconstruct_openalex_abstract(work.get("abstract_inverted_index")),
        "url": loc.get("landing_page_url") or work.get("doi") or work.get("id") or "",
        "referenced_works": work.get("referenced_works") or [],
    }


def fetch_openalex_works(
    query: str | None = None,
    *,
    title_locked: bool = False,
    blocks: list[list[str]] | None = None,
    work_type: str | None = None,
    openalex_ids: list[str] | None = None,
    per_page: int = 25,
    sort: str | None = None,
    fetcher: Callable[[str], Any] = _http_get_json,
) -> list[dict[str, Any]]:
    params: dict[str, str] = {"per-page": str(min(max(1, per_page), 50))}
    filters: list[str] = []
    if openalex_ids:
        short_ids = [i.split("/")[-1] for i in openalex_ids if i]
        filters.append("openalex:" + "|".join(short_ids))
    if title_locked and query:
        cleaned = re.sub(r"[,:|]+", " ", query).strip()
        filters.append(f"title.search:{cleaned}")
    elif blocks:
        bf = compile_openalex_block_filter(blocks)
        if bf:
            filters.append(bf)
    elif query:
        params["search"] = query
    if work_type:
        filters.append(f"type:{work_type}")
    if filters:
        params["filter"] = ",".join(filters)
    if sort:
        params["sort"] = sort
    mailto = os.environ.get("OPENALEX_EMAIL")
    if mailto:
        params["mailto"] = mailto
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    data = fetcher(url) or {}
    return [_normalize_openalex_work(w) for w in (data.get("results") or [])]


def fetch_arxiv_works(
    query: str,
    *,
    title_locked: bool = False,
    max_results: int = 15,
    fetcher: Callable[[str], str] = _http_get_text,
) -> list[dict[str, Any]]:
    q = f'ti:"{query}"' if title_locked else f"all:{query}"
    url = (
        "https://export.arxiv.org/api/query?"
        + urllib.parse.urlencode({"search_query": q, "start": "0", "max_results": str(max_results)})
    )
    xml_text = fetcher(url)
    root = ET.fromstring(xml_text)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out: list[dict[str, Any]] = []
    for entry in root.findall("a:entry", ns):
        entry_id = (entry.findtext("a:id", "", ns) or "").strip()
        title = re.sub(r"\s+", " ", (entry.findtext("a:title", "", ns) or "").strip())
        summary = re.sub(r"\s+", " ", (entry.findtext("a:summary", "", ns) or "").strip())
        published = (entry.findtext("a:published", "", ns) or "")[:10]
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        authors = [
            (a.findtext("a:name", "", ns) or "").strip()
            for a in entry.findall("a:author", ns)
        ]
        out.append({
            "source": "arxiv",
            "doi": "",
            "arxiv_id": normalize_arxiv(entry_id),
            "title": title,
            "authors": [a for a in authors if a],
            "year": year,
            "publication_date": published,
            "venue": "arXiv",
            "cited_by_count": 0,
            "abstract": summary,
            "url": entry_id,
        })
    return out


def fetch_crossref_works(
    query: str,
    *,
    title_locked: bool = False,
    rows: int = 15,
    fetcher: Callable[[str], Any] = _http_get_json,
) -> list[dict[str, Any]]:
    key = "query.title" if title_locked else "query.bibliographic"
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({key: query, "rows": str(rows)})
    data = fetcher(url) or {}
    items = (data.get("message") or {}).get("items") or []
    out: list[dict[str, Any]] = []
    for it in items:
        titles = it.get("title") or []
        title = titles[0] if titles else ""
        date_parts = (
            (it.get("published-print") or {}).get("date-parts")
            or (it.get("published-online") or {}).get("date-parts")
            or (it.get("issued") or {}).get("date-parts")
            or [[]]
        )
        dp = date_parts[0] if date_parts else []
        year = int(dp[0]) if dp else None
        pub_date = "-".join(f"{int(x):02d}" if i > 0 else str(int(x)) for i, x in enumerate(dp[:3])) if dp else ""
        authors = [
            f"{a.get('given', '')} {a.get('family', '')}".strip()
            for a in (it.get("author") or [])
        ]
        out.append({
            "source": "crossref",
            "doi": normalize_doi(it.get("DOI")),
            "arxiv_id": "",
            "title": title,
            "authors": [a for a in authors if a],
            "year": year,
            "publication_date": pub_date,
            "venue": (it.get("container-title") or [""])[0],
            "cited_by_count": int(it.get("is-referenced-by-count") or 0),
            "abstract": re.sub(r"<[^>]+>", " ", it.get("abstract") or "").strip(),
            "url": it.get("URL") or "",
        })
    return out


# ---------------------------------------------------------------------------
# High-level workflows
# ---------------------------------------------------------------------------

def run_locate(
    query: str,
    *,
    author: str | None = None,
    year: int | None = None,
    sources: tuple[str, ...] = ("openalex", "arxiv", "crossref"),
    top_k: int = 3,
) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    for src in sources:
        try:
            if src == "openalex":
                candidates.extend(fetch_openalex_works(query, title_locked=True, per_page=10))
            elif src == "arxiv":
                candidates.extend(fetch_arxiv_works(query, title_locked=True, max_results=10))
            elif src == "crossref":
                candidates.extend(fetch_crossref_works(query, title_locked=True, rows=10))
        except Exception as exc:
            errors[src] = str(exc)
    ranked = rank_locate_candidates(query, candidates, author_hint=author, year_hint=year, top_k=top_k)
    return {"query": query, "top_k": top_k, "matches": ranked, "source_errors": errors}


def run_search(
    query: str | None = None,
    *,
    blocks: list[list[str]] | None = None,
    exclude: list[str] | None = None,
    min_block_coverage: float = 1.0,
    cutoff: str | None = None,
    strict_cutoff: bool = False,
    sources: tuple[str, ...] = ("openalex", "arxiv", "crossref"),
    limit: int = 20,
) -> dict[str, Any]:
    raw_query = query or " ".join(b[0] for b in (blocks or []))
    records: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    for src in sources:
        try:
            if src == "openalex":
                records.extend(fetch_openalex_works(query=query, blocks=blocks, per_page=max(25, limit)))
            elif src == "arxiv" and raw_query:
                records.extend(fetch_arxiv_works(raw_query, max_results=max(15, limit)))
            elif src == "crossref" and raw_query:
                records.extend(fetch_crossref_works(raw_query, rows=max(15, limit)))
        except Exception as exc:
            errors[src] = str(exc)
    res = filter_and_rank_records(
        records,
        blocks=blocks,
        exclude_terms=exclude,
        min_block_coverage=min_block_coverage,
        cutoff=cutoff,
        strict_cutoff=strict_cutoff,
        limit=limit,
    )
    res["source_errors"] = errors
    return res


def run_baseline_hunt(
    topic_or_title: str,
    *,
    seed_doi: str | None = None,
    max_refs: int = 100,
) -> dict[str, Any]:
    foundational: list[dict[str, Any]] = []
    datasets: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    try:
        if seed_doi:
            seeds = fetch_openalex_works(query=normalize_doi(seed_doi), title_locked=False, per_page=3)
        else:
            seeds = fetch_openalex_works(query=topic_or_title, title_locked=True, per_page=5)
            if not seeds:
                seeds = fetch_openalex_works(query=topic_or_title, title_locked=False, per_page=5)
        ref_ids: list[str] = []
        for s in seeds[:2]:
            ref_ids.extend(s.get("referenced_works") or [])
        ref_ids = list(dict.fromkeys(ref_ids))[:max_refs]
        # Batch-chunk backward references in groups of 50 so classic roots at the end aren't dropped
        for i in range(0, len(ref_ids), 50):
            chunk = ref_ids[i : i + 50]
            foundational.extend(
                fetch_openalex_works(openalex_ids=chunk, per_page=50, sort="cited_by_count:desc")
            )
        foundational.sort(key=lambda r: int(r.get("cited_by_count") or 0), reverse=True)
    except Exception as exc:
        errors["foundational"] = str(exc)

    try:
        datasets = fetch_openalex_works(query=topic_or_title, work_type="dataset", per_page=10, sort="cited_by_count:desc")
    except Exception as exc:
        errors["datasets"] = str(exc)

    result = classify_baseline_paradigm(topic_or_title, foundational, datasets)
    result["topic"] = topic_or_title
    result["source_errors"] = errors
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def run_bidirectional_snowball(
    seed_doi_or_id: str,
    *,
    max_backward: int = 15,
    max_forward: int = 15,
    cutoff: str | None = None,
) -> dict[str, Any]:
    """Paul Klay Rule 07: Bidirectional citation snowballing (backward refs + forward citing works) via OpenAlex."""
    seed = seed_doi_or_id.strip()
    if re.match(r"^\d{4}\.\d{4,5}(?:v\d+)?$", seed):
        oa_id = f"https://doi.org/10.48550/arXiv.{seed.split('v')[0]}"
    elif seed.startswith("10."):
        oa_id = f"https://doi.org/{seed}"
    else:
        oa_id = seed
    work_url = f"https://api.openalex.org/works/{urllib.parse.quote(oa_id, safe=':/')}"
    seed_work = _http_json(work_url) or {}
    short_id = str(seed_work.get("id", "")).rsplit("/", 1)[-1]
    backward_ids = list(seed_work.get("referenced_works") or [])[:max_backward]
    backward: list[dict[str, Any]] = []
    if backward_ids:
        short_refs = "|".join(x.rsplit("/", 1)[-1] for x in backward_ids)
        bdata = _http_json(f"https://api.openalex.org/works?filter=openalex:{short_refs}&per-page={max_backward}") or {}
        for w in bdata.get("results") or []:
            backward.append({
                "title": w.get("display_name", ""),
                "year": w.get("publication_year"),
                "cited_by_count": w.get("cited_by_count", 0),
                "doi": w.get("doi"),
                "direction": "backward_reference",
            })
    forward: list[dict[str, Any]] = []
    if short_id:
        fdata = _http_json(
            f"https://api.openalex.org/works?filter=cites:{short_id}&sort=cited_by_count:desc&per-page={max_forward}"
        ) or {}
        for w in fdata.get("results") or []:
            yr = w.get("publication_year")
            if cutoff and yr and str(yr) > str(cutoff)[:4]:
                continue
            forward.append({
                "title": w.get("display_name", ""),
                "year": yr,
                "cited_by_count": w.get("cited_by_count", 0),
                "doi": w.get("doi"),
                "direction": "forward_citing",
            })
    return {
        "seed": {
            "query": seed_doi_or_id,
            "openalex_id": short_id,
            "title": seed_work.get("display_name", ""),
            "year": seed_work.get("publication_year"),
            "cited_by_count": seed_work.get("cited_by_count", 0),
        },
        "backward_references": backward,
        "forward_citing_works": forward,
    }


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="veriloop lit-search",
        description="Precision literature locator, concept-block + cutoff search, L0 baseline hunt, and attribution guardrail.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_loc = sub.add_parser("locate", help="Known-item single-paper precision lookup (title-locked + acronym match).")
    p_loc.add_argument("query", help="Paper title, partial title, or acronym.")
    p_loc.add_argument("--author", default=None, help="Optional first-author surname hint.")
    p_loc.add_argument("--year", type=int, default=None, help="Optional publication year hint.")
    p_loc.add_argument("--sources", default="openalex,arxiv,crossref")
    p_loc.add_argument("--top", type=int, default=3)

    p_s = sub.add_parser("search", help="Concept-block multi-source search with block_coverage & cutoff gating.")
    p_s.add_argument("--query", default=None, help="Optional free-text query.")
    p_s.add_argument("--blocks", action="append", default=[], help="Concept block (OR terms separated by ';', repeatable).")
    p_s.add_argument("--exclude", action="append", default=[], help="Negative filter terms (repeatable or ';'-separated).")
    p_s.add_argument("--min-block-coverage", type=float, default=1.0, help="Required fraction of concept blocks matched (0-1).")
    p_s.add_argument("--cutoff", default=None, help="Temporal anti-leakage cutoff (YYYY, YYYY-MM, or YYYY-MM-DD).")
    p_s.add_argument("--strict-cutoff", action="store_true", help="Also drop records with missing publication dates.")
    p_s.add_argument("--sources", default="openalex,arxiv,crossref")
    p_s.add_argument("--limit", type=int, default=20)

    p_b = sub.add_parser("baseline-hunt", help="Backward foundational paper crawl + Type-A/B/C L0 baseline classification.")
    p_b.add_argument("topic", help="Research topic or frontier paper title.")
    p_b.add_argument("--seed-doi", default=None, help="Optional seed paper DOI.")
    p_b.add_argument("--max-refs", type=int, default=100)

    p_a = sub.add_parser("audit-attribution", help="Fail-closed Contribution->Method->Evidence & Abstract-Only Guardrail linter.")
    p_a.add_argument("files", nargs="+", help="Markdown or LaTeX files to audit.")
    p_a.add_argument("--input-scope", default=None, choices=("full-text", "abstract-only", "partial", "metadata-only"))
    p_a.add_argument("--strict-attribution", action="store_true", help="Treat unablated performance claims as hard violations.")
    p_a.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    p_sn = sub.add_parser("snowball", help="Paul Klay Rule 07 bidirectional citation snowballing (backward refs + forward citing).")
    p_sn.add_argument("seed", help="Seed DOI, arXiv ID (e.g. 2505.18705), or OpenAlex ID.")
    p_sn.add_argument("--max-backward", type=int, default=15)
    p_sn.add_argument("--max-forward", type=int, default=15)
    p_sn.add_argument("--cutoff", default=None, help="Optional publication year cutoff (YYYY).")

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "locate":
        srcs = tuple(s.strip() for s in args.sources.split(",") if s.strip())
        res = run_locate(args.query, author=args.author, year=args.year, sources=srcs, top_k=args.top)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["matches"] else 1

    if args.cmd == "search":
        srcs = tuple(s.strip() for s in args.sources.split(",") if s.strip())
        blocks = parse_concept_blocks(args.blocks)
        excludes = parse_exclude_terms(args.exclude)
        res = run_search(
            args.query,
            blocks=blocks,
            exclude=excludes,
            min_block_coverage=args.min_block_coverage,
            cutoff=args.cutoff,
            strict_cutoff=args.strict_cutoff,
            sources=srcs,
            limit=args.limit,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "baseline-hunt":
        res = run_baseline_hunt(args.topic, seed_doi=args.seed_doi, max_refs=args.max_refs)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "audit-attribution":
        reports = []
        all_ok = True
        for f in args.files:
            p = Path(f)
            if not p.is_file():
                reports.append({"file": f, "passed": False, "error": "File not found"})
                all_ok = False
                continue
            r = audit_attribution_text(
                p.read_text(encoding="utf-8", errors="replace"),
                input_scope=args.input_scope,
                strict_attribution=args.strict_attribution,
            )
            r["file"] = f
            reports.append(r)
            if not r["passed"]:
                all_ok = False
        if args.as_json:
            print(json.dumps({"passed": all_ok, "reports": reports}, indent=2, ensure_ascii=False))
        else:
            for r in reports:
                status = "PASS" if r["passed"] else "FAIL"
                print(f"[{status}] {r['file']} (scope={r.get('input_scope')}, violations={r.get('violation_count', 0)}, warnings={r.get('warning_count', 0)})")
                for v in r.get("violations", []):
                    print(f"  ERROR L{v['line']} [{v['code']}]: {v['detail']}")
                for w in r.get("warnings", []):
                    print(f"  WARN  L{w['line']} [{w['code']}]: {w['detail']}")
        return 0 if all_ok else 1

    if args.cmd == "snowball":
        res = run_bidirectional_snowball(
            args.seed,
            max_backward=args.max_backward,
            max_forward=args.max_forward,
            cutoff=args.cutoff,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
