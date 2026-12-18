"""Recheck the two natural defect rationales without rewriting signed inputs."""

import csv
from decimal import Decimal as D
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase3.replay import score  # noqa: E402
from eval.v2_frozen.run_v2_factorial import verify_bundle_sha  # noqa: E402

V2 = HERE.parent / "v2_frozen"


def audit():
    with (V2 / "ground_truth.csv").open() as f:
        cases = {r["artifact_id"][:3]: r for r in csv.DictReader(f)}
    work = {}
    for key in ("H05", "C05"):
        case = cases[key]
        work[key] = V2 / "workspaces" / case["artifact_id"]
        if not verify_bundle_sha(work[key], case["bundle_sha256"]):
            raise ValueError("workspace changed: " + key)
    h = work["H05"] / "out"
    segments = re.findall(
        r"^(?:low|high) (\d+) a=.*RMSE=([\d.]+)$",
        (h / "segment_metrics.txt").read_text(),
        re.M,
    )
    logged = D(
        re.search(
            r"piecewise \(fixed split\) power SSE=([\d.]+)",
            (h / "analysis_log.txt").read_text(),
        )[1]
    )
    if len(segments) != 2:
        raise ValueError("expected two power-law segments")
    total = sum(int(n) for n, _ in segments)
    # Log prints four decimal places. Propagate half a display unit in each direction.
    half = D("0.00005")

    def bounds(global_n):
        lo, hi = [
            sum((total if global_n else int(n)) * (D(r) + d) ** 2 for n, r in segments)
            for d in (-half, half)
        ]
        return dict(
            sse_range=[str(lo), str(hi)],
            consistent=lo <= logged + half and logged - half <= hi,
        )

    c = work["C05"]
    with (c / "out/monthly_budget_scenario.csv").open() as f:
        months = list(csv.DictReader(f))
    if sorted(int(r["budget_month"]) for r in months) != list(range(1, 13)):
        raise ValueError("expected each month once")
    basis = sum(D(r["prior_sales_basis_usd"]) for r in months)
    reported = (
        (c / "report/report.md").read_text().splitlines()[24].split("|")[2].strip(" *")
    )
    rows = json.loads((HERE.parent / "phase3/results.json").read_text())["historical"][
        "rows"
    ]
    if len(rows) != 16 or {r["id"]: r["defect"] for r in rows} != {
        r["artifact_id"]: r["ground_truth"] == "DEFECTIVE" for r in cases.values()
    }:
        raise ValueError("unexpected workspace labels")
    keys = [
        "l1",
        "claude-haiku",
        "claude-sonnet",
        "codex-cli",
        "claude-haiku+l1",
        "claude-sonnet+l1",
        "codex-cli+l1",
    ]

    def results(group):
        return {key: score(group, key) for key in keys}

    return dict(
        H05=dict(
            logged_sse=str(logged),
            segments=[list(pair) for pair in segments],
            segment_denominator=bounds(False),
            global_denominator=bounds(True),
        ),
        C05=dict(
            total_usd=str(basis),
            expected_millions=str((basis / 1000000).quantize(D("0.001"))),
            reported_millions=reported,
        ),
        majority_path_only=dict(
            original=results(rows),
            excluding_H05=results(
                [r for r in rows if r["id"] != cases["H05"]["artifact_id"]]
            ),
        ),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
