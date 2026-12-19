"""Freeze a disjoint sample from SIGIR's official short research track."""

import sys
import re
import json
import hashlib
from pathlib import Path
from collections import Counter
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare import norm, GROUPS, sortkey
from round2 import prefix

ROOT = Path(__file__).resolve().parent


def choose(html, program):
    section = BeautifulSoup(html, "html.parser").find(id="short-papers").find_next("ul")
    ids = {
        norm(t.get_text()): i
        for i, t in enumerate(section.select(".accepted-paper-title"), 1)
    }
    if len(ids) != 106:
        raise ValueError("short list changed")
    old = {
        p["doi"]
        for f in ["sources.json", "second-sources.json", "paired/sources.json"]
        for p in json.loads((ROOT.parent / f).read_text())
    }
    groups = GROUPS + [("LLM", r"language models?|\bLLMs?\b", 0)]
    rows = []
    for r in json.loads(program)["resource-list"]:
        p = r["paper"]
        t = p["title"]
        i = ids.get(norm(t))
        if (
            not i
            or not re.fullmatch(r"10.1145/3726302\.\d+", p.get("doi") or "")
            or p["doi"] in old
        ):
            continue
        if re.search(
            "attack|poison|backdoor|malicious|jailbreak|adversarial|vulnerab|security|injection",
            t,
            re.I,
        ):
            continue
        bg = prefix(p.get("abstract") or "")
        if len(bg) < 120 or norm(t) in norm(bg):
            continue
        for g, pattern, _ in groups:
            if re.search(pattern, t, re.I):
                rows.append(
                    dict(
                        index=i,
                        doi=p["doi"],
                        title=t,
                        group=g,
                        hashed_id=p["hashed_id"],
                        background=bg,
                        abstract=p["abstract"],
                    )
                )
                break
    limits = dict(
        agent=2, dialogue=4, rag=2, LLM=7, recommendation=11, ranking=10, retrieval=14
    )
    chosen = []
    for r in sorted(rows, key=sortkey):
        if limits[r["group"]] > 0:
            chosen.append(dict(case=len(chosen) + 1, **r))
            limits[r["group"]] -= 1
    if any(limits.values()) or len({p["doi"] for p in chosen}) != 50:
        raise ValueError(limits)
    return chosen


def public(rows):
    return [
        dict(
            {k: v for k, v in r.items() if k not in ("background", "abstract")},
            **{
                k + "_sha256": hashlib.sha256(r[k].encode()).hexdigest()
                for k in ("background", "abstract")
            },
        )
        for r in rows
    ]


if __name__ == "__main__":
    a, b, w = map(Path, sys.argv[1:])
    rows = choose(a.read_bytes(), b.read_bytes())
    print(Counter(r["group"] for r in rows))
    for field in ("background", "abstract"):
        (w / (field + ".txt")).write_text(
            "".join(
                f"{r['case']} {r['group']} " + " ".join(r[field].split()) + "\n"
                for r in rows
            )
        )
    (w / "sources.json").write_text(
        json.dumps(public(rows), indent=2, ensure_ascii=False) + "\n"
    )
