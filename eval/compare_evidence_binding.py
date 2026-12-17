"""Controlled regression cases comparing log-wide tracing and explicit binding.

Run from the repository root. These fixtures are intentionally visible to developers.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import evidence_binding as eb  # noqa: E402


def compare():
    template = "Candidate test accuracy on toy for seed 1 was {{accuracy}}."
    spec = {
        "version": 1,
        "lines": [template],
        "metrics": {
            "accuracy": {
                "source": "results.csv",
                "experiment_id": "candidate",
                "dataset": "toy",
                "split": "test",
                "metric": "accuracy",
                "unit": "fraction",
                "seeds": [1],
                "op": "value",
                "decimals": 4,
            }
        },
    }
    cases = [
        ("correct", "0.8300", "PASS"),
        ("wrong_split", "0.9412", "BLOCK"),
        ("wrong_metric", "0.9312", "BLOCK"),
        ("wrong_dataset", "0.9212", "BLOCK"),
        ("wrong_seed", "0.9112", "BLOCK"),
        ("wrong_experiment", "0.7900", "BLOCK"),
        ("absent", "0.1234", "BLOCK"),
        ("wrong_sign", "-0.8300", "BLOCK"),
    ]
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        source = ws / "results.csv"
        shutil.copyfile(ROOT / "examples/evidence-binding/results.csv", source)
        report = ws / "report.md"
        (ws / eb.SPEC).write_text(json.dumps(spec))
        (ws / eb.LOCK).write_text(json.dumps(eb.build(ws)))
        rows = []
        for case, literal, expected in cases:
            report.write_text(template.replace("{{accuracy}}", literal))
            p = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "skills/research-loop/scripts/trace_numbers.py"),
                    str(report),
                    "--logs",
                    str(source),
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
            if p.returncode not in (0, 1) or not isinstance(
                json.loads(p.stdout).get("traced"), int
            ):
                raise RuntimeError(p.stderr or p.stdout)
            rows.append(
                {
                    "case": case,
                    "reported": literal,
                    "expected": expected,
                    "trace": "PASS" if p.returncode == 0 else "BLOCK",
                    "binding": eb.verify(ws, report)[0]["decision"],
                }
            )
        return rows


if __name__ == "__main__":
    results = compare()
    print(json.dumps(results, indent=2))
    sys.exit(int(any(r["binding"] != r["expected"] for r in results)))
