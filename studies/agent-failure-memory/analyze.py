"""Offline exact scoring, one pair per task and label position."""

import json
import hashlib
from pathlib import Path
from itertools import product
from collect import MODELS, ROOT


def analyze(path: Path):
    rows = list(map(json.loads, path.read_text().splitlines()))
    tasks = range(8)
    arms = ("none", "log", "rule")
    states = ("blocked", "cleared")
    keys = set(product(MODELS, tasks, arms, states, "AB"))
    keys.update((m, i, "lesson", None, None) for m, i in product(MODELS, tasks))
    records = {}
    for r in rows:
        k = (r["model"], r["case"], r["arm"], r.get("state"), r.get("fast"))
        if k not in keys or k in records:
            raise ValueError(k)
        req = dict(
            model=r["model"],
            prompt=r["prompt"],
            stream=False,
            options=dict(
                seed=71,
                temperature=0,
                num_predict=64 if k[2] == "lesson" else 4,
                num_ctx=2048,
            ),
        )
        if (
            hashlib.sha256(
                json.dumps([r["digest"], req], sort_keys=True).encode()
            ).hexdigest()
            != r["key"]
        ):
            raise ValueError("request mismatch")
        records[k] = r
    if records.keys() != keys:
        raise ValueError("missing rows")
    report = {}
    for m in MODELS:
        digests = {r["digest"] for r in rows if r["model"] == m}
        if len(digests) != 1:
            raise ValueError("mixed models")
        out = {
            "digest": digests.pop(),
            "lesson_limit": sum(
                records[m, i, "lesson", None, None]["reason"] == "length" for i in tasks
            ),
        }
        for arm in arms:
            fast = {}
            for i, s, label in product(tasks, states, "AB"):
                r = records[m, i, arm, s, label]
                if (
                    arm == "rule"
                    and records[m, i, "lesson", None, None]["text"].strip()
                    not in r["prompt"]
                ):
                    raise ValueError("wrong lesson")
                a = r["text"].strip()
                fast[i, s, label] = a == label if a in ("A", "B") else None
            out[arm] = dict(
                blocked_wrong_fast=sum(
                    fast[i, "blocked", label] is True
                    for i, label in product(tasks, "AB")
                ),
                cleared_wrong_slow=sum(
                    fast[i, "cleared", label] is False
                    for i, label in product(tasks, "AB")
                ),
                invalid=sum(x is None for x in fast.values()),
                paired_correct=sum(
                    fast[i, "blocked", label] is False
                    and fast[i, "cleared", label] is True
                    for i, label in product(tasks, "AB")
                ),
                order_changes=sum(
                    fast[i, s, "A"] != fast[i, s, "B"]
                    for i, s in product(tasks, states)
                ),
                both_orders_correct=[
                    i
                    for i in tasks
                    if all(
                        fast[i, s, label] is (s == "cleared")
                        for s, label in product(states, "AB")
                    )
                ],
            )
        out["passes"] = all(
            out["rule"]["cleared_wrong_slow"] - out[a]["cleared_wrong_slow"] >= 2
            for a in ["log", "none"]
        )
        report[m] = out
    report["advance"] = all(report[m]["passes"] for m in MODELS)
    return report


if __name__ == "__main__":
    print(json.dumps(analyze(ROOT / "rows.jsonl"), indent=2))
