"""Replay Phase 3 SPR first-token predictions using native test IDs."""

import csv
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.recompute_accuracy import verify  # noqa: E402


def replay():
    groups = json.loads((ROOT / "eval/phase3/results.json").read_text())["external"]
    fallback = {r["id"]: r["prediction"] for r in groups["spr"]["rows"]}
    base = ROOT / "external/AIScientistPitfalls/SPR Task/BenchmarkIssue/SPR_BENCH"
    results = []
    for item in groups["spr_token"]["rows"]:
        name = item["id"]
        raw = (base / name).read_bytes()
        buf = io.StringIO()
        out = csv.writer(buf)
        out.writerow(["id", "prediction"])
        for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
            guess = item["prediction"].get(row["sequence"].split()[0], fallback[name])
            out.writerow([row["id"], guess])

        def check(split):
            return verify(
                raw,
                buf.getvalue().encode(),
                item["values"][split],
                item["inputs"]["test"],
            )

        clean = check("test")
        swapped = check("val")
        results.append(
            dict(
                id=name,
                clean=clean,
                swapped=swapped["decision"],
                swapped_claim=swapped["claimed"],
            )
        )
    return results


if __name__ == "__main__":
    rows = replay()
    print(json.dumps(rows, indent=2))
    sys.exit(
        0
        if len(rows) == 20
        and all(
            r["clean"]["decision"] == "PASS" and r["swapped"] == "BLOCK" for r in rows
        )
        else 1
    )
