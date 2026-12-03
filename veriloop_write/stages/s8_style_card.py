#!/usr/bin/env python3
"""Stage S8b: Distill and Cache `venue_style_card.md`.

Analyzes the 8-12 harvested top-venue exemplars (either deterministically via
corpus statistics or via an optional LLM backend) and writes a reusable,
venue-cached style card under `veriloop_write/cache/style_cards/<venue>_<years>.md`.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from veriloop_write.core import STYLE_CARDS_DIR, call_llm_backend, utc_now
from veriloop_write.stages.s8_exemplar_harvest import venue_slug

DOMAIN_VERBS = [
    "measure", "quantify", "isolate", "formulate", "decompose", "evaluate",
    "characterize", "examine", "identify", "control", "derive", "compare",
    "observe", "indicate", "demonstrate", "diagnose", "calibrate", "bound",
]
HEDGING_MARKERS = [
    "indicate", "indicates", "suggest", "suggests", "observe", "observes",
    "appear", "appears", "under", "on held-out", "across", "within",
]
ANTI_PATTERNS = [
    "delve / delves / delving",
    "tapestry / pivotal / realm / beacon / foster",
    "comprehensive / leverage / myriad / paradigm shift / seamless",
    "consecutive sentence-initial connectors (Moreover, / Furthermore, / Additionally, / In conclusion,)",
    "Chinese mechanical enumeration (首先 / 其次 / 再次 / 此外 / 综上所述 / 不可否认 / 值得注意的是)",
    "unhedged overclaims (proves / guarantees / conclusively / always / eliminates) unsupported by formal proof",
    "residual bullet lists inside narrative prose sections",
]


def _distill_deterministic(venue: str, years: list[int], papers: list[dict[str, Any]]) -> str:
    abstracts = [str(p.get("abstract") or "").strip() for p in papers if p.get("abstract")]
    combined = " ".join(abstracts)
    lower = combined.lower()

    # Measure empirical cadence & register statistics from exemplars
    sent_lens: list[int] = []
    we_starts = 0
    total_sents = 0
    for ab in abstracts:
        for s in re.split(r"(?<=[.!?])\s+", ab):
            wc = len(re.findall(r"[A-Za-z0-9]+", s))
            if wc >= 4:
                sent_lens.append(wc)
                total_sents += 1
                if re.match(r"^(?:We|Our)\b", s.strip()):
                    we_starts += 1
    mean_len = statistics.mean(sent_lens) if sent_lens else 19.5
    std_len = statistics.pstdev(sent_lens) if len(sent_lens) >= 2 else 5.2
    we_ratio = (we_starts / max(1, total_sents)) * 100.0
    total_words = max(1, len(re.findall(r"[A-Za-z0-9]+", combined)))
    mech_conn_hits = len(
        re.findall(r"\b(?:moreover|furthermore|additionally|in addition|in conclusion|consequently)\b", lower)
    )
    conn_per_100w = (mech_conn_hits / total_words) * 100.0
    booster_hits = len(re.findall(r"\b(?:dramatically|remarkably|strikingly|significantly|drastically|pivotal)\b", lower))

    verb_counts = collections.Counter()
    for v in DOMAIN_VERBS:
        cnt = len(re.findall(rf"\b{re.escape(v)}\w*\b", lower))
        if cnt > 0:
            verb_counts[v] = cnt
    top_verbs = [v for v, _ in verb_counts.most_common(10)] or DOMAIN_VERBS[:8]

    hedge_counts = collections.Counter()
    for h in HEDGING_MARKERS:
        cnt = len(re.findall(rf"\b{re.escape(h)}\b", lower))
        if cnt > 0:
            hedge_counts[h] = cnt
    top_hedges = [h for h, _ in hedge_counts.most_common(6)] or ["indicates", "suggests", "under tested conditions"]
    hedge_total = sum(hedge_counts.values())
    hedge_booster_ratio = hedge_total / max(1, booster_hits)

    titles_block = "\n".join(
        f"- ({p.get('year', '?')}) {p.get('title', 'Untitled')} [{p.get('source', 'corpus')}]"
        for p in papers[:12]
    )

    return f"""# Venue Style Card: {venue} ({", ".join(str(y) for y in years)})

- **Generated (UTC):** `{utc_now()}`
- **Exemplar Corpus Size:** `{len(papers)}` papers
- **Empirical Sentence Cadence:** mean `{mean_len:.1f}` words, std `{std_len:.1f}` words (maintain std >= 2.5 words per paragraph)
- **Active Voice (`We/Our` openings):** `{we_ratio:.1f}%` of sentences | **Mechanical Connectors:** `{conn_per_100w:.2f}` / 100 words | **Hedge-to-Booster Ratio:** `{hedge_booster_ratio:.1f}:1`

