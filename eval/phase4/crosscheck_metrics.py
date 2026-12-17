"""Optional external reference check. Requires scikit-learn."""

import csv
import io
import json
import math
import sys
from collections import Counter
from pathlib import Path

import sklearn
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from eval.phase4.classification import datasets  # noqa: E402
from tools.recompute_metrics import verify  # noqa: E402


def crosscheck():
    counts = Counter()
    for suite, item, labels, preds in datasets():
        truth = {
            r["id"]: int(r["label"])
            for r in csv.DictReader(io.StringIO(labels.decode()))
        }
        rows = list(csv.DictReader(io.StringIO(preds.decode())))
        y = [truth[r["id"]] for r in rows]
        guess = [int(r["prediction"]) for r in rows]
        scores = [float(r["score_1"]) for r in rows]
        expected = dict(
            accuracy=accuracy_score(y, guess), auroc=roc_auc_score(y, scores)
        )
        for avg in ("binary", "macro", "micro"):
            values = precision_recall_fscore_support(
                y, guess, average=avg, pos_label=1, zero_division=float("nan")
            )
            for name, value in zip(("precision", "recall", "f1"), values):
                expected[name + "_" + avg] = value
        actual = verify(labels, preds, ["0", "1"], "1", [])
        if (
            confusion_matrix(y, guess, labels=[0, 1]).tolist()
            != actual["confusion_matrix"]
        ):
            raise ValueError(item["id"])
        for key, value in expected.items():
            # sklearn omits undefined classes in a nan-aware macro mean.
            # Our contract withholds the entire macro value in that case.
            if actual["metrics"][key] is None:
                if key.endswith("_macro"):
                    idx = ("precision", "recall", "f1").index(key.split("_")[0])
                    by_class = precision_recall_fscore_support(
                        y,
                        guess,
                        average=None,
                        labels=[0, 1],
                        zero_division=float("nan"),
                    )[idx]
                    if any(math.isnan(x) for x in by_class):
                        counts["undefined_macro_checks"] += 1
                        continue
                raise ValueError((item["id"], key))
            counts["numeric_checks"] += 1
            if not abs(float(actual["metrics"][key]) - value) < 1e-12:
                raise ValueError((item["id"], key))
        swapped = verify(
            labels, preds, ["0", "1"], "1", [f"f1_macro={expected['f1_micro']:.6f}"]
        )
        counts[suite + "_tasks"] += 1
        counts["scalar_checks"] += len(expected)
        counts["matrix_checks"] += 1
        counts["micro_as_macro_blocked"] += swapped["decision"] == "BLOCK"
    if counts["sci_tasks"] != 20 or counts["spr_tasks"] != 20:
        raise ValueError("incomplete replay")
    return dict(sklearn=sklearn.__version__, **counts)


if __name__ == "__main__":
    print(json.dumps(crosscheck(), indent=2))
