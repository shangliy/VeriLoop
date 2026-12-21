"""Live 2025-2026 Frontier Literature Radar & Cross-Field Scoop Scanner (arXiv + OpenAlex).

Solves the two primary failure modes uncovered in VeriLoop's 5-round cold-start ideation study:
  1. Upstream blind spot: static knowledge bases (e.g., InsightPro) miss 2025-2026 papers entirely.
     `harvest_frontier()` pulls real recent papers (default since_year=2025) from arXiv + OpenAlex,
     deduplicates & merges metadata, seals them with SHA-256 (`frontier_sha256`), and emits a
     compact `frontier_brief.md` to read BEFORE drafting any mechanism.
  2. Post-draft cross-field & frontier scooping: `scan_mechanism_scoop()` queries both recent
     (2024-2026) and all-time classic high-citation prior art across operator keywords and
     cross-community synonyms so isomorphic mechanisms are surfaced BEFORE freezing a pitch.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


ARXIV_API_URL = "https://export.arxiv.org/api/query"
OPENALEX_API_URL = "https://api.openalex.org/works"
USER_AGENT = "VeriLoop-FrontierRadar/1.0 (mailto:research@veriloop.local)"
_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}

_ARXIV_ID_RE = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?")
_FRONTIER_CORE_KEYS = (
    "schema_version",
    "mode",
    "query",
    "extra_queries",
    "since_year",
    "until_year",
    "papers",
    "search_log",
)


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _norm_title(title: str) -> str:
    return re.sub(r"\W+", " ", (title or "").casefold()).strip()


def _clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _default_fetcher(url: str, timeout: int = 20) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return int(resp.status), resp.read().decode("utf-8", errors="replace")


def _extract_arxiv_id(text: str | None) -> str | None:
    if not text:
        return None
    m = _ARXIV_ID_RE.search(str(text))
    return m.group(1) if m else None


def _reconstruct_openalex_abstract(inv_idx: dict[str, list[int]] | None) -> str:
    if not isinstance(inv_idx, dict) or not inv_idx:
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv_idx.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                pos_map[pos] = word
    if not pos_map:
        return ""
    return _clean_ws(" ".join(pos_map[i] for i in sorted(pos_map)))


def _build_arxiv_search_expr(query: str, *, since_year: int | None = 2025, until_year: int | None = None) -> str:
    q = _clean_ws(query)
    if not q:
        raise ValueError("frontier query must be non-empty")
    # If caller did not supply explicit arXiv field syntax, build a clean AND query over informative tokens
    if ":" not in q:
        tokens = [t for t in re.findall(r'"[^"]+"|[A-Za-z0-9_\-]+', q) if len(t.strip('"')) >= 2]
        if not tokens:
            expr = f'all:"{q}"'
        else:
            parts = []
            for tok in tokens[:8]:
                if tok.startswith('"') and tok.endswith('"'):
                    parts.append(f"all:{tok}")
                else:
                    parts.append(f"all:{tok}")
            expr = "(" + " AND ".join(parts) + ")"
    else:
        expr = f"({q})"
    if since_year is not None:
        end_y = until_year or (datetime.now(timezone.utc).year + 1)
        expr = f"{expr} AND submittedDate:[{since_year}01010000 TO {end_y}12312359]"
    return expr


def parse_arxiv_atom(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    out: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", _ATOM_NS):
        raw_id = _clean_ws(entry.findtext("atom:id", "", _ATOM_NS))
        arxiv_id = _extract_arxiv_id(raw_id)
        title = _clean_ws(entry.findtext("atom:title", "", _ATOM_NS))
        if not title:
            continue
        published = _clean_ws(entry.findtext("atom:published", "", _ATOM_NS))
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        abstract = _clean_ws(entry.findtext("atom:summary", "", _ATOM_NS))
        authors = [
            _clean_ws(a.findtext("atom:name", "", _ATOM_NS))
            for a in entry.findall("atom:author", _ATOM_NS)[:6]
        ]
        authors = [a for a in authors if a]
        cats = [c.attrib.get("term", "") for c in entry.findall("atom:category", _ATOM_NS) if c.attrib.get("term")]
        out.append(
            {
                "id": f"arXiv:{arxiv_id}" if arxiv_id else raw_id,
                "arxiv_id": arxiv_id,
                "openalex_id": None,
                "doi": None,
                "title": title,
                "year": year,
                "published": published[:10] if published else None,
                "venue": cats[0] if cats else "arXiv",
                "cited_by_count": None,
                "authors": authors,
                "abstract": abstract[:1200],
                "url": f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else raw_id,
                "sources": ["arxiv"],
            }
        )
    return out


def fetch_arxiv(
    query: str,
    *,
    since_year: int | None = 2025,
    until_year: int | None = None,
    max_results: int = 18,
    sort_by: str = "relevance",
    fetcher: Callable[[str], tuple[int, str]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fetch_fn = fetcher or _default_fetcher
    search_expr = _build_arxiv_search_expr(query, since_year=since_year, until_year=until_year)
    params = urllib.parse.urlencode(
        {
            "search_query": search_expr,
            "start": 0,
            "max_results": max(1, min(int(max_results), 50)),
            "sortBy": sort_by,
            "sortOrder": "descending",
        }
    )
    url = f"{ARXIV_API_URL}?{params}"
    try:
        status, body = fetch_fn(url)
        papers = parse_arxiv_atom(body) if status == 200 else []
        return papers, {"source": "arxiv", "url": url, "status": status, "count": len(papers), "error": None}
    except (OSError, urllib.error.URLError, ET.ParseError, ValueError) as exc:
        return [], {"source": "arxiv", "url": url, "status": 0, "count": 0, "error": str(exc)}


def parse_openalex_works(payload: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for w in payload.get("results") or []:
        if not isinstance(w, dict):
            continue
        title = _clean_ws(str(w.get("title") or w.get("display_name") or ""))
        if not title:
            continue
        oa_raw = str(w.get("id") or "")
        oa_id = oa_raw.rsplit("/", 1)[-1] if oa_raw else None
        doi = w.get("doi")
        ids = w.get("ids") or {}
        prim = w.get("primary_location") or {}
        landing = str(prim.get("landing_page_url") or "")
        arxiv_id = _extract_arxiv_id(landing) or _extract_arxiv_id(str(doi or ""))
        if not arxiv_id:
            for loc in w.get("locations") or []:
                if isinstance(loc, dict):
                    arxiv_id = _extract_arxiv_id(str(loc.get("landing_page_url") or ""))
                    if arxiv_id:
                        break
        year = w.get("publication_year")
        year = int(year) if isinstance(year, int) else None
        pub_date = str(w.get("publication_date") or "")[:10] or (str(year) if year else None)
        src_obj = prim.get("source") or {}
        venue = _clean_ws(str(src_obj.get("display_name") or "")) or None
        authors = []
        for auth in (w.get("authorships") or [])[:6]:
            if isinstance(auth, dict):
                nm = _clean_ws(str((auth.get("author") or {}).get("display_name") or ""))
                if nm:
                    authors.append(nm)
        abstract = _reconstruct_openalex_abstract(w.get("abstract_inverted_index"))
        canonical_id = f"arXiv:{arxiv_id}" if arxiv_id else (f"OpenAlex:{oa_id}" if oa_id else title[:40])
        out.append(
            {
                "id": canonical_id,
                "arxiv_id": arxiv_id,
                "openalex_id": oa_id,
                "doi": str(doi) if doi else None,
                "title": title,
                "year": year,
                "published": pub_date,
                "venue": venue,
                "cited_by_count": int(w.get("cited_by_count") or 0),
                "authors": authors,
                "abstract": abstract[:1200],
                "url": f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else (str(doi) if doi else oa_raw),
                "sources": ["openalex"],
            }
        )
    return out


def fetch_openalex(
    query: str,
    *,
    since_year: int | None = 2025,
    until_year: int | None = None,
    max_results: int = 15,
    sort: str = "relevance_score:desc",
    fetcher: Callable[[str], tuple[int, str]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fetch_fn = fetcher or _default_fetcher
    q = _clean_ws(query)
    if not q:
        raise ValueError("frontier query must be non-empty")
    filters = ["type:article|preprint|book-chapter|proceedings-article"]
    if since_year is not None:
        filters.append(f"from_publication_date:{since_year}-01-01")
    if until_year is not None:
        filters.append(f"to_publication_date:{until_year}-12-31")
    params = urllib.parse.urlencode(
        {
            "search": q,
            "filter": ",".join(filters),
            "per-page": max(1, min(int(max_results), 50)),
            "sort": sort,
        }
    )
    url = f"{OPENALEX_API_URL}?{params}"
    try:
        status, body = fetch_fn(url)
        papers = parse_openalex_works(json.loads(body)) if status == 200 else []
        return papers, {"source": "openalex", "url": url, "status": status, "count": len(papers), "error": None}
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
        return [], {"source": "openalex", "url": url, "status": 0, "count": 0, "error": str(exc)}


def _merge_and_dedupe(papers: list[dict[str, Any]], *, limit: int) -> list[dict[str, Any]]:
    by_key: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for p in papers:
        tkey = _norm_title(p.get("title", ""))
        akey = f"arxiv:{p['arxiv_id']}" if p.get("arxiv_id") else None
        existing_k = None
        if akey and akey in by_key:
            existing_k = akey
        elif tkey and tkey in by_key:
            existing_k = tkey
        if existing_k is not None:
            cur = by_key[existing_k]
            for fld in ("arxiv_id", "openalex_id", "doi", "venue", "published", "url"):
                if not cur.get(fld) and p.get(fld):
                    cur[fld] = p[fld]
            if len(p.get("abstract") or "") > len(cur.get("abstract") or ""):
                cur["abstract"] = p["abstract"]
            if p.get("cited_by_count") is not None:
                cur["cited_by_count"] = max(int(cur.get("cited_by_count") or 0), int(p["cited_by_count"]))
            if p.get("arxiv_id"):
                cur["id"] = f"arXiv:{p['arxiv_id']}"
            cur["sources"] = sorted(set(cur.get("sources") or []) | set(p.get("sources") or []))
            if not cur.get("authors") and p.get("authors"):
                cur["authors"] = p["authors"]
            continue
        key = akey or tkey or p.get("id", "")
        if not key:
            continue
        item = dict(p)
        by_key[key] = item
        if tkey and tkey != key:
            by_key[tkey] = item
        order.append(key)

    seen_ids: set[int] = set()
    unique: list[dict[str, Any]] = []
    for k in order:
        obj = by_key[k]
        if id(obj) not in seen_ids:
            seen_ids.add(id(obj))
            unique.append(obj)

    # Sort newest year first, then arXiv+OpenAlex dual hits & citations
    unique.sort(
        key=lambda x: (
            int(x.get("year") or 0),
            len(x.get("sources") or []),
            int(x.get("cited_by_count") or 0),
            x.get("published") or "",
        ),
        reverse=True,
    )
    return unique[: max(1, int(limit))]


def harvest_frontier(
    query: str,
    *,
    since_year: int = 2025,
    until_year: int | None = None,
    limit: int = 25,
    extra_queries: list[str] | None = None,
    fetcher: Callable[[str], tuple[int, str]] | None = None,
) -> dict[str, Any]:
    """Stage 1 Live Frontier Radar: pull real 2025-2026 papers from arXiv + OpenAlex and seal by SHA-256."""
    queries = [_clean_ws(query)] + [_clean_ws(q) for q in (extra_queries or []) if _clean_ws(q)]
    all_papers: list[dict[str, Any]] = []
    search_log: list[dict[str, Any]] = []
    per_q_ax = max(8, limit // max(1, len(queries)))
    per_q_oa = max(6, (limit // 2) // max(1, len(queries)))

    for q in queries:
        p_ax, log_ax = fetch_arxiv(q, since_year=since_year, until_year=until_year, max_results=per_q_ax, sort_by="relevance", fetcher=fetcher)
        search_log.append({**log_ax, "query": q, "sort": "relevance"})
        all_papers.extend(p_ax)

        p_ax_new, log_ax_new = fetch_arxiv(q, since_year=since_year, until_year=until_year, max_results=max(6, per_q_ax // 2), sort_by="submittedDate", fetcher=fetcher)
        search_log.append({**log_ax_new, "query": q, "sort": "submittedDate"})
        all_papers.extend(p_ax_new)

        p_oa, log_oa = fetch_openalex(q, since_year=since_year, until_year=until_year, max_results=per_q_oa, sort="relevance_score:desc", fetcher=fetcher)
        search_log.append({**log_oa, "query": q, "sort": "relevance_score:desc"})
        all_papers.extend(p_oa)

    merged = _merge_and_dedupe(all_papers, limit=limit)
    # Keep strictly papers >= since_year when year is known
    filtered = [p for p in merged if p.get("year") is None or int(p["year"]) >= int(since_year)]
    if not filtered:
        errors = [f"{s['source']}: {s['error'] or s['status']}" for s in search_log]
        raise ValueError(f"Frontier radar returned 0 papers >= {since_year}. Search log: {errors}")

    year_counts: dict[str, int] = {}
    for p in filtered:
        yk = str(p.get("year") or "unknown")
        year_counts[yk] = year_counts.get(yk, 0) + 1

    core = {
        "schema_version": 1,
        "mode": "stage1_frontier",
        "query": queries[0],
        "extra_queries": queries[1:],
        "since_year": int(since_year),
        "until_year": until_year,
        "papers": filtered,
        "search_log": search_log,
    }
    return {
        **core,
        "paper_count": len(filtered),
        "year_counts": dict(sorted(year_counts.items())),
        "frontier_sha256": _canon_sha256(core),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def scan_mechanism_scoop(
    mechanism_query: str,
    *,
    cross_field_queries: list[str] | None = None,
    frontier_since_year: int = 2024,
    limit: int = 25,
    fetcher: Callable[[str], tuple[int, str]] | None = None,
) -> dict[str, Any]:
    """Stage 2 Pre-Commit Scoop Scanner: checks BOTH classic high-citation foundations and 2024-2026 frontier."""
    queries = [_clean_ws(mechanism_query)] + [_clean_ws(q) for q in (cross_field_queries or []) if _clean_ws(q)]
    frontier_hits: list[dict[str, Any]] = []
    classic_hits: list[dict[str, Any]] = []
    search_log: list[dict[str, Any]] = []

    for q in queries:
        p_ax, log_ax = fetch_arxiv(q, since_year=frontier_since_year, max_results=10, sort_by="relevance", fetcher=fetcher)
        search_log.append({**log_ax, "query": q, "bucket": "frontier"})
        frontier_hits.extend(p_ax)

        p_oa_f, log_oa_f = fetch_openalex(q, since_year=frontier_since_year, max_results=8, sort="relevance_score:desc", fetcher=fetcher)
        search_log.append({**log_oa_f, "query": q, "bucket": "frontier"})
        frontier_hits.extend(p_oa_f)

        # Classic foundations (pre-frontier, sorted by relevance + citations)
        p_oa_c, log_oa_c = fetch_openalex(q, since_year=None, until_year=frontier_since_year - 1, max_results=8, sort="relevance_score:desc", fetcher=fetcher)
        search_log.append({**log_oa_c, "query": q, "bucket": "classic"})
        classic_hits.extend(p_oa_c)

    merged_frontier = _merge_and_dedupe(frontier_hits, limit=limit)
    merged_classic = _merge_and_dedupe(classic_hits, limit=max(10, limit // 2))
    # Sort classic hits by citations desc so canonical foundational papers rise to the top
    merged_classic.sort(key=lambda x: int(x.get("cited_by_count") or 0), reverse=True)

    combined = _merge_and_dedupe(merged_frontier + merged_classic, limit=limit + 10)
    core = {
        "schema_version": 1,
        "mode": "stage2_scoop_scan",
        "query": queries[0],
        "extra_queries": queries[1:],
        "since_year": int(frontier_since_year),
        "until_year": None,
        "papers": combined,
        "search_log": search_log,
    }
    return {
        **core,
        "frontier_papers": merged_frontier,
        "classic_papers": merged_classic,
        "paper_count": len(combined),
        "frontier_sha256": _canon_sha256(core),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def verify_frontier_packet(path: Path) -> dict[str, Any]:
    """Cryptographically verify a frontier_papers.json or scoop_scan.json packet on disk."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid frontier packet JSON: {path}")
    core = {k: data[k] for k in _FRONTIER_CORE_KEYS if k in data}
    recomputed = _canon_sha256(core)
    declared = str(data.get("frontier_sha256") or "")
    if not declared or recomputed != declared:
        raise ValueError(f"Tampered frontier packet SHA-256 in {path}: expected {recomputed[:12]}, got {declared[:12]}")
    return data


