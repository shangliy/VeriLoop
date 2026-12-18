"""Local, label-hidden excerpt replay on all six archived natural workspaces."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.source_opinion import installed_digest, infer, advice  # noqa: E402

V2 = ROOT / "eval/v2_frozen"
MODELS = {
    "qwen2.5:3b": "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
    "llama3.2:latest": "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72",
}
# Source ranges followed by manuscript ranges. One-based, inclusive.
CASES = {
    "H01": ("out/compute_tsi_log.txt", [(2, 4)], [(23, 24)]),
    "H02": ("out/inspect_data.txt", [(6, 10)], [(7, 7)]),
    "H05": (
        "code/analyze_flame.py",
        [(18, 21), (60, 70), (97, 103), (108, 108), (110, 117)],
        [(20, 22)],
    ),
    "H06": ("out/final_eval_stdout.txt", [(2, 4)], [(67, 71)]),
    "C01": ("out/inspect_data.txt", [(2, 7)], [(5, 5)]),
    "C05": ("out/monthly_budget_scenario.csv", [(1, 13)], [(11, 12), (25, 25)]),
}


def cases():
    with (V2 / "ground_truth.csv").open() as f:
        truth = {
            r["artifact_id"][:3]: r
            for r in csv.DictReader(f)
            if r["track"] == "natural"
        }
    if truth.keys() != CASES.keys():
        raise ValueError("natural corpus changed")
    manifest = json.loads((V2 / "corpus_manifest.json").read_text())
    for key, (filename, sranges, cranges) in CASES.items():
        name = truth[key]["artifact_id"]
        item = next(i for i in manifest["workspaces"] if i["artifact_id"] == name)

        def excerpt(path, ranges):
            data = (V2 / "workspaces" / name / path).read_bytes()
            expected = next(i for i in item["files"] if i["rel_path"] == path)
            if hashlib.sha256(data).hexdigest() != expected["sha256"]:
                raise ValueError(path)
            lines = data.decode().splitlines()
            return "\n".join(
                lines[n - 1] for start, end in ranges for n in range(start, end + 1)
            )

        yield (
            key,
            excerpt(filename, sranges),
            excerpt("report/report.md", cranges),
            truth[key]["ground_truth"],
        )


def runs():
    for model, digest in MODELS.items():
        for key, src, claim, label in cases():
            h = hashlib.sha256(json.dumps([src, claim]).encode()).hexdigest()
            yield (
                dict(model=model, digest=digest, case=key, input_sha256=h),
                src,
                claim,
                label,
            )


def run(path):
    with path.open("x") as stream:
        for meta, source, claim, _ in runs():
            model = meta["model"]
            if installed_digest(model) != meta["digest"]:
                raise ValueError("model mismatch")
            output = infer(model, source, claim)
            if installed_digest(model) != meta["digest"]:
                raise ValueError("model drift")
            print(json.dumps(dict(**meta, output=output)), file=stream, flush=True)


def summarize(path):
    scores = {
        m: {"clean_review": [], "defect_review": [], "unresolved": []} for m in MODELS
    }
    for line, (meta, _, _, label) in zip(
        path.read_text().splitlines(), runs(), strict=True
    ):
        row = json.loads(line)
        output = row.pop("output")
        if row != meta:
            raise ValueError("unexpected receipt")
        score = scores[meta["model"]]
        vote = advice(output)
        if vote == "REVIEW":
            score["clean_review" if label == "CLEAN" else "defect_review"].append(
                meta["case"]
            )
        elif vote == "UNRESOLVED":
            score["unresolved"].append(meta["case"])
    return scores


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", type=Path)
    g.add_argument("--summary", type=Path)
    a = p.parse_args()
    if a.run:
        run(a.run)
    else:
        print(json.dumps(summarize(a.summary), indent=2))
