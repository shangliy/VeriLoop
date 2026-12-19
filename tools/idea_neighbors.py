"""Find dated background for an ideation task from local arXiv metadata."""

from collections import Counter
from datetime import date
from hashlib import sha256
import heapq
import json
import math
import re


def words(text):
    text = re.sub(r"\bLLMs?\b", "large language model", text, flags=re.I)
    return [
        w.removesuffix("s") for w in re.findall("[a-z0-9]+", text.lower()) if len(w) > 1
    ]


def eligible(row, cutoff):
    aid = row.get("arxiv_id")
    if not isinstance(aid, str) or not re.fullmatch(
        r"[0-9]{2}(?:0[1-9]|1[0-2])\.[0-9]{4,5}(?:v1)?", aid
    ):
        return False
    try:
        stamp = date.fromisoformat(row["publicationDate"])
    except (KeyError, ValueError, TypeError):
        return False
    # Do not assume month-only identifiers precede a mid-month cutoff.
    year = 2000 + int(aid[:2])
    month = int(aid[2:4])
    if year < 2007 or (year, month) > (cutoff.year, cutoff.month) or stamp > cutoff:
        return False
    if (year, month) == (cutoff.year, cutoff.month) and stamp.strftime("%y%m") != aid[
        :4
    ]:
        return False
    return all(
        isinstance(row.get(k), str) and row[k].strip() for k in ("title", "abstract")
    )


def search(paths, query, before, limit=5, exclude=(), prior=None):
    terms = set(words(query))
    if not terms or limit < 1:
        raise ValueError("Provide English search terms and a positive limit")
    cutoff = date.fromisoformat(before)
    skip = {s.removesuffix("v1") for s in exclude}
    previous = None
    if prior is not None:
        raw = prior.read_bytes()
        old = json.loads(raw)
        if not isinstance(old, dict) or old.get("cutoff") != before:
            raise ValueError("previous topic search must use the same cutoff")
        if not isinstance(old.get("sources"), list) or not old["sources"]:
            raise ValueError("previous topic search needs at least one source")
        for item in old["sources"]:
            if not isinstance(item, dict) or not eligible(item, cutoff):
                raise ValueError("invalid topic source")
            skip.add(item["arxiv_id"].removesuffix("v1"))
        previous = sha256(raw).hexdigest()
    seen = set()
    counts = Counter()
    hits = []
    inputs = []
    for path in paths:
        checksum = sha256()
        with path.open("rb") as stream:
            for line_no, line in enumerate(stream, 1):
                checksum.update(line)
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f"expected a JSON object on line {line_no}")
                if not eligible(row, cutoff):
                    counts["invalid_or_late"] += 1
                    continue
                key = row["arxiv_id"].removesuffix("v1")
                if key in skip:
                    counts["excluded"] += 1
                    continue
                if key in seen:
                    counts["duplicate"] += 1
                    continue
                seen.add(key)
                title = row["title"]
                if not terms.intersection(words(title)):
                    counts["no_title_overlap"] += 1
                    continue
                abstract = row["abstract"]
                freq = Counter(words(title + " " + title + " " + abstract))
                match = {w: freq[w] for w in sorted(terms.intersection(freq))}
                source = {
                    k: row[k]
                    for k in ("arxiv_id", "publicationDate", "title", "abstract")
                }
                hits.append((source, match, sum(freq.values())))
        inputs.append(dict(name=path.name, sha256=checksum.hexdigest()))
    n = len(hits)
    avg = sum(size for _, _, size in hits) / max(n, 1)
    df = Counter(w for _, match, _ in hits for w in match)

    def ranked():
        for source, match, size in hits:
            score = sum(
                math.log((n + 1) / (df[w] + 0.5))
                * tf
                / (tf + 1.2 * (0.25 + 0.75 * size / avg))
                for w, tf in match.items()
            )
            yield dict(source, score=score, matched_terms=list(match))

    best = heapq.nsmallest(limit, ranked(), key=lambda r: (-r["score"], r["arxiv_id"]))
    return dict(
        status="inspect",
        query=query,
        cutoff=before,
        phase="mechanism" if prior is not None else "topic",
        previous_sha256=previous,
        excluded_ids=sorted(skip),
        inputs=inputs,
        candidates=n,
        skipped=dict(counts),
        sources=best,
        provenance="Metadata dates only. Verify the original version and screen for target aliases before blind use.",
        questions=[
            "Which decision and constraint did each prior method address?",
            "On which concrete input would those approaches fail or disagree?",
            "What new prediction distinguishes your change from applying the nearest method unchanged?",
        ],
    )
