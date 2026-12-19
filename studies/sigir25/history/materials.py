"""Bind task briefs to two historical neighbors. Keep the target packet separate."""

from pathlib import Path
from hashlib import sha256
import json
import sys
import re
from retrieve import ROOT, tasks

# One-based title relevance choices made before generation.
RANKS = {
    2: (4, 7),
    5: (1, 3),
    12: (6, 8),
    15: (3, 5),
    24: (3, 4),
    26: (6, 8),
    27: (1, 4),
    28: (2, 3),
    32: (4, 5),
    36: (3, 4),
    38: (2, 4),
    42: (1, 5),
    46: (4, 5),
    48: (2, 6),
    49: (4, 5),
}
REPLACE = {42: 35, 46: 39, 49: 44, 50: 50}


def digest(text):
    return sha256(text.encode()).hexdigest()


def sources():
    first, second = [
        json.loads((ROOT.parent / f).read_text())
        for f in ("sources.json", "second-sources.json")
    ]
    return [
        dict(second[REPLACE[i] - 1] if i in REPLACE else p, case=i)
        for i, p in enumerate(first, 1)
    ]


def norm(t):
    return re.sub("[^a-z0-9]", "", t.lower())


def build(w, program):
    work = json.loads((w / "ranked.json").read_text())
    official = {
        p["paper"].get("doi"): p["paper"]
        for p in json.loads(program.read_text())["resource-list"]
    }
    records = []
    packets = []
    targets = []
    used = {norm(r["title"]) for r in sources()}
    for i, ((idx, _, task), row, s) in enumerate(
        zip(tasks(), work, sources(), strict=True), 1
    ):
        p = official[s["doi"]]
        if (
            p["title"] != s["title"]
            or digest(p["abstract"]) != s["abstract_sha256"]
            or i != int(idx)
        ):
            raise ValueError(i)
        prior = []
        for rank in RANKS.get(i, (1, 2)):
            key, title, abstract = row[rank - 1]
            if norm(title) in used or key[:4] > "2406":
                raise ValueError((i, title))
            prior.append(dict(id=key, title=title, abstract=" ".join(abstract.split())))
            records.append(
                dict(
                    case=i,
                    rank=rank,
                    id=key,
                    title=title,
                    abstract_sha256=digest(prior[-1]["abstract"]),
                )
            )
        packets.append(dict(case=i, task=task, prior=prior))
        targets.append(dict(case=i, abstract=" ".join(p["abstract"].split())))

    def dump(data):
        return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data)

    return {
        "prior.jsonl": dump(packets),
        "target.jsonl": dump(targets),
        "neighbors.json": json.dumps(records, indent=2, ensure_ascii=False) + "\n",
    }


if __name__ == "__main__":
    w, program = map(Path, sys.argv[1:])
    for f, s in build(w, program).items():
        (w / f).write_text(s)
