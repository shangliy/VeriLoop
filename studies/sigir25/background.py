"""Export only broad task cues and prior references, no target metadata."""

import collections
import json
import re
import sys
import math
from pathlib import Path

TASKS = "conversational recommendation|conversational search|conversational question answering|sequential recommendation|session-based recommendation|social recommendation|bundle recommendation|cross-domain recommendation|news recommendation|multimodal recommendation|generative recommendation|recommender systems|collaborative filtering|recommendation|click-through rate|document ranking|learning to rank|re-ranking|reranking|ranking|query rewriting|query expansion|query suggestion|multi-hop question answering|question answering|fact checking|hallucination|retrieval-augmented generation|code search|product search|web search|conversational|e-commerce|personalized search|dense retrieval|sparse retrieval|generative retrieval|multi-modal retrieval|video retrieval|document retrieval|image retrieval|information retrieval|retrieval|user simulation|agents|agent|search".split(
    "|"
)


def terms(s):
    return set(re.findall("[a-z]{4,}", s.lower())) - set(
        "from using through based language models model large with that this learning arxiv proceedings conference".split()
    )


def references(p, folder):
    data = json.loads((folder / p["doi"].split("/")[-1]).read_text())
    records = {}
    for r in data:
        year = str(r.get("year", ""))
        if not year.isdigit() or not 1990 <= int(year) <= 2023:
            continue
        title = r.get("article-title", "")
        if not title:
            text = r.get("unstructured", "")
            found = re.search(
                r"\b" + year + r"[a-z]?\. (.+?)\. (?:In |[A-Z]|arXiv|[a-z]+ [0-9])",
                text,
            )
            title = found[1] if found else r.get("volume-title", "")
        title = re.split(r"\. (?:arXiv|In |Proceedings)", title, flags=re.I)[0].strip()
        if (
            len(title) < 14
            or len(title) > 158
            or title.lower().startswith(
                (
                    "proceedings",
                    "international conference",
                    "advances in neural",
                    "arxiv",
                    "the web conference",
                )
            )
            or not terms(title)
        ):
            continue
        if re.search(r"arxiv:(?:24|25)", title, re.I):
            continue
        records[title] = dict(year=int(year), key=r["key"], title=title)
    return records


def build(rows, folder):
    result = []
    for i, p in enumerate(rows, 1):
        refs = references(p, folder)
        task = next((t for t in TASKS if t in p["title"].lower()), p["group"])
        freq = collections.Counter(t for title in refs for t in terms(title))

        def value(title):
            words = terms(title)
            return sum(math.log(freq[t]) for t in words) / len(words) ** 0.5

        selected = sorted(refs, key=lambda t: (-value(t), t))[:5]
        result.append(
            dict(case=i, group=p["group"], task=task, prior=[refs[t] for t in selected])
        )
    return result


if __name__ == "__main__":
    rows = build(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
