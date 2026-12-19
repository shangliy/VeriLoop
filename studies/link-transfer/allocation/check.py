"""Verify paired counts without raw corpora or sklearn."""

import json
from pathlib import Path

root = Path(__file__).resolve().parent
rows = list(map(json.loads, (root / "rows.jsonl").read_text().splitlines()))
results = json.loads((root / "result.json").read_text())
assert set(results) == {r["site"] for r in rows} == {"mu", "wi", "hot"}
for site, report in results.items():
    subset = [r for r in rows if r["site"] == site]
    assert len({r["unit"] for r in subset}) == len(subset) == 600
    for r in subset:
        assert r["first"] in (0, 1) and set(r["pairs"]) <= {0, 1}
        assert r["selected"][0] == min(10, r["available"])
        for added, selected, cap in zip(r["new"], r["selected"], [10, 5], strict=True):
            assert 0 <= added <= selected <= min(cap, r["available"])
    a, b, m = [
        {r["unit"] for r in subset if r["first"] and r["pairs"][j]} for j in range(3)
    ]
    assert [len(a), len(b), len(m)] == [report[k] for k in "ABM"]
    assert (len(a - b), len(b - a)) == (report["only_A"], report["only_B"])
    assert len(a | b) == report["oracle"]
    assert len(a | b) - max(map(len, [a, b, m])) == report["headroom"]
    print(
        site,
        "B only vs M",
        len(b - m),
        "M only vs B",
        len(m - b),
        "at most five available",
        sum(r["available"] <= 5 for r in subset),
    )
