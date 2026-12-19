"""Bound a pairwise leaderboard change using a previous binary success."""

from math import comb
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def minimum_draws(n, positive):
    # Post hoc sensitivity only. The number of positives is unknown at deployment.
    if not positive:
        return None
    return next(k for k in range(1, n + 1) if 10 * comb(n - positive, k) <= comb(n, k))


def certify(delta, checks):
    """Query only until the fixed order proves a winner or a tie."""
    low = delta + sum(a for a, _, _ in checks)
    high = delta + sum(b for _, b, _ in checks)
    for i, (a, b, x) in enumerate(checks):
        if low > 0 or high < 0 or low == high:
            return i
        low += x - a
        high += x - b
    return len(checks)


def audit(rows, overlap):
    n = sum(r["single"] for r in rows)
    if len(rows) != 600 or n != len(overlap):
        raise ValueError("missing cases")
    gains = {k: sum(r[k] for r in rows if not r["single"]) for k in ("pool", "sum")}
    delta = gains["sum"] - gains["pool"]
    low = high = delta
    checks = []
    naive = []
    for r, o in zip((r for r in rows if r["single"]), overlap, strict=True):
        if (r["site"], r["unit"]) != (o["site"], o["unit"]):
            raise ValueError("changed order")
        a, b = o["pool_only"], o["sum_only"]
        if not 0 <= a <= 20 or not 0 <= b <= 20 or ((a or b) and not o["changed"]):
            raise ValueError("invalid overlap")
        observed = r["sum"] - r["pool"]
        if o["changed"]:
            naive.append((-1, 1, observed))
        lo, hi = -int(a > 0), int(b > 0)
        if not lo <= observed <= hi:
            raise ValueError("contradiction")
        low += lo
        high += hi
        if lo != hi:
            checks.append((lo, hi, observed))
    total = delta + sum(x for _, _, x in checks)
    pos = sum(x == 1 for _, _, x in checks)
    neg = sum(x == -1 for _, _, x in checks)
    return dict(
        previous_success=n,
        certify_changed=certify(delta, naive),
        certify_overlap=certify(delta, checks),
        recovered=gains,
        failure_only_margin=delta,
        all_margin=total,
        changed_outputs=sum(o["changed"] for o in overlap),
        unresolved=len(checks),
        interval=[low, high],
        sum_only_hits=pos,
        pool_only_hits=neg,
        draws_for_one_positive_90pct=dict(
            uniform=minimum_draws(n, pos), screened=minimum_draws(len(checks), pos)
        ),
    )


def report():
    rows, overlap = [
        list(map(json.loads, (ROOT / file).read_text().splitlines()))
        for file in ("rows.jsonl", "overlap.jsonl")
    ]
    return {
        site: audit(
            [r for r in rows if r["site"] == site],
            [o for o in overlap if o["site"] == site],
        )
        for site in ("mu", "wi", "hot")
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
