"""Offline consistency checks for the published policy and post-hoc diagnostics."""

from collections import Counter
from contextlib import redirect_stdout
import io
import json
from analyze import summarize
from control import check
from run import HERE, MODELS, ACTIONS, run

trials = run()
if trials != json.loads((HERE / "episodes.json").read_text()) or summarize(
    trials
) != json.loads((HERE / "results.json").read_text()):
    raise ValueError("replay mismatch")
with redirect_stdout(io.StringIO()) as out:
    check(False)
for model in MODELS:
    votes = Counter(
        "ABC"[(ACTIONS.index(e["action"]) - r["rotation"]) % 3]
        for r in trials
        if r["model"] == model
        for e in r["events"]
    )
    print(model, dict(votes))
    for fmt in ["letter", "word"]:
        items = [
            s.split()
            for s in out.getvalue().splitlines()
            if s.startswith(model + " " + fmt + " ")
        ]
        print(fmt, sum(s[-1] == "True" for s in items), len(items))
print("Matched SQLite execution and summary for", len(trials), "episodes")