## Lexical Register
- **Preferred Domain Verbs:** {", ".join(f"`{v}`" for v in top_verbs)}
- **Hedging Conventions:** Anchor empirical findings with scoped qualifiers ({", ".join(f"`{h}`" for h in top_hedges)}). Never escalate beyond `claim_ceiling` in `verified_manifest.json`.
- **Precision over Praise:** Replace vague intensifiers ("very strong", "comprehensive", "pivotal") with exact manifest metrics and confidence intervals.

## Argumentation Cadence
- **Abstract:** Open directly with the concrete problem/phenomenon, state the exact method or diagnostic lens, report key locked metrics with intervals, and close with the scoped takeaway.
- **Introduction:** Frame the gap using specific empirical or structural failure modes rather than generic hype openings; justify design choices through falsifiable tension.
- **Method:** Separate formal specification from motivation; explain *why* each component addresses a concrete failure mode.
- **Experiments:** Lead each paragraph with the empirical finding first, then cite the table/figure and report exact manifest values, CIs, ablations, and negative or boundary results candidly.

## Paragraph Transitions
- Connect paragraphs via **semantic bridging** (echoing the previous paragraph's diagnostic object or causal tension in the new subject) instead of mechanical sentence-initial adverbs.
- Mix short declarative topic claims (10–14 words) with structured analytical sentences (20–30 words) to preserve natural scholarly rhythm.

## Venue Anti-Patterns (Hard-Blocked by G8/G10)
{chr(10).join(f"- {item}" for item in ANTI_PATTERNS)}

## Exemplar Corpus Reference
{titles_block}
"""


def distill_style_card(
    venue: str,
    years: list[int],
    papers: list[dict[str, Any]],
    *,
    cache_dir: str | Path | None = None,
    refresh: bool = False,
    provider: str = "deterministic",
    model: str = "default",
) -> tuple[Path, str, bool]:
    """Distill or load cached `venue_style_card.md`. Returns (path, markdown_text, from_cache)."""
    sdir = Path(cache_dir) if cache_dir else STYLE_CARDS_DIR
    sdir.mkdir(parents=True, exist_ok=True)
    slug = venue_slug(venue, years)
    card_path = sdir / f"{slug}.md"

    if not refresh and card_path.is_file():
        return card_path, card_path.read_text(encoding="utf-8"), True

    llm_card = None
    if provider not in ("none", "deterministic", "offline"):
        exemplar_summary = "\n\n".join(
            f"[{i+1}] ({p.get('year')}) {p.get('title')}\nAbstract: {str(p.get('abstract') or '')[:600]}"
            for i, p in enumerate(papers[:12])
        )
        prompt = (
            f"You are executing Stage 1 of the venue-polish skill for {venue} ({years}).\n"
            "Do NOT draft a paper. Distill a concise `venue_style_card.md` from these exemplars with four sections:\n"
            "1. Lexical Register\n2. Argumentation Cadence\n3. Paragraph Transitions\n4. Venue Anti-Patterns\n\n"
            f"Exemplars:\n{exemplar_summary}"
        )
        llm_card = call_llm_backend(prompt, provider=provider, model=model)

    card_text = llm_card if llm_card else _distill_deterministic(venue, years, papers)
    card_path.write_text(card_text.strip() + "\n", encoding="utf-8")
    return card_path, card_text.strip() + "\n", False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Stage S8b: Distill & cache venue_style_card.md")
    ap.add_argument("--exemplars", required=True, help="Path to harvested exemplars JSON")
    ap.add_argument("--venue", default=None, help="Override venue name")
    ap.add_argument("--years", nargs="+", type=int, default=None, help="Override years")
    ap.add_argument("--cache-dir", default=None, help="Override style card cache directory")
    ap.add_argument("--provider", default="deterministic", help="LLM backend provider")
    ap.add_argument("--model", default="default", help="LLM model name")
    ap.add_argument("--refresh", action="store_true", help="Ignore existing cache and re-distill")
    ap.add_argument("--out", default=None, help="Optional copy path for venue_style_card.md")
    args = ap.parse_args(argv)

    bundle = json.loads(Path(args.exemplars).read_text(encoding="utf-8"))
    venue = args.venue or bundle.get("venue", "SIGIR")
    years = args.years or bundle.get("years", [2025, 2026])
    papers = bundle.get("papers", [])

    card_path, text, cached = distill_style_card(
        venue,
        years,
        papers,
        cache_dir=args.cache_dir,
        refresh=args.refresh,
        provider=args.provider,
        model=args.model,
    )
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(text, encoding="utf-8")
    print(f"S8_STYLE_CARD: path={card_path} from_cache={cached}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
