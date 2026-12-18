"""Join the frozen receipt to the external labels and compute separate referral rates."""

import argparse
from collections import Counter, defaultdict
import re
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from tools.evidence_ledger import _unique_json_pairs  # noqa: E402
from eval.phase10.predict import DATA, MODEL, key, pair, read_table, screen, sha  # noqa: E402

CLASSES = ("correct", "incorrect", "unrelated")
METHODS = ("wording", "nli", "union")


def read_receipt(path):
    header, *rows = (
        json.loads(line, object_pairs_hook=_unique_json_pairs)
        for line in path.read_text().splitlines()
    )
    if header.get("data") != DATA or header.get("model") != MODEL:
        raise ValueError("wrong data or model")
    predictions = {}
    for r in rows:
        k = r["key"]
        if (
            not isinstance(k, str)
            or not re.fullmatch("[0-9a-f]{64}", k)
            or k in predictions
            or type(r["rule"]) is not bool
            or type(r["length"]) is not int
            or r["length"] < 1
            or len(r["logits"]) != 3
            or any(type(x) is not float or not math.isfinite(x) for x in r["logits"])
        ):
            raise ValueError("invalid or duplicate prediction")
        predictions[k] = r
    return predictions


def decide(row):
    logits = row["logits"]
    nli = logits.index(max(logits)) != 1
    return dict(wording=row["rule"], nli=nli, union=row["rule"] or nli)


def join(rows, predictions):
    if {key(pair(r)) for r in rows} != predictions.keys():
        raise ValueError("predictions do not cover exactly the expected inputs")
    joined = []
    for r in rows:
        source, claim = pair(r)
        k = key((source, claim))
        pred = predictions[k]
        if pred["rule"] != screen(source, claim):
            raise ValueError("source audit result changed")
        label = r["Label"].strip().lower()
        if label not in CLASSES:
            raise ValueError("unknown class")
        joined.append(dict(key=k, source=sha(source.encode()), label=label))
    return joined


def paired(joined, predictions):
    """Restrict to unambiguous one-to-one source matches, independent of input order."""
    sources = defaultdict(lambda: defaultdict(list))
    for r in joined:
        sources[r["source"]][r["label"]].append(r["key"])
    counts = {method: Counter() for method in METHODS}
    n = 0
    for groups in sources.values():
        if len(groups["correct"]) != 1 or len(groups["incorrect"]) != 1:
            continue
        n += 1
        original, distorted = [
            decide(predictions[groups[label][0]]) for label in ("correct", "incorrect")
        ]
        for m in METHODS:
            cell = {
                (False, False): "neither",
                (True, True): "both",
                (False, True): "distorted_only",
                (True, False): "correct_only",
            }[original[m], distorted[m]]
            counts[m][cell] += 1
    return dict(
        pairs=n,
        methods={
            m: {
                cell: counts[m][cell]
                for cell in ("distorted_only", "correct_only", "both", "neither")
            }
            for m in METHODS
        },
    )


def summarize(joined, predictions):
    if {r["key"] for r in joined} != predictions.keys():
        raise ValueError("missing or unused predictions")
    if set(r["label"] for r in joined) != set(CLASSES):
        raise ValueError("invalid classes")
    results = {}
    for label in CLASSES:
        subset = [r for r in joined if r["label"] == label]
        by_source = defaultdict(list)
        truncated = 0
        for r in subset:
            pred = predictions[r["key"]]
            truncated += pred["length"] > 512
            by_source[r["source"]].append(decide(pred))
        metrics = {}
        for m in METHODS:
            hits = [sum(v[m] for v in vs) for vs in by_source.values()]
            avg = math.fsum(
                h / len(vs) for h, vs in zip(hits, by_source.values(), strict=True)
            ) / len(hits)
            metrics[m] = dict(
                referred=sum(hits),
                row_rate=round(sum(hits) / len(subset), 8),
                source_rate=round(avg, 8),
            )
        results[label] = dict(
            rows=len(subset),
            sources=len(by_source),
            max_rows_per_source=max(map(len, by_source.values())),
            truncated=truncated,
            methods=metrics,
        )
    return dict(
        rows=len(joined),
        unique_pairs=len(predictions),
        sources=len({r["source"] for r in joined}),
        paired=paired(joined, predictions),
        classes=results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("--receipt", type=Path, default=HERE / "predictions.jsonl")
    p.add_argument("--save-index", type=Path)
    a = p.parse_args()
    predictions = read_receipt(a.receipt)
    joined = join(read_table(a.data), predictions)
    report = summarize(joined, predictions)
    if a.save_index:
        with a.save_index.open("x") as stream:
            for row in joined:
                print(json.dumps(row), file=stream)
    print(json.dumps(report, indent=2))
