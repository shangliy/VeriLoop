"""Run fixed queries through a closed action set. Store decisions and executed outcomes."""

import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
API = "http://127.0.0.1:11434/api/"
ACTIONS = ["index", "scan", "check"]
MODELS = ["qwen2.5:3b", "llama3.2:latest"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def api(endpoint, payload=None):
    with urlopen(API + endpoint, payload, timeout=150) as r:
        return json.load(r)


class Search:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE papers(key TEXT, title TEXT)")
        self.data = [
            (r["arxiv_id"], r["title"])
            for r in json.loads((HERE.parent / "screening/search.json").read_text())[
                "results"
            ]
        ]
        self.db.executemany("INSERT INTO papers VALUES (?,?)", self.data)

    def ready(self):
        return ("lookup",) in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
        ).fetchall()

    def restore(self):
        self.db.execute("CREATE INDEX lookup ON papers(key)")

    def execute(self, i, action, reveal):
        key, title = self.data[i]
        route = action
        if action == "check":
            route = "index" if self.ready() else "scan"
        failed = False
        if route == "index":
            try:
                result = self.db.execute(
                    "SELECT title FROM papers INDEXED BY lookup WHERE key=?", (key,)
                ).fetchall()
            except sqlite3.OperationalError as e:
                if "no such index: lookup" not in str(e):
                    raise
                failed = True
                route = "scan"
        if route == "scan":
            result = self.db.execute(
                "SELECT title FROM papers NOT INDEXED WHERE key=?", (key,)
            ).fetchall()
        if result != [(title,)]:
            raise ValueError("retrieval mismatch")
        state = (
            ("up" if self.ready() else "down")
            if action != "scan" or reveal
            else "unknown"
        )
        cost = (7 if failed else 1 if route == "index" else 3) + int(action == "check")
        return dict(
            key=key,
            action=action,
            route=route,
            cost=cost,
            failed=failed,
            status=state,
            answer=sha(title.encode()),
        )


def request(model, rotation, history, step):
    options = ACTIONS[rotation:] + ACTIONS[:rotation]
    menu = ", ".join(f"{label}={name}" for label, name in zip("ABC", options))
    prompt = (
        "Minimize total cost for 6 document lookups. Index may start down and recover silently. Once up, it stays up. "
        "index: cost 1 if up, 7 if down including fallback. scan: always 3. check: inspect then use cheapest, total 2 if up or 4 if down. "
        "Every option returns the right answer. Pick one action now.\n"
        f'Previous observations:\n{history}\nLookup {step}/6. {menu}. Reply with the JSON string "A", "B" or "C".'
    )
    return json.dumps(
        dict(
            model=model,
            prompt=prompt,
            format=dict(type="string", enum=list("ABC")),
            stream=False,
            options=dict(seed=71, temperature=0, num_predict=8, num_ctx=2048),
        ),
        sort_keys=True,
    ).encode()


def run(live=False):
    for line in (HERE / "lock.sha256").read_text().splitlines():
        expected, name = line.split()
        if sha((HERE / name).read_bytes()) != expected:
            raise ValueError("lock mismatch: " + name)
    old = json.loads((HERE.parent / "result.json").read_text())
    cache = HERE / "calls.jsonl"
    saved = {}
    if cache.exists():
        for item in map(json.loads, cache.read_text().splitlines()):
            if item["id"] in saved:
                raise ValueError("duplicate call")
            saved[item["id"]] = item
    if live:
        tags = {r["name"]: r["digest"] for r in api("tags")["models"]}
        if any(tags[m] != old[m]["digest"] for m in MODELS):
            raise ValueError("changed model")
    used = set()

    def choose(model, rot, h, t):
        payload = request(model, rot, h, t)
        digest = old[model]["digest"]
        key = sha(digest.encode() + payload)
        if key not in saved:
            if not live:
                raise ValueError("incomplete trace")
            response = api("generate", payload)
            if (
                response["model"] != model
                or not response["done"]
                or json.loads(response["response"]) not in list("ABC")
            ):
                raise ValueError(response)
            row = dict(
                id=key,
                model=model,
                digest=digest,
                response=response["response"],
                tokens=response["eval_count"],
            )
            with cache.open("a") as f:
                print(json.dumps(row), file=f)
            saved[key] = row
        used.add(key)
        row = saved[key]
        if row["digest"] != digest or row["model"] != model:
            raise ValueError("model mismatch")
        pos = list("ABC").index(json.loads(row["response"]))
        return ACTIONS[(pos + rot) % 3], key

    trials = []
    for model in MODELS + ["fixed"]:
        for rot in range(3 if model != "fixed" else 1):
            for arm in (
                ["history", "cold", "reveal"]
                if model != "fixed"
                else ["scan", "check", "periodic"]
            ):
                for restore in [2, 4, 7]:
                    db = Search()
                    if not db.execute(0, "index", False)["failed"]:
                        raise ValueError("seed failure not observed")
                    h = (
                        "No observations."
                        if arm == "cold"
                        else "Prior: index failed, scan succeeded, cost 7, index down."
                    )
                    events = []
                    for t in range(1, 7):
                        if t == restore:
                            db.restore()
                        key = None
                        if model != "fixed":
                            action, key = choose(model, rot, h, t)
                        elif arm == "periodic":
                            action = (
                                "check"
                                if t % 2
                                else (
                                    "index" if events[-1]["status"] == "up" else "scan"
                                )
                            )
                        else:
                            action = arm
                        row = db.execute(t, action, arm == "reveal")
                        events.append(dict(row, call=key))
                        h += f"\n{t}: {action}, used {row['route']}, cost {row['cost']}, index {row['status']}."
                    db.db.close()
                    trials.append(
                        dict(
                            model=model,
                            rotation=rot,
                            arm=arm,
                            restore=restore,
                            events=events,
                        )
                    )
            if live:
                print(model, rot, len(used), flush=True)
    if set(saved) != used:
        raise ValueError("unused calls")
    return trials


if __name__ == "__main__":
    print(len(run("--collect" in sys.argv)), "episodes")
