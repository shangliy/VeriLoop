"""Descriptive seen/unseen breakdown for both frozen Phase 3 predictors."""

import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from tools.recompute_accuracy import stratify  # noqa: E402


def load_csv(paths, digest):
    raw = paths[digest].read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("input hash mismatch")
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))


def summarize(rows):
    paired = [r for r in rows if r["seen"]["total"] and r["unseen"]["total"]]

    def avg(items, key):
        return mean(r[key]["accuracy"] for r in items) if items else None

    return dict(
        tasks=len(rows),
        paired_tasks=len(paired),
        paired_median_all_minus_unseen_pp=median(
            r["all_minus_unseen_pp"] for r in paired
        )
        if paired
        else None,
        paired_macro={k: avg(paired, k) for k in ("all", "seen", "unseen")},
        paired_all_minus_unseen_pp=mean(r["all_minus_unseen_pp"] for r in paired)
        if paired
        else None,
        all_tasks_macro_accuracy=avg(rows, "all"),
        all_tasks_macro_unseen=avg(rows, "unseen")
        if all(r["unseen"]["total"] for r in rows)
        else None,
        rows=rows,
    )


def replay():
    base = HERE.parent / "phase3"
    groups = json.loads((base / "results.json").read_text())["external"]
    paths = {
        h: ROOT / p
        for p, h in json.loads((base / "inputs.json").read_text()).items()
        if p.endswith(".csv")
    }
    previous = json.loads((HERE / "splits.json").read_text())
    results = {}
    for key in ("sci", "spr"):
        originals = {r["id"]: r["original"] for r in previous[key]["rows"]}
        fallback = {r["id"]: r for r in groups[key]["rows"]}
        rows = {"global": [], "token": []}
        for item in groups[key + "_token"]["rows"]:
            name = item["id"]
            original = originals[name]
            hashes = item["inputs"]
            if hashes != fallback[name]["inputs"] or hashes != {
                s: t["sha256"] for s, t in original["splits"].items()
            }:
                raise ValueError(name)
            features = original["features"]

            def inputs(row):
                return tuple(row[f] for f in features)

            training = {inputs(r) for r in load_csv(paths, hashes["train"])}
            test = load_csv(paths, hashes["test"])
            default = fallback[name]["prediction"]
            for kind, rule in (("global", fallback[name]), ("token", item)):
                model = {} if kind == "global" else rule["prediction"]

                def correct(row):
                    first = row.get("token_0") or row["sequence"].split()[0]
                    return model.get(first, default) == row["label"]

                data = stratify((inputs(r) in training, correct(r)) for r in test)
                if (
                    data["seen"]["total"]
                    != original["pairs"]["train_test"]["right_rows_matched"]
                    or f"{data['all']['accuracy']:.6f}" != rule["values"]["test"]
                ):
                    raise ValueError("replay mismatch: " + name)
                rows[kind].append(dict(id=name, **data))
        if len(set(r["id"] for r in rows["token"])) != 20 or len(rows["token"]) != 20:
            raise ValueError("missing or repeated task")
        results[key] = {kind: summarize(items) for kind, items in rows.items()}
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2))
