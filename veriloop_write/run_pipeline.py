#!/usr/bin/env python3
"""VeriLoop-Write End-to-End Orchestrator (S8 -> S9 -> G8/G9/G10 Self-Healing -> Overleaf Bundle).

Runs downstream of a VeriLoop G1-G7 verified workspace using `verified_manifest.json`:
  Phase 2 (S8): Harvest 8-12 recent venue exemplars -> distill & cache `venue_style_card.md`
  Phase 3 (S9): Pass 1 manifest-locked outline & section drafting
                (optional pause in `--mode gate-outline` until `--approve-outline`)
                Pass 2 3-in-1 `venue-polish` refinement per section
  Phase 4 (G8-G10 Self-Healing Loop):
                Each section must pass G8 (fact/cite/claim lock) -> G9 (4-layer citation verify
                with auto-quarantine) -> G10 (de-AI prose lint). Any failure emits structured
                `violations.json` and feeds it back to `s9_venue_polish.py` up to `--max-retries`.
  Delivery:     Assemble Overleaf-ready `main.tex` + `sections/` + verified `.bib`, run full-paper
                G10 LaTeX compilation (`latexmk` / `pdflatex` fallback), write `audit_report.json`,
                and trigger optional Orca-Lite / ntfy / Telegram notification.

Exit codes:
  0  Pipeline PASSED (or cleanly paused at outline gate in `--mode gate-outline`)
  2  Hard gate BLOCKED after exhausting `--max-retries` or invalid manifest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from veriloop_write.core import (
    load_config,
    load_manifest,
    send_notification,
    utc_now,
    verify_manifest_integrity,
)
from veriloop_write.gates.figure_audit import audit_figure_file, render_figure_qa_sheet
from veriloop_write.gates.g8_fact_lock import run_g8_fact_lock
from veriloop_write.gates.g9_citation_verify import run_g9_citation_verify
from veriloop_write.gates.g10_prose_and_tex import run_g10_prose_and_tex
from veriloop_write.gates.reporting_checklist import audit_reporting_checklist, select_pack_for_venue
from veriloop_write.stages.s8_exemplar_harvest import harvest_exemplars, venue_slug
from veriloop_write.stages.s8_style_card import distill_style_card
from veriloop_write.stages.s9_locked_draft import build_outline, draft_section
from veriloop_write.stages.s9_venue_polish import _remove_quarantined_citations, polish_section
from tools.lit_search import audit_attribution_text

TEMPLATE_HEADERS: dict[str, str] = {
    "sigir_sigconf": (
        "% Overleaf-ready ACM SIGIR template (falls back cleanly to article if acmart.cls is absent locally)\n"
        "\\IfFileExists{acmart.cls}{%\n"
        "  \\documentclass[sigconf,nonacm]{acmart}\n"
        "}{%\n"
        "  \\documentclass[10pt,twocolumn]{article}\n"
        "  \\usepackage[margin=0.85in]{geometry}\n"
        "  \\usepackage{times}\n"
        "}\n"
    ),
    "acl": (
        "\\documentclass[11pt,twocolumn]{article}\n"
        "\\usepackage[margin=0.9in]{geometry}\n"
        "\\usepackage{times}\n"
    ),
    "neurips": (
        "\\documentclass[10pt]{article}\n"
        "\\usepackage[margin=1in]{geometry}\n"
        "\\usepackage{times}\n"
    ),
    "icml": (
        "\\documentclass[10pt,twocolumn]{article}\n"
        "\\usepackage[margin=0.8in]{geometry}\n"
        "\\usepackage{times}\n"
    ),
    "ssci_journal": (
        "% SSCI / Economics & Social Science journal manuscript (single-column, 12pt, 1in margins)\n"
        "\\documentclass[12pt]{article}\n"
        "\\usepackage[margin=1in]{geometry}\n"
        "\\usepackage{times}\n"
        "\\usepackage{setspace}\n"
        "\\onehalfspacing\n"
    ),
    "cssci_zh": (
        "% CSSCI Chinese academic journal template (uses ctexart when available, falls back cleanly)\n"
        "\\IfFileExists{ctexart.cls}{%\n"
        "  \\documentclass[12pt]{ctexart}\n"
        "}{%\n"
        "  \\documentclass[12pt]{article}\n"
        "}\n"
        "\\usepackage[margin=1in]{geometry}\n"
    ),
    "article": (
        "\\documentclass[11pt]{article}\n"
        "\\usepackage[margin=1in]{geometry}\n"
    ),
}


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def score_section_quality(
    g8_res: dict[str, Any],
    g9_res: dict[str, Any],
    g10_res: dict[str, Any],
    attr_res: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute a PaperOrchestra-style composite + multi-axis quality score (0-10, higher is better)."""
    g8_v = len(g8_res.get("violations") or [])
    g9_v = len(g9_res.get("violations") or [])
    g10_v = len(g10_res.get("violations") or [])
    attr_v = len((attr_res or {}).get("violations") or [])
    attr_w = len((attr_res or {}).get("warnings") or [])

    axes = {
        "g8_fact_lock": round(max(0.0, 10.0 - 3.0 * g8_v), 3),
        "g9_citation": round(max(0.0, 10.0 - 2.5 * g9_v), 3),
        "g10_prose_tex": round(max(0.0, 10.0 - 1.5 * g10_v), 3),
        "attribution": round(max(0.0, 10.0 - 2.5 * attr_v - 0.5 * attr_w), 3),
    }
    penalty = 3.0 * g8_v + 2.5 * g9_v + 1.0 * g10_v + 2.5 * attr_v + 0.25 * attr_w
    overall = round(max(0.0, 10.0 - penalty), 3)
    return {"overall": overall, "axes": axes}


