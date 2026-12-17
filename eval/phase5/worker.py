"""Fixed binary first-token majority baseline. No repository imports."""

import csv
import io
import json
import sys
from collections import Counter, defaultdict


def fit(rows):
    counts = defaultdict(Counter)
    prior = Counter()
    for token, label in rows:
        if not token or label not in ("0", "1"):
            raise ValueError("expected binary training rows")
        counts[token][label] += 1
        prior[label] += 1
    if not prior:
        raise ValueError("empty training set")

    def decision(counter):
        total = sum(counter.values())
        ones = counter["1"]
        n = (2 * ones * 10**12 + total) // (2 * total)
        return ["1" if ones * 2 > total else "0", f"{n // 10**12}.{n % 10**12:012d}"]

    return {
        "default": decision(prior),
        "tokens": {k: decision(v) for k, v in counts.items()},
    }


def predict(model, inputs):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "prediction", "score_1"])
    # Match the frozen Phase 4 serialization, including reversed record order.
    for key, token in reversed(inputs):
        writer.writerow([key, *model["tokens"].get(token, model["default"])])
    return output.getvalue().encode()


if __name__ == "__main__":
    data = json.load(sys.stdin)
    if sys.argv[1] == "fit":
        result = json.dumps(fit(data), sort_keys=True, separators=(",", ":")).encode()
    elif sys.argv[1] == "predict":
        result = predict(data["model"], data["inputs"])
    else:
        raise ValueError("unknown stage")
    sys.stdout.buffer.write(result)
