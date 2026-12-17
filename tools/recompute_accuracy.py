"""Check a fixed-point test accuracy against separate test labels and predictions."""

import argparse
import csv
import hashlib
import io
import json
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from pathlib import Path


def records(raw, field):
    reader = csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
    )
    header = reader.fieldnames or []
    if len(header) != len(set(header)) or not {"id", field} <= set(header):
        raise ValueError(f"expected unique columns including id and {field}")
    result = {}
    for row in reader:
        key, value = row["id"], row[field]
        if (
            None in row
            or None in row.values()
            or any(not s or s.strip() != s for s in (key, value))
        ):
            raise ValueError(f"invalid {field} row at line {reader.line_num}")
        if key in result:
            raise ValueError(f"duplicate id in {field} at line {reader.line_num}")
        result[key] = value
    if not result:
        raise ValueError(f"empty {field} file")
    return result


def verify(labels, predictions, claimed, labels_sha256=None):
    """Use exact string class IDs and round once at the claimed precision."""
    if not re.fullmatch(r"(?:0\.[0-9]{1,12}|1\.0{1,12})", claimed):
        raise ValueError("claimed accuracy must be a fraction with 1–12 decimal places")
    digest = hashlib.sha256(labels).hexdigest()
    if labels_sha256 is not None and digest != labels_sha256:
        raise ValueError("unexpected test label digest")
    if labels == predictions:
        raise ValueError("expected independent files")
    truth = records(labels, "label")
    guesses = records(predictions, "prediction")
    if truth.keys() != guesses.keys():
        raise ValueError(
            f"ID mismatch: missing={len(truth.keys() - guesses.keys())}, extra={len(guesses.keys() - truth.keys())}"
        )
    correct = sum(guesses[key] == label for key, label in truth.items())
    with localcontext() as ctx:
        ctx.prec = 50
        actual = (Decimal(correct) / len(truth)).quantize(
            Decimal(claimed), rounding=ROUND_HALF_UP
        )
    return dict(
        decision="PASS" if actual == Decimal(claimed) else "BLOCK",
        correct=correct,
        total=len(truth),
        accuracy=str(actual),
        claimed=claimed,
        labels_sha256=digest,
        predictions_sha256=hashlib.sha256(predictions).hexdigest(),
    )


def stratify(observations):
    """Summarize (seen in train, correct) flags. Each test record counts once."""
    totals = {"seen": [0, 0], "unseen": [0, 0], "all": [0, 0]}
    for seen, correct in observations:
        for key in ("seen" if seen else "unseen", "all"):
            totals[key][0] += int(correct)
            totals[key][1] += 1
    if not totals["all"][1]:
        raise ValueError("empty test set")
    rates = {k: Fraction(c, n) if n else None for k, (c, n) in totals.items()}
    result = {
        k: dict(correct=c, total=n, accuracy=float(rates[k]) if n else None)
        for k, (c, n) in totals.items()
    }
    for key in ("seen", "all"):
        result[key + "_minus_unseen_pp"] = (
            float(100 * (rates[key] - rates["unseen"]))
            if rates[key] is not None and rates["unseen"] is not None
            else None
        )
    return result


def by_overlap(train, labels, predictions, features):
    if (
        not features
        or len(set(features)) != len(features)
        or set(features) & {"id", "label", "prediction"}
    ):
        raise ValueError(
            "select unique feature columns excluding id, label and prediction"
        )

    def rows(raw):
        reader = csv.DictReader(
            io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
        header = reader.fieldnames or []
        if len(set(header)) != len(header) or not set(features) <= set(header):
            raise ValueError("missing or ambiguous feature column")
        for row in reader:
            if (
                None in row
                or None in row.values()
                or any(not row[k].strip() for k in features)
            ):
                raise ValueError("invalid feature record")
            yield row, tuple(row[k] for k in features)

    inputs = {x for _, x in rows(train)}
    if not inputs:
        raise ValueError("empty train set")
    truth = records(labels, "label")
    guesses = records(predictions, "prediction")
    if truth.keys() != guesses.keys():
        raise ValueError("test and prediction IDs differ")
    return dict(
        features=features,
        train_sha256=hashlib.sha256(train).hexdigest(),
        **stratify(
            (x in inputs, guesses[row["id"]] == row["label"]) for row, x in rows(labels)
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--labels", required=True, type=Path, help="test CSV with id,label"
    )
    parser.add_argument(
        "--predictions", required=True, type=Path, help="CSV with id,prediction"
    )
    parser.add_argument(
        "--claimed", required=True, help="reported fraction, e.g. 0.900"
    )
    parser.add_argument("--labels-sha256", help="trusted SHA-256 of original test CSV")
    parser.add_argument(
        "--train", type=Path, help="optional training CSV for overlap analysis"
    )
    parser.add_argument(
        "--features", nargs="+", help="columns defining an exact input match"
    )
    args = parser.parse_args()
    if bool(args.train) != bool(args.features):
        parser.error("--train and --features must be used together")
    try:
        labels = args.labels.read_bytes()
        predictions = args.predictions.read_bytes()
        result = verify(
            labels,
            predictions,
            args.claimed,
            args.labels_sha256,
        )
        if args.train:
            result["overlap"] = by_overlap(
                args.train.read_bytes(), labels, predictions, args.features
            )
    except (OSError, ValueError, csv.Error) as exc:
        result = dict(decision="BLOCK", error=str(exc))
    print(json.dumps(result))
    return 0 if result["decision"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
