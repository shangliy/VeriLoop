"""Rank only QASPER development paper body paragraphs and questions."""

import argparse
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase10.predict import sha, clean, key  # noqa: E402
from tools.evidence_sentences import locate, context  # noqa: E402

ARCHIVE = "a28fdf966db827bcee3d873107d6b6669864fb7ca8fbf73a192f5e39191bdb5a"


def papers(path):
    if sha(path.read_bytes()) != ARCHIVE:
        raise ValueError("unexpected QASPER release")
    with tarfile.open(path) as f:
        data = json.load(f.extractfile("qasper-dev-v0.3.json"))
    if (
        len(data) != 281
        or len({q["question_id"] for p in data.values() for q in p["qas"]}) != 1005
    ):
        raise ValueError("unexpected development corpus")
    return data


def body(paper):
    blocks = [
        (i, clean(p))
        for i, s in enumerate(paper["full_text"])
        for p in s["paragraphs"]
        if p.strip()
    ]
    return [i for i, _ in blocks], [s for _, s in blocks]


def predict(data):
    for paper_id, paper in data.items():
        sections, texts = body(paper)
        doc = key([sections, texts])
        for q in paper["qas"]:
            query = clean(q["question"])
            ranked = locate(texts, query, limit=6)
            expanded = [r["index"] for r in context(texts, query, sections)]
            yield dict(
                paper=paper_id,
                id=q["question_id"],
                digest=key([doc, query]),
                size=len(texts),
                ranked=ranked,
                expanded=expanded,
                words={
                    str(i): len(texts[i].split())
                    for i in sorted(set(ranked + expanded))
                },
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    for record in predict(papers(parser.parse_args().archive)):
        print(json.dumps(record))
