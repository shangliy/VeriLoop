"""SciFact development replay. Only claim, full abstract and indexed rationale text reach screens."""

import argparse
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase10.predict import key, sha, clean, screen  # noqa: E402
from tools.source_triage import wording, classify  # noqa: E402

ARCHIVE = "11c621288d41ac144d29b13b0f8503b3820b7d6e8b1f6ff24dff335c196d76be"


def cases(path):
    if sha(path.read_bytes()) != ARCHIVE:
        raise ValueError("unexpected SciFact archive")
    with tarfile.open(path) as f:
        docs = {
            r["doc_id"]: r["abstract"]
            for r in map(json.loads, f.extractfile("data/corpus.jsonl"))
        }
        claims = list(map(json.loads, f.extractfile("data/claims_dev.jsonl")))
    if len(docs) != 5183 or len(claims) != 300:
        raise ValueError("unexpected archive contents")
    for row in claims:
        for doc, groups in row["evidence"].items():
            abstract = docs[int(doc)]
            indexes = sorted({i for g in groups for i in g["sentences"]})
            if not indexes or min(indexes) < 0 or max(indexes) >= len(abstract):
                raise ValueError("invalid evidence indexes")
            yield (
                (row["id"], int(doc)),
                clean(row["claim"]),
                clean(" ".join(abstract)),
                clean(" ".join(abstract[i] for i in indexes)),
                groups,
            )


def inputs(path):
    records = []
    for ids, claim, source, rationale, _ in cases(path):
        records.append(
            (
                dict(
                    ids=ids,
                    input_sha256=key([source, rationale, claim]),
                    baseline=screen(source, claim),
                    candidate=wording(source, claim),
                ),
                (rationale, claim),
            )
        )
    if len(records) != 209 or len({r["ids"] for r, _ in records}) != 209:
        raise ValueError("unexpected pair count")
    return records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "model", "out"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    data = inputs(args.archive)
    results = classify(args.model, [pair for _, pair in data])
    with args.out.open("x") as f:
        for (row, _), nli in zip(data, results, strict=True):
            print(json.dumps(dict(**row, nli=nli)), file=f)
