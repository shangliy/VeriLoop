"""Exact matched-budget holdout comparison on the pinned binary registry."""

import json
import random
import sys
from itertools import product

from task.environment.replay import DIGEST, MODELS, OH, read_registry


def scores(source, target):
    """Counts over 81 choices of one omitted index in each of four cells."""
    a, b, c, d = *source, *target
    local = transfer = 0
    for i, j, k, last in product(range(3), repeat=4):
        on, off = int(k < c), int(last < d)
        local += on if c - on >= d - off else off
        transfer += on if a - (i < a) >= b - (j < b) else off
    return local, transfer, 27 * c


def summarize(rows):
    n = len(rows)
    scale = 100 / (81 * n)
    rng = random.Random(4107)
    keys = ["local_transfer", "local_on", "transfer_on"]
    values = [(a - b, a - c, b - c) for a, b, c in rows]
    samples = [[] for _ in keys]
    for _ in range(10000):
        for bucket, column in zip(samples, zip(*rng.choices(values, k=n))):
            bucket.append(sum(column) * scale)
    result = {}
    for key, column, bucket in zip(keys, zip(*values), samples):
        bucket.sort()
        result[key] = [sum(column) * scale, bucket[249], bucket[9749]]
    advance = all(result[key][0] >= 1 and result[key][1] > 0 for key in keys[:2])
    return dict(
        rates_pct={
            k: round(sum(v) * scale, 4)
            for k, v in zip(["local", "transfer", "on"], zip(*rows))
        },
        contrasts_pp={
            k: list(map(lambda x: round(x, 4), v)) for k, v in result.items()
        },
        advance=advance,
    )


def analyze(data):
    configs = {c for c, _ in next(iter(data.values()))}
    output = {}
    for model in MODELS.values():
        (oh,) = [c for c in configs if c[:2] == (model, OH)]
        (native,) = [c for c in configs if c[0] == model and c[1] != OH]
        pairs = []
        for _, obs in sorted(data.items()):
            pairs.append(
                [(obs[c, "With Skills"], obs[c, "No Skills"]) for c in (native, oh)]
            )
        output[model] = dict(
            primary=summarize([scores(a, b) for a, b in pairs]),
            reverse=summarize([scores(b, a) for a, b in pairs]),
        )
    return dict(
        registry_sha256=DIGEST,
        tasks=len(data),
        models=output,
        advance=all(m["primary"]["advance"] for m in output.values()),
    )


if __name__ == "__main__":
    print(json.dumps(analyze(read_registry(sys.argv[1])), indent=2))
