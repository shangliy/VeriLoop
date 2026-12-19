"""Construct a minimum expected acquisition cost decision tree on finite cases."""

from collections import defaultdict
from functools import lru_cache
from itertools import combinations

if __package__:
    from . import research_question as rq
else:
    import research_question as rq


def construct(spec):
    decision = rq._text(spec, "decision")
    unit = rq._text(spec, "cost_unit")
    rows, costs = spec.get("cases"), spec.get("costs")
    if not isinstance(rows, list) or not 2 <= len(rows) <= 512:
        raise ValueError("provide 2 to 512 design cases")
    if (
        not isinstance(costs, dict)
        or not 1 <= len(costs) <= 8
        or any(not k.strip() or type(c) is not int or c <= 0 for k, c in costs.items())
    ):
        raise ValueError(
            "provide 1 to 8 named measurements with positive integer costs"
        )
    ids = set()
    for r in rows:
        key = rq._text(r, "id")
        rq._text(r, "action")
        rq._text(r, "state")
        if key in ids:
            raise ValueError("duplicate case")
        ids.add(key)
        values = r.get("available")
        if not isinstance(values, dict) or values.keys() != costs.keys():
            raise ValueError("every case must supply the same observable measurements")
        for k in costs:
            rq._text(values, k)

    def group(indices, feature=None):
        blocks = defaultdict(list)
        for i in indices:
            r = rows[i]
            blocks[r["state"] if feature is None else r["available"][feature]].append(i)
        return {k: tuple(v) for k, v in sorted(blocks.items())}

    @lru_cache(None)
    def solve(indices):
        actions = {rows[i]["action"] for i in indices}
        if len(actions) == 1:
            return 0, dict(action=actions.pop())
        best = None
        for name, cost in sorted(costs.items()):
            parts = group(indices, name)
            if len(parts) == 1:
                continue
            total = cost * len(indices)
            branches = {}
            for value, sub in parts.items():
                result = solve(sub)
                if result is None:
                    break
                subtotal, node = result
                total += subtotal
                branches[value] = node
            else:
                if best is None or total < best[0]:
                    best = total, dict(read=name, branches=branches)
        return best

    policy = {}
    total = 0
    witnesses = []
    conflicts = {}
    for state, indices in group(range(len(rows))).items():
        first = rows[indices[0]]
        other = next(
            (rows[i] for i in indices if rows[i]["action"] != first["action"]), None
        )
        if other:
            witnesses.append([first["id"], other["id"]])
        for i in indices:
            row = rows[i]
            key = (state, tuple(row["available"][k] for k in sorted(costs)))
            previous = conflicts.setdefault(key, row)
            if previous["action"] != row["action"]:
                return dict(
                    status="inspect",
                    reason="identical observables require different actions",
                    witness=[previous["id"], row["id"]],
                )
        cost, policy[state] = solve(indices)
        total += cost
    if not witnesses:
        return dict(
            status="inspect", reason="no observed conflict under the original state"
        )

    def sufficient(names):
        labels = {}
        for row in rows:
            key = (row["state"], tuple(row["available"][k] for k in names))
            if labels.setdefault(key, row["action"]) != row["action"]:
                return False
        return True

    fixed_cost, fixed_reads = min(
        (sum(costs[k] for k in names) * len(rows), names)
        for n in range(1, len(costs) + 1)
        for names in combinations(sorted(costs), n)
        if sufficient(names)
    )
    return dict(
        status="draft",
        fixed_reads=list(fixed_reads),
        fixed_cost=fixed_cost,
        decision=decision,
        witnesses=witnesses,
        policy=policy,
        cases=len(rows),
        cost_unit=unit,
        total_cost=total,
        read_all_cost=len(rows) * sum(costs.values()),
        scope="Uniform design cases only. Unseen branches require a fallback.",
        control="Compare with the cheapest fixed measurement subset and the original state on new cases. Charge state construction, fallback and measurement costs.",
        stop="Discard if measurements are unavailable before the decision or a matched fixed policy dominates.",
    )


def predict(tree, state, available):
    node = tree.get(state)
    while node and "read" in node:
        node = node["branches"].get(available.get(node["read"]))
    return node["action"] if node else None
