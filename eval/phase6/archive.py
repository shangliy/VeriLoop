"""Read-only replication of the earlier archive audit on MetricMisuse."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase6.inventory import inventory, WORKFLOWS, UP  # noqa: E402
from eval.workflow_comparison.compare import measure, summarize, sha, TRACE, ROOT  # noqa: E402


def run():
    frozen = inventory()
    if frozen != json.loads((HERE / "inventory.json").read_text()):
        raise ValueError("archive inventory drift")
    blocked = {
        x["pair"]
        for x in frozen["records"]
        if x["overlaps_any_version"] or x["overlaps_pitfall_log"]
    }
    tasks = {}
    for x in frozen["records"]:
        name, pair = x["workflow"], x["pair"]
        if pair in blocked:
            continue
        result = measure(UP / name / "generated_research/MetricMisuse" / pair, name)
        if (
            result["pdf_sha256"] != x["pdf_sha256"]
            or result["log_files"] != x["logs"]
            or result["compile_sha256"] != x["compile_sha256"]
        ):
            raise ValueError(pair)
        tasks.setdefault(pair, {})[name] = result
    if len(tasks) != 33 or any(set(pair) != set(WORKFLOWS) for pair in tasks.values()):
        raise ValueError("missing pair")
    shared = {}
    for digits in ("3", "2", "1"):
        rows = [
            [p[w] if digits == "3" else p[w]["sensitivity"][digits] for w in WORKFLOWS]
            for p in tasks.values()
        ]
        valid = [r for r in rows if all(x["checked"] for x in r)]
        shared[digits] = dict(
            pairs=len(valid),
            flagged={
                w: sum(r[i]["flagged"] for r in valid) for i, w in enumerate(WORKFLOWS)
            }
            if valid
            else None,
        )
    return dict(
        revision=frozen["revision"],
        excluded=sorted(blocked),
        shared=shared,
        tracer=sha(TRACE.read_bytes()),
        pdf_audit=sha((ROOT / "tools/pdf_audit.py").read_bytes()),
        summary={w: summarize([p[w] for p in tasks.values()]) for w in WORKFLOWS},
        tasks=tasks,
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