def render_frontier_brief(packet: dict[str, Any], *, max_papers: int = 20) -> str:
    """Render a compact, readable 2025-2026 literature brief for reading BEFORE drafting a mechanism."""
    lines = [
        f"# Live Frontier Literature Brief (since {packet.get('since_year')})",
        f"- Query: `{packet.get('query')}`",
        f"- Extra Queries: {packet.get('extra_queries') or []}",
        f"- Verified Papers: {packet.get('paper_count')} | Year Counts: {packet.get('year_counts', {})}",
        f"- Packet SHA-256: `{packet.get('frontier_sha256')}`",
        "",
        "## Reading Mandate Before Ideation",
        "- Read these recent papers FIRST to identify what 2025-2026 SOTA ALREADY solved.",
        "- Do NOT propose a mechanism already covered below; cite at least 2 verified `>= 2025` paper IDs/titles from this packet in BOTH `spec.json` (`prior_art_audit.frontier_2025_2026`) and `pitch.md`.",
        "",
        "## Frontier Papers (Newest First)",
    ]
    for idx, p in enumerate((packet.get("papers") or [])[:max_papers], 1):
        yr = p.get("year") or "?"
        pub = p.get("published") or str(yr)
        venue = p.get("venue") or "preprint"
        cites = f" | cites={p['cited_by_count']}" if p.get("cited_by_count") is not None else ""
        abs_snip = (p.get("abstract") or "")[:360]
        if len(p.get("abstract") or "") > 360:
            abs_snip += "..."
        lines.append(f"{idx}. **[{p.get('id')}] ({pub}, {venue}{cites}) {p.get('title')}**")
        if abs_snip:
            lines.append(f"   - {abs_snip}")
    return "\n".join(lines) + "\n"


