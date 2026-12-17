"""Replay first-token decisions. Derive a separate training-frequency ranking score."""

import csv
import io
import json
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from eval.phase4.generalization import load_csv  # noqa: E402
from tools.recompute_metrics import render, verify  # noqa: E402


def table(header, rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue().encode()


def first(row):
    return row.get("token_0") or row["sequence"].split()[0]


def datasets():
    base = HERE.parent / "phase3"
    groups = json.loads((base / "results.json").read_text())["external"]
    paths = {
        h: ROOT / p
        for p, h in json.loads((base / "inputs.json").read_text()).items()
        if p.endswith(".csv")
    }
    for suite in ("sci", "spr"):
        fallback = {r["id"]: r["prediction"] for r in groups[suite]["rows"]}
        for item in groups[suite + "_token"]["rows"]:
            train = load_csv(paths, item["inputs"]["train"])
            test = load_csv(paths, item["inputs"]["test"])
            counts = defaultdict(Counter)
            for row in train:
                counts[first(row)][row["label"]] += 1
            prior = Counter(r["label"] for r in train)
            labels = []
            preds = []
            for i, row in enumerate(test):
                key = row.get("id", str(i))
                token = first(row)
                dist = counts.get(token, prior)
                score = render(Fraction(dist["1"], sum(dist.values())), 12)
                guess = item["prediction"].get(token, fallback[item["id"]])
                labels.append((key, row["label"]))
                preds.append((key, guess, score))
            yield (
                suite,
                item,
                table(["id", "label"], labels),
                table(["id", "prediction", "score_1"], reversed(preds)),
            )


def replay():
    out = {"sci": [], "spr": []}
    for suite, item, labels, preds in datasets():
        result = verify(
            labels, preds, ["0", "1"], "1", ["accuracy=" + item["values"]["test"]]
        )
        if result["decision"] != "PASS":
            raise ValueError(item["id"])
        out[suite].append(dict(id=item["id"], **result))
    return out


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2))
