#!/usr/bin/env python3
"""VeriLoop Per-Page PDF Layout, Visual Margin & Expanded-Macro Auditor (stdlib-only + poppler).

Audits a compiled conference PDF (arXiv / ICML / NeurIPS / ICLR / ACL / SIGIR) end to end:
  1. Page count & main-body page limit check (before References / Impact / Appendix).
  2. Embedded font hygiene (blocks Type-3 bitmap fonts rejected by camera-ready systems).
  3. Unresolved LaTeX reference/citation markers (`??`, `[?]`) & near-blank pages.
  4. Optional double-blind anonymity leak scan (`--forbidden-terms ...`).
  5. Optional LaTeX `.log` `Overfull \\hbox` (>10pt) check when sibling `.log` exists.
  6. Per-page PNG rendering (`--render-dir`, via `pdftoppm`) + optional pixel edge-margin
     ink-overflow check (if Pillow is installed) to catch overflowing tables/equations visually.
  7. Expanded-macro numerical provenance (`--logs ...`): runs `trace_numbers.py` on the
     final compiled PDF text (after LaTeX macros expand!) against raw execution logs.

Usage:
  pdf_audit.py paper/main_icml2027.pdf --max-main-pages 8 --forbidden-terms "Shanglin" "Zhan Shi" "shangliy"
  pdf_audit.py examples/gpu-dl-benchmark/paper/gpu_showcase.pdf --logs examples/gpu-dl-benchmark/paper/bound/bound_metrics.txt examples/gpu-dl-benchmark/out/gpu_runs.log --render-dir /tmp/gpu_pages
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RL_SCRIPTS = REPO_ROOT / "skills/research-loop/scripts"

BACKMATTER_RE = re.compile(
    # "Appendix G tests ..." is a cross-reference. Require a heading on one line.
    r"^[ \t]*(?:AI Use Statement|Impact Statement|Broader Impact|Ethics Statement|References|Bibliography|"
    r"Appendix(?:[ \t]+(?:[A-Z]|[0-9]+)(?:\.[0-9]+)*(?:[.:-][ \t]*.*|[ \t]+[A-Z].*)?)?)[ \t\r]*$",
    re.M,
)
UNRESOLVED_RE = re.compile(r"(?:\[\?\]|\(\?\)|(?<![\w?])\?\?(?![\w?]))")
OVERFULL_RE = re.compile(r"Overfull \\hbox \(([0-9.]+)pt too wide\)")
CONCLUSION_RE = re.compile(r"^\s*(?:\d+\.?\s+)?Conclusions?(?:\s+and\s+Future\s+Work)?\s*$", re.M | re.I)
PDF_FLOAT_CAPTION_RE = re.compile(r"^\s*(?:Figure|Fig\.|Table)\s+\d+\s*[:.]", re.M)


def audit_tex_layout(tex_path: Path) -> dict:
    """Deterministic LaTeX formatting audit (inspired by PaperOrchestra format_agent).

    Checks:
      1. Figures/tables placed after \\section{Conclusion} (before \\appendix / \\bibliography).
      2. \\label{fig:...} / \\label{tab:...} never referenced via \\ref / \\cref / \\autoref.
      3. \\includegraphics setting both width= and height= simultaneously (aspect-ratio distortion).
    """
    issues: list[dict] = []
    warnings: list[dict] = []
    if not tex_path.is_file():
        return {"tex": str(tex_path), "issues": issues, "warnings": warnings}
    raw = tex_path.read_text(encoding="utf-8", errors="replace")
    # Inline \input{...} relative sections for complete cross-reference checking
    base_dir = tex_path.parent

    def _expand_inputs(src: str, depth: int = 0) -> str:
        if depth > 3:
            return src
        def _repl(m: re.Match) -> str:
            rel = m.group(1).strip()
            cand = base_dir / (rel if rel.endswith(".tex") else f"{rel}.tex")
            if cand.is_file():
                return "\n" + _expand_inputs(cand.read_text(encoding="utf-8", errors="replace"), depth + 1) + "\n"
            return m.group(0)
        return re.sub(r"\\input\{([^}]+)\}", _repl, src)

    full = _expand_inputs(raw)
    # Strip LaTeX comments
    no_comments = re.sub(r"(?<!\\)%.*$", "", full, flags=re.M)

    # 1. Float placed after Conclusion (and before Appendix/Bibliography)
    concl = re.search(r"\\section\*?\{[^}]*conclusion[^}]*\}", no_comments, re.I)
    if concl:
        after_concl = no_comments[concl.end():]
        back = re.search(r"(?:\\appendix\b|\\bibliography\b|\\begin\{thebibliography\}|\\printbibliography\b)", after_concl, re.I)
        tail_main = after_concl[:back.start()] if back else after_concl
        for m in re.finditer(r"\\begin\{(figure\*?|table\*?)\}", tail_main):
            issues.append({
                "severity": "HIGH",
                "code": "FLOAT_AFTER_CONCLUSION",
                "detail": f"LaTeX `{m.group(1)}` environment appears after Conclusion section (move before Conclusion or into Appendix).",
            })

    # 2. Unreferenced figure/table labels
    labels = re.findall(r"\\label\{((?:fig|tab):[^}]+)\}", no_comments)
    refs = set(re.findall(r"\\(?:[cC]?ref|autoref|eqref|pageref)\{([^}]+)\}", no_comments))
    expanded_refs: set[str] = set()
    for r in refs:
        for part in r.split(","):
            expanded_refs.add(part.strip())
    for lbl in labels:
        if lbl not in expanded_refs:
            warnings.append({
                "severity": "MEDIUM",
                "code": "UNREFERENCED_FLOAT",
                "detail": f"Float label `\\label{{{lbl}}}` is never referenced in the manuscript.",
            })

    # 3. Fixed height AND width on \includegraphics (breaks aspect ratio)
    for m in re.finditer(r"\\includegraphics\[([^\]]+)\]", no_comments):
        opts = m.group(1)
        if re.search(r"\bwidth\s*=", opts) and re.search(r"\bheight\s*=", opts) and "keepaspectratio" not in opts:
            warnings.append({
                "severity": "MEDIUM",
                "code": "FIXED_ASPECT_IMAGE",
                "detail": f"`\\includegraphics[{opts[:60]}]` sets both width and height without keepaspectratio.",
            })

    return {"tex": str(tex_path), "issues": issues, "warnings": warnings}


def build_visual_layout_pack(
    pdf_path: Path,
    png_paths: list[Path],
    grid_dir: Path,
    guidelines_path: Path | None = None,
    citation_map_path: Path | None = None,
    cols: int = 2,
    rows: int = 2,
) -> dict:
    """Create 2x2 page grid images (when Pillow is available), an HTML contact sheet, and a VLM review prompt pack."""
    grid_dir.mkdir(parents=True, exist_ok=True)
    grid_pngs: list[str] = []
    per_grid = max(1, cols * rows)

    try:
        from PIL import Image  # optional

        for gi in range(0, len(png_paths), per_grid):
            batch = png_paths[gi : gi + per_grid]
            imgs = [Image.open(p).convert("RGB") for p in batch]
            max_w = max(im.width for im in imgs)
            max_h = max(im.height for im in imgs)
            canvas = Image.new("RGB", (max_w * cols, max_h * rows), (255, 255, 255))
            for idx, im in enumerate(imgs):
                r, c = divmod(idx, cols)
                canvas.paste(im, (c * max_w, r * max_h))
            out_png = grid_dir / f"{pdf_path.stem}_grid_{(gi // per_grid) + 1}.png"
            canvas.save(out_png)
            grid_pngs.append(str(out_png))
    except ImportError:
        pass

    # Pure-stdlib HTML visual contact sheet fallback (always works without Pillow)
    cards = "\n".join(
        f'<figure style="border:1px solid #d4d4d8;padding:8px;margin:0;background:#fff">'
        f'<figcaption style="font:600 13px sans-serif;margin-bottom:6px">{p.name}</figcaption>'
        f'<img src="{p.name}" style="width:100%;height:auto;display:block"/></figure>'
        for p in png_paths
    )
    html_path = grid_dir / f"{pdf_path.stem}_layout_sheet.html"
    html_path.write_text(
        f"<!doctype html><html><head><meta charset='utf-8'><title>VeriLoop PDF Layout Sheet - {pdf_path.name}</title></head>"
        f"<body style='background:#f4f4f5;padding:16px;font-family:system-ui,sans-serif'>"
        f"<h2>VeriLoop PDF Visual Layout Audit: {pdf_path.name} ({len(png_paths)} pages)</h2>"
        f"<div style='display:grid;grid-template-columns:repeat({cols},1fr);gap:14px'>{cards}</div></body></html>\n",
        encoding="utf-8",
    )

    guidelines_txt = (
        guidelines_path.read_text(encoding="utf-8", errors="replace")[:4000]
        if guidelines_path and guidelines_path.is_file()
        else "Enforce strict conference page limits, clean margins, no overflowing tables, no floats after Conclusion."
    )
    prompt_pack = {
        "pdf": str(pdf_path),
        "page_images": [str(p) for p in png_paths],
        "grid_images": grid_pngs,
        "layout_sheet_html": str(html_path),
        "citation_map_path": str(citation_map_path) if citation_map_path else None,
        "vlm_system_prompt": (
            "You are a senior conference formatting gatekeeper. Inspect the rendered PDF pages against guidelines. "
            "Check: (1) Figure/Table placement near first reference and NEVER after Conclusion; "
            "(2) Table overflow/overlap/margin clipping; (3) Strict main-body page limit; "
            "(4) Orphan headings and typography; (5) Citations strictly within citation_map.json. "
            "Return JSON with critical_errors, minor_issues, and targeted LaTeX actions."
        ),
        "guidelines_excerpt": guidelines_txt,
    }
    prompt_path = grid_dir / "vlm_format_review_prompt.json"
    prompt_path.write_text(json.dumps(prompt_pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "grid_images": grid_pngs,
        "layout_sheet_html": str(html_path),
        "vlm_prompt_json": str(prompt_path),
    }


def _run(cmd: list[str]) -> tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def check_compile_log(text: str, pdf_name: str, pages: int, size: int) -> dict | None:
    """Require one compatible output footer before attributing compiler warnings."""
    outputs = re.findall(
        r"^Output written on (.+?\.pdf)\s*\(\s*(\d+)\s+pages?,\s*(\d+)\s+bytes\)\.",
        text, re.M,
    )
    if len(outputs) != 1 or len(re.findall(r"^Output written on ", text, re.M)) != 1:
        return {"severity": "HIGH", "code": "COMPILE_LOG_UNVERIFIED",
                "detail": "Expected a single PDF output footer with page and byte counts"}
    name, count, length = outputs[0]
    if Path(name).name != pdf_name or not pages or (int(count), int(length)) != (pages, size):
        return {"severity": "HIGH", "code": "COMPILE_LOG_MISMATCH",
                "detail": f"Expected {pdf_name} ({pages} pages, {size} bytes), found {name} ({count} pages, {length} bytes)"}
    warning = re.search(
        r"^(?:LaTeX|Package (?:natbib|biblatex)) Warning:\s*(?:There were undefined (?:references|citations)|"
        r"(?:Citation|Reference) [^\n]{0,200}?(?:undefined|not found))",
        text, re.M | re.I,
    )
    if warning:
        return {"severity": "HIGH", "code": "COMPILE_UNRESOLVED_REF",
                "detail": f"Log line {text.count(chr(10), 0, warning.start()) + 1} — {warning.group()}"}
    return None


def audit_pdf(
    pdf_path: Path,
    max_main_pages: int | None = None,
    forbidden_terms: list[str] | None = None,
    log_paths: list[Path] | None = None,
    render_dir: Path | None = None,
    dpi: int = 120,
    edge_margin_px: int = 10,
    tex_path: Path | None = None,
    grid_dir: Path | None = None,
    guidelines_path: Path | None = None,
    citation_map_path: Path | None = None,
    compile_log: Path | None = None,
) -> dict:
    issues = []
    warnings = []
    info = {"pdf": str(pdf_path), "pages": 0, "main_body_end_page": None, "type3_fonts": [], "rendered_pages": []}

    if not pdf_path.is_file():
        return {"error": f"PDF not found: {pdf_path}", "issues": [{"severity": "HIGH", "code": "MISSING_PDF"}], "warnings": []}

    # 1. Page count via pdfinfo
    if shutil.which("pdfinfo"):
        rc, out, _ = _run(["pdfinfo", str(pdf_path)])
        m = re.search(r"Pages:\s+(\d+)", out)
        if m:
            info["pages"] = int(m.group(1))

    # 2. Type-3 font check via pdffonts
    if shutil.which("pdffonts"):
        rc, out, _ = _run(["pdffonts", str(pdf_path)])
        for line in out.splitlines()[2:]:
            if re.search(r"\bType\s+3\b", line, re.I):
                info["type3_fonts"].append(line.strip())
        if info["type3_fonts"]:
            issues.append({
                "severity": "HIGH", "code": "TYPE3_FONT",
                "detail": f"Found {len(info['type3_fonts'])} Type-3 bitmap font(s): {info['type3_fonts'][:3]}",
            })

    # 3. Per-page text extraction via pdftotext
    pages_text = []
    if shutil.which("pdftotext") and info["pages"] > 0:
        for pg in range(1, info["pages"] + 1):
            _, ptxt, _ = _run(["pdftotext", "-f", str(pg), "-l", str(pg), str(pdf_path), "-"])
            pages_text.append((pg, ptxt))
            words = re.findall(r"[A-Za-z]{2,}", ptxt)
            if len(words) < 15:
                warnings.append({
                    "severity": "MEDIUM", "code": "SPARSE_OR_BLANK_PAGE", "page": pg,
                    "detail": f"Page {pg} has only {len(words)} words (check for stray page break)",
                })
            if UNRESOLVED_RE.search(ptxt):
                issues.append({
                    "severity": "HIGH", "code": "UNRESOLVED_LATEX_REF", "page": pg,
                    "detail": f"Unresolved LaTeX reference/citation marker (`??` or `[?]`) on page {pg}",
                })
            bm = BACKMATTER_RE.search(ptxt)
            if info["main_body_end_page"] is None and bm:
                # If backmatter begins near the top of the page (e.g. after \newpage), main body ended on pg - 1;
                # if substantial main text precedes References on the same page, main body ends on pg.
                prefix_words = len(re.findall(r"[A-Za-z]{2,}", ptxt[:bm.start()]))
                info["main_body_end_page"] = (pg - 1) if (pg > 1 and prefix_words < 40) else pg

        if info["main_body_end_page"] is None:
            info["main_body_end_page"] = info["pages"]

        if max_main_pages is not None and info["main_body_end_page"] > max_main_pages:
            issues.append({
                "severity": "HIGH", "code": "MAIN_PAGE_LIMIT_EXCEEDED",
                "detail": f"Main body reaches page {info['main_body_end_page']} (limit: {max_main_pages})",
            })

        # 3b. Check for Figure/Table captions appearing after Conclusion (before Backmatter)
        concl_seen_page = None
        for pg, ptxt in pages_text:
            if pg > info["main_body_end_page"]:
                break
            if concl_seen_page is None:
                cm = CONCLUSION_RE.search(ptxt)
                if cm:
                    concl_seen_page = pg
                    tail = ptxt[cm.end():]
                    bm = BACKMATTER_RE.search(tail)
                    tail = tail[:bm.start()] if bm else tail
                    if PDF_FLOAT_CAPTION_RE.search(tail):
                        warnings.append({
                            "severity": "MEDIUM", "code": "PDF_FLOAT_AFTER_CONCLUSION", "page": pg,
                            "detail": f"Figure/Table caption detected after Conclusion on page {pg}",
                        })
            elif pg <= info["main_body_end_page"]:
                bm = BACKMATTER_RE.search(ptxt)
                body = ptxt[:bm.start()] if bm else ptxt
                if PDF_FLOAT_CAPTION_RE.search(body):
                    warnings.append({
                        "severity": "MEDIUM", "code": "PDF_FLOAT_AFTER_CONCLUSION", "page": pg,
                        "detail": f"Figure/Table caption detected after Conclusion on page {pg}",
                    })

        # 4. Double-blind anonymity check
        if forbidden_terms:
            full_txt = "\n".join(t for _, t in pages_text)
            for term in forbidden_terms:
                if not term:
                    continue
                if re.search(re.escape(term), full_txt, re.I):
                    issues.append({
                        "severity": "HIGH", "code": "ANONYMITY_LEAK",
                        "detail": f"Forbidden/identifying term '{term}' found in compiled PDF",
                    })

    # 5. Explicit logs also require matching output metadata and resolved citations.
    tex_log = compile_log or pdf_path.with_suffix(".log")
    log_text = ""
    if compile_log is not None or tex_log.is_file():
        try:
            raw = tex_log.read_bytes()
        except OSError as exc:
            issues.append({"severity": "HIGH", "code": "COMPILE_LOG_UNREADABLE", "detail": str(exc)})
        else:
            log_text = raw.decode("utf-8", errors="replace")
            if compile_log is not None:
                info["compile_log"] = {"path": str(compile_log), "sha256": hashlib.sha256(raw).hexdigest()}
                finding = check_compile_log(log_text, pdf_path.name, info["pages"], pdf_path.stat().st_size)
                if finding:
                    issues.append(finding)
                    if finding["code"] != "COMPILE_UNRESOLVED_REF":
                        log_text = ""
    if log_text:
        overfulls = []
        for m in OVERFULL_RE.finditer(log_text):
            pts = float(m.group(1))
            if pts >= 10.0:
                overfulls.append(pts)
        if overfulls:
            warnings.append({
                "severity": "MEDIUM", "code": "OVERFULL_HBOX",
                "detail": f"{len(overfulls)} Overfull \\hbox >= 10pt (max={max(overfulls):.1f}pt) in {tex_log.name}",
            })

    # 5b. Optional sibling or explicit .tex layout audit (float placement, unreferenced labels, fixed aspect)
    candidate_tex = tex_path or (pdf_path.with_suffix(".tex") if pdf_path.with_suffix(".tex").is_file() else None)
    if candidate_tex and candidate_tex.is_file():
        tex_layout = audit_tex_layout(candidate_tex)
        info["tex_layout_audit"] = tex_layout
        issues.extend(tex_layout["issues"])
        warnings.extend(tex_layout["warnings"])

    # 6. Per-page PNG rendering & optional visual margin-ink overflow check
    effective_render_dir = render_dir or grid_dir
    if effective_render_dir is not None and shutil.which("pdftoppm"):
        effective_render_dir.mkdir(parents=True, exist_ok=True)
        prefix = effective_render_dir / pdf_path.stem
        _run(["pdftoppm", "-png", "-r", str(dpi), str(pdf_path), str(prefix)])
        pngs = sorted(effective_render_dir.glob(f"{pdf_path.stem}-*.png"))
        info["rendered_pages"] = [str(p) for p in pngs]
        if grid_dir is not None and pngs:
            info["visual_layout_pack"] = build_visual_layout_pack(
                pdf_path, pngs, grid_dir, guidelines_path=guidelines_path, citation_map_path=citation_map_path
            )
        try:
            from PIL import Image  # optional visual margin check

            for p in pngs:
                im = Image.open(p).convert("L")
                w, h = im.size
                # Check if dark ink (< 200 gray) touches extreme left/right edges (table/eq overflow)
                left_box = im.crop((0, int(h * 0.08), edge_margin_px, int(h * 0.92)))
                right_box = im.crop((w - edge_margin_px, int(h * 0.08), w, int(h * 0.92)))
                if left_box.getextrema()[0] < 180 or right_box.getextrema()[0] < 180:
                    warnings.append({
                        "severity": "MEDIUM", "code": "VISUAL_EDGE_OVERFLOW",
                        "detail": f"Ink detected within {edge_margin_px}px of horizontal page edge in {p.name}",
                    })
        except ImportError:
            pass

    # 7. Expanded-macro numerical provenance check on compiled PDF text
    if log_paths and pages_text:
        # Exclude References/Bibliography onwards (DOIs/years/arXiv IDs) while keeping main text on the same page
        chunks = []
        for pg, t in pages_text:
            bm = BACKMATTER_RE.search(t)
            if bm:
                chunks.append(t[:bm.start()])
                break
            chunks.append(t)
        main_txt = "\n".join(chunks)
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
            tf.write(main_txt)
            tmp_txt = Path(tf.name)
        try:
            cmd = [sys.executable, str(RL_SCRIPTS / "trace_numbers.py"), str(tmp_txt), "--json"]
            for lp in log_paths:
                cmd.extend(["--logs", str(lp)])
            rc, out, _ = _run(cmd)
            if out.strip().startswith("{"):
                tr = json.loads(out)
                info["pdf_number_trace"] = {
                    "traced": tr.get("traced", 0),
                    "untraced": len(tr.get("untraced", [])),
                    "sign_mismatches": len(tr.get("sign_mismatches", [])),
                    "untraced_samples": [u["number"] for u in tr.get("untraced", [])[:10]],
                }
                if tr.get("untraced") or tr.get("sign_mismatches"):
                    warnings.append({
                        "severity": "MEDIUM", "code": "PDF_EXPANDED_UNTRACED",
                        "detail": (
                            f"Compiled PDF main-body text has {len(tr.get('untraced', []))} untraced "
                            f"and {len(tr.get('sign_mismatches', []))} sign-mismatched decimals "
                            f"(samples: {[u['number'] for u in tr.get('untraced', [])[:5]]})"
                        ),
                    })
        finally:
            tmp_txt.unlink(missing_ok=True)

    return {**info, "issues_count": len(issues), "warnings_count": len(warnings), "issues": issues, "warnings": warnings}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", help="Compiled PDF file to audit")
    ap.add_argument("--max-main-pages", type=int, default=None, help="Maximum allowed main-body pages (e.g. 8 for ICML)")
    ap.add_argument("--forbidden-terms", nargs="*", default=[], help="Terms that must NOT appear (double-blind anonymity check)")
    ap.add_argument("--compile-log", type=Path, help="Require matching LaTeX output metadata and check undefined citations and references")
    ap.add_argument("--logs", nargs="*", default=[], help="Optional raw log file(s)/dir(s) for expanded-macro PDF number tracing")
    ap.add_argument("--render-dir", default=None, help="Optional directory to render per-page PNG screenshots for visual inspection")
    ap.add_argument("--grid-out", default=None, help="Optional directory to build 2x2 page grids, HTML layout sheet, and VLM format-review prompt JSON")
    ap.add_argument("--tex", default=None, help="Optional main .tex file for float-placement & aspect-ratio layout audit")
    ap.add_argument("--guidelines", default=None, help="Optional conference guidelines .md for VLM format-review prompt pack")
    ap.add_argument("--citation-map", default=None, help="Optional citation_map.json path for closed-set VLM format-review prompt pack")
    ap.add_argument("--dpi", type=int, default=120, help="PNG render DPI (default: 120)")
    ap.add_argument("--strict-warnings", action="store_true", help="Exit 1 on MEDIUM warnings too")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    res = audit_pdf(
        Path(a.pdf).resolve(),
        max_main_pages=a.max_main_pages,
        compile_log=a.compile_log,
        forbidden_terms=a.forbidden_terms,
        log_paths=[Path(p).resolve() for p in a.logs] if a.logs else None,
        render_dir=Path(a.render_dir).resolve() if a.render_dir else None,
        dpi=a.dpi,
        tex_path=Path(a.tex).resolve() if a.tex else None,
        grid_dir=Path(a.grid_out).resolve() if a.grid_out else None,
        guidelines_path=Path(a.guidelines).resolve() if a.guidelines else None,
        citation_map_path=Path(a.citation_map).resolve() if a.citation_map else None,
    )
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        status = "FAILED" if (res["issues_count"] > 0 or (a.strict_warnings and res["warnings_count"] > 0)) else "PASSED"
        print(
            f"PDF_AUDIT: {status} | {a.pdf} | pages={res['pages']} main_end={res['main_body_end_page']} "
            f"| type3={len(res['type3_fonts'])} | issues={res['issues_count']} warnings={res['warnings_count']}"
        )
        if "pdf_number_trace" in res:
            pt = res["pdf_number_trace"]
            print(f"  expanded_pdf_numbers: traced={pt['traced']} untraced={pt['untraced']} sign={pt['sign_mismatches']}")
        if res["rendered_pages"]:
            print(f"  rendered_pngs: {len(res['rendered_pages'])} pages -> {a.render_dir}")
        for iss in res["issues"]:
            print(f"  [HIGH] {iss['code']}: {iss['detail']}")
        for w in res["warnings"]:
            print(f"  [WARN] {w['code']}: {w['detail']}")
    failed = res["issues_count"] > 0 or (a.strict_warnings and res["warnings_count"] > 0)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
