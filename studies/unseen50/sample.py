"""Deterministically sample 50 strictly unseen 2026 research papers across 5 groups."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]

EXCLUDE_TITLE_RE = re.compile(
    r"\b(survey|review|benchmark|dataset|corpus|leaderboard|overview|tutorial|position paper|"
    r"challenge|shared task|workshop|demo|demonstration|erratum|comment on|rebuttal|taxonomy)\b",
    re.I,
)
EXCLUDE_ABS_RE = re.compile(
    r"\b(comprehensive survey|we survey|we introduce a benchmark|we release a dataset|"
    r"we present a benchmark|position paper|literature review)\b",
    re.I,
)

GROUP_RULES = [
    (
        "retrieval",
        re.compile(
            r"\b(dense retrieval|sparse retrieval|passage retrieval|document retrieval|"
            r"information retrieval|multi-vector retrieval|hybrid retrieval|conversational search|"
            r"query expansion|query rewriting)\b",
            re.I,
        ),
    ),
    (
        "recommendation",
        re.compile(
            r"\b(sequential recommendation|collaborative filtering|recommender system|"
            r"generative recommendation|click-through rate|next poi recommendation|"
            r"multimodal recommendation|cold-start recommendation|session-based recommendation)\b",
            re.I,
        ),
    ),
    (
        "rag_llm",
        re.compile(
            r"\b(retrieval-augmented generation|retrieval augmented generation|"
            r"long-context retrieval|parametric knowledge|knowledge conflict|"
            r"grounded generation|citation generation|faithfulness in rag)\b",
            re.I,
        ),
    ),
    (
        "agents_rsi",
        re.compile(
            r"\b(self-improving|self-improvement|recursive self|agentic|tool-use agent|"
            r"language agent|agent memory|trajectory optimization|step-level preference|"
            r"multi-agent planning|autonomous agent)\b",
            re.I,
        ),
    ),
    (
        "reranking_efficiency",
        re.compile(
            r"\b(reranking|reranker|cross-encoder|late interaction|colbert|"
            r"approximate nearest neighbor|vector quantization|speculative decoding|"
            r"kv cache compression|token pruning|early exit)\b",
            re.I,
        ),
    ),
]


def norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def load_dev_titles():
    used = set()
    for p in (
        REPO / "studies/sigir25/sources.json",
        REPO / "studies/sigir25/second-sources.json",
        REPO / "studies/sigir25/paired/sources.json",
        REPO / "studies/sigir25/transfer/sources.json",
    ):
        if p.exists():
            for row in json.loads(p.read_text()):
                if row.get("title"):
                    used.add(norm(row["title"]))
    taste = REPO / "studies/idea-origins/taste.csv"
    if taste.exists():
        with taste.open() as f:
            for row in csv.DictReader(f):
                for k in ("title", "paper", "id"):
                    if row.get(k):
                        used.add(norm(row[k]))
    return used


def sample(corpus_path, work_dir):
    dev_titles = load_dev_titles()
    buckets = {name: [] for name, _ in GROUP_RULES}
    seen_ids = set()

    with Path(corpus_path).open() as f:
        for line in f:
            r = json.loads(line)
            aid = r.get("arxiv_id") or ""
            pub = r.get("publicationDate") or ""
            title = (r.get("title") or "").strip()
            abstract = " ".join((r.get("abstract") or "").split())
            if not re.fullmatch(r"26(?:0[1-9]|1[0-2])\.\d{4,5}", aid):
                continue
            if pub < "2026-01-01" or len(abstract) < 600 or len(abstract) > 2600:
                continue
            if aid in seen_ids or norm(title) in dev_titles:
                continue
            if EXCLUDE_TITLE_RE.search(title) or EXCLUDE_ABS_RE.search(abstract[:400]):
                continue
            # Require a concrete method/algorithm signal in abstract (not pure commentary)
            if not re.search(r"\b(we propose|we introduce|we present|our method|we formulate|we design)\b", abstract, re.I):
                continue
            blob = title + " " + abstract[:500]
            matched = [name for name, pat in GROUP_RULES if pat.search(title)]
            if len(matched) != 1:
                continue
            group = matched[0]
            seen_ids.add(aid)
            key = sha256(aid.encode()).hexdigest()
            buckets[group].append((key, aid, pub, title, abstract))

    chosen = []
    for group, _ in GROUP_RULES:
        rows = sorted(buckets[group], key=lambda x: x[0])
        if len(rows) < 10:
            raise ValueError(f"group {group} only has {len(rows)} candidates")
        for _, aid, pub, title, abstract in rows[:10]:
            chosen.append(
                dict(
                    group=group,
                    arxiv_id=aid,
                    publicationDate=pub,
                    title=title,
                    abstract=abstract,
                    abstract_sha256=sha256(abstract.encode()).hexdigest(),
                )
            )

    sources = []
    targets = []
    for i, item in enumerate(chosen, 1):
        sources.append(
            dict(
                case=i,
                group=item["group"],
                arxiv_id=item["arxiv_id"],
                publicationDate=item["publicationDate"],
                title=item["title"],
                abstract_sha256=item["abstract_sha256"],
            )
        )
        targets.append(
            dict(
                case=i,
                group=item["group"],
                arxiv_id=item["arxiv_id"],
                title=item["title"],
                abstract=item["abstract"],
            )
        )

    (ROOT / "sources.json").write_text(
        json.dumps(sources, indent=2, ensure_ascii=False) + "\n"
    )
    out = Path(work_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "targets.jsonl").write_text(
        "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in targets)
    )
    print(
        "Sampled 50 strictly unseen 2026 papers:",
        {g: len(buckets[g]) for g, _ in GROUP_RULES},
    )


if __name__ == "__main__":
    sample(sys.argv[1], sys.argv[2])
