"""Predict before loading SciFact training annotations for scoring."""

import argparse
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase10.predict import clean, key, sha, screen  # noqa: E402
from eval.phase11.predict import ARCHIVE  # noqa: E402
from tools.evidence_sentences import locate, excerpt  # noqa: E402
from tools.source_triage import classify  # noqa: E402

SAMPLE = 64


def load(archive):
    if sha(archive.read_bytes()) != ARCHIVE:
        raise ValueError("wrong data release")
    with tarfile.open(archive) as f:

        def rows(name):
            return list(map(json.loads, f.extractfile(f"data/{name}.jsonl")))

        docs = {r["doc_id"]: list(map(clean, r["abstract"])) for r in rows("corpus")}
        dev = rows("claims_dev")
        train = rows("claims_train")
    used_docs = {int(d) for r in dev for d in [*r["evidence"], *r["cited_doc_ids"]]}
    used_text = {" ".join(docs[d]).casefold() for d in used_docs}
    used_claims = {clean(r["claim"]).casefold() for r in dev}
    used_ids = {r["id"] for r in dev}
    skipped = 0
    records = []
    for r in train:
        claim = clean(r["claim"])
        for d in r["evidence"]:
            doc = int(d)
            sentences = docs[doc]
            if (
                doc in used_docs
                or " ".join(sentences).casefold() in used_text
                or r["id"] in used_ids
                or claim.casefold() in used_claims
            ):
                skipped += 1
                continue
            records.append(([r["id"], doc], claim, sentences))
    if len(records) + skipped != 564 or len({tuple(r[0]) for r in records}) != len(
        records
    ):
        raise ValueError("unexpected training pairs")
    return sorted(records, key=lambda row: key(["phase12", *row[0]]))


def inputs(archive):
    rows = []
    requests = {}
    claims = set()
    docs = set()
    for ids, claim, sentences in load(archive):
        ranked = locate(sentences, claim)
        abstract = " ".join(sentences)
        select = (
            len(docs) < SAMPLE
            and claim.casefold() not in claims
            and abstract.casefold() not in docs
        )
        if select:
            claims.add(claim.casefold())
            docs.add(abstract.casefold())
        row = dict(
            ids=ids,
            input_sha256=key([claim, sentences]),
            sentences=len(sentences),
            ranked=ranked,
            selected=select,
            full=screen(abstract, claim),
            arms={},
        )
        for name, indices in (("single", ranked[:1]), ("three", ranked)):
            text = excerpt(sentences, indices)
            row["arms"][name] = dict(
                words=len(text.split()), review=screen(text, claim) if indices else True
            )
            if select and indices:
                requests.setdefault((text, claim), []).append((len(rows), name))
        rows.append(row)
    if len(docs) != SAMPLE:
        raise ValueError("incomplete sample")
    return rows, requests


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "model", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    rows, requests = inputs(args.archive)
    votes = classify(args.model, list(requests))
    for links, v in zip(requests.values(), votes, strict=True):
        for i, name in links:
            rows[i]["arms"][name]["nli"] = v
    with args.output.open("x") as f:
        for r in rows:
            print(json.dumps(r), file=f)
