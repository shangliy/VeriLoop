#!/usr/bin/env python3
"""Stage S8a: Automated Top-Venue Exemplar Harvesting (OpenAlex / S2 / arXiv).

Fetches 8-12 recent high-relevance papers (default last 2 years) from the target
venue using stdlib-only HTTP clients (OpenAlex, Semantic Scholar, arXiv),
deduplicates across sources, and caches the resulting exemplar bundle for
Stage S8b (`s8_style_card.py`).

Supports `--offline` / `--exemplars-file` for deterministic local or air-gapped runs.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from veriloop_write.core import CACHE_DIR, utc_now

USER_AGENT = "VeriLoop-Write/0.1 (https://github.com/shangliy/VeriLoop)"

VENUE_ALIASES: dict[str, list[str]] = {
    "SIGIR": ["SIGIR", "ACM SIGIR", "Research and Development in Information Retrieval"],
    "ACL": ["ACL", "Association for Computational Linguistics"],
    "EMNLP": ["EMNLP", "Empirical Methods in Natural Language Processing"],
    "NEURIPS": ["NeurIPS", "Neural Information Processing Systems"],
    "ICML": ["ICML", "International Conference on Machine Learning"],
    "ICLR": ["ICLR", "International Conference on Learning Representations"],
    "KDD": ["KDD", "ACM SIGKDD", "Knowledge Discovery and Data Mining"],
    "WWW": ["WWW", "TheWebConf", "ACM Web Conference"],
    "CVPR": ["CVPR", "Computer Vision and Pattern Recognition"],
    "AER": ["AER", "American Economic Review"],
    "QJE": ["QJE", "Quarterly Journal of Economics"],
    "SSCI": ["SSCI", "Journal of", "Review of"],
    "CSSCI": ["CSSCI", "经济研究", "管理世界", "中国社会科学"],
}


def venue_slug(venue: str, years: list[int]) -> str:
    v = re.sub(r"[^a-z0-9]+", "_", venue.strip().lower()).strip("_") or "venue"
    ys = "_".join(str(y) for sorted_y in [sorted(set(int(x) for x in years))] for y in sorted_y)
    return f"{v}_{ys}" if ys else v


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> Any:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_get_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _reconstruct_openalex_abstract(inv_idx: dict[str, list[int]] | None) -> str:
    if not isinstance(inv_idx, dict) or not inv_idx:
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv_idx.items():
        for p in positions:
            pos_map[int(p)] = word
    return " ".join(pos_map[i] for i in sorted(pos_map))


def fetch_openalex_exemplars(venue: str, keywords: str, years: list[int], limit: int = 12) -> list[dict[str, Any]]:
    yr_filter = f"{min(years)}-{max(years)}" if years else ""
    q = f"{venue} {keywords}".strip()
    params = {
        "search": q,
        "per-page": str(max(limit, 12)),
        "sort": "cited_by_count:desc",
    }
    if yr_filter:
        params["filter"] = f"publication_year:{yr_filter}"
    url = f"https://api.openalex.org/works?{urllib.parse.urlencode(params)}"
    try:
        data = _http_get_json(url)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for w in data.get("results") or []:
        title = (w.get("title") or "").strip()
        if not title:
            continue
        loc = (w.get("primary_location") or {}).get("source") or {}
        src_venue = loc.get("display_name") or ""
        out.append(
            {
                "source": "openalex",
                "title": title,
                "year": w.get("publication_year"),
                "venue": src_venue or venue,
                "citations": int(w.get("cited_by_count") or 0),
                "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
                "arxiv_id": "",
                "authors": [
                    (a.get("author") or {}).get("display_name", "")
                    for a in (w.get("authorships") or [])[:6]
                    if (a.get("author") or {}).get("display_name")
                ],
                "abstract": _reconstruct_openalex_abstract(w.get("abstract_inverted_index")),
            }
        )
    return out


def fetch_s2_exemplars(venue: str, keywords: str, years: list[int], limit: int = 12) -> list[dict[str, Any]]:
    q = f"{venue} {keywords}".strip()
    params = {
        "query": q,
        "limit": str(max(limit, 12)),
        "fields": "title,abstract,year,venue,authors,externalIds,citationCount",
    }
    if years:
        params["year"] = f"{min(years)}-{max(years)}"
    headers: dict[str, str] = {}
    api_key = os.environ.get("S2_API_KEY") or os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    if api_key:
        headers["x-api-key"] = api_key.strip()
    url = f"https://api.semanticscholar.org/graph/v1/paper/search?{urllib.parse.urlencode(params)}"
    try:
        data = _http_get_json(url, headers=headers)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for it in data.get("data") or []:
        title = (it.get("title") or "").strip()
        if not title:
            continue
        ext = it.get("externalIds") or {}
        out.append(
            {
                "source": "semantic_scholar",
                "title": title,
                "year": it.get("year"),
                "venue": it.get("venue") or venue,
                "citations": int(it.get("citationCount") or 0),
                "doi": ext.get("DOI") or "",
                "arxiv_id": ext.get("ArXiv") or "",
                "authors": [a.get("name", "") for a in (it.get("authors") or [])[:6] if a.get("name")],
                "abstract": re.sub(r"\s+", " ", it.get("abstract") or "").strip(),
            }
        )
    return out


def fetch_arxiv_exemplars(venue: str, keywords: str, years: list[int], limit: int = 12) -> list[dict[str, Any]]:
    terms = [t.strip() for t in re.split(r"[,;]+", keywords) if t.strip()]
    q_expr = " AND ".join(f'all:"{t}"' for t in terms[:3]) if terms else f'all:"{venue}"'
    params = {
        "search_query": q_expr,
        "start": "0",
        "max_results": str(max(limit, 12)),
        "sortBy": "relevance",
        "sortOrder": "descending",
    }
    url = f"http://export.arxiv.org/api/query?{urllib.parse.urlencode(params)}"
    try:
        xml_text = _http_get_text(url)
        root = ET.fromstring(xml_text)
    except Exception:
        return []
    ns = {"a": "http://www.w3.org/2005/Atom"}
    yr_set = set(int(y) for y in years) if years else set()
    out: list[dict[str, Any]] = []
    for entry in root.findall("a:entry", ns):
        title = re.sub(r"\s+", " ", (entry.findtext("a:title", "", ns) or "")).strip()
        abstract = re.sub(r"\s+", " ", (entry.findtext("a:summary", "", ns) or "")).strip()
        published = entry.findtext("a:published", "", ns) or ""
        yr = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        if yr_set and yr and yr not in yr_set:
            continue
        id_url = entry.findtext("a:id", "", ns) or ""
        aid = id_url.rsplit("/", 1)[-1] if "/" in id_url else id_url
        authors = [a.findtext("a:name", "", ns) or "" for a in entry.findall("a:author", ns)][:6]
        out.append(
            {
                "source": "arxiv",
                "title": title,
                "year": yr,
                "venue": venue,
                "citations": 0,
                "doi": "",
                "arxiv_id": aid,
                "authors": [a for a in authors if a],
                "abstract": abstract,
            }
        )
    return out


def _build_offline_exemplar_seeds(venue: str, keywords: str, years: list[int], count: int) -> list[dict[str, Any]]:
    """Deterministic structural exemplar stubs used only when offline and no local fixture exists."""
    kw_list = [k.strip() for k in re.split(r"[,;]+", keywords) if k.strip()] or ["information retrieval", "evaluation"]
    yr = max(years) if years else 2026
    seeds: list[dict[str, Any]] = []
    patterns = [
        ("Quantifying {k} under Controlled Perturbations", "We measure {k} across benchmark splits and show that apparent gains narrow substantially once confounders are controlled. Rather than attributing error to a single factor, our analysis isolates calibration drift and sampling variance across three evaluation regimes."),
        ("Calibrated {k} for Multi-Turn Retrieval", "Existing pipelines often treat {k} as a static heuristic, which degrades under distribution shift. We formulate a lightweight decision rule that balances accuracy and latency while preserving interpretable error bounds."),
        ("Diagnosing Sensitivity in {k} Benchmarks", "Standard aggregate metrics obscure systematic failure modes in {k}. By decomposing performance across query strata, we identify where routing gains concentrate and report confidence intervals across repeated trials."),
        ("Empirical Limits of {k} in Neural Ranking", "We examine whether reported improvements in {k} persist under neutral lexical rewrites. Our measurements indicate that a substantial fraction of headline headroom disappears when surface cues are normalized."),
        ("Reproducible Evaluation Protocols for {k}", "Small changes in preprocessing and prompt formatting can alter {k} rankings. We introduce a reproducible audit protocol that binds every reported metric directly to raw execution logs."),
        ("Variance-Aware {k} via Stratified Sampling", "High query-level variance frequently masks true system differences in {k}. We derive stratified estimators that tighten interval widths without increasing labeling cost."),
        ("Analyzing Failure Modes of {k} Pipelines", "Error propagation across pipeline stages remains under-studied in {k}. Through controlled ablations, we separate retrieval recall bottlenecks from downstream scoring errors."),
        ("Toward Robust {k} under Query Paraphrasing", "Paraphrased user queries expose brittleness in learned {k} policies. We evaluate invariance regularizers and observe consistent retention gains on held-out test sets."),
    ]
    for i in range(max(8, min(count, 12))):
        pat_t, pat_a = patterns[i % len(patterns)]
        kw = kw_list[i % len(kw_list)]
        seeds.append(
            {
                "source": "offline_seed",
                "title": pat_t.format(k=kw.title()),
                "year": yr if i % 2 == 0 else max(yr - 1, 2024),
                "venue": venue,
                "citations": 25 - i * 2,
                "doi": "",
                "arxiv_id": "",
                "authors": [f"Researcher {chr(65 + (i % 8))}"],
                "abstract": pat_a.format(k=kw),
            }
        )
    return seeds[:count]


def _score_and_dedup(papers: list[dict[str, Any]], venue: str, limit: int) -> list[dict[str, Any]]:
    aliases = [a.lower() for a in VENUE_ALIASES.get(venue.upper(), [venue])]
    seen_titles: set[str] = set()
    unique: list[dict[str, Any]] = []
    for p in papers:
        norm = re.sub(r"[^a-z0-9]+", " ", (p.get("title") or "").lower()).strip()
        if not norm or norm in seen_titles:
            continue
        seen_titles.add(norm)
        v_str = (p.get("venue") or "").lower()
        venue_hit = 1 if any(al in v_str for al in aliases) else 0
        has_abs = 1 if len((p.get("abstract") or "").strip()) >= 80 else 0
        p["_rank_score"] = (venue_hit * 1000) + (has_abs * 100) + int(p.get("citations") or 0)
        unique.append(p)
    unique.sort(key=lambda x: x.get("_rank_score", 0), reverse=True)
    trimmed = unique[:limit]
    for item in trimmed:
        item.pop("_rank_score", None)
    return trimmed


def harvest_exemplars(
    venue: str,
    keywords: str,
    years: list[int] | None = None,
    *,
    count: int = 10,
    online: bool = False,
    exemplars_file: str | Path | None = None,
    cache_dir: str | Path | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Harvest or load cached top-venue exemplars (8-12 papers)."""
    yrs = years or [2025, 2026]
    target_n = max(8, min(int(count), 12))
    cdir = Path(cache_dir) if cache_dir else (CACHE_DIR / "exemplars")
    cdir.mkdir(parents=True, exist_ok=True)
    slug = venue_slug(venue, yrs)
    cache_path = cdir / f"{slug}.json"

    if exemplars_file and Path(exemplars_file).is_file():
        loaded = json.loads(Path(exemplars_file).read_text(encoding="utf-8"))
        papers = loaded.get("papers", loaded) if isinstance(loaded, dict) else loaded
        bundle = {
            "venue": venue,
            "years": yrs,
            "keywords": keywords,
            "harvested_utc": utc_now(),
            "source_mode": "local_fixture",
            "papers": papers[:target_n],
        }
        cache_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return bundle

    if not refresh and cache_path.is_file():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    papers: list[dict[str, Any]] = []
    source_mode = "offline_seed"
    if online:
        papers.extend(fetch_openalex_exemplars(venue, keywords, yrs, limit=target_n))
        papers.extend(fetch_s2_exemplars(venue, keywords, yrs, limit=target_n))
        papers.extend(fetch_arxiv_exemplars(venue, keywords, yrs, limit=target_n))
        papers = _score_and_dedup(papers, venue, target_n)
        if papers:
            source_mode = "online_multi_api"

    if len(papers) < 8:
        # Pad with offline seeds only if online returned too few or offline mode requested
        seeds = _build_offline_exemplar_seeds(venue, keywords, yrs, target_n)
        papers = _score_and_dedup(papers + seeds, venue, target_n)

    bundle = {
        "venue": venue,
        "years": yrs,
        "keywords": keywords,
        "harvested_utc": utc_now(),
        "source_mode": source_mode,
        "papers": papers,
    }
    cache_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return bundle


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Stage S8a: Harvest 8-12 top-venue exemplar papers")
    ap.add_argument("--venue", required=True, help="Target venue name, e.g., SIGIR, ACL, NeurIPS")
    ap.add_argument("--keywords", default="", help="Comma-separated topic keywords")
    ap.add_argument("--years", nargs="+", type=int, default=[2025, 2026], help="Target publication years")
    ap.add_argument("--count", type=int, default=10, help="Number of exemplars to keep (8-12)")
    ap.add_argument("--online", action="store_true", help="Query live OpenAlex/S2/arXiv APIs")
    ap.add_argument("--exemplars-file", default=None, help="Optional local exemplars JSON file")
    ap.add_argument("--refresh", action="store_true", help="Bypass cache and re-harvest")
    ap.add_argument("--out", default=None, help="Optional explicit output JSON path")
    args = ap.parse_args(argv)

    bundle = harvest_exemplars(
        args.venue,
        args.keywords,
        args.years,
        count=args.count,
        online=args.online,
        exemplars_file=args.exemplars_file,
        refresh=args.refresh,
    )
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"S8_EXEMPLAR_HARVEST: venue={args.venue} count={len(bundle['papers'])} mode={bundle['source_mode']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
