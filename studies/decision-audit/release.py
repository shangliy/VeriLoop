"""Screen cross-system signals without using evaluation outcomes to prioritize."""

import csv
import hashlib
import io
import json
import math
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

if __package__:
    from .replay import BUDGETS, FOLDS, load
else:
    from replay import BUDGETS, FOLDS, load

SHA23 = "a2b2f50a9938d42819cadb8666932eea7191de2c22042499f4851c6d278a6622"
EXCLUDED = {"AutoGluon_benchmark", "autosklearn", "mlr3automl"}
RULES = ("peer_errors", "duration", "four_hour", "peer_duration", "random")


def predict(old):
    _, grid = load(old)
    short, long = (grid[b] for b in BUDGETS)
    duration = defaultdict(list)
    for r in csv.DictReader(io.StringIO(old.read_text())):
        if r["constraint"] == BUDGETS[0]:
            value = float(r["duration"])
            if not math.isfinite(value):
                raise ValueError("Invalid duration")
            duration[r["id"], r["framework"]].append(value)
    records = defaultdict(list)
    for task, systems in short.items():
        for f in sorted(set(systems) - EXCLUDED):
            if systems[f]:
                continue
            peers = [g for g in systems if g != f]
            records[f].append(
                dict(
                    task=task,
                    peer_errors=sum(len(systems[g]) for g in peers),
                    duration=max(duration[task, f]),
                    four_hour=len(long[task][f]),
                    peer_duration=math.fsum(x for g in peers for x in duration[task, g])
                    / (FOLDS * len(peers)),
                    random=0,
                )
            )
    return records


def expected(rows, rule, k):
    threshold = sorted((r[rule] for r in rows), reverse=True)[k - 1]
    above = [r for r in rows if r[rule] > threshold]
    tied = [r for r in rows if r[rule] == threshold]
    return sum(r["failure"] for r in above) + Fraction(k - len(above), len(tied)) * sum(
        r["failure"] for r in tied
    )


def evaluate(predictions, new):
    raw = new.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA23:
        raise ValueError("Unexpected 2023 archive")
    outcomes = defaultdict(dict)
    for r in csv.DictReader(io.StringIO(raw.decode())):
        f, t, i = r["framework"], r["id"], int(r["fold"])
        if f not in predictions or r["constraint"] != BUDGETS[0]:
            continue
        bad = not r["result"].strip()
        if (
            i in outcomes[f, t]
            or bad != bool(r["info"].strip())
            or (not bad and not math.isfinite(float(r["result"])))
        ):
            raise ValueError((f, t, i))
        outcomes[f, t][i] = bad
    report = {}
    for f, rows in predictions.items():
        for r in rows:
            flags = outcomes[f, r["task"]]
            if set(flags) != set(range(FOLDS)):
                raise ValueError("incomplete suite")
            r["focal_combined"] = (r["four_hour"], r["duration"])
            r["augmented"] = (r["four_hour"], r["peer_errors"], r["duration"])
            r["failure"] = any(flags.values())
        k = math.ceil(len(rows) / 10)
        report[f] = dict(
            eligible=len(rows),
            quota=k,
            failures=sum(r["failure"] for r in rows),
            **{
                rule: expected(rows, rule, k)
                for rule in (*RULES, "focal_combined", "augmented")
            },
        )
    total = {
        key: sum(r[key] for r in report.values()) for key in next(iter(report.values()))
    }
    best = max(RULES[1:], key=total.get)
    wins = sum(r["peer_errors"] > r[best] for r in report.values())
    return dict(
        systems=report,
        total=total,
        comparator=best,
        wins=wins,
        screen_pass=total["failures"] >= 10
        and total["peer_errors"] - total[best] >= 2
        and wins >= 3,
    )


if __name__ == "__main__":
    data = predict(Path(sys.argv[1]))
    result = evaluate(data, Path(sys.argv[2]))
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print(json.dumps(result, indent=2, default=lambda x: round(float(x), 6)))
