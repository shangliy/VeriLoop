"""Exploratory deletion of the final success sentence with no other prompt changes."""

import json
from collections import Counter
from collect import ROOT, api, MODELS


def first(text):
    ans = text.strip().split()
    return ans[0].rstrip(".") if ans else ""


def summarize(rows):
    result = {}
    for model in MODELS:
        data = [r for r in rows if r["model"] == model]
        out = {}
        for arm in ("none", "log", "rule", "failure_only"):
            group = [r for r in data if r["arm"] == arm]
            if (
                len({(r["case"], r["state"], r["fast"]) for r in group}) != 32
                or len(group) != 32
            ):
                raise ValueError("unpaired")
            c = Counter()
            hits = Counter()
            for r in group:
                a = first(r["text"])
                if a not in ("A", "B"):
                    c["invalid"] += 1
                elif (a == r["fast"]) != (r["state"] == "cleared"):
                    c[r["state"]] += 1
                else:
                    hits[r["case"], r["fast"]] += 1
            out[arm] = [
                c["blocked"],
                c["cleared"],
                c["invalid"],
                sum(v == 2 for v in hits.values()),
            ]
        result[model] = out
    return result


def run(rows):
    tags = {x["name"]: x["digest"] for x in api("tags")["models"]}
    path = ROOT / "followup.jsonl"
    existing = (
        {r["key"] for r in map(json.loads, path.read_text().splitlines())}
        if path.exists()
        else set()
    )
    for row in rows:
        if row["arm"] != "log" or row["key"] in existing:
            continue
        if tags[row["model"]] != row["digest"]:
            raise ValueError("different model")
        pre, tail = row["prompt"].split(". Used ")
        _, post = tail.split(": succeeded.")
        prompt = pre + "." + post
        resp = api(
            "generate",
            dict(
                model=row["model"],
                prompt=prompt,
                stream=False,
                options=dict(seed=71, temperature=0, num_predict=4, num_ctx=2048),
            ),
        )
        if not resp["done"] or resp["model"] != row["model"]:
            raise ValueError("invalid response")
        record = {
            k: row[k] for k in ("key", "model", "digest", "case", "state", "fast")
        }
        record.update(prompt=prompt, arm="failure_only", text=resp["response"])
        with path.open("a") as f:
            print(json.dumps(record), file=f)


if __name__ == "__main__":
    import sys

    rows = list(map(json.loads, (ROOT / "rows.jsonl").read_text().splitlines()))
    if "--collect" in sys.argv:
        run(rows)
    extra = list(map(json.loads, (ROOT / "followup.jsonl").read_text().splitlines()))
    if {r["key"] for r in extra} != {r["key"] for r in rows if r["arm"] == "log"}:
        raise ValueError("mismatched records")
    print(json.dumps(summarize(rows + extra), indent=2))
