"""Check every direct classification observation underlying a locked manuscript."""

import csv
from decimal import Decimal, DecimalException

from tools import (
    check_splits,
    evidence_binding as eb,
    recompute_accuracy,
    recompute_metrics,
)

SPEC = "recompute.json"


def enabled(ws):
    path = ws / SPEC
    return path.exists() or path.is_symlink()


def run_key(row, seed):
    return (
        eb.identifier(row["experiment_id"]),
        eb.identifier(seed),
        eb.identifier(row["step"]) if "step" in row else None,
    )


def check(ws, binding):
    eb.require(
        binding and binding["decision"] != "BLOCK", "valid evidence binding required"
    )
    raw = eb.source_path(ws, SPEC).read_bytes()
    spec = eb.parse_json(raw)
    fields = {
        "version",
        "dataset",
        "classes",
        "positive",
        "features",
        "train",
        "val",
        "test",
        "runs",
        "sha256",
    }
    eb.require(
        isinstance(spec, dict)
        and set(spec) == fields
        and type(spec["version"]) is int
        and spec["version"] == 1,
        "invalid recompute.json schema",
    )
    eb.require(
        isinstance(spec["runs"], list)
        and spec["runs"]
        and isinstance(spec["sha256"], dict),
        "missing runs or hashes",
    )
    for field in ("features", "classes"):
        eb.require(
            isinstance(spec[field], list)
            and all(isinstance(s, str) for s in spec[field]),
            f"expected {field} list",
        )
    eb.require("prediction" not in spec["features"], "prediction cannot be a feature")
    hashes = spec["sha256"]
    used = set()

    def read(name):
        data = eb.source_path(ws, name).read_bytes()
        eb.require(
            eb.digest(data) == hashes.get(name), f"missing or changed SHA-256: {name}"
        )
        used.add(name)
        return data

    lock = eb.parse_json(read(eb.LOCK))
    eb.require(hashes[eb.LOCK] == binding["lock_sha256"], "binding changed")
    tables = {s: read(spec[s]) for s in check_splits.SPLITS}
    split = check_splits.audit(tables, spec["features"], "global")
    if split["decision"] == "BLOCK":
        return dict(decision="BLOCK", error="shared sample IDs", splits=split)
    required = {}
    for name, entry in lock["metrics"].items():
        rule = entry["rule"]
        if "inputs" not in entry:
            continue
        eb.require(
            rule["dataset"] == spec["dataset"]
            and rule["split"] == "test"
            and rule["unit"] == "fraction",
            f"{name}: expected matching test fraction",
        )
        for point in entry["inputs"]:
            key = run_key(rule, point["seed"])
            required.setdefault(key, []).append(
                (name, rule["metric"], Decimal(point["value"]))
            )
    runs = []
    for run in spec["runs"]:
        fields = {"experiment_id", "seed", "predictions"}
        eb.require(
            isinstance(run, dict) and set(run) in (fields, fields | {"step"}),
            "invalid run fields",
        )
        key = run_key(run, run["seed"])
        eb.require(key in required, f"duplicate or undeclared run {key}")
        predictions = read(run["predictions"])
        metrics, info = recompute_metrics.compute(
            tables["test"], predictions, spec["classes"], spec["positive"]
        )
        overlap = recompute_accuracy.by_overlap(
            tables["train"], tables["test"], predictions, spec["features"]
        )
        checked = {}
        for name, metric, value in required.pop(key):
            actual = metrics.get(metric)
            eb.require(
                actual is not None,
                f"{name}: unavailable or undefined {metric} for {key}",
            )
            expected = recompute_metrics.render(actual, 12)
            eb.require(
                value == Decimal(expected),
                f"{name}: {metric} for {key} recomputed {expected}, source {value}",
            )
            checked[name] = expected
        runs.append(dict(**run, **info, checked=checked, overlap=overlap))
    eb.require(not required, f"missing prediction runs: {list(required)}")
    eb.require(used == set(hashes), "unused SHA-256 entries")
    return dict(
        decision=split["decision"],
        spec_sha256=eb.digest(raw),
        dataset=spec["dataset"],
        splits=split,
        runs=runs,
    )


def verify(ws, binding):
    try:
        return check(ws.resolve(), binding)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        DecimalException,
        csv.Error,
    ) as exc:
        return dict(decision="BLOCK", error=str(exc))
