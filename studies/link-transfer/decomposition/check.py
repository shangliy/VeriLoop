"""Check the published count identities without access to the corpora."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
data = json.loads((root / "result.json").read_text())
prior = json.loads((root.parent / "pilot/result.json").read_text())
assert set(data) == {"mu", "wi", "hot"}
for name, row in data.items():
    t = row["totals"]
    assert row["n"] == 600
    for counts in t.values():
        for k in ("base", "exact"):
            assert 0 <= counts[k] <= counts["reachable"] <= counts["first"] <= 600
    for ab, pairs in row["transitions"].items():
        a, b = ab
        for key in t[a]:
            gain = pairs[key + "_gain"]
            loss = pairs[key + "_loss"]
            assert 0 <= loss <= t[a][key]
            assert 0 <= gain <= 600 - t[a][key]
            assert t[b][key] == t[a][key] + gain - loss
        assert not pairs["first_gain_pair_loss"]
    assert row["transitions"]["DP"]["first_gain"] == 0
    assert row["transitions"]["DP"]["reachable_gain"] == 0
    if name in prior:
        for key, label in [("L", "provided"), ("P", "pooled")]:
            assert all(prior[name][label][m] == n for m, n in t[key].items())
    print(name, "OK")