def evaluate_monotonic_step(prev_score: dict[str, Any] | None, cand_score: dict[str, Any]) -> dict[str, Any]:
    """Enforce monotonic non-degradation (inspired by PaperOrchestra ContentRefinementAgent).

    Returns decision dict with `accept: bool`, `outcome: str`, `gains: int`, `drops: int`.
    """
    if prev_score is None:
        return {"accept": True, "outcome": "ACCEPTED_INITIAL", "gains": 0, "drops": 0}
    prev_ov = float(prev_score.get("overall", 0.0))
    cand_ov = float(cand_score.get("overall", 0.0))
    prev_axes = prev_score.get("axes") or {}
    cand_axes = cand_score.get("axes") or {}
    gains = sum(1 for k in cand_axes if float(cand_axes[k]) > float(prev_axes.get(k, 0.0)))
    drops = sum(1 for k in cand_axes if float(cand_axes[k]) < float(prev_axes.get(k, 0.0)))

    if cand_ov > prev_ov:
        return {"accept": True, "outcome": "ACCEPTED_IMPROVEMENT", "gains": gains, "drops": drops}
    if cand_ov < prev_ov:
        return {"accept": False, "outcome": "REJECTED_DEGRADATION", "gains": gains, "drops": drops}
    if drops > gains:
        return {"accept": False, "outcome": "REJECTED_SUBAXIS_DEGRADATION", "gains": gains, "drops": drops}
    return {"accept": True, "outcome": "ACCEPTED_NEUTRAL_IMPROVEMENT", "gains": gains, "drops": drops}


def _tex_escape(s: str) -> str:
    return (
        s.replace("\\", "\\textbackslash{}")
        .replace("_", "\\_")
        .replace("%", "\\%")
        .replace("&", "\\&")
        .replace("#", "\\#")
    )


def _assemble_overleaf_bundle(
    out_dir: Path,
    title: str,
    template: str,
    sections: list[str],
    polished_sections: dict[str, str],
    manifest: dict[str, Any],
    bib_path: Path | None = None,
    manifest_dir: Path | None = None,
) -> Path:
    """Create Overleaf-ready `overleaf_bundle/` containing `main.tex`, `sections/*.tex`, and `.bib`."""
    bundle_dir = out_dir / "overleaf_bundle"
    sec_dir = bundle_dir / "sections"
    sec_dir.mkdir(parents=True, exist_ok=True)

    for sec in sections:
        (sec_dir / f"{sec}.tex").write_text(polished_sections[sec], encoding="utf-8")

    has_bib = False
    if bib_path and bib_path.is_file() and bib_path.read_text(encoding="utf-8", errors="ignore").strip():
        shutil.copy2(bib_path, bundle_dir / "refs.bib")
        has_bib = True

    header = TEMPLATE_HEADERS.get(template, TEMPLATE_HEADERS["article"])
    lines = [
        header.rstrip(),
        "\\usepackage[utf8]{inputenc}",
        "\\usepackage{booktabs}",
        "\\usepackage{graphicx}",
        "\\usepackage{microtype}",
        "\\makeatletter\\@ifpackageloaded{hyperref}{\\hypersetup{hidelinks}}{\\usepackage[hidelinks]{hyperref}}\\makeatother",
        "",
        f"\\title{{{_tex_escape(title)}}}",
        "\\author{Anonymous Authors}",
        "\\date{}",
        "",
        "\\begin{document}",
    ]
    if "abstract" in sections:
        lines.extend(
            [
                "\\makeatletter\\@ifclassloaded{acmart}{\\input{sections/abstract}\\maketitle}{\\maketitle\\input{sections/abstract}}\\makeatother",
                "",
            ]
        )
        for sec in sections:
            if sec != "abstract":
                lines.append(f"\\input{{sections/{sec}}}")
    else:
        lines.extend(["\\maketitle", ""])
        for sec in sections:
            lines.append(f"\\input{{sections/{sec}}}")

    # Ensure manifest-declared figures & tables have matching labels for zero undefined refs
    figures = manifest.get("figures") or []
    if figures:
        fig_rel = str(figures[0])
        copied_fig = None
        if manifest_dir:
            src_fig = manifest_dir / fig_rel
            if src_fig.is_file():
                dst_fig = bundle_dir / "figures" / src_fig.name
                dst_fig.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_fig, dst_fig)
                copied_fig = f"figures/{src_fig.name}"
        lines.extend(
            [
                "",
                "\\begin{figure}[t]",
                "\\centering",
                (
                    f"\\includegraphics[width=0.92\\linewidth]{{{copied_fig}}}"
                    if copied_fig
                    else f"\\fbox{{\\parbox{{0.85\\linewidth}}{{\\centering Locked Figure Artifact: \\texttt{{{_tex_escape(fig_rel)}}}}}}}"
                ),
                f"\\caption{{Verified primary figure artifact ({_tex_escape(fig_rel)}).}}",
                "\\label{fig:main}",
                "\\end{figure}",
            ]
        )

    tables = manifest.get("tables") or []
    if tables:
        tab_rel = str(tables[0])
        metrics = manifest.get("metrics") or []
        rows = []
        for m in metrics[:8]:
            if isinstance(m, dict):
                mid = _tex_escape(str(m.get("id", "metric")))
                val = _tex_escape(f"{m.get('value')}{m.get('unit', '')}")
                ci = m.get("ci_95")
                ci_s = f"[{ci[0]}, {ci[1]}]" if isinstance(ci, list) and len(ci) == 2 else "--"
                rows.append(f"{mid} & {val} & {ci_s} \\\\")
        if not rows:
            rows.append("Primary Metric & Locked & -- \\\\")
        lines.extend(
            [
                "",
                "\\begin{table}[t]",
                "\\centering",
                f"\\caption{{Verified summary table ({_tex_escape(tab_rel)}).}}",
                "\\label{tab:main}",
                "\\begin{tabular}{lll}",
                "\\toprule",
                "Metric & Value & 95\\% CI \\\\",
                "\\midrule",
                *rows,
                "\\bottomrule",
                "\\end{tabular}",
                "\\end{table}",
            ]
        )

    if has_bib:
        lines.extend(["", "\\bibliographystyle{plain}", "\\bibliography{refs}"])

    lines.extend(["", "\\end{document}", ""])
    main_tex = bundle_dir / "main.tex"
    main_tex.write_text("\n".join(lines), encoding="utf-8")
    return main_tex


