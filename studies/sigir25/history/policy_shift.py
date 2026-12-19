"""A small counterexample for post-generation revision of case 30."""

import json
from itertools import product
from fractions import Fraction as F


def compare(old, new):
    """Each first action deterministically reaches one state with one right move."""
    a, b = old
    x, y = new

    def sign(v):
        return int(v > 0) - int(v < 0)

    drift = abs(x - a) + abs(y - b)
    return dict(
        old_gap=a - b,
        new_gap=x - y,
        drift=drift,
        stable=abs(a - b) > drift,
        reversed=sign(a - b) * sign(x - y) < 0,
        stale_regret=max(x, y) - (x if a >= b else y),
    )


def check():
    grid = [F(i, 10) for i in range(11)]
    counts = dict(non_tied=0, stable=0, flips=0, monotone_flips=0)
    for a, b, x, y in product(grid, repeat=4):
        if a == b:
            continue
        r = compare((a, b), (x, y))
        counts["non_tied"] += 1
        counts["stable"] += r["stable"]
        counts["flips"] += r["reversed"]
        counts["monotone_flips"] += r["reversed"] and x >= a and y >= b
        if r["stable"] and r["new_gap"] * r["old_gap"] <= 0:
            raise ValueError("invalid sign guarantee")
    return dict(
        example=compare((F(7, 10), F(4, 10)), (F(8, 10), F(9, 10))), grid=counts
    )


if __name__ == "__main__":
    print(json.dumps(check(), default=str, indent=2))
