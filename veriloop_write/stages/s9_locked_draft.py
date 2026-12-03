#!/usr/bin/env python3
"""Stage S9a (Pass 1): Manifest-Locked Outline & Section Drafting.

Drafts every paper section strictly bound to `verified_manifest.json` (metrics,
95% CIs, p-values, allowed claims, figures, tables, and verified citation keys).
Produces both `outline.json` (for optional `--mode gate-outline` human review)
and `sections_v0/<section>.tex`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from veriloop_write.core import call_llm_backend, load_manifest, verify_manifest_integrity


def _fmt_metric(m: dict[str, Any]) -> str:
    val = m.get("value")
    unit = str(m.get("unit") or "")
    u_tex = r"\%" if unit == "%" else (f" {unit}" if unit else "")
    s = f"{val}{u_tex}"
    ci = m.get("ci_95")
    if isinstance(ci, list) and len(ci) == 2:
        s += f" (95\\% CI [{ci[0]}, {ci[1]}])"
    pv = m.get("p_value")
    if isinstance(pv, (int, float)):
        s += f" ($p = {pv}$)"
    return s


def build_outline(
    manifest: dict[str, Any],
    *,
    venue: str = "SIGIR",
    title: str | None = None,
    sections: list[str] | None = None,
    cite_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Build structured outline + claim mapping locked to verified_manifest.json."""
    sec_list = sections or ["abstract", "introduction", "related_work", "method", "experiments", "conclusion"]
    claims = manifest.get("claims_allowed", []) or []
    metrics = manifest.get("metrics", []) or []
    paper_title = title or manifest.get("title") or f"Empirical Analysis of Verified Research Findings ({venue})"
    return {
        "title": paper_title,
        "venue": venue,
        "manifest_sha256": manifest.get("manifest_sha256", ""),
        "sections": [
            {
                "name": s,
                "bound_claims": [c.get("id") for c in claims if isinstance(c, dict)],
                "bound_metrics": [m.get("id") for m in metrics if isinstance(m, dict)] if s in ("abstract", "introduction", "experiments", "conclusion") else [],
                "bound_citations": list(cite_keys or []),
            }
            for s in sec_list
        ],
        "claims_allowed": claims,
        "metrics_count": len(metrics),
        "figures": manifest.get("figures", []),
        "tables": manifest.get("tables", []),
    }


def _draft_section_deterministic(
    section: str,
    manifest: dict[str, Any],
    *,
    venue: str = "SIGIR",
    cite_keys: list[str] | None = None,
) -> str:
    metrics = [m for m in (manifest.get("metrics") or []) if isinstance(m, dict)]
    claims = [c for c in (manifest.get("claims_allowed") or []) if isinstance(c, dict)]
    figures = manifest.get("figures") or []
    tables = manifest.get("tables") or []
    cites = [c for c in (cite_keys or []) if c]
    cite_str = f"~\\cite{{{', '.join(cites[:2])}}}" if cites else ""

    primary_claim = claims[0]["statement"] if claims else "the evaluated protocol isolates primary experimental effects"
    primary_metric = metrics[0] if metrics else None
    metric_phrase = (
        f"`{primary_metric.get('id', 'metric')}` reaches {_fmt_metric(primary_metric)}"
        if primary_metric
        else "the primary metric aligns with the locked experimental manifest"
    )
    metric_phrase = metric_phrase.replace("`", "")

    if section == "abstract":
        return (
            "\\begin{abstract}\n"
            f"Reliable empirical evaluation requires separating genuine system gains from surface artifacts{cite_str}. "
            f"We conduct a controlled measurement study locked to audited execution logs and verify every reported statistic before drafting. "
            f"Across the evaluated benchmarks, our primary finding indicates that {primary_claim}. "
            f"In concrete terms, {metric_phrase}, providing a reproducible baseline for subsequent diagnostic work.\n"
            "\\end{abstract}\n"
        )

    if section == "introduction":
        return (
            "\\section{Introduction}\\label{sec:intro}\n"
            f"Benchmark evaluation frequently conflates structural improvements with dataset-specific cues{cite_str}. "
            f"When experimental artifacts drift between execution logs and manuscript prose, reviewers cannot distinguish substantive gains from reporting noise. "
            f"To examine this gap directly, we lock every quantitative observation in a verified manifest prior to writing.\n\n"
            f"Our measurements indicate that {primary_claim}. "
            f"Specifically, {metric_phrase} under the audited evaluation protocol. "
            f"Section~\\ref{{sec:method}} details the verification and measurement design, and Section~\\ref{{sec:experiments}} reports the complete locked evidence.\n"
        )

    if section == "related_work":
        return (
            "\\section{Related Work}\\label{sec:related}\n"
            f"Prior work in {venue} and adjacent venues studies evaluation robustness, retrieval calibration, and automated benchmarking{cite_str}. "
            f"Existing workflows typically treat experimental logging and manuscript preparation as decoupled stages, leaving room for silent numerical drift during editing.\n\n"
            f"Unlike unconstrained post-hoc drafting, our pipeline enforces deterministic provenance checks between raw experimental manifests and final prose. "
            f"This separation preserves stylistic clarity while preventing unsupported claim escalation.\n"
        )

    if section == "method":
        return (
            "\\section{Methodology}\\label{sec:method}\n"
            f"We anchor every experimental quantity inside an immutable, SHA-256-verified manifest exported after gate clearance. "
            f"Each entry records the metric identifier, exact point estimate, confidence interval when available, statistical test output, and maximum permitted claim ceiling.\n\n"
            f"During manuscript drafting, section generation binds directly to this manifest rather than raw free-form notes. "
            f"Subsequent stylistic refinement runs under deterministic diff gates that block numeric alterations, citation drift, and unhedged overclaiming.\n"
        )

    if section == "experiments":
        metric_sentences = []
        for m in metrics:
            mid = str(m.get("id", "metric")).replace("_", " ")
            metric_sentences.append(f"For {mid}, the audited measurement is {_fmt_metric(m)}.")
        if not metric_sentences:
            metric_sentences.append("All reported metrics match the verified workspace snapshot without modification.")
        fig_escaped = str(figures[0]).replace("_", "\\_") if figures else ""
        tab_escaped = str(tables[0]).replace("_", "\\_") if tables else ""
        fig_note = f" Figure~\\ref{{fig:main}} visualizes the primary outcome (\\texttt{{{fig_escaped}}})." if figures else ""
        tab_note = f" Table~\\ref{{tab:main}} summarizes the corresponding tabular breakdown (\\texttt{{{tab_escaped}}})." if tables else ""
        return (
            "\\section{Experiments}\\label{sec:experiments}\n"
            f"We report all empirical outcomes directly from the verified manifest without rounding or post-hoc filtering{cite_str}. "
            f"Our primary observation indicates that {primary_claim}.\n\n"
            f"{' '.join(metric_sentences)} "
            f"These measurements remain scoped to the tested benchmarks and preserve the exact uncertainty intervals recorded at evaluation time.{fig_note}{tab_note}\n"
        )

    # conclusion / fallback
    return (
        "\\section{Conclusion}\\label{sec:conclusion}\n"
        f"We presented an evidence-locked empirical study demonstrating on the tested benchmarks that {primary_claim}. "
        f"By binding manuscript numbers directly to an audited manifest, the reported result ({metric_phrase}) remains traceable from raw execution logs to final prose.\n\n"
        f"Future work should extend this evaluation across broader task families and multilingual settings where variance patterns may differ.\n"
    )


