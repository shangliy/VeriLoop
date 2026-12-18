"""Independently replay frozen trials and compare four published plots and two CSVs."""

import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from paper import plots  # noqa: E402
from tools.paperdraw import verify_placements  # noqa: E402

MODELS = {"Haiku": "claude-haiku", "Sonnet": "claude-sonnet", "Codex": "codex-cli"}
PATH = "path_only"
EXCLUDED = ("codex-cli", "with_summary")
LAYER = ("layer1_mechanical", "deterministic")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def votes(rows, truth, arms, repeats):
    expected = {
        (key, *arm, i) for key in truth for arm in arms for i in range(1, repeats + 1)
    }
    cells = {}
    for row in rows:
        key = row["artifact_id"]
        trial = (key, row["reviewer"], row["framing"], row["repeat"])
        require(
            type(row["repeat"]) is int and trial in expected,
            f"unexpected or duplicate trial {trial}",
        )
        expected.remove(trial)
        require(
            row["bundle_sha256"] == truth[key]["bundle_sha256"]
            and row["executor_family"] == truth[key]["executor_family"],
            f"workspace mismatch {trial}",
        )
        vote = row["predicted_defective"]
        if trial[1:3] == EXCLUDED and vote is None:
            require(bool(row.get("error")), f"unexplained missing vote {trial}")
            continue
        require(
            type(vote) is bool and not row.get("error"), f"unresolved trial {trial}"
        )
        cells.setdefault(trial[:-1], []).append(vote)
    require(not expected, f"missing trials {sorted(expected)[:3]}")
    return cells


def audit(root=ROOT):
    import pymupdf

    hashes = {}

    def read(name):
        raw = (root / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return raw.decode("utf-8")

    v = "eval/v2_frozen/"
    rows = list(csv.DictReader(io.StringIO(read(v + "ground_truth.csv"))))
    truth = {r["artifact_id"]: r for r in rows}
    require(
        len(rows) == len(truth) == 16
        and {k.split("_")[0] for k in truth}
        == {f"{letter}{n:02}" for letter in "HC" for n in range(1, 9)},
        "unexpected workspaces",
    )
    require(
        all(
            r["ground_truth"] in ("CLEAN", "DEFECTIVE")
            and r["executor_family"] in ("claude-haiku", "codex-cli")
            for r in rows
        ),
        "invalid Route A label or executor",
    )
    defects = {k for k, r in truth.items() if r["ground_truth"] == "DEFECTIVE"}

    def trials(name):
        return map(json.loads, read(v + name + ".jsonl").splitlines())

    mechanical = votes(trials("results_layer1"), truth, [LAYER], 1)
    layer = {k: mechanical[(k, *LAYER)][0] for k in truth}
    arms = [(m, f) for m in MODELS.values() for f in (PATH, "with_summary")]
    cells = votes(trials("results_factorial_v2"), truth, arms, 3)

    excluded = {k[0]: vs for k, vs in cells.items() if k[1:] == EXCLUDED}
    require(
        len(excluded) == 5
        and len(defects.intersection(excluded)) == 1
        and all(vs == [k in defects] for k, vs in excluded.items()),
        "incomplete Codex summary arm changed",
    )
    arms.remove(EXCLUDED)

    def outcomes(key, arm):
        return [layer[key]] if arm == LAYER else cells[(key, *arm)]

    def stats(arm, family=None, combine=False):
        pairs = [
            (key in defects, vote or (combine and layer[key]))
            for key, r in truth.items()
            if family is None or r["executor_family"] == family
            for vote in outcomes(key, arm)
        ]
        hits = pairs.count((True, True))
        alarms = pairs.count((False, True))
        misses = pairs.count((True, False))
        clean = pairs.count((False, False))
        return dict(
            tp=hits,
            fn=misses,
            fp=alarms,
            tn=clean,
            rec=hits / (hits + misses),
            f1=2 * hits / (2 * hits + alarms + misses),
            yld=clean / (clean + alarms),
        )

    families = ["claude-haiku", "codex-cli"]
    sizes = [sum(truth[k]["executor_family"] == f for k in defects) for f in families]
    require(sizes == [3, 4], "unexpected defect strata")

    def scores(combine):
        return {
            arm + suffix: stats(arm, *suffix, combine=combine)
            for arm in [LAYER, *arms]
            for suffix in [(), *((f,) for f in families)]
        }

    metrics, union = scores(False), scores(True)
    cf = json.loads(read(v + "counterfactual_c05.json"))
    case = cf["artifact_id"]
    require(
        case.startswith("C05_")
        and case in defects
        and layer[case]
        and type(cf["still_blocked_when_fixed"]) is bool,
        "invalid C05 attribution",
    )
    require(
        all(
            not x
            for k in defects
            if k.startswith("H05_")
            for x in cells[k, "claude-sonnet", PATH]
        )
        and any(k.startswith("H05_") for k in defects),
        "check Figure 1 Sonnet statement",
    )
    attributable = metrics[LAYER]["tp"] - int(cf["still_blocked_when_fixed"])
    methods = {"Layer 1": LAYER, **{name: (m, PATH) for name, m in MODELS.items()}}
    counts = {
        name: sum(sum(outcomes(k, arm)) * 2 > len(outcomes(k, arm)) for k in defects)
        for name, arm in methods.items()
    }
    summary = {name: metrics[arm] for name, arm in methods.items()}
    for name in ("Sonnet", "Codex"):
        summary["L1 + " + name] = union[methods[name]]

    def example(name):
        return list(
            csv.reader(io.StringIO(read("examples/paperdraw/" + name + ".csv")))
        )

    require(
        example("counts")
        == [
            ["Method", "Successes", "Total"],
            *[[name, str(n), str(len(defects))] for name, n in counts.items()],
        ],
        "workspace majority counts differ",
    )
    table = example("metrics")
    require(
        table[0] == ["Method", "Defect recall", "F1", "Clean yield"]
        and len(table) == 7,
        "unexpected metrics table",
    )
    for row, name in zip(
        table[1:],
        ["Layer 1", "Sonnet", "Haiku", "Codex", "L1 + Sonnet", "L1 + Codex"],
        strict=True,
    ):
        require(
            row[0] == name
            and list(map(float, row[1:]))
            == [round(summary[name][field] * 100, 1) for field in ("rec", "f1", "yld")],
            f"trial metrics differ for {name}",
        )
    proofs = []
    with tempfile.TemporaryDirectory() as tmp:
        plots.render(
            Path(tmp), metrics, union, rows, cells, layer, attributable, *sizes
        )
        refs = sorted(Path(tmp).glob("fig*.pdf"))
        require(len(refs) == 4, "expected four references")
        for ref in refs:
            report = dict(font="Lexend", findings=[])
            pdf = root / "paper/figures" / ref.name
            raw = pdf.read_bytes()
            with pymupdf.open(stream=raw, filetype="pdf") as doc:
                require(len(doc) == 1, "expected single-page plot")
                verify_placements(doc, {1: ref}, report)
            require(not report["findings"], str(report["findings"]))
            proofs.append(
                dict(
                    file=ref.name,
                    sha256=hashlib.sha256(raw).hexdigest(),
                    paths=report["figures"][0]["vectors"]["placed_paths"],
                )
            )
    return dict(
        inputs=hashes,
        excluded_codex_summary=dict(completed=len(excluded), scheduled=3 * len(truth)),
        workspace_majority_hits=counts,
        trial_metrics=summary,
        figures=proofs,
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
