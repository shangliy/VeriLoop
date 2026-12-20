"""Upstream cross-domain Problem & Insight harvester for VeriLoop derive_v2 via the public InsightPro API.

Connects the read-only InsightPro knowledge base (https://insightpro-api.einsia.ai, no API key required)
directly ahead of VeriLoop's `derive_v2` internal-operator derivation, two-phase prior-neighbor check
(`./veriloop ideate neighbors --after`), deterministic anti-wrapper gate (`./veriloop ideate derive`),
and real-GPU closed-loop verification.

Stdlib-only (`urllib.request`, `json`, `hashlib`). Supports dependency-injected `fetcher` for 100%
offline unit testing and deterministic replay.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE_URL = "https://insightpro-api.einsia.ai"
DEFAULT_TIMEOUT = 20


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def default_http_fetcher(
    method: str,
    url: str,
    payload: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> tuple[int, dict[str, Any]]:
    """Perform a read-only HTTP request against the InsightPro API using Python stdlib only."""
    headers = {
        "Accept": "application/json",
        "User-Agent": "VeriLoop-InsightPro-Bridge/1.0",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200))
            body = json.loads(resp.read().decode("utf-8"))
            return status, body
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"InsightPro HTTP {exc.code} on {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"InsightPro connection error on {url}: {exc.reason}") from exc


def _build_url(base_url: str, path: str, params: dict[str, Any] | None = None) -> str:
    base = base_url.rstrip("/")
    clean_params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
    if not clean_params:
        return f"{base}{path}"
    return f"{base}{path}?{urllib.parse.urlencode(clean_params)}"


def _slim_entry(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(entry.get("id", "")).strip(),
        "kind": str(entry.get("kind", "")).strip(),
        "unit": str(entry.get("unit", "")).strip(),
        "unit_name": str(entry.get("unit_name", "")).strip(),
        "statement": str(entry.get("statement", "")).strip(),
        "mechanism": str(entry.get("mechanism", "")).strip(),
        "scope": str(entry.get("scope", "")).strip(),
        "paper_count": int(entry.get("paper_count", 0) or 0),
        "supporting_papers": [int(p) for p in (entry.get("supporting_papers") or []) if str(p).isdigit()][:8],
    }


def _slim_paper(paper: dict[str, Any], base_url: str, fallback_id: int | None = None) -> dict[str, Any]:
    pid = paper.get("id", paper.get("paper_id", fallback_id))
    url = f"{base_url.rstrip('/')}/api/v1/papers/{pid}" if pid is not None else ""
    abstract = str(paper.get("abstract") or "").strip()
    return {
        "paper_id": pid,
        "title": str(paper.get("title") or "").strip(),
        "year": paper.get("year"),
        "arxiv": paper.get("arxiv"),
        "url": url,
        "read_depth": "abstract" if abstract else "metadata",
        "abstract_excerpt": abstract[:420],
    }


def build_derive_v2_brief(packet: dict[str, Any]) -> str:
    """Render a compact, structured derive_v2 upstream brief from harvested InsightPro entries."""
    doms = packet.get("primary_domains") or []
    dom_str = ", ".join(f"{d['id']} ({d['name']})" for d in doms[:3]) or "(unresolved)"
    lines = [
        "# Upstream InsightPro Harvest -> VeriLoop derive_v2 Brief",
        f"- Query: {packet['query']}",
        f"- Primary Domain(s): {dom_str}",
        f"- Packet SHA-256: {packet['packet_sha256']}",
        "- Provenance Rule: InsightPro entries are starting hypotheses only (not verified novelty). "
        "Cite real entry IDs in `mechanism_spec.json` under `insightpro_provenance`, then run "
        "`./veriloop ideate neighbors --after` and `./veriloop ideate derive` before any GPU pilot.",
        "",
        "## Harvested Core Problems (Target Domain)",
    ]
    for p in packet.get("problems", [])[:6]:
        lines.append(f"- [{p['id']}] ({p['unit']}, papers={p['paper_count']}): {p['statement']}")
        if p.get("mechanism"):
            lines.append(f"  Obstacle/Mechanism: {p['mechanism']}")
    lines.append("")
    lines.append("## Harvested Cross-Domain Transfer Insights (Outside Primary Domain)")
    for ins in packet.get("cross_domain_insights", [])[:8]:
        lines.append(f"- [{ins['id']}] (from {ins['unit']} / {ins['unit_name']}, papers={ins['paper_count']}): {ins['statement']}")
        if ins.get("mechanism"):
            lines.append(f"  Transferable Mechanism: {ins['mechanism']}")
    lines.extend(
        [
            "",
            "## Next Required VeriLoop Pipeline Steps",
            "1. Derive an internal-operator mechanism via `derive_v2` (write a minimal anti-wrapper counterexample + >=3 orthogonal internal operator moves across representation, compute placement, supervision/loss, or decoding).",
            "2. Run two-phase prior-neighbor screening (`./veriloop ideate neighbors` on topic, then `--after` keyed on the drafted internal operator) to rule out recent 2025-2026 overlap.",
            "3. Pass the deterministic anti-wrapper & regime gate (`./veriloop ideate derive --spec mechanism_spec.json --output derived_gate.json`).",
            "4. Register G1-G7 claims (`./veriloop claims add ...`), select hyperparameters strictly on `val`, and execute multi-seed real-GPU experiments against strong baselines and ablations.",
        ]
    )
    return "\n".join(lines) + "\n"


def harvest(
    query: str,
    *,
    cross_query: str | None = None,
    domain: str | None = None,
    lang: str = "en",
    domain_limit: int = 3,
    overview_limit: int = 8,
    cross_limit: int = 12,
    resolve_papers: int = 8,
    base_url: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    fetcher: Callable[[str, str, dict[str, Any] | None, int], tuple[int, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Harvest real domain problems + cross-domain transfer insights from the public InsightPro API."""
    q = (query or "").strip()
    if not q:
        raise ValueError("query must be a non-empty string")
    if lang not in ("en", "zh"):
        raise ValueError("lang must be 'en' or 'zh'")

    base = (base_url or os.environ.get("INSIGHTPRO_API_BASE") or DEFAULT_BASE_URL).rstrip("/")
    call = fetcher or default_http_fetcher
    lang_param = "zh" if lang == "zh" else None
    search_log: list[dict[str, Any]] = []

    def _get(path: str, params: dict[str, Any] | None = None, label: str = "") -> dict[str, Any]:
        merged = dict(params or {})
        if lang_param:
            merged["lang"] = lang_param
        url = _build_url(base, path, merged)
        status, body = call("GET", url, None, timeout)
        if not isinstance(body, dict) or not body.get("ok", True):
            raise RuntimeError(f"InsightPro API returned non-ok response for {url}: {body}")
        data = body.get("data")
        count = len(data) if isinstance(data, list) else (1 if data else 0)
        search_log.append({"step": label, "method": "GET", "url": url, "status": status, "count": count})
        return body

    # 1. Locate primary domain(s)
    primary_domains: list[dict[str, Any]] = []
    if domain:
        primary_id = domain.strip()
        primary_domains.append({"id": primary_id, "name": primary_id, "score": 1.0, "counts": {}})
    else:
        dom_resp = _get("/api/v1/domains/search", {"q": q, "limit": domain_limit}, label="domain_search")
        for row in (dom_resp.get("data") or [])[:domain_limit]:
            primary_domains.append(
                {
                    "id": str(row.get("id", "")).strip(),
                    "name": str(row.get("name", "")).strip(),
                    "score": round(float(row.get("score", 0.0) or 0.0), 4),
                    "counts": row.get("counts") or {},
                }
            )
    if not primary_domains or not primary_domains[0]["id"]:
        raise RuntimeError(f"No InsightPro domain found for query: {q!r}")

    primary_id = primary_domains[0]["id"]
    primary_id_set = {primary_id}

    # 2. Fetch primary domain overview (top problems & in-domain insights)
    ov_resp = _get(f"/api/v1/domains/{primary_id}/overview", {"limit": overview_limit}, label="domain_overview")
    ov_data = ov_resp.get("data") or {}
    if ov_data.get("name"):
        primary_domains[0]["name"] = str(ov_data["name"])
    if ov_data.get("counts"):
        primary_domains[0]["counts"] = ov_data["counts"]

    problems = [_slim_entry(e) for e in (ov_data.get("problems") or [])[:overview_limit]]
    in_domain_insights = [_slim_entry(e) for e in (ov_data.get("insights") or [])[:overview_limit]]

    # 3. Search cross-domain transfer insights (explicitly excluding primary_id)
    xq = (cross_query or q).strip()
    search_resp = _get(
        "/api/v1/search",
        {"q": xq, "kind": "insight", "mode": "any", "limit": max(cross_limit * 2, 20)},
        label="cross_domain_insight_search",
    )
    seen_ids = {e["id"] for e in in_domain_insights}
    cross_domain_insights: list[dict[str, Any]] = []
    for raw in search_resp.get("data") or []:
        entry = _slim_entry(raw)
        if not entry["id"] or entry["id"] in seen_ids:
            continue
        if entry["unit"] in primary_id_set:
            continue
        seen_ids.add(entry["id"])
        cross_domain_insights.append(entry)
        if len(cross_domain_insights) >= cross_limit:
            break

    # 4. Resolve supporting source papers via POST /api/v1/papers/batch
    paper_ids: list[int] = []
    for pool in (problems, cross_domain_insights, in_domain_insights):
        for entry in pool:
            for pid in entry.get("supporting_papers") or []:
                if pid not in paper_ids:
                    paper_ids.append(pid)
                if len(paper_ids) >= resolve_papers:
                    break
            if len(paper_ids) >= resolve_papers:
                break
        if len(paper_ids) >= resolve_papers:
            break

    papers: list[dict[str, Any]] = []
    if paper_ids and resolve_papers > 0:
        batch_url = _build_url(base, "/api/v1/papers/batch", {"lang": lang_param} if lang_param else None)
        status, p_body = call("POST", batch_url, {"ids": paper_ids}, timeout)
        raw_papers = (p_body.get("data") or {}).get("papers") if isinstance(p_body.get("data"), dict) else p_body.get("data")
        raw_list = raw_papers if isinstance(raw_papers, list) else []
        search_log.append(
            {"step": "papers_batch", "method": "POST", "url": batch_url, "status": status, "count": len(raw_list)}
        )
        for idx, p_obj in enumerate(raw_list):
            if isinstance(p_obj, dict):
                fb = paper_ids[idx] if idx < len(paper_ids) else None
                papers.append(_slim_paper(p_obj, base, fallback_id=fb))

    core_payload = {
        "schema_version": 1,
        "source": "insightpro_public_api",
        "base_url": base,
        "query": q,
        "cross_query": xq,
        "lang": lang,
        "primary_domains": primary_domains,
        "problems": problems,
        "in_domain_insights": in_domain_insights,
        "cross_domain_insights": cross_domain_insights,
        "papers": papers,
        "search_log": search_log,
    }
    packet_sha256 = _canon_sha256(core_payload)
    packet = {
        **core_payload,
        "packet_sha256": packet_sha256,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "next_stage": {
            "derive_v2_input": "Use problems + cross_domain_insights to construct anti_wrapper_counterexample and >=3 orthogonal internal operator moves.",
            "prior_art_gate": "./veriloop ideate neighbors --corpus <arxiv.jsonl> --query <topic> ... && ./veriloop ideate neighbors --after <topic.json> --query <mechanism>",
            "mechanism_gate": "./veriloop ideate derive --spec <mechanism_spec.json> --output <derived_gate.json>",
            "experiment_gate": "./veriloop claims add ... -> val-only tuning -> multi-seed GPU benchmark -> ./veriloop gate",
        },
    }
    packet["derive_v2_brief"] = build_derive_v2_brief(packet)
    return packet


def write_packet(packet: dict[str, Any], output_path: Path, brief_path: Path | None = None) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if brief_path is not None:
        brief_path.parent.mkdir(parents=True, exist_ok=True)
        brief_path.write_text(packet["derive_v2_brief"], encoding="utf-8")
