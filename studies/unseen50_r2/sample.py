"""Deterministically sample 50 brand-new unseen 2026 papers (disjoint from all 300 prior dev + R1 papers)."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
sys.path.insert(0, str(REPO / "studies/unseen50"))
import sample as r1_sample  # noqa: E402


def load_all_prior_excluded():
    titles = r1_sample.load_dev_titles()
    ids = set()
    r1 = REPO / "studies/unseen50/sources.json"
    if r1.exists():
        for row in json.loads(r1.read_text()):
            titles.add(r1_sample.norm(row["title"]))
            ids.add(row["arxiv_id"])
    return titles, ids


def sample_r2(corpus_path, work_dir):
    ex_titles, ex_ids = load_all_prior_excluded()
    buckets = {name: [] for name, _ in r1_sample.GROUP_RULES}
    seen_ids = set(ex_ids)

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
            if aid in seen_ids or r1_sample.norm(title) in ex_titles:
                continue
            if r1_sample.EXCLUDE_TITLE_RE.search(title) or r1_sample.EXCLUDE_ABS_RE.search(abstract[:400]):
                continue
            if not re.search(
                r"\b(we propose|we introduce|we present|our method|we formulate|we design)\b",
                abstract,
                re.I,
            ):
                continue
            matched = [name for name, pat in r1_sample.GROUP_RULES if pat.search(title)]
            if len(matched) != 1:
                continue
            group = matched[0]
            seen_ids.add(aid)
            key = sha256(aid.encode()).hexdigest()
            buckets[group].append((key, aid, pub, title, abstract))

    chosen = []
    for group, _ in r1_sample.GROUP_RULES:
        rows = sorted(buckets[group], key=lambda x: x[0])
        if len(rows) < 10:
            raise ValueError(f"group {group} only has {len(rows)} remaining candidates")
        for _, aid, pub, title, abstract in rows[:10]:
            assert aid not in ex_ids and r1_sample.norm(title) not in ex_titles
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
        f"Sampled 50 brand-new unseen 2026 R2 papers (excluded {len(ex_ids)} R1 ids + {len(ex_titles)} titles):",
        {g: len(buckets[g]) for g, _ in r1_sample.GROUP_RULES},
    )


if __name__ == "__main__":
    sample_r2(sys.argv[1], sys.argv[2])
