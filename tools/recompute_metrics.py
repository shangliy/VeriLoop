"""Verify named single-label classification metrics against ID-aligned CSVs."""

import argparse
import csv
import hashlib
import io
import itertools
import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

if __package__:
    from .recompute_accuracy import records
else:
    from recompute_accuracy import records


def ratio(n, d):
    return Fraction(n, d) if d else None


def prf(tp, fp, fn):
    return dict(
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
    )


def auc(pairs):
    """Count concordant positive-negative pairs, with half credit for tied scores."""
    negatives = positives = twice = 0
    for _, group in itertools.groupby(sorted(pairs), key=lambda pair: pair[0]):
        counts = Counter(flag for _, flag in group)
        twice += counts[True] * (2 * negatives + counts[False])
        negatives += counts[False]
        positives += counts[True]
    return ratio(twice, 2 * positives * negatives)


def render(value, places):
    if value is None:
        return None
    # Round nonnegative fractions half up without conversion to binary floats.
    scale = 10**places
    n = (2 * value.numerator * scale + value.denominator) // (2 * value.denominator)
    return f"{n // scale}.{n % scale:0{places}d}"


def compute(labels, predictions, classes, positive=None):
    if (
        len(set(classes)) != len(classes)
        or len(classes) < 2
        or any(not k or k.strip() != k for k in classes)
    ):
        raise ValueError("declare distinct class names")
    if positive is not None and (len(classes) != 2 or positive not in classes):
        raise ValueError("positive class must be one of two declared classes")
    if labels == predictions:
        raise ValueError("expected separate labels and predictions")
    truth = records(labels, "label")
    guesses = records(predictions, "prediction")
    if truth.keys() != guesses.keys():
        raise ValueError("test and prediction IDs differ")
    if (set(truth.values()) | set(guesses.values())) - set(classes):
        raise ValueError("undeclared class")
    counts = Counter((y, guesses[i]) for i, y in truth.items())
    actual = Counter(truth.values())
    predicted = Counter(guesses.values())
    correct = sum(counts[k, k] for k in classes)
    errors = len(truth) - correct
    per_class = {
        k: prf(counts[k, k], predicted[k] - counts[k, k], actual[k] - counts[k, k])
        for k in classes
    }
    metrics = {"accuracy": Fraction(correct, len(truth))}
    for name, micro in prf(correct, errors, errors).items():
        metrics[name + "_micro"] = micro
        values = [per_class[k][name] for k in classes]
        metrics[name + "_macro"] = None if None in values else sum(values) / len(values)
        if positive is not None:
            metrics[name + "_binary"] = per_class[positive][name]
    header = next(csv.reader(io.StringIO(predictions.decode("utf-8-sig"))))
    score_column = f"score_{positive}" if positive is not None else None
    if score_column in header:
        scores = records(predictions, score_column)
        pairs = []
        for key, text in scores.items():
            try:
                value = Decimal(text)
            except InvalidOperation as exc:
                raise ValueError("invalid ranking score") from exc
            if not value.is_finite():
                raise ValueError("nonfinite ranking score")
            pairs.append((value, truth[key] == positive))
        metrics["auroc"] = auc(pairs)
    return metrics, dict(
        classes=classes,
        positive=positive,
        total=len(truth),
        score_column=score_column if score_column in header else None,
        confusion_matrix=[[counts[y, p] for p in classes] for y in classes],
        per_class={
            k: {name: render(v, 12) for name, v in row.items()}
            for k, row in per_class.items()
        },
        labels_sha256=hashlib.sha256(labels).hexdigest(),
        predictions_sha256=hashlib.sha256(predictions).hexdigest(),
    )


def verify(labels, predictions, classes, positive, claims):
    metrics, report = compute(labels, predictions, classes, positive)
    checks = {}
    for claim in claims:
        key, _, literal = claim.partition("=")
        if key in checks or not re.fullmatch(r"(?:0\.[0-9]{1,12}|1\.0{1,12})", literal):
            raise ValueError(
                "expected distinct metric=fraction claims with 1–12 decimal places"
            )
        if key not in metrics:
            raise ValueError(
                f"unavailable metric {key}, check averaging, --positive and score column"
            )
        value = render(metrics[key], len(literal) - 2)
        checks[key] = dict(claimed=literal, actual=value, matched=value == literal)
    decision = (
        "COMPUTED"
        if not checks
        else "PASS"
        if all(r["matched"] for r in checks.values())
        else "BLOCK"
    )
    return dict(
        **report,
        metrics={k: render(v, 12) for k, v in metrics.items()},
        checks=checks,
        decision=decision,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument(
        "--classes",
        nargs="+",
        required=True,
        help="matrix order, rows true and columns predicted",
    )
    parser.add_argument(
        "--positive", help="binary positive label, AUROC uses score_<label>"
    )
    parser.add_argument(
        "--claim", action="append", default=[], help="repeatable, e.g. f1_macro=0.875"
    )
    parser.add_argument("--labels-sha256")
    args = parser.parse_args()
    try:
        labels = args.labels.read_bytes()
        if (
            args.labels_sha256 is not None
            and hashlib.sha256(labels).hexdigest() != args.labels_sha256
        ):
            raise ValueError("unexpected test label digest")
        result = verify(
            labels,
            args.predictions.read_bytes(),
            args.classes,
            args.positive,
            args.claim,
        )
    except (OSError, ValueError, csv.Error) as exc:
        result = dict(decision="BLOCK", error=str(exc))
    print(json.dumps(result, indent=2))
    return 2 if result["decision"] == "BLOCK" else 0


if __name__ == "__main__":
    raise SystemExit(main())
