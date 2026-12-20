"""Deterministic corpus & pre-2025 historical neighbor builder for the 50-paper SIGIR 2026 blind benchmark."""

from collections import Counter
from datetime import date
import hashlib
import heapq
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import idea_neighbors  # noqa: E402

STUDY = Path(__file__).resolve().parent
POOL_PATH = Path("/tmp/sigir2026_main_pool.json")
VLH_FILES = [Path(f"/tmp/vlh/{yr}.jsonl") for yr in (2022, 2023, 2024)]
CUTOFF = "2024-12-31"

NON_METHOD_RE = re.compile(
    r"(resource paper|perspectives track|reproducibility|benchmarking|test collection|survey|position paper|dataset|negative results|erratum)",
    re.I,
)


def classify_domain(p: dict) -> str:
    t = (p["title"] + " " + p["abstract"]).lower()
    if any(k in t for k in ("recommend", "collaborative", "sequential rec", "ctr", "click model", "item")):
        return "recommendation"
    if any(k in t for k in ("agent", "conversational", "elicitation", "multi-turn", "tool use", "tool-use")):
        return "agentic_conv_ir"
    if any(k in t for k in ("rag", "retrieval-augmented", "hallucination", "generation", "llm")):
        return "rag_llm_ir"
    if any(k in t for k in ("rerank", "re-rank", "sparse", "colbert", "quantization", "index", "pruning", "latency")):
        return "ranking_efficiency"
    return "dense_neural_retrieval"


def load_pre_cutoff_index(paths: list[Path], cutoff_str: str):
    cutoff = date.fromisoformat(cutoff_str)
    rows = []
    seen = set()
    for path in paths:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                if not isinstance(row, dict) or not idea_neighbors.eligible(row, cutoff):
                    continue
                key = row["arxiv_id"].removesuffix("v1")
                if key in seen:
                    continue
                seen.add(key)
                title = row["title"]
                abstract = row["abstract"]
                t_words = set(idea_neighbors.words(title))
                freq = Counter(idea_neighbors.words(title + " " + title + " " + abstract))
                rows.append((key, row["publicationDate"], title, abstract, t_words, freq, sum(freq.values())))
    return rows


def search_in_memory(index, query: str, limit: int = 2, exclude: set[str] | None = None):
    terms = set(idea_neighbors.words(query))
    skip = exclude or set()
    hits = []
    for key, pdate, title, abstract, t_words, freq, size in index:
        if key in skip or not terms.intersection(t_words):
            continue
        match = {w: freq[w] for w in terms.intersection(freq)}
        hits.append((key, pdate, title, abstract, match, size))
    n = len(hits)
    avg = sum(h[5] for h in hits) / max(n, 1)
    df = Counter(w for _, _, _, _, m, _ in hits for w in m)

    def ranked():
        for key, pdate, title, abstract, match, size in hits:
            score = sum(
                math.log((n + 1) / (df[w] + 0.5)) * tf / (tf + 1.2 * (0.25 + 0.75 * size / avg))
                for w, tf in match.items()
            )
            yield {
                "arxiv_id": key,
                "publicationDate": pdate,
                "title": title,
                "abstract": abstract[:500],
                "score": round(score, 4),
            }

    return heapq.nsmallest(limit, ranked(), key=lambda r: (-r["score"], r["arxiv_id"]))


def main():
    pool = json.loads(POOL_PATH.read_text(encoding="utf-8"))
    prev_ids = set()
    for fn in (ROOT / "studies/unseen50/sources.json", ROOT / "studies/unseen50_r2/sources.json"):
        for row in json.loads(fn.read_text(encoding="utf-8")):
            prev_ids.add(str(row.get("arxiv_id", "")))

    method_pool = [
        p
        for p in pool
        if p["arxiv_id"] not in prev_ids and not NON_METHOD_RE.search(p["comment"] + " " + p["title"])
    ]
    method_pool.sort(key=lambda x: hashlib.sha256(x["arxiv_id"].encode("utf-8")).hexdigest())
    selected = method_pool[:50]
    assert len(selected) == 50

    sources = []
    for idx, p in enumerate(selected, 1):
        sources.append(
            {
                "case_id": f"S26_{idx:02d}",
                "arxiv_id": p["arxiv_id"],
                "published": p["published"],
                "comment": p["comment"],
                "domain": classify_domain(p),
                "title": p["title"],
                "authors": p["authors"][:6],
                "abstract": p["abstract"],
            }
        )

    (STUDY / "sources.json").write_text(json.dumps(sources, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Selected 50 real SIGIR 2026 papers: {dict(Counter(s['domain'] for s in sources))}", flush=True)

    print("Loading 2022-2024 arXiv index...", flush=True)
    index = load_pre_cutoff_index(VLH_FILES, CUTOFF)
    print(f"Loaded {len(index)} eligible pre-2025 arXiv records.", flush=True)

    neighbors_out = []
    for s in sources:
        hits = search_in_memory(index, f"{s['title']} {s['abstract'][:260]}", limit=2, exclude={s["arxiv_id"]})
        neighbors_out.append({"case_id": s["case_id"], "cutoff": CUTOFF, "neighbors": hits})

    (STUDY / "neighbors.json").write_text(
        json.dumps(neighbors_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote {len(neighbors_out)} pre-2025 neighbor pairs -> studies/sigir26_50/neighbors.json", flush=True)


if __name__ == "__main__":
    main()
