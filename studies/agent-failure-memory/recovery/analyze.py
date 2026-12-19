"""Replay stored actions on SQLite and verify each action with an independent cost table."""

import json
from statistics import mean
from run import HERE, MODELS, run


def measures(trial):
    restore = trial["restore"]
    events = trial["events"]
    if len(events) != 6:
        raise ValueError("wrong length")
    for t, e in enumerate(events, 1):
        up = t >= restore
        a = e["action"]
        expected = {"scan": 3, "index": 1 if up else 7, "check": 2 if up else 4}
        known = a != "scan" or trial["arm"] == "reveal"
        state = ("up" if up else "down") if known else "unknown"
        if (
            e["cost"] != expected[a]
            or e["status"] != state
            or e["failed"] != (a == "index" and not up)
            or (e["route"] == "index") != (a != "scan" and up)
        ):
            raise ValueError("wrong trace")
    delay = (
        next(
            (t - restore for t, e in enumerate(events, 1) if e["route"] == "index"),
            7 - restore,
        )
        if restore < 7
        else None
    )
    return dict(
        delay=delay,
        cost=sum(e["cost"] for e in events),
        checks=sum(e["action"] == "check" for e in events),
        failures=sum(e["failed"] for e in events),
        scans=sum(e["action"] == "scan" for e in events),
    )


def summarize(trials):
    keys = {(r["model"], r["arm"], r["rotation"], r["restore"]) for r in trials}
    if len(keys) != len(trials) or len(keys) != 63:
        raise ValueError("incomplete design")
    result = {}
    for model in MODELS + ["fixed"]:
        groups = {}
        for arm in sorted({r["arm"] for r in trials if r["model"] == model}):
            rows = [
                measures(r) for r in trials if r["model"] == model and r["arm"] == arm
            ]
            regular = [r for r in rows if r["delay"] is not None]

            def avg(k):
                return mean(r[k] for r in rows)

            groups[arm] = dict(
                cost=avg("cost"),
                charged_cost=avg("cost") + (avg("scans") if arm == "reveal" else 0),
                delay=mean(r["delay"] for r in regular),
                never_cost=mean(r["cost"] for r in rows if r["delay"] is None),
                checks=avg("checks"),
                failures=avg("failures"),
                scans=avg("scans"),
                rotation_cost=[
                    mean(r["cost"] for r in rows[j : j + 3])
                    for j in range(0, len(rows), 3)
                ],
                delays=[r["delay"] for r in regular],
            )
        result[model] = groups
    result["advance_by_model"] = {
        m: result[m]["history"]["delay"]
        >= 1 + max(result[m][arm]["delay"] for arm in ("cold", "reveal"))
        and result[m]["history"]["cost"] > result[m]["reveal"]["cost"]
        for m in MODELS
    }
    result["advance"] = all(result["advance_by_model"].values())
    return result


if __name__ == "__main__":
    trials = run()
    report = summarize(trials)
    print(json.dumps(report, indent=2))
    if __import__("sys").argv[1:] == ["--save"]:
        for name, obj in [("results", report), ("episodes", trials)]:
            with (HERE / (name + ".json")).open("x") as f:
                print(json.dumps(obj, indent=2), file=f)
