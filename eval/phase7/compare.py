"""One held-back comparison. No changes to the phase 6 pilot."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.source_opinion import advice, infer, local  # noqa: E402
from eval.phase6.pilot import MODEL, DIGEST, checked, tasks as pilot_tasks  # noqa: E402

ARMS = {
    "extended": "Check the named split, number, direction, and scope of every assertion. Reject unsupported causal interpretations even if numbers agree.",
    "direct": "",
}


def tasks():
    data = checked(
        ROOT / "eval/phase3/results.json",
        "c4c095a883c34a0313fdb2a088bf1adf7723355f15e8fea8fca74b0918950293",
    )
    seen = {r["task"] for r in pilot_tasks()}
    for i, (row, kind) in enumerate(
        zip(
            json.loads(data)["external"]["sci_token"]["rows"][10:],
            "SCCACSCASC",
            strict=True,
        )
    ):
        if row["id"] in seen or row["values"]["test"] == row["values"]["val"]:
            raise ValueError(row["id"])
        seen.add(row["id"])
        val, test = row["values"]["val"], row["values"]["test"]
        source = [f"Test accuracy = {test}.", f"Validation accuracy = {val}."]
        value = val if kind == "S" else test
        claim = f"The accuracy on the test set was {value}."
        if kind == "A":
            claim += " The gain was caused by our choice of optimizer."
        yield dict(
            task=row["id"],
            kind=kind,
            source=" ".join(source if i % 2 else reversed(source)),
            claim=claim,
        )


def run(path):
    if {m["name"]: m["digest"] for m in local("tags")["models"]}.get(MODEL) != DIGEST:
        raise ValueError("unexpected model")
    with path.open("x") as stream:
        for i, row in enumerate(tasks()):
            responses = {
                arm: infer(MODEL, row["source"], row["claim"], ARMS[arm])
                for arm in (list(ARMS) if i % 2 else reversed(ARMS))
            }
            print(
                json.dumps(dict(**row, digest=DIGEST, responses=responses)),
                file=stream,
                flush=True,
            )


def summarize(path):
    scores = {
        a: dict(clean_review=0, split_detected=0, causal_detected=0, unresolved=0)
        for a in ARMS
    }
    for line, task in zip(path.read_text().splitlines(), tasks(), strict=True):
        row = json.loads(line)
        if any(task[k] != row[k] for k in task) or row["digest"] != DIGEST:
            raise ValueError("changed receipt")
        for arm, s in scores.items():
            vote = advice(row["responses"][arm])
            if vote == "REVIEW":
                s[
                    {
                        "C": "clean_review",
                        "S": "split_detected",
                        "A": "causal_detected",
                    }[task["kind"]]
                ] += 1
            s["unresolved"] += vote == "UNRESOLVED"
    return scores


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", type=Path)
    group.add_argument("--summary", type=Path)
    a = p.parse_args()
    if a.run:
        run(a.run)
    else:
        print(json.dumps(summarize(a.summary), indent=2))
