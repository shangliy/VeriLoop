"""Exhaustive scalar example. No real users, learned scores or ranking labels."""

from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.idea_construct import construct, predict  # noqa: E402


def experiment():
    costs = {f"item{i}_bit{j}": 1 for i in range(3) for j in (1, 0)}
    cases = []
    for x in product(range(8), repeat=3):
        cases.append(
            dict(
                id=str(x),
                state=str(sum(v // 4 for v in x)),
                available={
                    f"item{i}_bit{j}": str((v >> j) & 1)
                    for i, v in enumerate(x)
                    for j in (1, 0)
                },
                action=str(int(sum(x) >= 11)),
            )
        )
    spec = dict(
        decision="Choose the higher scoring item from the sign of the aggregate margin",
        cost_unit="extra bits",
        costs=costs,
        cases=cases,
    )
    result = construct(spec)
    errors = sum(
        predict(result["policy"], r["state"], r["available"]) != r["action"]
        for r in cases
    )
    return dict(
        cases=len(cases),
        coarse_errors=sum(str(int(int(r["state"]) >= 2)) != r["action"] for r in cases),
        conflicts=result["witnesses"],
        adaptive_errors=errors,
        adaptive_bits=result["total_cost"],
        fixed_bits=result["fixed_cost"],
    )


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