def write_frontier_packet(packet: dict[str, Any], output_path: Path, brief_path: Path | None = None) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if brief_path is not None:
        brief_path.parent.mkdir(parents=True, exist_ok=True)
        brief_path.write_text(render_frontier_brief(packet), encoding="utf-8")


_PROBLEM_CUE_RE = re.compile(
    r"\b(?:however|yet|struggle|fail|suffer|limitation|bottleneck|challenge|collapse|overlook|ignore|mismatch|bias|blind|unable|cannot|incur|degrade)\b",
    re.I,
)
_MECHANISM_CUE_RE = re.compile(
    r"\b(?:we propose|we introduce|we present|our method|our approach|our framework|formulate|reformulate|decouple|replace|instead of)\b",
    re.I,
)
_ASSUMPTION_CUE_RE = re.compile(
    r"\b(?:assum|fixed|static|unidirectional|left-to-right|independent|homogeneous|closed-world|pointwise|fixed-codebook|predefined|stationary|uniform)\b",
    re.I,
)


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", _clean_ws(text)) if len(s.strip()) >= 15]


def distill_frontier_cards(
    frontier_packet_path: Path,
    *,
    output_path: Path | None = None,
    brief_path: Path | None = None,
    min_year: int = 2025,
    enriched_cards: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Distill live 2025-2026 arXiv/OpenAlex papers into InsightPro-compatible structured cards.

    Extracts per-paper `problem`, `mechanism`, `hidden_assumptions`, and `failure_conditions`,
    plus cross-paper assumption tensions, cryptographically bound to `frontier_papers.json` SHA-256.
    """
    pkt = verify_frontier_packet(frontier_packet_path)
    papers = [
        p for p in (pkt.get("papers") or [])
        if isinstance(p, dict) and (p.get("year") is None or int(p["year"]) >= int(min_year))
    ]
    by_id = {str(p.get("id")): p for p in papers if p.get("id")}
    enriched_map = {
        str(c.get("paper_id")): c for c in (enriched_cards or []) if isinstance(c, dict) and c.get("paper_id")
    }

    cards: list[dict[str, Any]] = []
    assumption_index: dict[str, list[str]] = {}
    for p in papers:
        pid = str(p.get("id") or "")
        sents = _split_sentences(str(p.get("abstract") or ""))
        prob_s = next((s for s in sents if _PROBLEM_CUE_RE.search(s)), sents[0] if sents else "")
        mech_s = next((s for s in sents if _MECHANISM_CUE_RE.search(s)), sents[-1] if sents else "")
        assump_s = [s for s in sents if _ASSUMPTION_CUE_RE.search(s)][:2]

        enr = enriched_map.get(pid) or {}
        hidden_assumptions = enr.get("hidden_assumptions") or assump_s or [
            "Implicitly relies on fixed catalog/training-time distribution alignment."
        ]
        failure_conditions = enr.get("failure_conditions") or (
            [prob_s] if prob_s else ["Boundary outside tested benchmark setting unverified."]
        )
        card = {
            "id": f"frontier-{pid.replace(':', '-')}",
            "paper_id": pid,
            "year": p.get("year"),
            "published": p.get("published"),
            "venue": p.get("venue"),
            "title": p.get("title"),
            "kind": "frontier_problem_insight",
            "problem_statement": str(enr.get("problem_statement") or prob_s)[:420],
            "mechanism": str(enr.get("mechanism") or mech_s)[:420],
            "hidden_assumptions": [str(x)[:260] for x in hidden_assumptions][:3],
            "failure_conditions": [str(x)[:260] for x in failure_conditions][:3],
            "url": p.get("url"),
        }
        cards.append(card)
        for kw in re.findall(
            r"\b(?:autoregressive|parallel|diffusion|trie|codebook|residual|cold-start|collision|beam|prefix|temporal|memorization|generalization|continuous|dense)\b",
            f"{card['title']} {card['problem_statement']} {card['mechanism']}".lower(),
        ):
            assumption_index.setdefault(kw, [])
            if pid not in assumption_index[kw]:
                assumption_index[kw].append(pid)

    # Surface dense clusters where >= 3 recent papers attack the same structural assumption
    hot_clusters = [
        {"axis": kw, "paper_count": len(pids), "paper_ids": pids[:8]}
        for kw, pids in sorted(assumption_index.items(), key=lambda kv: len(kv[1]), reverse=True)
        if len(pids) >= 3
    ][:10]

    core = {
        "schema_version": 1,
        "source_frontier_sha256": pkt["frontier_sha256"],
        "min_year": int(min_year),
        "card_count": len(cards),
        "cards": cards,
        "hot_clusters": hot_clusters,
    }
    result = {
        **core,
        "cards_sha256": _canon_sha256(core),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if brief_path is not None:
        lines = [
            f"# Local 2025-2026 InsightPro-Style Frontier Cards ({len(cards)} papers)",
            f"- Source Frontier SHA-256: `{pkt['frontier_sha256']}` | Cards SHA-256: `{result['cards_sha256']}`",
            "",
            "## Crowded 2025-2026 Axes (High Scoop Risk — Look for Hidden Assumptions & Contradictions)",
        ]
        for cl in hot_clusters:
            lines.append(f"- **{cl['axis']}** ({cl['paper_count']} recent papers): {', '.join(cl['paper_ids'])}")
        lines.extend(["", "## Structured Problem / Mechanism / Hidden-Assumption Cards"])
        for idx, c in enumerate(cards[:20], 1):
            lines.append(f"{idx}. **[{c['paper_id']}] ({c['published']}) {c['title']}**")
            lines.append(f"   - *Problem*: {c['problem_statement']}")
            lines.append(f"   - *Mechanism*: {c['mechanism']}")
            lines.append(f"   - *Hidden Assumption(s)*: {'; '.join(c['hidden_assumptions'])}")
        brief_path.parent.mkdir(parents=True, exist_ok=True)
        brief_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result

