"""Post-hoc error breakdown, without changing decisions or selecting a threshold."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase10.predict import LABELS, pair, read_table, digest, judge  # noqa: E402
from eval.phase10.score import CLASSES, join, read_receipt  # noqa: E402


def breakdown(rows, predictions):
    groups = {
        k: dict(reasons=Counter(), nli=Counter(), truncated_nli=Counter())
        for k in CLASSES
    }
    for row, idx in zip(rows, join(rows, predictions), strict=True):
        source, claim = pair(row)
        raw = source.encode()
        item = dict(
            text=claim,
            quote=source,
            line=1,
            source_line=1,
            source_sha256=digest(raw),
            relation="supports",
            reviewer="simulation",
            rationale="assumed support for wording stress test",
        )
        _, reason = judge(item, [claim], raw)
        result = groups[idx["label"]]
        result["reasons"][reason] += 1
        pred = predictions[idx["key"]]
        logits = pred["logits"]
        decision = LABELS[logits.index(max(logits))]
        result["nli"][decision] += 1
        if pred["length"] > 512:
            result["truncated_nli"][decision] += 1
    return groups


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    args = p.parse_args()
    print(
        json.dumps(
            breakdown(read_table(args.data), read_receipt(HERE / "predictions.jsonl")),
            indent=2,
            sort_keys=True,
        )
    )
