"""Retrieve prior work for task briefs without using later citations or results."""

import csv
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent


def words(text):
    text = re.sub(r"\bLLMs?\b", "large language model", text, flags=re.I)
    return [
        w.removesuffix("s") for w in re.findall("[a-z0-9]+", text.lower()) if len(w) > 1
    ]


def index(queries, folder):
    terms = set().union(*queries)
    posts = defaultdict(list)
    docs = []
    total = 0
    for year in (2022, 2023, 2024):
        with (folder / f"{year}.jsonl").open() as file:
            for line in file:
                r = json.loads(line)
                text = r.get("abstract")
                title = r.get("title")
                key = r["arxiv_id"]
                if (
                    not text
                    or not title
                    or not "2201" <= key[:4] <= "2406"
                    or len(text) < 300
                ):
                    continue
                if not "2020-01-01" <= (r.get("publicationDate") or "") <= "2024-06-30":
                    continue
                if re.search(
                    "attack|poison|backdoor|malicious|jailbreak|adversarial|vulnerab|security|injection|cryptanaly",
                    title,
                    re.I,
                ):
                    continue
                # Reduce the working set before tokenizing full abstracts.
                if not terms.intersection(words(title)):
                    continue
                freq = Counter(words(title + " " + title + " " + text))
                n = sum(freq.values())
                total += n
                for w in terms.intersection(freq):
                    posts[w].append((len(docs), freq[w]))
                docs.append((key, title, text, n))
    print(len(docs), "candidates after title filter")
    for query in queries:
        scores = defaultdict(float)
        for w in sorted(query):
            hits = posts[w]
            idf = math.log((len(docs) + 1) / (len(hits) + 0.5))
            for j, tf in hits:
                scores[j] += (
                    idf
                    * tf
                    / (tf + 1.2 * (0.25 + 0.75 * docs[j][3] * len(docs) / total))
                )
        yield [
            docs[j][:3]
            for j in sorted(scores, key=lambda x: (-scores[x], docs[x][0]))[:8]
        ]


def tasks():
    with (ROOT / "tasks.tsv").open() as f:
        return list(csv.reader(f, delimiter="\t"))


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    top = list(index([set(words(t)) for _, t, _ in tasks()], folder))
    (folder / "ranked.json").write_text(json.dumps(top))
