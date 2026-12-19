"""Exchange a frozen lit-search result set with ASReview LAB. Labels are never inferred."""

import argparse
import csv
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path

FIELDS = ("vl_id", "title", "abstract", "authors", "year", "doi", "url")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def records(data):
    doc = json.loads(data)
    if not isinstance(doc, dict):
        raise ValueError("expected a search object")
    rows = doc["results"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected nonempty lit-search results")
    pool = {}
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("expected a paper object")
        authors = row.get("authors") or ""
        item = {k: str(row.get(k) or "").strip() for k in FIELDS[1:]}
        if isinstance(authors, list):
            item["authors"] = "; ".join(authors)
        if not isinstance(row.get("title"), str) or not item["title"]:
            raise ValueError("missing title")
        if not item["url"] and row.get("arxiv_id"):
            item["url"] = "https://arxiv.org/abs/" + str(row["arxiv_id"])
        for k in ("title", "doi", "url"):
            val = " ".join(item[k].casefold().split())
            if val and (k, val) in seen:
                raise ValueError(f"duplicate {k}, resolve before screening: {val}")
            seen.add((k, val))
        key = "vl-" + sha(json.dumps(item, sort_keys=True).encode())[:24]
        pool[key] = dict(vl_id=key, **item)
    return pool, doc.get("source_errors", {})


def prepare(pool):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(pool.values())
    return out.getvalue().encode()


def labels(data, pool):
    reader = csv.DictReader(
        io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True
    )
    header = reader.fieldnames or []
    if not {"vl_id", "title", "asreview_label"} <= set(header) or len(header) != len(
        set(header)
    ):
        raise ValueError("need unique vl_id, title, asreview_label columns")
    seen = set()
    decisions = {}
    for row in reader:
        key = row["vl_id"]
        if None in row or None in row.values() or key not in pool or key in seen:
            raise ValueError(f"unknown, duplicate or malformed record: {key}")
        seen.add(key)
        for field in ("title", "abstract", "doi", "url"):
            if field in row and row[field].strip() != pool[key][field]:
                raise ValueError(f"changed {field} for {key}")
        label = row["asreview_label"].strip()
        if not label:
            continue
        if label not in ("0", "1", "0.0", "1.0"):
            raise ValueError(f"invalid asreview_label for {key}")
        decisions[key] = dict(
            label=int(label[0]),
            note=row.get("asreview_note", ""),
            time=row.get("asreview_time", ""),
            reviewer=row.get("asreview_user_name", ""),
        )
    return decisions


def prioritize(pool, decisions):
    if {d["label"] for d in decisions.values()} != {0, 1}:
        raise ValueError("ranking requires positive and negative seeds")
    # ASReview 3.2 imports synergy_dataset, which creates a cache in cwd.
    # Only this CLI invokes the optional engine. Keep its cache out of the study.
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as scratch:
        try:
            os.chdir(scratch)
            return _rank(pool, decisions)
        finally:
            os.chdir(cwd)


def _rank(pool, decisions):
    import asreview
    import pandas as pd
    import numpy as np
    from asreview.models.classifiers import NaiveBayes
    from asreview.models.feature_extractors import Tfidf
    from asreview.models.queriers import Max

    ids = list(pool)
    obs = [i for i, k in enumerate(ids) if k in decisions]
    cycle = asreview.ActiveLearningCycle(
        querier=Max(), classifier=NaiveBayes(), feature_extractor=Tfidf()
    )
    x = cycle.transform(pd.DataFrame(list(pool.values()))[["title", "abstract"]])
    cycle.fit(x[obs], np.array([decisions[ids[i]]["label"] for i in obs]))
    order = [ids[i] for i in cycle.rank(x) if ids[i] not in decisions]
    if sorted(order) != sorted(set(ids) - decisions.keys()):
        raise ValueError("ranking changed the candidate set")
    return order, dict(
        version=asreview.__version__, features="tfidf", classifier="nb", querier="max"
    )


def reconcile(data, lab, protocol, origin, rank=False):
    if not protocol.strip() or origin not in ("ai", "human", "mixed", "unknown"):
        raise ValueError("provide a screening protocol and label origin")
    pool, errors = records(data)
    try:
        decisions = labels(lab, pool)
    except csv.Error as exc:
        raise ValueError(f"malformed label CSV: {exc}") from exc
    pending = [k for k in pool if k not in decisions]
    backend = None
    if rank and pending:
        pending, backend = prioritize(pool, decisions)
    positive = sum(x["label"] for x in decisions.values())
    return dict(
        schema="veriloop-screen/v1",
        input_sha256=dict(search=sha(data), labels=sha(lab), protocol=sha(protocol)),
        origin=origin,
        source_errors=errors,
        counts=dict(
            total=len(pool),
            relevant=positive,
            irrelevant=len(decisions) - positive,
            pending=len(pending),
        ),
        decisions=decisions,
        queue=[
            dict(vl_id=k, title=pool[k]["title"], url=pool[k]["url"]) for k in pending
        ],
        asreview=backend,
        scope="Screening only. Pending records have no decision. No full-text inclusion or independent reviewer is implied.",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    subs = ap.add_subparsers(dest="action", required=True)
    export = subs.add_parser("prepare")
    review = subs.add_parser("reconcile")
    for cmd in (export, review):
        cmd.add_argument("search", type=Path)
        cmd.add_argument("--out", required=True, type=Path)
    review.add_argument("--labels", type=Path, required=True)
    review.add_argument("--protocol", type=Path, required=True)
    review.add_argument(
        "--origin", choices=["ai", "human", "mixed", "unknown"], required=True
    )
    review.add_argument(
        "--rank",
        action="store_true",
        help="Use the optional ASReview Python package to order pending records",
    )
    args = ap.parse_args()
    try:
        data = args.search.read_bytes()
        if args.action == "prepare":
            pool, errors = records(data)
            payload = prepare(pool)
            summary = dict(total=len(pool), source_errors=errors)
        else:
            doc = reconcile(
                data,
                args.labels.read_bytes(),
                args.protocol.read_bytes(),
                args.origin,
                args.rank,
            )
            payload = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode()
            summary = dict(
                **doc["counts"],
                asreview=doc["asreview"],
                source_errors=doc["source_errors"],
            )
        with args.out.open("xb") as f:
            f.write(payload)
        print(json.dumps(summary, ensure_ascii=False))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        csv.Error,
        ImportError,
    ) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