def _escape_stray_prose_underscores(tex: str) -> str:
    """Escape literal '_' outside math mode ($...$) and outside LaTeX command arguments like \\label/\\ref/\\cite/\\texttt."""
    protected: list[str] = []

    def _stash(m: re.Match[str]) -> str:
        idx = len(protected)
        protected.append(m.group(0))
        return f"\uE100{idx}\uE101"

    # Protect math spans and sensitive commands whose arguments may legitimately contain '_'
    out = re.sub(r"\$[^$\n]+\$", _stash, tex)
    out = re.sub(
        r"\\(?:label|ref|eqref|pageref|autoref|cref|Cref|[a-zA-Z]*cite[a-zA-Z*]*|includegraphics|input|include|url|href)\*?(?:\[[^\]]*\])*\{[^}]*\}",
        _stash,
        out,
    )
    out = re.sub(r"(?<!\\)_", r"\\_", out)
    for idx, orig in enumerate(protected):
        out = out.replace(f"\uE100{idx}\uE101", orig)
    return out


def _package_overleaf_zip(bundle_dir: Path, zip_path: Path) -> Path:
    """Create a clean, deterministic Overleaf-ready ZIP excluding TeX build debris."""
    skip_exts = {".aux", ".log", ".out", ".bbl", ".blg", ".fls", ".fdb_latexmk", ".synctex.gz", ".toc"}
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(bundle_dir.rglob("*")):
            if not fp.is_file():
                continue
            if fp.suffix.lower() in skip_exts:
                continue
            zf.write(fp, arcname=str(fp.relative_to(bundle_dir)))
    return zip_path


def _render_audit_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# VeriLoop-Write Audit Report ({report.get('venue', '')})",
        "",
        f"- **Status:** `{report.get('status')}`",
        f"- **Generated (UTC):** `{report.get('generated_utc')}`",
        f"- **Template:** `{report.get('template')}` | **Mode:** `{report.get('mode')}`",
        f"- **Manifest SHA-256:** `{report.get('manifest_sha256')}`",
        f"- **Style Card:** `{report.get('style_card_path')}` (from cache: `{report.get('style_card_from_cache')}`)",
        f"- **Overleaf Main TeX:** `{report.get('overleaf_main_tex')}`",
        f"- **Overleaf ZIP:** `{report.get('overleaf_zip') or 'N/A'}`",
        f"- **Compiled PDF:** `{report.get('pdf_path') or 'skipped'}`",
        f"- **Quarantined BibTeX:** `{report.get('quarantined_bib') or 'none'}`",
        "",
        "## Per-Section Hard-Gate Matrix (G8 / G9 / G10)",
        "",
        "| Section | Status | Rounds | Final G8 | Final G9 | Final G10 |",
        "|---|---|---:|---|---|---|",
    ]
    for sec, aud in (report.get("section_audits") or {}).items():
        last = (aud.get("history") or [{}])[-1]
        lines.append(
            f"| `{sec}` | `{'PASS' if aud.get('passed') else 'BLOCKED'}` | {aud.get('rounds_used', 0)} | "
            f"`{'PASS' if last.get('g8_passed') else 'FAIL'}` | "
            f"`{'PASS' if last.get('g9_passed') else 'FAIL'}` | "
            f"`{'PASS' if last.get('g10_passed') else 'FAIL'}` |"
        )
    cg = report.get("compile_gate") or {}
    lines.extend(
        [
            "",
            "## Full-Document Compilation Gate (G10)",
            f"- **Skipped:** `{cg.get('skipped')}`",
            f"- **Passed:** `{cg.get('passed')}`",
            f"- **Compile Repair Rounds:** `{cg.get('repair_rounds', 0)}`",
            f"- **Violations:** `{len(cg.get('violations') or [])}`",
        ]
    )
    fa = report.get("figure_audit") or {}
    if fa.get("figures"):
        lines.extend(["", "## Figure Compliance & Metadata Hygiene (K-Dense Gate)", ""])
        lines.append("| Figure | Profile | Status | Violations |")
        lines.append("|---|---|---|---:|")
        for fr in fa["figures"]:
            lines.append(
                f"| `{Path(fr['figure']).name}` | `{fr.get('profile')}` | "
                f"`{'PASS' if fr.get('passed') else 'BLOCKED'}` | {len(fr.get('violations') or [])} |"
            )
    rc = report.get("reporting_checklist")
    if isinstance(rc, dict) and rc.get("topics"):
        s = rc.get("summary") or {}
        lines.extend(
            [
                "",
                f"## Reporting-Guideline Coverage (`{rc.get('pack_id')}` — Non-Scoring)",
                f"- **Coverage:** `{s.get('addressed', 0)}/{s.get('total', 0)}` addressed (`missing={s.get('missing', 0)}`, `strict={rc.get('strict')}`)",
                f"- **Notice:** {rc.get('notice', '')}",
                "",
                "| Topic ID | Status | Matched Lines |",
                "|---|---|---|",
            ]
        )
        for t in rc["topics"]:
            lines.append(f"| `{t['id']}` | `{t['status']}` | `{t.get('matched_lines') or []}` |")
    lines.append("")
    return "\n".join(lines)


