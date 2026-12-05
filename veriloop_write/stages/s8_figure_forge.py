#!/usr/bin/env python3
"""Stage S8c: FigureForge Two-Stage Top-Conference Figure 1 Generator (stdlib-only).

Absorbs the two-stage retrieval-augmented visual design workflow from
`topconf-paper-figure-gallery` (FigureForge) and pairs it directly with
VeriLoop's Okabe-Ito WCAG 2.2 accessible palette & `figure_audit.py` gate:

  - 8 Canonical Visual Modes (`METHODOLOGY.md`):
      framework | pipeline | architecture | conceptual | teaser | taxonomy | results | comparison
  - Stage 1 (`distill_figure_style_card`):
      Distills layout grammar, visual hierarchy, color roles, and anti-patterns
      into a reusable cached `figure_style_card_<mode>.md`.
  - Stage 2 (`forge_editable_svg`):
      Generates a clean, editable vector SVG Figure 1 (with semantic `<g id="...">`
      layers, safe margins preventing `border_ink` clipping, and WCAG >= 3.0:1
      Okabe-Ito colors), then validates it through `figure_audit.py`.

Zero hard external dependencies (pure Python stdlib).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from veriloop_write.core import CACHE_DIR, call_llm_backend, load_manifest, utc_now
from veriloop_write.gates.figure_audit import audit_figure_file

VISUAL_MODES: dict[str, dict[str, Any]] = {
    "framework": {
        "label": "System / Multi-Agent Framework Overview",
        "layout": "Left-to-right 3-zone modular canvas (Inputs -> Core Engine -> Verified Outputs) with bottom governance bus",
        "cues": "Distinct module containers, directional arrows, explicit feedback loop, clean whitespace margins",
    },
    "pipeline": {
        "label": "End-to-End Stage Pipeline",
        "layout": "Sequential horizontal stages with numbered stage badges and explicit gate/checkpoint diamonds",
        "cues": "Linear progression, stage headers, explicit pass/fail loop-back arrow",
    },
    "architecture": {
        "label": "Model / Internal Architecture Diagram",
        "layout": "Hierarchical encoder -> core interaction block -> decoder / head stack with tensor annotations",
        "cues": "Compact layer blocks, skip connections, crisp tensor shape labels",
    },
    "conceptual": {
        "label": "Conceptual Contrast / Visual Metaphor",
        "layout": "Split two-panel Before/After or Naive-vs-Verified side-by-side contrast",
        "cues": "High-contrast failure vs. solution framing with concise callouts",
    },
    "teaser": {
        "label": "Teaser / Hero Overview",
        "layout": "Top headline takeaway strip over dual-column visual + headline quantitative badge",
        "cues": "Immediate 5-second visual takeaway without dense text walls",
    },
    "taxonomy": {
        "label": "Task / Benchmark Taxonomy",
        "layout": "Root problem node branching into structured category cards with scope badges",
        "cues": "Balanced tree/grid hierarchy, color-coded category headers",
    },
    "results": {
        "label": "Designed Quantitative Results Summary",
        "layout": "Aligned horizontal bar / metric summary cards bound strictly to verified_manifest.json",
        "cues": "Zero baseline, explicit 95% CI ranges, direct value labels",
    },
    "comparison": {
        "label": "Method Comparison Matrix",
        "layout": "Clean structured capability grid comparing baseline approaches against the proposed method",
        "cues": "Redundant icon + color coding, minimal chrome",
    },
}

# High-contrast Okabe-Ito WCAG 2.2 compliant colors (all >= 3.0:1 on #FFFFFF)
PALETTE = {
    "ink": "#1F2937",        # 14.6:1
    "blue": "#0072B2",       # 5.3:1
    "vermilion": "#D55E00",  # 3.9:1
    "teal": "#006B54",       # 6.5:1
    "purple": "#7A3E9D",     # 7.0:1
    "slate": "#4B5563",      # 7.6:1
    "fill_blue": "#EAF4FB",
    "fill_teal": "#E6F5F0",
    "fill_warm": "#FDF1E8",
    "fill_paper": "#FFFFFF",
}

FIGURE_CARDS_DIR = CACHE_DIR / "figure_cards"

# Built-in domain x visual-intent reference catalog (inspired by PaperBanana Top-K Retriever)
EXEMPLAR_GALLERY: list[dict[str, Any]] = [
    {"id": "ref_agent_fw", "domain": "agent_reasoning", "mode": "framework", "venue": "NeurIPS", "year": 2025,
     "title": "Multi-Agent Verification & Tool-Use Orchestration Framework",
     "keywords": ["agent", "tool", "reasoning", "verification", "loop", "orchestrator", "planning"]},
    {"id": "ref_agent_pipe", "domain": "agent_reasoning", "mode": "pipeline", "venue": "ICML", "year": 2025,
     "title": "End-to-End Autonomous Research & Self-Healing Gate Pipeline",
     "keywords": ["pipeline", "stage", "gate", "audit", "autonomous", "research", "self-healing"]},
    {"id": "ref_vision_arch", "domain": "vision_perception", "mode": "architecture", "venue": "CVPR", "year": 2025,
     "title": "Hierarchical Cross-Attention Encoder-Decoder Vision Architecture",
     "keywords": ["vision", "image", "encoder", "decoder", "attention", "transformer", "tensor", "segmentation"]},
    {"id": "ref_gen_concept", "domain": "generative_learning", "mode": "conceptual", "venue": "ICLR", "year": 2025,
     "title": "Naive Unconstrained Generation vs. Manifest-Locked Grounded Generation",
     "keywords": ["diffusion", "llm", "hallucination", "contrast", "grounding", "before", "after"]},
    {"id": "ref_sci_teaser", "domain": "science_systems", "mode": "teaser", "venue": "Nature", "year": 2025,
     "title": "Hero Quantitative Overview with Locked Confidence Interval Badges",
     "keywords": ["science", "systems", "benchmark", "speedup", "accuracy", "hero", "teaser"]},
    {"id": "ref_bench_tax", "domain": "agent_reasoning", "mode": "taxonomy", "venue": "ACL", "year": 2025,
     "title": "Structured Failure-Mode & Evaluation Gate Taxonomy",
     "keywords": ["taxonomy", "benchmark", "category", "evaluation", "classification", "survey"]},
    {"id": "ref_emp_res", "domain": "science_systems", "mode": "results", "venue": "SIGIR", "year": 2025,
     "title": "Multi-Metric Controlled Evaluation Results with 95% CI Bars",
     "keywords": ["results", "metric", "ablation", "retrieval", "ranking", "bar", "evaluation"]},
    {"id": "ref_sys_cmp", "domain": "science_systems", "mode": "comparison", "venue": "ICML", "year": 2025,
     "title": "Capability & Verification Matrix Comparing Autonomous Research Frameworks",
     "keywords": ["comparison", "matrix", "baseline", "systems", "framework", "table"]},
]


def _tokenize_intent(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2}


def retrieve_figure_exemplars(
    mode: str,
    title: str,
    *,
    methodology: str = "",
    domain: str | None = None,
    candidate_pool: list[dict[str, Any]] | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """PaperBanana-style Top-K reference diagram retriever prioritizing Visual Intent + Domain."""
    target_mode = mode.strip().lower()
    target_domain = (domain or "").strip().lower()
    q_tokens = _tokenize_intent(f"{title} {methodology} {target_domain}")
    pool = list(candidate_pool or []) + list(EXEMPLAR_GALLERY)

    ranked: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, ex in enumerate(pool):
        ex_id = str(ex.get("id") or f"cand_{idx}")
        if ex_id in seen_ids:
            continue
        seen_ids.add(ex_id)
        ex_mode = str(ex.get("mode") or "").strip().lower()
        ex_dom = str(ex.get("domain") or "").strip().lower()
        ex_tokens = _tokenize_intent(
            f"{ex.get('title', '')} {' '.join(ex.get('keywords') or [])} {ex_dom}"
        )
        overlap = (len(q_tokens & ex_tokens) / len(q_tokens | ex_tokens)) if (q_tokens and ex_tokens) else 0.0
        same_intent = ex_mode == target_mode
        same_domain = bool(target_domain and ex_dom and target_domain == ex_dom)
        # PaperBanana ranking priority: visual structure > topic overlap > avoid mismatched visual intent
        score = (5.0 if same_intent else -2.0) + (3.0 if same_domain else 0.0) + round(overlap * 4.0, 4)
        reason = (
            "same_intent+same_domain" if (same_intent and same_domain)
            else ("same_intent" if same_intent else ("same_domain_only" if same_domain else "fallback"))
        )
        item = dict(ex)
        item["retrieval_score"] = round(score, 4)
        item["match_reason"] = reason
        ranked.append(item)

    ranked.sort(key=lambda r: r["retrieval_score"], reverse=True)
    return ranked[: max(1, top_k)]


def _parse_float(val: str | None) -> float | None:
    if not val:
        return None
    m = re.match(r"^\s*([-+]?\d+(?:\.\d+)?)", str(val))
    return float(m.group(1)) if m else None


def critique_svg_figure(
    svg_text: str,
    *,
    min_font_px: float = 8.0,
    min_margin_px: float = 12.0,
    audit_res: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic SVG Visual Critic checking typography, margins, overlap, and WCAG compliance."""
    issues: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        return {
            "passed": False,
            "score": 0.0,
            "issues": [{"code": "SVG_PARSE_ERROR", "severity": "HIGH", "detail": str(exc)}],
        }

    vb = (root.attrib.get("viewBox") or "").replace(",", " ").split()
    vb_w = float(vb[2]) if len(vb) == 4 else 700.0
    vb_h = float(vb[3]) if len(vb) == 4 else 320.0

    # Check typography floor & edge clipping
    card_boxes: list[tuple[str, float, float, float, float]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == "text":
            fs = _parse_float(elem.attrib.get("font-size"))
            if fs is not None and fs < min_font_px:
                issues.append({
                    "code": "SVG_FONT_TOO_SMALL",
                    "severity": "HIGH",
                    "detail": f"Text font-size={fs} < {min_font_px}px ('{(elem.text or '')[:30]}')",
                })
            tx = _parse_float(elem.attrib.get("x"))
            ty = _parse_float(elem.attrib.get("y"))
            if tx is not None and (tx < min_margin_px or tx > vb_w - min_margin_px):
                issues.append({
                    "code": "SVG_MARGIN_CLIPPING",
                    "severity": "HIGH",
                    "detail": f"Text x={tx} violates safe horizontal margin {min_margin_px}px (width={vb_w})",
                })
            if ty is not None and (ty < min_margin_px or ty > vb_h - 4.0):
                issues.append({
                    "code": "SVG_MARGIN_CLIPPING",
                    "severity": "HIGH",
                    "detail": f"Text y={ty} violates safe vertical margin (height={vb_h})",
                })
            txt = (elem.text or "").strip()
            if tx is not None and fs is not None and txt:
                est_end_x = tx + len(txt) * fs * 0.52
                if est_end_x > vb_w - min_margin_px / 2.0:
                    issues.append({
                        "code": "SVG_TEXT_OVERFLOW",
                        "severity": "MEDIUM",
                        "detail": f"Estimated text right edge {est_end_x:.1f} exceeds viewBox width {vb_w} ('{txt[:30]}')",
                    })
        elif tag == "g":
            gid = elem.attrib.get("id") or ""
            if gid.startswith("node-"):
                rects = [c for c in elem if c.tag.split("}")[-1].lower() == "rect"]
                if rects:
                    r0 = rects[0]
                    rx = _parse_float(r0.attrib.get("x")) or 0.0
                    ry = _parse_float(r0.attrib.get("y")) or 0.0
                    rw = _parse_float(r0.attrib.get("width")) or 0.0
                    rh = _parse_float(r0.attrib.get("height")) or 0.0
                    if rx < min_margin_px or ry < min_margin_px or (rx + rw) > (vb_w - min_margin_px) or (ry + rh) > (vb_h - min_margin_px):
                        issues.append({
                            "code": "SVG_MARGIN_CLIPPING",
                            "severity": "HIGH",
                            "detail": f"Card `{gid}` box ({rx},{ry},{rw}x{rh}) encroaches on {min_margin_px}px safe border.",
                        })
                    card_boxes.append((gid, rx, ry, rx + rw, ry + rh))

    # Pairwise card overlap check
    for i in range(len(card_boxes)):
        id1, x1a, y1a, x1b, y1b = card_boxes[i]
        for j in range(i + 1, len(card_boxes)):
            id2, x2a, y2a, x2b, y2b = card_boxes[j]
            if x1a < x2b and x1b > x2a and y1a < y2b and y1b > y2a:
                issues.append({
                    "code": "SVG_RECT_OVERLAP",
                    "severity": "HIGH",
                    "detail": f"Module boxes `{id1}` and `{id2}` overlap geometrically.",
                })

    if audit_res and not audit_res.get("passed", True):
        for v in audit_res.get("violations") or []:
            issues.append({
                "code": str(v.get("code", "FIGURE_AUDIT_VIOLATION")),
                "severity": "HIGH",
                "detail": str(v.get("detail", "Figure audit violation")),
            })

    highs = sum(1 for i in issues if i["severity"] == "HIGH")
    meds = sum(1 for i in issues if i["severity"] != "HIGH")
    score = round(max(0.0, 10.0 - 2.5 * highs - 1.0 * meds), 3)
    return {"passed": highs == 0 and score >= 8.0, "score": score, "issues": issues}


def _auto_repair_svg_deterministic(svg_text: str, min_font_px: float = 9.0) -> str:
    """Apply safe deterministic repairs (lift tiny font sizes) before escalating to fallback."""
    def _lift_font(m: re.Match) -> str:
        val = float(m.group(1))
        return f'font-size="{max(val, min_font_px):g}"'
    return re.sub(r'font-size="([0-9.]+)"', _lift_font, svg_text)


def _xml_esc(text: str, max_len: int = 44) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return html.escape(s, quote=True)


def distill_figure_style_card(
    mode: str,
    venue: str = "NeurIPS",
    *,
    paper_title: str = "",
    exemplars: list[dict[str, Any]] | None = None,
    cache_dir: str | Path | None = None,
    refresh: bool = False,
    provider: str = "deterministic",
    model: str = "default",
) -> tuple[Path, str, bool]:
    """Stage 1: Distill and cache a FigureForge visual style card for (venue, mode)."""
    m = mode.strip().lower()
    if m not in VISUAL_MODES:
        raise ValueError(f"Unknown visual mode {mode!r}. Supported: {sorted(VISUAL_MODES)}")

    cdir = Path(cache_dir) if cache_dir else FIGURE_CARDS_DIR
    cdir.mkdir(parents=True, exist_ok=True)
    slug = f"{re.sub(r'[^a-z0-9]+', '_', venue.lower()).strip('_')}_{m}"
    card_path = cdir / f"{slug}.md"

    if not refresh and card_path.is_file():
        return card_path, card_path.read_text(encoding="utf-8"), True

    spec = VISUAL_MODES[m]
    ex_list = exemplars or []
    ex_block = (
        "\n".join(
            f"- ({e.get('year', '2025')} {e.get('venue', venue)}) {e.get('title', 'Exemplar')} — mode=`{e.get('mode', m)}`"
            for e in ex_list[:10]
        )
        or f"- Curated {venue} `{m}` layout archetype (topconf-paper-figure-gallery 8-mode taxonomy)"
    )

    llm_card = None
    if provider not in ("none", "deterministic", "offline"):
        prompt = (
            f"You are Stage 1 of FigureForge for {venue} ({spec['label']}).\n"
            "Distill a concise visual layout card (Layout Grammar, Hierarchy, Palette Roles, Anti-Patterns).\n"
            f"Paper title: {paper_title}\nReference exemplars:\n{ex_block}"
        )
        llm_card = call_llm_backend(prompt, provider=provider, model=model)

    card_text = llm_card or f"""# Figure Style Card: {venue} — `{m}` ({spec['label']})

- **Generated (UTC):** `{utc_now()}`
- **Visual Mode:** `{m}`
- **Target Width:** `175 mm` (two-column top-venue full width; 16:9 / 2.2:1 balanced aspect)

## Layout Grammar
- **Primary Structure:** {spec['layout']}
- **Visual Cues:** {spec['cues']}
- **Safe Margins:** Keep >= 16 px clean white padding on all four sides (zero `border_ink` clipping).

## Accessible Color & Typography Roles (WCAG 2.2 >= 3.0:1)
- **Primary Structural Ink:** `{PALETTE['ink']}` (headers, arrows, borders)
- **Stage / Input Accent:** `{PALETTE['blue']}` (Okabe-Ito Blue, 5.3:1 on white)
- **Verification / Gate Accent:** `{PALETTE['teal']}` (Deep Teal, 6.5:1 on white)
- **Alert / Self-Healing Accent:** `{PALETTE['vermilion']}` (Okabe-Ito Vermilion, 3.9:1 on white)
- **Typography:** Sans-serif Helvetica/Arial, 7–9 pt rendered equivalent, bold uppercase zone headers.

## Anti-Patterns (Rejected by Figure Gallery & `figure_audit.py`)
- No raw matplotlib dumps, dense text walls, or unlabeled photo grids (>82% bitmap area).
- No border-touching shapes or truncated edge labels (`FIGURE_BORDER_CLIPPED`).
- No low-contrast pastel text/strokes (<3.0:1 on white) or Type-3 bitmap fonts.
- No fabricated metrics: every plotted number must come verbatim from `verified_manifest.json`.

## Reference Exemplars
{ex_block}
"""
    card_path.write_text(card_text.strip() + "\n", encoding="utf-8")
    return card_path, card_text.strip() + "\n", False


def _render_svg_deterministic(
    mode: str,
    title: str,
    manifest: dict[str, Any] | None = None,
    *,
    nodes: list[str] | None = None,
) -> str:
    """Render a clean, editable vector SVG Figure 1 (175mm x 84mm, WCAG >= 3.0:1, safe margins)."""
    m = mode.strip().lower()
    metrics = (manifest or {}).get("metrics") or []
    claims = (manifest or {}).get("claims_allowed") or []

    metric_badge = "Locked Manifest Evidence"
    if metrics and isinstance(metrics[0], dict):
        m0 = metrics[0]
        unit = m0.get("unit") or ""
        ci = m0.get("ci_95")
        ci_s = f" [{ci[0]}, {ci[1]}]" if isinstance(ci, list) and len(ci) == 2 else ""
        metric_badge = f"{m0.get('id', 'metric')}: {m0.get('value')}{unit}{ci_s}"

    claim_short = claims[0].get("statement", "Verified empirical result") if claims and isinstance(claims[0], dict) else "Evidence-locked scientific workflow"

    default_nodes_by_mode: dict[str, list[tuple[str, str]]] = {
        "framework": [
            ("1. Audited Inputs", "Manifest + Code + BibTeX"),
            ("2. Core Engine", "Style Card + Locked Draft"),
            ("3. Hard Gates", "G8 Fact · G9 Cite · G10 TeX"),
        ],
        "pipeline": [
            ("Stage 1: Ingest", "Sources & Manifest Lock"),
            ("Stage 2: Synthesize", "Draft + 3-in-1 Polish"),
            ("Stage 3: Verify", "Self-Healing Gate -> PDF"),
        ],
        "architecture": [
            ("Encoder / Parser", "AST + Provenance Index"),
            ("Core Block", "Cross-Modal Verification"),
            ("Output Head", "Bound LaTeX & Audit UI"),
        ],
        "conceptual": [
            ("Unverified Baseline", "Silent drift & AI clichés"),
            ("VeriLoop Kernel", "Deterministic G8-G10 Lock"),
            ("Verified Release", "100% Traceable Artifacts"),
        ],
        "teaser": [
            ("Problem & Scope", _xml_esc(claim_short, 32)),
            ("Locked Evidence", _xml_esc(metric_badge, 32)),
            ("Audited Deliverable", "Overleaf ZIP + Audit Report"),
        ],
        "taxonomy": [
            ("Data & Code Gates", "G1-G7 · AST · Signed Trace"),
            ("Writing & Cite Gates", "G8 Fact · G9 4-Layer Cite"),
            ("Visual & Policy Gates", "G10 TeX · WCAG · Checklists"),
        ],
        "results": [
            ("Primary Metric", _xml_esc(metric_badge, 32)),
            ("Uncertainty Lock", "Exact 95% CI & p-Value"),
            ("Zero-Drift Audit", "100% Manifest Traceable"),
        ],
        "comparison": [
            ("Existing Pipelines", "Advisory review, no hard lock"),
            ("Skill Ecosystems", "Broad domain prompts (AERS/K-Dense)"),
            ("VeriLoop Kernel", "Fail-closed rc=2 Verification"),
        ],
    }

    if nodes and len(nodes) >= 3:
        cards = [(nodes[i], f"Module {i + 1}") for i in range(3)]
    else:
        cards = default_nodes_by_mode.get(m, default_nodes_by_mode["framework"])

    accents = [PALETTE["blue"], PALETTE["teal"], PALETTE["vermilion"]]
    # Use high-contrast solid white cards with colored stroke & header band so every SVG color passes WCAG >= 3.0:1
    box_x = [36, 256, 476]
    box_w = 188
    box_y = 78
    box_h = 112

    card_svgs: list[str] = []
    for idx, (hdr, sub) in enumerate(cards):
        x = box_x[idx]
        acc = accents[idx % len(accents)]
        card_svgs.append(
            f'  <g id="node-{idx + 1}">\n'
            f'    <rect x="{x}" y="{box_y}" width="{box_w}" height="{box_h}" rx="8" fill="#FFFFFF" stroke="{acc}" stroke-width="2.2"/>\n'
            f'    <rect x="{x}" y="{box_y}" width="{box_w}" height="28" rx="8" fill="{acc}"/>\n'
            f'    <text x="{x + 12}" y="{box_y + 19}" font-family="Helvetica, Arial, sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">{_xml_esc(hdr, 24)}</text>\n'
            f'    <text x="{x + 12}" y="{box_y + 56}" font-family="Helvetica, Arial, sans-serif" font-size="10.5" fill="{PALETTE["ink"]}">{_xml_esc(sub, 28)}</text>\n'
            f'    <text x="{x + 12}" y="{box_y + 82}" font-family="Helvetica, Arial, sans-serif" font-size="9.5" fill="{PALETTE["slate"]}">Mode: {html.escape(m)} · Layer {idx + 1}</text>\n'
            f'  </g>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="175mm" height="80mm" viewBox="0 0 700 320" role="img" aria-label="{_xml_esc(title, 80)}">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="{PALETTE['ink']}"/>
    </marker>
  </defs>
  <rect x="0" y="0" width="700" height="320" fill="#FFFFFF"/>
  <g id="header">
    <text x="36" y="38" font-family="Helvetica, Arial, sans-serif" font-size="14" font-weight="bold" fill="{PALETTE['ink']}">{_xml_esc(title, 68)}</text>
    <text x="36" y="57" font-family="Helvetica, Arial, sans-serif" font-size="10" fill="{PALETTE['slate']}">Visual Mode: {html.escape(m.upper())} | Verified Metric: {_xml_esc(metric_badge, 48)}</text>
  </g>
{chr(10).join(card_svgs)}
  <g id="connectors">
    <line x1="224" y1="134" x2="252" y2="134" stroke="{PALETTE['ink']}" stroke-width="2" marker-end="url(#arrow)"/>
    <line x1="444" y1="134" x2="472" y2="134" stroke="{PALETTE['ink']}" stroke-width="2" marker-end="url(#arrow)"/>
  </g>
  <g id="governance-loop">
    <rect x="36" y="222" width="628" height="62" rx="8" fill="#FFFFFF" stroke="{PALETTE['ink']}" stroke-width="1.6" stroke-dasharray="6,4"/>
    <text x="52" y="246" font-family="Helvetica, Arial, sans-serif" font-size="11" font-weight="bold" fill="{PALETTE['teal']}">Hard Verification &amp; Self-Healing Feedback Loop (Exit Code 2 on Drift)</text>
    <text x="52" y="266" font-family="Helvetica, Arial, sans-serif" font-size="10" fill="{PALETTE['ink']}">Claim Anchor: {_xml_esc(claim_short, 74)}</text>
  </g>
</svg>
"""


def forge_figure(
    mode: str,
    title: str,
    out_svg: str | Path,
    *,
    venue: str = "NeurIPS",
    manifest: dict[str, Any] | None = None,
    nodes: list[str] | None = None,
    exemplars: list[dict[str, Any]] | None = None,
    methodology: str = "",
    domain: str | None = None,
    cache_dir: str | Path | None = None,
    profile: str = "ml_venue",
    provider: str = "deterministic",
    model: str = "default",
    max_critic_rounds: int = 3,
    critic_hook: Callable[[str, dict[str, Any], int], str] | None = None,
) -> dict[str, Any]:
    """Run PaperBanana-augmented FigureForge (Intent Retrieval -> Style Card -> SVG -> Multi-Round Critic)."""
    retrieved_exemplars = retrieve_figure_exemplars(
        mode,
        title,
        methodology=methodology,
        domain=domain,
        candidate_pool=exemplars,
        top_k=5,
    )
    card_path, card_md, from_cache = distill_figure_style_card(
        mode,
        venue=venue,
        paper_title=title,
        exemplars=retrieved_exemplars,
        cache_dir=cache_dir,
        provider=provider,
        model=model,
    )

    svg_text: str | None = None
    if provider not in ("none", "deterministic", "offline"):
        prompt = (
            f"You are Stage 2 of FigureForge. Generate ONLY a clean, self-contained editable <svg> "
            f"(width='175mm' height='80mm' viewBox='0 0 700 320') matching this visual style card.\n"
            "All strokes and text must have WCAG >= 3.0:1 contrast on #FFFFFF, font-size >= 9, with >= 16px clean white borders.\n\n"
            f"STYLE CARD:\n{card_md}\n\nTITLE: {title}\n"
        )
        llm_svg = call_llm_backend(prompt, provider=provider, model=model)
        if llm_svg and "<svg" in llm_svg and "</svg>" in llm_svg:
            m_svg = re.search(r"<svg[\s\S]*?</svg>", llm_svg)
            if m_svg:
                svg_text = m_svg.group(0) + "\n"

    if not svg_text:
        svg_text = _render_svg_deterministic(mode, title, manifest=manifest, nodes=nodes)

    out_p = Path(out_svg)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    # Multi-round Visual Critic & monotonic refinement loop (PaperOrchestra PlottingAgent pattern)
    rounds_budget = max(1, int(max_critic_rounds))
    critic_history: list[dict[str, Any]] = []
    best_svg = svg_text
    best_score = -1.0
    best_audit: dict[str, Any] = {}
    best_critique: dict[str, Any] = {}

    cur_svg = svg_text
    for r_idx in range(1, rounds_budget + 1):
        out_p.write_text(cur_svg, encoding="utf-8")
        audit_res = audit_figure_file(out_p, profile=profile, check_anonymity=True, check_svg_palette=True)
        critique = critique_svg_figure(cur_svg, audit_res=audit_res)
        critic_history.append({
            "round": r_idx,
            "score": critique["score"],
            "passed": critique["passed"] and audit_res["passed"],
            "issue_codes": [i["code"] for i in critique["issues"]],
        })
        if critique["score"] > best_score:
            best_score = critique["score"]
            best_svg = cur_svg
            best_audit = audit_res
            best_critique = critique

        if critique["passed"] and audit_res["passed"]:
            break

        if r_idx < rounds_budget:
            if critic_hook is not None:
                cur_svg = critic_hook(cur_svg, critique, r_idx)
            elif provider not in ("none", "deterministic", "offline"):
                fix_prompt = (
                    "Repair the following SVG to resolve EVERY critic issue below. Return ONLY valid <svg>...</svg>.\n"
                    f"ISSUES: {json.dumps(critique['issues'], ensure_ascii=False)}\n\nCURRENT SVG:\n{cur_svg}"
                )
                repaired = call_llm_backend(fix_prompt, provider=provider, model=model)
                m_rep = re.search(r"<svg[\s\S]*?</svg>", repaired or "")
                cur_svg = (m_rep.group(0) + "\n") if m_rep else _auto_repair_svg_deterministic(cur_svg)
            else:
                repaired = _auto_repair_svg_deterministic(cur_svg)
                cur_svg = repaired if repaired != cur_svg else _render_svg_deterministic(mode, title, manifest=manifest, nodes=nodes)

    # Restore highest-scoring SVG monotonically
    out_p.write_text(best_svg, encoding="utf-8")
    final_passed = bool(best_audit.get("passed")) and bool(best_critique.get("passed"))
    return {
        "mode": mode,
        "venue": venue,
        "style_card_path": str(card_path),
        "style_card_from_cache": from_cache,
        "retrieved_exemplars": retrieved_exemplars,
        "svg_path": str(out_p),
        "audit": best_audit,
        "critic": best_critique,
        "critic_rounds_used": len(critic_history),
        "critic_history": critic_history,
        "passed": final_passed,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="FigureForge Two-Stage Editable Figure 1 Generator")
    ap.add_argument("--mode", choices=sorted(VISUAL_MODES.keys()), default="framework")
    ap.add_argument("--title", required=True, help="Figure title or paper title")
    ap.add_argument("--venue", default="NeurIPS", help="Target venue name")
    ap.add_argument("--manifest", default=None, help="Optional verified_manifest.json to lock metrics/claims")
    ap.add_argument("--nodes", nargs="*", default=[], help="Optional 3 custom module titles")
    ap.add_argument("--domain", default=None, help="Optional research domain hint (agent_reasoning|vision_perception|generative_learning|science_systems)")
    ap.add_argument("--methodology", default="", help="Optional methodology/caption summary for PaperBanana-style exemplar retrieval")
    ap.add_argument("--max-critic-rounds", type=int, default=3, help="Max visual critic refinement rounds (default: 3)")
    ap.add_argument("--profile", default="ml_venue", help="Figure audit profile")
    ap.add_argument("--provider", default="deterministic", help="LLM backend provider")
    ap.add_argument("--model", default="default", help="LLM model")
    ap.add_argument("--out", required=True, help="Output editable .svg path")
    ap.add_argument("--out-json", default=None, help="Optional JSON summary output")
    args = ap.parse_args(argv)

    manifest = load_manifest(args.manifest) if args.manifest else None
    res = forge_figure(
        args.mode,
        args.title,
        args.out,
        venue=args.venue,
        manifest=manifest,
        nodes=args.nodes or None,
        domain=args.domain,
        methodology=args.methodology,
        max_critic_rounds=args.max_critic_rounds,
        profile=args.profile,
        provider=args.provider,
        model=args.model,
    )
    if args.out_json:
        op = Path(args.out_json)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    status = "PASSED" if res["passed"] else "BLOCKED"
    print(f"FIGURE_FORGE: {status} | mode={args.mode} | svg={res['svg_path']} | card={res['style_card_path']}")
    return 0 if res["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
