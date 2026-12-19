"""Retrieve two pre-2024-06-30 arXiv CS neighbors per unseen 2026 task without target leakage."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
sys.path.insert(0, str(REPO))
from tools import idea_neighbors  # noqa: E402


def norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def build(corpus_dir, work_dir):
    corpus_paths = [Path(corpus_dir) / f"{y}.jsonl" for y in (2022, 2023, 2024)]
    sources = json.loads((ROOT / "sources.json").read_text())
    target_titles = {norm(s["title"]) for s in sources}
    with (ROOT / "tasks.tsv").open() as f:
        tasks = list(csv.reader(f, delimiter="\t"))
    if len(tasks) != 50:
        raise ValueError(f"expected 50 tasks, got {len(tasks)}")

    # Pre-index once across all 50 queries using the same cutoff and eligibility as tools/idea_neighbors.py
    from collections import Counter, defaultdict
    from datetime import date
    import math

    cutoff = date.fromisoformat("2024-06-30")
    queries = [set(idea_neighbors.words(t[1])) for t in tasks]
    all_terms = set().union(*queries)

    seen = set()
    docs = []
    posts = defaultdict(list)
    total = 0
    for path in corpus_paths:
        with path.open() as stream:
            for line in stream:
                row = json.loads(line)
                if not idea_neighbors.eligible(row, cutoff):
                    continue
                aid = row["arxiv_id"].removesuffix("v1")
                if aid in seen:
                    continue
                title = row["title"]
                if norm(title) in target_titles:
                    continue
                abstract = " ".join(row["abstract"].split())
                if len(abstract) < 300:
                    continue
                if not all_terms.intersection(idea_neighbors.words(title)):
                    continue
                seen.add(aid)
                freq = Counter(idea_neighbors.words(title + " " + title + " " + abstract))
                n = sum(freq.values())
                total += n
                idx = len(docs)
                for w in all_terms.intersection(freq):
                    posts[w].append((idx, freq[w]))
                docs.append((aid, row["publicationDate"], title, abstract, n))

    avg = total / max(len(docs), 1)
    packets = []
    neighbors = []
    for i, (row, qterms) in enumerate(zip(tasks, queries, strict=True), 1):
        if int(row[0]) != i:
            raise ValueError(f"misaligned task row {i}")
        scores = defaultdict(float)
        for w in sorted(qterms):
            hits = posts[w]
            if not hits:
                continue
            idf = math.log((len(docs) + 1) / (len(hits) + 0.5))
            for j, tf in hits:
                scores[j] += idf * tf / (tf + 1.2 * (0.25 + 0.75 * docs[j][4] / avg))
        top = sorted(scores, key=lambda x: (-scores[x], docs[x][0]))[:2]
        if len(top) < 2:
            raise ValueError(f"case {i} retrieved fewer than 2 neighbors: {len(top)}")
        priors = []
        for rank, j in enumerate(top, 1):
            aid, pub, title, abstract, _ = docs[j]
            priors.append(dict(id=aid, title=title, abstract=abstract))
            neighbors.append(
                dict(
                    case=i,
                    rank=rank,
                    id=aid,
                    publicationDate=pub,
                    title=title,
                    abstract_sha256=sha256(abstract.encode()).hexdigest(),
                )
            )
        packets.append(dict(case=i, task=row[2], prior=priors))

    (ROOT / "neighbors.json").write_text(
        json.dumps(neighbors, indent=2, ensure_ascii=False) + "\n"
    )
    out = Path(work_dir)
    out.mkdir(parents=True, exist_ok=True)
    prior_text = "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in packets)
    (out / "prior.jsonl").write_text(prior_text)
    print(f"Indexed {len(docs)} pre-2024-06 candidates; wrote 50 packets ({len(neighbors)} neighbors).")


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