def draft_section(
    section: str,
    manifest: dict[str, Any],
    *,
    venue: str = "SIGIR",
    cite_keys: list[str] | None = None,
    provider: str = "deterministic",
    model: str = "default",
) -> str:
    """Draft a single manifest-locked LaTeX section (Pass 1)."""
    errs = verify_manifest_integrity(manifest)
    if errs:
        raise ValueError(f"Refusing to draft from invalid manifest: {errs}")

    if provider not in ("none", "deterministic", "offline"):
        prompt = (
            f"Draft the `{section}` section in LaTeX for a {venue} paper.\n"
            "STRICT RULES:\n"
            "1. Every number, percentage, CI, and p-value MUST match verified_manifest.json verbatim.\n"
            "2. Never exceed `claim_ceiling` or `max_strength`, and never use any `forbidden_words`.\n"
            f"3. Only cite from these verified keys: {cite_keys or []}.\n"
            "4. Write cohesive academic paragraphs with NO bullet points.\n\n"
            f"verified_manifest.json:\n{json.dumps(manifest, indent=2, ensure_ascii=False)}"
        )
        llm_out = call_llm_backend(prompt, provider=provider, model=model)
        if llm_out:
            return llm_out.strip() + "\n"

    return _draft_section_deterministic(section, manifest, venue=venue, cite_keys=cite_keys)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Stage S9a: Manifest-locked section drafting (Pass 1)")
    ap.add_argument("--manifest", required=True, help="Path to verified_manifest.json")
    ap.add_argument("--venue", default="SIGIR", help="Target venue")
    ap.add_argument("--sections", nargs="+", default=["abstract", "introduction", "related_work", "method", "experiments", "conclusion"])
    ap.add_argument("--cites", nargs="*", default=[], help="Verified BibTeX citation keys")
    ap.add_argument("--provider", default="deterministic", help="LLM backend provider")
    ap.add_argument("--model", default="default", help="LLM model")
    ap.add_argument("--out-dir", required=True, help="Output directory for outline.json and sections_v0/")
    args = ap.parse_args(argv)

    manifest = load_manifest(args.manifest)
    out_dir = Path(args.out_dir)
    sec_dir = out_dir / "sections_v0"
    sec_dir.mkdir(parents=True, exist_ok=True)

    outline = build_outline(manifest, venue=args.venue, sections=args.sections, cite_keys=args.cites)
    (out_dir / "outline.json").write_text(json.dumps(outline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for sec in args.sections:
        tex = draft_section(sec, manifest, venue=args.venue, cite_keys=args.cites, provider=args.provider, model=args.model)
        (sec_dir / f"{sec}.tex").write_text(tex, encoding="utf-8")
    print(f"S9_LOCKED_DRAFT: wrote {len(args.sections)} sections to {sec_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
