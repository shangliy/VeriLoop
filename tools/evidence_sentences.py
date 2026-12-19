"""Rank evidence sentences within a single document. No external dependencies."""

from collections import Counter
import math
import re

from tools.source_triage import STOP

BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])|(?<=[。！？])\s*")
TOKEN = re.compile(r"\d+(?:\.\d+)?%?|[^\W_]+", re.UNICODE)


def split(text):
    return [s.strip() for s in BOUNDARY.split(text) if s.strip()]


def tokens(text):
    return [
        w
        for w in TOKEN.findall(text.casefold())
        if w not in STOP and (len(w) > 1 or w.isnumeric())
    ]


def locate(sentences, claim, limit=3):
    """BM25 within a passage. Stable tie break by source position, no zero-score padding."""
    words = set(tokens(claim))
    docs = [Counter(tokens(s)) for s in sentences]
    df = Counter(k for d in docs for k in d.keys() if k in words)
    n = len(docs)
    if not df:
        return []
    mean = sum(d.total() for d in docs) / n
    scores = []
    for i, d in enumerate(docs):
        norm = 1.2 * (0.25 + 0.75 * d.total() / mean)
        score = math.fsum(
            math.log1p((n - df[t] + 0.5) / (df[t] + 0.5)) * 2.2 * d[t] / (d[t] + norm)
            for t in sorted(words.intersection(d))
        )
        if score > 0:
            scores.append((i, score))
    return [i for i, _ in sorted(scores, key=lambda x: -x[1])[:limit]]


def excerpt(sentences, indices):
    return " ".join(sentences[i] for i in sorted(indices))


CUES = {
    "contrast": re.compile(
        r"\b(?:however|whereas|although|but|nevertheless|in contrast|despite)\b|但是|然而|尽管",
        re.I,
    ),
    "scope": re.compile(
        r"\b(?:only|except|unless|limited to|restricted to|provided that|excluding|under the assumption)\b|仅限|只有|除非|仅在",
        re.I,
    ),
    "uncertainty": re.compile(
        r"\b(?:may|might|uncertain|inconclusive|not significant|no evidence|cannot|could not|did not)\b|不显著|无法|未能|尚无",
        re.I,
    ),
}
LINK = re.compile(
    r"^(?:these|this|those|it|they|such|we also|therefore|thus|consequently|in particular)\b|^因此|^这些",
    re.I,
)


def cues(text):
    return [name for name, pattern in CUES.items() if pattern.search(text)]


def context(sentences, claim, sections):
    """Keep three lexical anchors, then add up to three context units within section boundaries."""
    if len(sentences) != len(sections):
        raise ValueError("section count mismatch")
    ranked = locate(sentences, claim, limit=None)
    return expand_ranked(sentences, sections, ranked)


def expand_ranked(sentences, sections, ranked):
    """Expand a supplied ranking, allowing order and rank interventions independently."""
    if len(sentences) != len(sections):
        raise ValueError("section count mismatch")
    ranked = list(ranked)
    if any(type(i) is not int or not 0 <= i < len(sentences) for i in ranked) or len(
        set(ranked)
    ) != len(ranked):
        raise ValueError("expected distinct in-range paragraph indices")
    anchors = ranked[:3]
    positions = {i: rank for rank, i in enumerate(ranked)}
    candidates = {}
    for rank, i in enumerate(anchors):
        for j in (i + 1, i - 1):
            if (
                not 0 <= j < len(sentences)
                or sections[j] != sections[i]
                or j in anchors
            ):
                continue
            candidates.setdefault(j, []).append(i)

    def priority(j):
        # A gap between two hits and a local qualification take precedence over a bare neighbor.
        linked = any(LINK.search(sentences[max(i, j)].strip()) for i in candidates[j])
        kind = (
            0
            if len(candidates[j]) > 1
            else 1
            if cues(sentences[j])
            else 2
            if linked
            else 3
        )
        return (
            kind,
            min(positions[i] for i in candidates[j]),
            positions.get(j, len(sentences)),
            j,
        )

    additions = sorted(candidates, key=priority)[:3]
    for i in ranked[3:]:
        if len(additions) >= 3:
            break
        if i not in additions:
            additions.append(i)
    return [
        dict(
            index=i,
            role="anchor"
            if i in anchors
            else "neighbor"
            if i in candidates
            else "fallback",
            links=candidates.get(i, []),
            cues=cues(sentences[i]),
        )
        for i in anchors + additions
    ]


def source_units(text, unit):
    """Map one-based physical locations to sentences or blank-line separated paragraphs."""
    if unit not in ("sentence", "paragraph"):
        raise ValueError("expected sentence or paragraph")
    section = 0
    units = []
    for line, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped:
            if unit == "sentence":
                section += 1
            continue
        if re.match(r"^#{1,6}\s+", stripped):
            section += 1
            continue
        if unit == "sentence":
            for number, s in enumerate(split(stripped), 1):
                units.append(
                    dict(
                        line=line,
                        end_line=line,
                        sentence=number,
                        section=section,
                        text=s,
                    )
                )
        elif units and units[-1]["end_line"] == line - 1:
            units[-1]["end_line"] = line
            units[-1]["text"] += " " + stripped
        else:
            units.append(dict(line=line, end_line=line, section=section, text=stripped))
    return units


def navigation(text, claim, registered_line, unit):
    """Preserve six BM25 hits and show immediate caveats separately from model input."""
    units = source_units(text, unit)
    texts = [u["text"] for u in units]
    ranked = locate(texts, claim, limit=6)
    ranks = {i: rank for rank, i in enumerate(ranked, 1)}

    def entry(i):
        item = units[i]
        return dict(
            line=item["line"],
            end_line=item["end_line"],
            **({"sentence": item["sentence"]} if unit == "sentence" else {}),
            registered_line=item["line"] <= registered_line <= item["end_line"],
            cues=cues(texts[i]),
            text=texts[i],
        )

    matches = [dict(rank=ranks[i], **entry(i)) for i in ranked]
    adjacent = {}
    for i in ranked:
        for j in (i - 1, i + 1):
            if (
                0 <= j < len(units)
                and j not in ranks
                and units[j]["section"] == units[i]["section"]
                and cues(texts[j])
            ):
                adjacent.setdefault(j, []).append(ranks[i])
    notes = [dict(near_ranks=adjacent[j], **entry(j)) for j in sorted(adjacent)]
    return dict(
        unit=unit,
        status="CANDIDATES" if matches else "NO_MATCH",
        matches=matches,
        adjacent_cues=notes,
    ), excerpt(texts, ranked)
