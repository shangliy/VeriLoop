"""Offline replay of a single backup choice. No runs or scores are imputed."""

import csv
import hashlib
import io
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

SHA = "3d48f5b8ffa836c34fd9741d970ab64704f945bdbe957b053577a1bd9ff4725c"
BUDGETS = ("1h8c_gp3", "4h8c_gp3")
EXCLUDE = {"constantpredictor", "RandomForest", "TunedRandomForest", "autosklearn2"}
FOLDS = 10


def load(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Unexpected AMLB release")
    seen = set()
    errors = 0
    runs = defaultdict(dict)
    names = set()
    for row in csv.DictReader(io.StringIO(raw.decode())):
        name, budget, task, fold = (
            row["framework"],
            row["constraint"],
            row["id"],
            int(row["fold"]),
        )
        key = (name, budget, task, fold)
        if key in seen or budget not in BUDGETS or fold not in range(FOLDS):
            raise ValueError(key)
        seen.add(key)
        failed = not row["result"].strip()
        if failed != bool(row["info"].strip()) or (
            not failed and not math.isfinite(float(row["result"]))
        ):
            raise ValueError(key)
        errors += failed
        if name not in EXCLUDE:
            names.add(name)
            runs[task][name, budget, fold] = failed
    if len(names) != 9 or len(runs) != 104:
        raise ValueError("inconsistent archive dimensions")
    excluded = sorted(
        t for t, r in runs.items() if len(r) != len(names) * len(BUDGETS) * FOLDS
    )
    grids = {
        b: {
            t: {n: {i for i in range(FOLDS) if r[n, b, i]} for n in sorted(names)}
            for t, r in sorted(runs.items())
            if t not in excluded
        }
        for b in BUDGETS
    }
    return dict(records=len(seen), errors=errors, excluded=excluded), grids


def replay(tasks):
    names = sorted(next(iter(tasks.values())))
    if len(tasks) < 2 or len(names) < 2:
        raise ValueError("insufficient grid")
    total = Counter()
    joint = Counter()
    for grid in tasks.values():
        for p in names:
            total[p] += len(grid[p])
            for q in names:
                joint[p, q] += len(grid[p] & grid[q])
    rows = []
    for task, held in tasks.items():
        # Subtract all ten folds before selecting either backup.
        train = {n: total[n] - len(held[n]) for n in names}
        for p in names:
            candidates = [q for q in names if q != p]
            base = min(candidates, key=lambda q: (train[q], q))
            co = {q: joint[p, q] - len(held[p] & held[q]) for q in candidates}
            alt = min(candidates, key=lambda q: (co[q], train[q], q))
            hard = min(
                candidates,
                key=lambda q: (
                    sum(
                        joint[q, other] - len(held[q] & held[other])
                        for other in candidates
                        if other != q
                    ),
                    train[q],
                    q,
                ),
            )
            a = held[p] & held[base]
            b = held[p] & held[alt]
            rows.append(
                dict(
                    task=task,
                    primary=p,
                    base=base,
                    hard=hard,
                    hard_misses=len(held[p] & held[hard]),
                    alt=alt,
                    failed=len(held[p]),
                    base_misses=len(a),
                    alt_misses=len(b),
                    wins=len(a - b),
                    losses=len(b - a),
                    pooled=len(held[p]) * train[base] / ((len(tasks) - 1) * FOLDS),
                    within=len(held[p]) * len(held[base]) / FOLDS,
                )
            )

    def summed(k):
        return sum(r[k] for r in rows)

    delta = Counter()
    for r in rows:
        delta[r["task"]] += r["wins"] - r["losses"]
    for other in ("base", "hard"):
        diff = Counter()
        for r in rows:
            diff[r["task"]] += r[other + "_misses"] - r["alt_misses"]
        worst = sum(diff.values()) - max(diff.values())
        if other == "base":
            base_min = worst
        else:
            hard_min = worst
    failed = summed("failed")
    result = {
        k: summed(k) for k in ("failed", "base_misses", "alt_misses", "wins", "losses")
    }
    result.update(
        tasks=len(tasks),
        hard_misses=summed("hard_misses"),
        min_drop_one_vs_base=base_min,
        min_drop_one_vs_hard=hard_min,
        jobs=len(rows) * FOLDS,
        switched=sum(r["failed"] for r in rows if r["base"] != r["alt"]),
        net_positive_tasks=sum(x > 0 for x in delta.values()),
        net_negative_tasks=sum(x < 0 for x in delta.values()),
        recovery_gain_pp=round(100 * (summed("wins") - summed("losses")) / failed, 6)
        if failed
        else None,
        expected_base_misses_pooled=round(summed("pooled"), 3),
        expected_base_misses_within_task=round(summed("within"), 3),
        marginal_failures=dict(total),
    )
    return result, rows


def run(path):
    result, grids = load(path)
    details = {}
    for b, grid in grids.items():
        result[b], details[b] = replay(grid)
    a, b = (result[k] for k in BUDGETS)
    result["screen_pass"] = bool(
        a["net_positive_tasks"] >= 5
        and min(a["min_drop_one_vs_base"], a["min_drop_one_vs_hard"]) > 0
        and a["recovery_gain_pp"] >= 2
        and b["wins"] > b["losses"]
    )
    return result, details


if __name__ == "__main__":
    result, details = run(Path(sys.argv[1]))
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(details, separators=(",", ":")) + "\n")
    print(json.dumps(result, indent=2))
