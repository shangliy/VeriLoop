"""Replay fixed SkillsBench aggregates with integer counts throughout."""

import hashlib
import json
from pathlib import Path

DIGEST = "7635fd1d5e4bbca688506432c433ed337c30d1a0ab65124ae84d024c76c23ee6"
MODELS = {"gpt": "GPT-5.5", "opus": "Opus 4.7", "gemini": "Gemini 3.1 Pro"}
OH = "OpenHands"


def read_registry(path):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected registry digest")
    data = {}
    configs = set()
    for row in json.loads(raw):
        config = row["modelShort"], row["harness"], row["family"]
        configs.add(config)
        key = config, row["condition"]
        group = data.setdefault(row["task"], {})
        n = row["passCount"]
        if key in group or row["trials"] != 3 or type(n) is not int or not 0 <= n <= 3:
            raise ValueError("Duplicate or invalid observation")
        group[key] = n
    expected = {(c, s) for c in configs for s in ("No Skills", "With Skills")}
    if (
        len(data) != 87
        or len(configs) != 18
        or any(g.keys() != expected for g in data.values())
    ):
        raise ValueError("Incomplete panel")
    return data


def replay(data, arm):
    configs = {c for c, _ in next(iter(data.values()))}
    model = MODELS[arm]
    (target,) = [c for c in configs if c[:2] == (model, OH)]
    (native,) = [c for c in configs if c[0] == model and c[1] != OH]
    peers = [c for c in configs if c[1] == OH and c[2] != target[2]]
    rows = []
    for task, obs in sorted(data.items()):

        def delta(c):
            return obs[c, "With Skills"] - obs[c, "No Skills"]

        a, b = delta(native), sum(map(delta, peers))
        on, off = obs[target, "With Skills"], obs[target, "No Skills"]
        rows.append(
            dict(
                task=task,
                native_delta=a,
                peer_sum=b,
                on=on,
                off=off,
                A=on if a >= 0 else off,
                B=on if b >= 0 else off,
                ceiling=max(on, off),
            )
        )
    counts = {k: sum(r[k] for r in rows) for k in ("on", "off", "A", "B", "ceiling")}
    for policy in ("A", "B"):
        diffs = [r[policy] - r["on"] for r in rows]
        counts[policy + "_gain"] = sum(max(d, 0) for d in diffs)
        counts[policy + "_loss"] = sum(max(-d, 0) for d in diffs)
    products = [r["native_delta"] * (r["on"] - r["off"]) for r in rows]
    counts.update(
        opposite=sum(p < 0 for p in products),
        nonzero=sum(p != 0 for p in products),
        peers=len(peers),
        trials=len(rows) * 3,
    )
    counts["advance"] = counts["A"] >= max(counts[k] for k in ("on", "off", "B")) + 3
    return counts, rows
