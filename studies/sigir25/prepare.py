"""Join SIGIR's full-paper list to its program, without printing solutions."""

from collections import defaultdict
import hashlib
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup

OFFICIAL = "https://sigir2025.dei.unipd.it/"
ROOT = Path(__file__).resolve().parent
GROUPS = [
    (
        "agent",
        r"\bagents?\b|self.improv|self.refin|self.train|feedback loop|reflecti|tool.use",
        8,
    ),
    (
        "dialogue",
        r"conversational|multi.turn|dialogue|user simul|interactive search",
        5,
    ),
    ("rag", r"retrieval.augmented|\brag\b|question answering|fact.check|hallucinat", 8),
    ("ranking", r"rank|relevance|click.through|click model", 8),
    ("retrieval", r"retriev|search|quer(y|ies)|information seeking", 10),
    ("recommendation", r"recommen", 11),
]


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def pool(html, program):
    section = BeautifulSoup(html, "html.parser").find(id="full-papers").find_next("ul")
    papers = {
        norm(x.get_text()): i
        for i, x in enumerate(section.select(".accepted-paper-title"), 1)
    }
    assert len(papers) == 239
    grouped = defaultdict(list)
    for item in json.loads(program)["resource-list"]:
        p = item["paper"]
        title = p["title"]
        i = papers.get(norm(title))
        if (
            not i
            or i <= 8
            or not p.get("abstract")
            or not re.fullmatch(r"10.1145/3726302\.\d+", p.get("doi", ""))
            or re.search(
                "DiSCo:|Search-Based Interaction For Conversation|CSMF:|Agent Perspective In LLM",
                title,
                re.I,
            )
        ):
            continue
        for group, pattern, _ in GROUPS:
            if re.search(pattern, title, re.I):
                grouped[group].append(dict(p, index=i, group=group))
                break
    return grouped


def sortkey(p):
    return hashlib.sha256(("VeriLoop-SIGIR25-" + p["doi"]).encode()).hexdigest()


def select(html, program):
    grouped = pool(html, program)
    result = []
    for group, _, n in GROUPS:
        options = sorted(grouped[group], key=sortkey)
        print(group, len(options), n)
        result.extend(options[:n])
    return sorted(result, key=sortkey)


if __name__ == "__main__":
    import sys

    rows = select(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes())
    print(len(rows), len({p["doi"] for p in rows}))
    Path(sys.argv[3]).write_text(json.dumps(rows, ensure_ascii=False))
