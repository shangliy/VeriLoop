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
from pathlib import Path
from typing import Any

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
    cache_dir: str | Path | None = None,
    profile: str = "ml_venue",
    provider: str = "deterministic",
    model: str = "default",
) -> dict[str, Any]:
    """Run full 2-stage FigureForge (Style Card -> Editable SVG -> `figure_audit.py` gate)."""
    card_path, card_md, from_cache = distill_figure_style_card(
        mode,
        venue=venue,
        paper_title=title,
        exemplars=exemplars,
        cache_dir=cache_dir,
        provider=provider,
        model=model,
    )

    svg_text: str | None = None
    if provider not in ("none", "deterministic", "offline"):
        prompt = (
            f"You are Stage 2 of FigureForge. Generate ONLY a clean, self-contained editable <svg> "
            f"(width='175mm' height='80mm' viewBox='0 0 700 320') matching this visual style card.\n"
            "All strokes and text must have WCAG >= 3.0:1 contrast on #FFFFFF, with >= 16px clean white borders.\n\n"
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
    out_p.write_text(svg_text, encoding="utf-8")

    audit_res = audit_figure_file(out_p, profile=profile, check_anonymity=True, check_svg_palette=True)
    return {
        "mode": mode,
        "venue": venue,
        "style_card_path": str(card_path),
        "style_card_from_cache": from_cache,
        "svg_path": str(out_p),
        "audit": audit_res,
        "passed": audit_res["passed"],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="FigureForge Two-Stage Editable Figure 1 Generator")
    ap.add_argument("--mode", choices=sorted(VISUAL_MODES.keys()), default="framework")
    ap.add_argument("--title", required=True, help="Figure title or paper title")
    ap.add_argument("--venue", default="NeurIPS", help="Target venue name")
    ap.add_argument("--manifest", default=None, help="Optional verified_manifest.json to lock metrics/claims")
    ap.add_argument("--nodes", nargs="*", default=[], help="Optional 3 custom module titles")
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