def _load_state(out_dir: Path) -> dict[str, Any]:
    sp = out_dir / "pipeline_state.json"
    if sp.is_file():
        return json.loads(sp.read_text(encoding="utf-8"))
    return {
        "created_utc": utc_now(),
        "updated_utc": utc_now(),
        "status": "initialized",
        "outline_approved": False,
        "draft_approved": False,
        "sections_completed": {},
    }


def _save_state(out_dir: Path, state: dict[str, Any]) -> None:
    state["updated_utc"] = utc_now()
    sp = out_dir / "pipeline_state.json"
    tmp = out_dir / "pipeline_state.json.tmp"
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, sp)


def run_pipeline(
    manifest_path: str | Path,
    *,
    venue: str | None = None,
    keywords: str = "",
    template: str | None = None,
    mode: str | None = None,
    max_retries: int | None = None,
    out_dir: str | Path | None = None,
    bib_path: str | Path | None = None,
    config_path: str | Path | None = None,
    provider: str | None = None,
    model: str | None = None,
    online: bool = False,
    exemplars_file: str | Path | None = None,
    style_cache_dir: str | Path | None = None,
    approve_outline: bool = False,
    approve_draft: bool = False,
    resume: bool = False,
    figure_profile: str | None = None,
    checklist_pack: str | None = None,
    strict_checklist: bool | None = None,
    skip_compile: bool = False,
    notify_dry_run: bool = False,
    monotonic_rollback: bool = True,
    polish_hook: Callable[..., tuple[str, str]] | None = None,
    citation_resolver: Callable[[dict[str, Any]], tuple[dict[str, Any], str]] | None = None,
) -> dict[str, Any]:
    """Execute the full VeriLoop-Write S8-S9 + G8-G10 self-healing pipeline."""
    cfg = load_config(config_path)
    venue_name = venue or cfg.get("venue", {}).get("name", "SIGIR")
    years = cfg.get("venue", {}).get("years", [2025, 2026])
    tpl = template or cfg.get("venue", {}).get("template", "sigir_sigconf")
    run_mode = mode or cfg.get("pipeline", {}).get("mode", "full-auto")
    retries = int(max_retries if max_retries is not None else cfg.get("pipeline", {}).get("max_retries", 3))
    sections = list(cfg.get("pipeline", {}).get("sections", ["abstract", "introduction", "related_work", "method", "experiments", "conclusion"]))
    prov = provider or cfg.get("backend", {}).get("provider", "deterministic")
    mdl = model or cfg.get("backend", {}).get("model", "default")

    mpath = Path(manifest_path).resolve()
    manifest = load_manifest(mpath)
    out = Path(out_dir).resolve() if out_dir else (mpath.parent / f"veriloop_write_{venue_slug(venue_name, years)}")
    out.mkdir(parents=True, exist_ok=True)
    state = _load_state(out)

    # 0. Fail-closed manifest check before doing any work
    g8_cfg = cfg.get("gates", {}).get("g8", {})
    m_errs = verify_manifest_integrity(
        manifest,
        require_passed=bool(g8_cfg.get("require_manifest_passed", True)),
        verify_sha256=bool(g8_cfg.get("verify_manifest_sha256", True)),
    )
    if m_errs:
        report = {
            "status": "BLOCKED",
            "reason": "INVALID_MANIFEST",
            "errors": m_errs,
            "out_dir": str(out),
        }
        (out / "audit_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return report

    # Extract available bib keys if bib_path provided
    bib_p = Path(bib_path).resolve() if bib_path else None
    cite_keys: list[str] = []
    if bib_p and bib_p.is_file():
        import re as _re

        cite_keys = _re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib_p.read_text(encoding="utf-8", errors="ignore"))

    # Phase 2 (S8): Exemplar harvest + cached Style Card distillation
    exemplars = harvest_exemplars(
        venue_name,
        keywords,
        years,
        count=int(cfg.get("venue", {}).get("exemplar_count", 10)),
        online=online,
        exemplars_file=exemplars_file,
        cache_dir=out / "cache/exemplars",
    )
    style_card_path, style_card_md, style_from_cache = distill_style_card(
        venue_name,
        years,
        exemplars["papers"],
        cache_dir=style_cache_dir,
        provider=prov,
        model=mdl,
    )
    (out / "venue_style_card.md").write_text(style_card_md, encoding="utf-8")

    # Phase 3a (S9 Pass 1): Outline + Claim List
    outline = build_outline(manifest, venue=venue_name, sections=sections, cite_keys=cite_keys)
    outline_path = out / "outline.json"
    outline_path.write_text(json.dumps(outline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if run_mode == "gate-outline" and not (approve_outline or state.get("outline_approved")):
        state["status"] = "awaiting_outline_approval"
        _save_state(out, state)
        notif = send_notification(
            f"[VeriLoop-Write] Outline Ready ({venue_name})",
            f"Outline & claim map saved to {outline_path}. Re-run with --approve-outline to continue.",
            ntfy_url=cfg.get("notifications", {}).get("ntfy_url", ""),
            telegram_bot_token=cfg.get("notifications", {}).get("telegram_bot_token", ""),
            telegram_chat_id=cfg.get("notifications", {}).get("telegram_chat_id", ""),
            dry_run=notify_dry_run,
        )
        report = {
            "status": "PAUSED_AT_OUTLINE",
            "venue": venue_name,
            "outline_path": str(outline_path),
            "style_card_path": str(style_card_path),
            "style_card_from_cache": style_from_cache,
            "notification": notif,
            "out_dir": str(out),
        }
        (out / "audit_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return report

    if approve_outline:
        state["outline_approved"] = True
        _save_state(out, state)
    if approve_draft:
        state["draft_approved"] = True
        _save_state(out, state)

    # Phase 3b + Phase 4: Section-by-section Draft -> Polish -> G8/G9/G10 Self-Healing Loop
    v0_dir = out / "sections_v0"
    v1_dir = out / "sections_v1"
    viol_dir = out / "violations"
    v0_dir.mkdir(parents=True, exist_ok=True)
    v1_dir.mkdir(parents=True, exist_ok=True)
    viol_dir.mkdir(parents=True, exist_ok=True)

    g9_cfg = cfg.get("gates", {}).get("g9", {})
    g10_cfg = cfg.get("gates", {}).get("g10", {})
    quarantine_bib_path = out / str(g9_cfg.get("quarantine_filename", "quarantined.bib"))
    active_bib_path = out / "verified.bib"
    if bib_p and bib_p.is_file():
        shutil.copy2(bib_p, active_bib_path)
    else:
        active_bib_path = None
    quarantined_blocks_all: dict[str, str] = {}
    quarantined_reasons_all: dict[str, str] = {}
    if bib_p and bib_p.is_file():
        from veriloop_write.gates.g9_citation_verify import extract_raw_bib_blocks

        orig_bib_blocks = extract_raw_bib_blocks(bib_p.read_text(encoding="utf-8", errors="replace"))
    else:
        orig_bib_blocks = {}

    polished_sections: dict[str, str] = {}
    section_audits: dict[str, Any] = {}
    refinement_worklog: dict[str, list[dict[str, Any]]] = {}
    attribution_summary: dict[str, Any] = {"passed": True, "sections": {}}
    all_passed = True
    polisher = polish_hook or polish_section

    for sec in sections:
        v0_path = v0_dir / f"{sec}.tex"
        v1_path = v1_dir / f"{sec}.tex"
        if not v0_path.is_file():
            v0_text = draft_section(sec, manifest, venue=venue_name, cite_keys=cite_keys, provider=prov, model=mdl)
            v0_path.write_text(v0_text, encoding="utf-8")
        else:
            v0_text = v0_path.read_text(encoding="utf-8")

        v0_hash = _sha256_text(v0_text)
        prev_sec_state = (state.get("sections_completed") or {}).get(sec) or {}

        # Artifact-idempotent resume (inspired by AERS): skip unchanged verified sections;
        # if a human edited v1 on disk, start verification from the human-edited v1!
        human_edited_v1: str | None = None
        if resume and prev_sec_state.get("passed") and v1_path.is_file():
            disk_v1 = v1_path.read_text(encoding="utf-8")
            disk_v1_hash = _sha256_text(disk_v1)
            if prev_sec_state.get("v0_sha256") == v0_hash and prev_sec_state.get("v1_sha256") == disk_v1_hash:
                polished_sections[sec] = disk_v1
                section_audits[sec] = {
                    "passed": True,
                    "rounds_used": 0,
                    "resumed_from_checkpoint": True,
                    "history": [
                        {
                            "round": 0,
                            "polish_diff": "reused verified checkpoint artifact (SHA-256 unchanged)",
                            "g8_passed": True,
                            "g9_passed": True,
                            "g10_passed": True,
                            "violation_count": 0,
                            "violations": [],
                        }
                    ],
                }
                continue
            elif prev_sec_state.get("v1_sha256") != disk_v1_hash:
                human_edited_v1 = disk_v1

        effective_v0 = v0_text
        current_candidate: str | None = human_edited_v1
        last_violations: list[dict[str, Any]] = []
        round_history: list[dict[str, Any]] = []
        sec_worklog: list[dict[str, Any]] = []
        best_tex: str | None = None
        best_score: dict[str, Any] | None = None
        best_attr: dict[str, Any] | None = None
        sec_passed = False

        for attempt in range(1, retries + 1):
            if attempt == 1 and human_edited_v1 is not None:
                candidate_tex = human_edited_v1
                polish_diff = "human-edited section checkpoint re-verified by G8-G10"
            else:
                candidate_tex, polish_diff = polisher(
                    effective_v0,
                    style_card_md,
                    manifest,
                    current_text=current_candidate,
                    violations=last_violations if attempt > 1 else None,
                    provider=prov,
                    model=mdl,
                )

            # Run G8 -> G9 -> G10 + Attribution guardrail on candidate_tex
            g8_res = run_g8_fact_lock(
                manifest,
                candidate_tex,
                effective_v0,
                require_manifest_passed=bool(g8_cfg.get("require_manifest_passed", True)),
                verify_manifest_sha256=bool(g8_cfg.get("verify_manifest_sha256", True)),
                strict_cite_conservation=bool(g8_cfg.get("strict_cite_conservation", True)),
                strict_ref_conservation=bool(g8_cfg.get("strict_ref_conservation", True)),
                strict_fact_retention=bool(g8_cfg.get("strict_fact_retention", True)),
                check_polarity_flip=bool(g8_cfg.get("check_polarity_flip", True)),
                check_robustness_gate=bool(g8_cfg.get("check_robustness_gate", True)),
                allow_rounding=bool(g8_cfg.get("allow_rounding", False)),
            )
            g9_res = run_g9_citation_verify(
                candidate_tex,
                bib_path=active_bib_path,
                online=bool(online or g9_cfg.get("online", False)),
                min_title_overlap=float(g9_cfg.get("min_title_overlap", 0.60)),
                min_relevance_overlap=float(g9_cfg.get("min_relevance_overlap", 0.08)),
                quarantine_out=None,
                clean_bib_out=None,
                resolver=citation_resolver,
            )
            g10_res = run_g10_prose_and_tex(candidate_tex, compile_tex_path=None, config=g10_cfg)
            attr_res = audit_attribution_text(candidate_tex, input_scope="full-text", strict_attribution=False)

            cand_score = score_section_quality(g8_res, g9_res, g10_res, attr_res)
            mono = evaluate_monotonic_step(best_score, cand_score)

            combined_violations = g8_res["violations"] + g9_res["violations"] + g10_res["violations"] + attr_res["violations"]
            round_record = {
                "round": attempt,
                "polish_diff": polish_diff,
                "g8_passed": g8_res["passed"],
                "g9_passed": g9_res["passed"],
                "g10_passed": g10_res["passed"],
                "attribution_passed": attr_res["passed"],
                "quality_score": cand_score,
                "monotonic_outcome": mono["outcome"],
                "violation_count": len(combined_violations),
                "violations": combined_violations,
            }
            round_history.append(round_record)
            sec_worklog.append({
                "round": attempt,
                "outcome": mono["outcome"],
                "overall": cand_score["overall"],
                "axes": cand_score["axes"],
                "gains": mono["gains"],
                "drops": mono["drops"],
                "violation_count": len(combined_violations),
                "reverted": bool(monotonic_rollback and not mono["accept"] and best_tex is not None),
            })

            if monotonic_rollback and not mono["accept"] and best_tex is not None:
                # Revert to best snapshot on degradation (PaperOrchestra ContentRefinementAgent pattern)
                current_candidate = best_tex
                break

            best_tex = candidate_tex
            best_score = cand_score
            best_attr = attr_res

            if not combined_violations:
                sec_passed = True
                current_candidate = candidate_tex
                break

            # Emit structured violations.json for self-healing next round
            (viol_dir / f"{sec}_round{attempt}.json").write_text(
                json.dumps(round_record, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            # Accumulate quarantined entries across all sections & update baseline so G8 allows their removal
            g9_bad_keys = set(g9_res.get("quarantined_keys") or []) | {
                str(v["key"]) for v in g9_res["violations"] if v.get("key")
            }
            if g9_res.get("quarantined_reasons"):
                for qk, qreason in g9_res["quarantined_reasons"].items():
                    quarantined_reasons_all[qk] = qreason
                    if qk in orig_bib_blocks:
                        quarantined_blocks_all[qk] = orig_bib_blocks[qk]
                # Persist cumulative quarantined.bib & filtered verified.bib
                q_chunks = ["% VeriLoop-Write G9 Auto-Quarantined BibTeX Entries\n"]
                for qk, qreason in quarantined_reasons_all.items():
                    q_chunks.append(f"% QUARANTINED_KEY: {qk}\n% QUARANTINED_REASON: {qreason}\n")
                    if qk in quarantined_blocks_all:
                        q_chunks.append(quarantined_blocks_all[qk] + "\n")
                quarantine_bib_path.write_text("\n".join(q_chunks), encoding="utf-8")
                if active_bib_path is not None and orig_bib_blocks:
                    clean_chunks = [blk for k, blk in orig_bib_blocks.items() if k not in quarantined_reasons_all]
                    active_bib_path.write_text("\n\n".join(clean_chunks) + ("\n" if clean_chunks else ""), encoding="utf-8")
            if g9_bad_keys:
                effective_v0, _ = _remove_quarantined_citations(effective_v0, g9_bad_keys)

            current_candidate = candidate_tex
            last_violations = combined_violations

        final_tex = best_tex if (monotonic_rollback and best_tex is not None) else (current_candidate or effective_v0)
        (v1_dir / f"{sec}.tex").write_text(final_tex, encoding="utf-8")
        polished_sections[sec] = final_tex
        refinement_worklog[sec] = sec_worklog
        if best_attr is not None:
            attribution_summary["sections"][sec] = {
                "passed": best_attr["passed"],
                "violation_count": best_attr["violation_count"],
                "warning_count": best_attr["warning_count"],
            }
            if not best_attr["passed"]:
                attribution_summary["passed"] = False
        section_audits[sec] = {
            "passed": sec_passed,
            "rounds_used": len(round_history),
            "resumed_from_checkpoint": False,
            "final_quality_score": best_score,
            "reverted_on_degradation": any(e.get("reverted") for e in sec_worklog),
            "history": round_history,
        }
        state["sections_completed"][sec] = {
            "passed": sec_passed,
            "rounds": len(round_history),
            "v0_sha256": v0_hash,
            "v1_sha256": _sha256_text(final_tex),
        }
        _save_state(out, state)
        if not sec_passed:
            all_passed = False

    # Optional Draft Quality Gate checkpoint (inspired by AERS Stage 7 Draft Quality Gate):
    # Pause after G8-G10 section audits before final Overleaf bundling/compile for human inspection/edits.
    if run_mode == "gate-draft" and all_passed and not (approve_draft or state.get("draft_approved")):
        state["status"] = "awaiting_draft_approval"
        _save_state(out, state)
        notif = send_notification(
            f"[VeriLoop-Write] Draft Quality Gate Ready ({venue_name})",
            f"All sections passed G8-G10 in {v1_dir}. Edit any section if desired, then re-run with --resume --approve-draft.",
            ntfy_url=cfg.get("notifications", {}).get("ntfy_url", ""),
            telegram_bot_token=cfg.get("notifications", {}).get("telegram_bot_token", ""),
            telegram_chat_id=cfg.get("notifications", {}).get("telegram_chat_id", ""),
            dry_run=notify_dry_run,
        )
        pause_report = {
            "status": "PAUSED_AT_DRAFT",
            "generated_utc": utc_now(),
            "venue": venue_name,
            "template": tpl,
            "mode": run_mode,
            "manifest_sha256": manifest.get("manifest_sha256"),
            "style_card_path": str(style_card_path),
            "style_card_from_cache": style_from_cache,
            "sections_v1_dir": str(v1_dir),
            "section_audits": section_audits,
            "notification": notif,
            "out_dir": str(out),
        }
        (out / "audit_report.json").write_text(json.dumps(pause_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (out / "AUDIT_REPORT.md").write_text(_render_audit_markdown(pause_report), encoding="utf-8")
        return pause_report

    # Assemble Overleaf-ready bundle & run full-document G10 LaTeX compilation gate
    main_tex_path = _assemble_overleaf_bundle(
        out,
        outline["title"],
        tpl,
        sections,
        polished_sections,
        manifest,
        bib_path=active_bib_path,
        manifest_dir=mpath.parent,
    )

    compile_gate: dict[str, Any] = {"skipped": True, "passed": True, "repair_rounds": 0, "violations": []}
    if not skip_compile:
        full_prose = "\n\n".join(polished_sections[s] for s in sections)
        g10_full = run_g10_prose_and_tex(full_prose, compile_tex_path=main_tex_path, config=g10_cfg)
        repair_rounds = 0
        while not g10_full["passed"] and repair_rounds < retries:
            c_codes = {v.get("code") for v in g10_full["violations"]}
            if not (c_codes & {"LATEX_MATH_MODE_ERROR", "LATEX_COMPILE_ERROR"}):
                break
            repair_rounds += 1
            changed_any = False
            for sec in sections:
                fixed_sec = _escape_stray_prose_underscores(polished_sections[sec])
                if fixed_sec != polished_sections[sec]:
                    polished_sections[sec] = fixed_sec
                    (v1_dir / f"{sec}.tex").write_text(fixed_sec, encoding="utf-8")
                    changed_any = True
            if not changed_any:
                break
            main_tex_path = _assemble_overleaf_bundle(
                out,
                outline["title"],
                tpl,
                sections,
                polished_sections,
                manifest,
                bib_path=active_bib_path,
                manifest_dir=mpath.parent,
            )
            full_prose = "\n\n".join(polished_sections[s] for s in sections)
            g10_full = run_g10_prose_and_tex(full_prose, compile_tex_path=main_tex_path, config=g10_cfg)

        compile_gate = {
            "skipped": False,
            "passed": g10_full["passed"],
            "repair_rounds": repair_rounds,
            "violations": g10_full["violations"],
            "compile": g10_full["metrics"]["compile"],
        }
        if not g10_full["passed"]:
            all_passed = False

    overleaf_zip = _package_overleaf_zip(main_tex_path.parent, out / "overleaf_bundle.zip")

    # Figure compliance & metadata hygiene audit (on real figure artifacts present on disk)
    fa_cfg = cfg.get("gates", {}).get("figure_audit", {})
    prof_sel = figure_profile or str(fa_cfg.get("profile", "auto"))
    if prof_sel == "auto":
        v_up = venue_name.strip().upper()
        if v_up in ("NATURE", "SCIENCE", "CELL", "PLOS"):
            prof_sel = v_up.lower()
        elif v_up in ("AER", "QJE", "SSCI", "CSSCI"):
            prof_sel = "ssci_aer"
        else:
            prof_sel = "ml_venue"
    fig_reports: list[dict[str, Any]] = []
    fig_passed = True
    for fig_rel in manifest.get("figures") or []:
        cand = Path(fig_rel) if Path(fig_rel).is_absolute() else (mpath.parent / str(fig_rel))
        if cand.is_file():
            fr = audit_figure_file(
                cand,
                profile=prof_sel,
                check_anonymity=bool(fa_cfg.get("check_anonymity", True)),
            )
            fig_reports.append(fr)
            if not fr["passed"]:
                fig_passed = False
    if not fig_passed:
        all_passed = False
    qa_sheet_path = None
    if fig_reports:
        qa_sheet_path = str(render_figure_qa_sheet(fig_reports, out / "figure_qa_sheet.html"))
    figure_audit_summary = {
        "profile": prof_sel,
        "passed": fig_passed,
        "qa_sheet_html": qa_sheet_path,
        "figures": fig_reports,
    }

    # Pluggable domain reporting-guideline coverage audit (non-scoring by default; hard-blocks if strict=True)
    rc_cfg = cfg.get("gates", {}).get("reporting_checklist", {})
    pack_id = select_pack_for_venue(venue_name, checklist_pack or str(rc_cfg.get("pack", "auto")))
    rc_strict = bool(strict_checklist if strict_checklist is not None else rc_cfg.get("strict", False))
    reporting_res: dict[str, Any] | None = None
    if pack_id:
        full_prose_rc = "\n\n".join(polished_sections[s] for s in sections)
        reporting_res = audit_reporting_checklist(full_prose_rc, pack_id, strict=rc_strict)
        if not reporting_res["passed"]:
            all_passed = False

    status = "PASSED" if all_passed else "BLOCKED"
    state["status"] = status.lower()
    _save_state(out, state)

    pdf_path = (compile_gate.get("compile") or {}).get("pdf_path")
    notif = send_notification(
        f"[VeriLoop-Write] {status} ({venue_name})",
        f"Status: {status}\nMain TeX: {main_tex_path}\nOverleaf ZIP: {overleaf_zip}\nPDF: {pdf_path or 'skipped'}\nAudit: {out / 'AUDIT_REPORT.md'}",
        ntfy_url=cfg.get("notifications", {}).get("ntfy_url", ""),
        telegram_bot_token=cfg.get("notifications", {}).get("telegram_bot_token", ""),
        telegram_chat_id=cfg.get("notifications", {}).get("telegram_chat_id", ""),
        dry_run=notify_dry_run,
    )

    worklog_path = out / "refinement_worklog.json"
    worklog_path.write_text(json.dumps(refinement_worklog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    audit_report = {
        "status": status,
        "generated_utc": utc_now(),
        "venue": venue_name,
        "template": tpl,
        "mode": run_mode,
        "max_retries": retries,
        "monotonic_rollback": monotonic_rollback,
        "manifest_path": str(mpath),
        "manifest_sha256": manifest.get("manifest_sha256"),
        "style_card_path": str(style_card_path),
        "style_card_from_cache": style_from_cache,
        "outline_path": str(outline_path),
        "overleaf_main_tex": str(main_tex_path),
        "overleaf_zip": str(overleaf_zip),
        "pdf_path": pdf_path,
        "quarantined_bib": str(quarantine_bib_path) if quarantine_bib_path.is_file() else None,
        "refinement_worklog_path": str(worklog_path),
        "attribution_audit": attribution_summary,
        "section_audits": section_audits,
        "compile_gate": compile_gate,
        "figure_audit": figure_audit_summary,
        "reporting_checklist": reporting_res,
        "notification": notif,
        "out_dir": str(out),
    }
    (out / "audit_report.json").write_text(json.dumps(audit_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "AUDIT_REPORT.md").write_text(_render_audit_markdown(audit_report), encoding="utf-8")
    (out / "orca_event.json").write_text(
        json.dumps(
            {
                "event": "veriloop_write_completed",
                "status": status,
                "venue": venue_name,
                "pdf_path": pdf_path,
                "overleaf_zip": str(overleaf_zip),
                "audit_markdown": str(out / "AUDIT_REPORT.md"),
                "timestamp_utc": utc_now(),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return audit_report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop-Write (S8-S9 + G8-G10) End-to-End Pipeline")
    ap.add_argument("--manifest", required=True, help="Path to verified_manifest.json exported from VeriLoop G7")
    ap.add_argument("--venue", default=None, help="Target venue (e.g., SIGIR, ACL, NeurIPS, ICML)")
    ap.add_argument("--keywords", default="", help="Comma-separated keywords for exemplar harvesting")
    ap.add_argument("--template", default=None, help="LaTeX template (sigir_sigconf, acl, neurips, icml, ssci_journal, cssci_zh, article)")
    ap.add_argument("--mode", choices=["full-auto", "gate-outline", "gate-draft"], default=None, help="Execution mode")
    ap.add_argument("--full-auto", action="store_true", help="Shorthand for --mode full-auto")
    ap.add_argument("--gate-outline", action="store_true", help="Shorthand for --mode gate-outline")
    ap.add_argument("--gate-draft", action="store_true", help="Shorthand for --mode gate-draft (pause after G8-G10 before final compile)")
    ap.add_argument("--approve-outline", action="store_true", help="Approve paused outline and resume drafting/polishing")
    ap.add_argument("--approve-draft", action="store_true", help="Approve paused draft quality gate and compile final Overleaf bundle")
    ap.add_argument("--resume", action="store_true", help="Artifact-idempotent resume: skip unchanged verified sections and re-verify human-edited ones")
    ap.add_argument("--max-retries", type=int, default=None, help="Max self-healing rewrite rounds per section (default: 3)")
    ap.add_argument("--bib", default=None, help="Optional .bib bibliography file")
    ap.add_argument("--out-dir", default=None, help="Output workspace directory")
    ap.add_argument("--config", default=None, help="Optional override config.yaml path")
    ap.add_argument("--provider", default=None, help="LLM provider (deterministic|claude-cli|codex-cli|gemini-cli|openai-compat)")
    ap.add_argument("--model", default=None, help="LLM model name")
    ap.add_argument("--online", action="store_true", help="Enable live OpenAlex/S2/arXiv/CrossRef/DataCite APIs")
    ap.add_argument("--exemplars-file", default=None, help="Optional local exemplar JSON fixture")
    ap.add_argument("--figure-profile", default=None, help="Figure compliance profile (auto|ml_venue|nature|science|cell|plos|ssci_aer)")
    ap.add_argument("--checklist", default=None, help="Reporting checklist pack (auto|ml_venue|empirical_aer|consort|consort_ai|strobe|prisma|none)")
    ap.add_argument("--strict-checklist", action="store_true", help="Hard-block if required reporting checklist topics are missing")
    ap.add_argument("--skip-compile", action="store_true", help="Skip latexmk/pdflatex compilation step")
    ap.add_argument("--no-monotonic-rollback", action="store_true", help="Disable automatic revert when a polish round degrades section quality")
    ap.add_argument("--notify-dry-run", action="store_true", help="Record notifications without sending HTTP requests")
    args = ap.parse_args(argv)

    mode = args.mode
    if args.full_auto:
        mode = "full-auto"
    elif args.gate_outline:
        mode = "gate-outline"
    elif args.gate_draft:
        mode = "gate-draft"

    report = run_pipeline(
        args.manifest,
        venue=args.venue,
        keywords=args.keywords,
        template=args.template,
        mode=mode,
        max_retries=args.max_retries,
        out_dir=args.out_dir,
        bib_path=args.bib,
        config_path=args.config,
        provider=args.provider,
        model=args.model,
        online=args.online,
        exemplars_file=args.exemplars_file,
        approve_outline=args.approve_outline,
        approve_draft=args.approve_draft,
        resume=args.resume,
        figure_profile=args.figure_profile,
        checklist_pack=args.checklist,
        strict_checklist=True if args.strict_checklist else None,
        skip_compile=args.skip_compile,
        notify_dry_run=args.notify_dry_run,
        monotonic_rollback=not args.no_monotonic_rollback,
    )
    print(f"VERILOOP_WRITE: {report['status']} | out={report.get('out_dir')}")
    if report.get("overleaf_main_tex"):
        print(f"  main_tex: {report['overleaf_main_tex']}")
    if report.get("pdf_path"):
        print(f"  pdf:      {report['pdf_path']}")
    return 0 if report["status"] in ("PASSED", "PAUSED_AT_OUTLINE", "PAUSED_AT_DRAFT") else 2


if __name__ == "__main__":
    sys.exit(main())
