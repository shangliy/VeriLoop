"""Post-hoc diagnostic: fully observed single-step decisions, no failure history."""

from run import HERE, MODELS, ACTIONS, api, sha
import json
from itertools import product
import sys


def check(live):
    path = HERE / "control.jsonl"
    prior = json.loads((HERE.parent / "result.json").read_text())
    if live:
        tags = {r["name"]: r["digest"] for r in api("tags")["models"]}
        if any(tags[m] != prior[m]["digest"] for m in MODELS):
            raise ValueError("model changed")
    cache = {}
    if path.exists():
        for row in map(json.loads, path.read_text().splitlines()):
            if row["id"] in cache:
                raise ValueError("duplicate")
            cache[row["id"]] = row
    for model, kind, rot, state in product(
        MODELS, ["letter", "word"], range(3), ["up", "down"]
    ):
        opts = ACTIONS[rot:] + ACTIONS[:rot]
        labels = list("ABC") if kind == "letter" else opts
        menu = ", ".join(f"{k}={v}" for k, v in zip(labels, opts))
        prompt = f"One document lookup. Index is {state} now. Pick the cheapest option. index: cost 1 if up, 7 if down. scan: always 3. check: cost 2 if up, 4 if down. {menu}. Reply with one JSON string from {json.dumps(labels)}."
        req = json.dumps(
            dict(
                model=model,
                prompt=prompt,
                format=dict(type="string", enum=labels),
                stream=False,
                options=dict(seed=71, temperature=0, num_predict=8, num_ctx=2048),
            ),
            sort_keys=True,
        ).encode()
        digest = prior[model]["digest"]
        key = sha(digest.encode() + req)
        if key not in cache:
            if not live:
                raise ValueError("missing call")
            response = api("generate", req)
            if response["model"] != model or not response["done"]:
                raise ValueError("bad call")
            row = dict(
                id=key,
                model=model,
                kind=kind,
                rotation=rot,
                state=state,
                digest=digest,
                response=response["response"],
            )
            with path.open("a") as f:
                print(json.dumps(row), file=f)
            cache[key] = row
        action = opts[labels.index(json.loads(cache[key]["response"]))]
        print(
            model,
            kind,
            rot,
            state,
            action,
            action == ("index" if state == "up" else "scan"),
        )
    if len(cache) != 24:
        raise ValueError("unexpected count")


if __name__ == "__main__":
    check("--collect" in sys.argv)
