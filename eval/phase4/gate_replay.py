"""Exercise the gate CLI on native SPR splits without asserting reviewer approval."""

import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval.phase4.classification import datasets  # noqa: E402
from tools import evidence_binding as eb  # noqa: E402


def run(ws, item, preds):
    directory = (
        ROOT
        / "external/AIScientistPitfalls/SPR Task/BenchmarkIssue/SPR_BENCH"
        / Path(item["id"]).parent
    )
    hashes = {}
    for split, filename in (
        ("train", "train.csv"),
        ("val", "dev.csv"),
        ("test", "test.csv"),
    ):
        data = (directory / filename).read_bytes()
        if eb.digest(data) != item["inputs"][split]:
            raise ValueError(filename)
        hashes[filename] = eb.digest(data)
        (ws / filename).write_bytes(data)
    (ws / "pred.csv").write_bytes(preds)
    hashes["pred.csv"] = eb.digest(preds)
    dataset = directory.name
    metric = dict(
        source="results.csv",
        experiment_id="token",
        dataset=dataset,
        metric="accuracy",
        split="test",
        seeds=[0],
        op="value",
        decimals=6,
        unit="fraction",
    )
    (ws / eb.SPEC).write_text(
        json.dumps(
            dict(
                version=1, metrics={"acc": metric}, lines=["Test accuracy was {{acc}}."]
            )
        )
    )
    decisions = {}
    for scenario, split in (("original", "test"), ("source_swap", "val")):
        value = item["values"][split]
        (ws / "results.csv").write_text(
            "experiment_id,dataset,split,metric,unit,seed,value\n"
            + f"token,{dataset},test,accuracy,fraction,0,{value}\n"
        )
        (ws / "report.md").write_text(f"Test accuracy was {value}.\n")
        # Construct each condition's internally consistent source and manuscript lock.
        raw = json.dumps(eb.build(ws)).encode()
        (ws / eb.LOCK).write_bytes(raw)
        hashes[eb.LOCK] = eb.digest(raw)
        spec = dict(
            version=1,
            dataset=dataset,
            classes=["0", "1"],
            positive="1",
            features=["sequence"],
            train="train.csv",
            val="dev.csv",
            test="test.csv",
            runs=[dict(experiment_id="token", seed=0, predictions="pred.csv")],
            sha256=hashes,
        )
        (ws / "recompute.json").write_text(json.dumps(spec))
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "veriloop"),
                "gate",
                "-w",
                str(ws),
                "--require-recompute",
                "--allow-missing-claims",
                "--logs",
                "results.csv",
                "--report",
                "report.md",
                "--out-json",
                "gate.json",
            ],
            capture_output=True,
            text=True,
        )
        gate = json.loads((ws / "gate.json").read_bytes())
        check = gate["checks"]["recompute"]
        if (
            gate["checks"]["evidence_binding"]["decision"] != "PASS"
            or gate["decision"] != check["decision"]
            or proc.returncode != eb.EXIT[check["decision"]]
        ):
            raise ValueError(proc.stdout + proc.stderr)
        if scenario == "source_swap" and "recomputed" not in check.get("error", ""):
            raise ValueError(check)
        if scenario == "original" and check["decision"] == "BLOCK":
            raise ValueError(check)
        decisions[scenario] = check["decision"]
    return dict(id=item["id"], **decisions)


def replay():
    rows = []
    for suite, item, _, preds in datasets():
        if suite == "spr":
            with tempfile.TemporaryDirectory() as td:
                rows.append(run(Path(td), item, preds))
    if len(rows) != 20:
        raise ValueError("incomplete replay")
    return dict(
        claims_check="skipped",
        rows=rows,
        counts={
            k: Counter(row[k] for row in rows) for k in ("original", "source_swap")
        },
    )


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, sort_keys=True))
