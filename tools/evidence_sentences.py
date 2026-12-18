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


def locate(sentences, claim):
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
    return [i for i, _ in sorted(scores, key=lambda x: -x[1])[:3]]


def excerpt(sentences, indices):
    return " ".join(sentences[i] for i in sorted(indices))
