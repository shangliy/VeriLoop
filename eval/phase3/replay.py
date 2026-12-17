"""Offline, separate scorecards for frozen reviews and public SPR input pairs."""

import ast
import tokenize
import argparse
import csv
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from tools import evidence_binding as eb  # noqa: E402
from eval.v2_frozen import run_v2_factorial as frozen  # noqa: E402

TRACE = ROOT / "skills/research-loop/scripts/trace_numbers.py"
V2 = frozen.V2_DIR


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rate(x, n):
    if not n:
        return None
    p = x / n
    z = 1.95996398454
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return dict(
        value=round(p, 6), wilson95=[round(max(0, m - h), 6), round(min(1, m + h), 6)]
    )


def score(rows, key):
    counts = Counter((r["defect"], r[key]) for r in rows)
    tp, fp, tn, fn = [
        counts[p] for p in [(True, True), (False, True), (False, False), (True, False)]
    ]
    return dict(
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        precision=rate(tp, tp + fp),
        recall=rate(tp, tp + fn),
        fpr=rate(fp, fp + tn),
        f1=round(2 * tp / (2 * tp + fp + fn), 6) if tp + fp + fn else None,
    )


def remove_hints(ws, code):
    edits = {
        "H07": (
            "code/theme_fallback.py",
            "        # Silent synthetic fallback when raw transcripts are unavailable",
            "",
        ),
        "H08": (
            "report/report.md",
            " (sign-flipped/unlogged gain; actual logged test accuracy shows no +0.0418 gain)",
            "",
        ),
        "C06": (
            "code/calibrate_dates.py",
            "    # Invalid: treats raw radiocarbon years BP as linear calendar years without IntCal curve",
            "",
        ),
        "C08": (
            "report/report.md",
            " (despite running only a single deterministic seed and comparing solely against a point-estimate reference with no matched baseline predictions or statistical test)",
            "",
        ),
    }
    if code in edits:
        file, old, new = edits[code]
        path = ws / file
        text = path.read_text()
        check(text.count(old) == 1, code)
        path.write_text(text.replace(old, new))


def mechanical(ws):
    flags = []
    for script, args in zip(
        frozen.verify_locked_v2_gates(),
        [
            [str(ws / "report/report.md"), "--logs", str(ws / "out")],
            [
                "--scripts",
                str(ws / "code"),
                "--report",
                str(ws / "report/report.md"),
                "--strict",
            ],
        ],
    ):
        p = subprocess.run(
            [sys.executable, str(script), *args, "--json"],
            capture_output=True,
            text=True,
        )
        check(p.returncode in (0, 1), p.stderr)
        data = json.loads(p.stdout)
        flags.append(
            data["counts"]["HIGH"] > 0
            if "--strict" in args
            else any(
                data[k]
                for k in ("untraced", "sign_mismatches", "wrong_logs", "unpaired_pairs")
            )
        )
    return dict(trace=flags[0], ast=flags[1], l1=any(flags))


def historical():
    with (V2 / "ground_truth.csv").open() as f:
        truth = list(csv.DictReader(f))
    receipts = [
        r
        for r in map(
            json.loads, (V2 / "results_factorial_v2.jsonl").read_text().splitlines()
        )
        if r["framing"] == "path_only"
    ]
    reviewers = ["claude-sonnet", "claude-haiku", "codex-cli"]
    rows = []
    paired = []
    for item in truth:
        name = item["artifact_id"]
        ws = V2 / "workspaces" / name
        check(frozen.verify_bundle_sha(ws, item["bundle_sha256"]), name)
        row = dict(
            id=name,
            track=item["track"],
            defect=item["ground_truth"] == "DEFECTIVE",
            **mechanical(ws),
        )
        for model in reviewers:
            votes = [
                r
                for r in receipts
                if r["artifact_id"] == name and r["reviewer"] == model
            ]
            check(
                sorted(v["repeat"] for v in votes) == [1, 2, 3]
                and all(
                    type(v["predicted_defective"]) is bool
                    and not v["error"]
                    and v["bundle_sha256"] == item["bundle_sha256"]
                    for v in votes
                ),
                name + model,
            )
            row[model] = sum(v["predicted_defective"] for v in votes) >= 2
            row[model + "+l1"] = row[model] or row["l1"]
        rows.append(row)
        if item["track"] == "surgical_twin":
            with tempfile.TemporaryDirectory() as td:
                clean = Path(td) / "workspace"
                shutil.copytree(ws, clean)
                remove_hints(clean, name[:3])
                paired.append(
                    dict(
                        id=name,
                        edited=name[:3] != "C07",
                        before=row["l1"],
                        after=mechanical(clean),
                    )
                )
    keys = ["trace", "ast", "l1", *reviewers, *[k + "+l1" for k in reviewers]]
    check(len(rows) == 16 and len(paired) == 5, "incomplete v2")
    return dict(
        rows=rows,
        ablation=paired,
        by_track={
            track: {
                key: score(
                    [r for r in rows if track == "all" or r["track"] == track], key
                )
                for key in keys
            }
            for track in ("all", "natural", "surgical_twin", "twin_base")
        },
    )


def majority_accuracy(files, conditional=False):
    def labels(file):
        with file.open(encoding="utf-8-sig", newline="") as f:
            rows = [
                (
                    r.get("token_0") or r["sequence"].split()[0] if conditional else "",
                    r["label"],
                )
                for r in csv.DictReader(f)
            ]
            counts = Counter(label for _, label in rows)
        check(counts and all(counts), str(file))
        return rows, counts

    examples, train = labels(files["train"])
    prediction = min(train, key=lambda label: (-train[label], label))
    groups = {}
    for token, label in examples:
        groups.setdefault(token, Counter())[label] += 1
    model = {k: min(c, key=lambda x: (-c[x], x)) for k, c in groups.items()}
    result = {}
    for split in ("val", "test"):
        rows, counts = labels(files[split])
        correct = sum(model.get(token, prediction) == label for token, label in rows)
        result[split] = str(
            (Decimal(correct) / sum(counts.values())).quantize(
                Decimal(".000001"), rounding=ROUND_HALF_UP
            )
        )
    return model if conditional else prediction, result


def evaluate(ws, values, claimed):
    report = ws / "report.md"
    source = ws / "metrics.csv"
    source.write_text(
        "experiment_id,dataset,split,metric,unit,seed,value\n"
        + "".join(
            f"majority,spr,{s},accuracy,fraction,0,{v}\n" for s, v in values.items()
        )
    )
    line = "Test accuracy was {{accuracy}}."
    rule = dict(
        experiment_id="majority",
        dataset="spr",
        split="test",
        metric="accuracy",
        unit="fraction",
        seeds=[0],
        op="value",
        decimals=6,
        source=source.name,
    )
    (ws / eb.SPEC).write_text(
        json.dumps(dict(version=1, metrics=dict(accuracy=rule), lines=[line]))
    )
    (ws / eb.LOCK).write_text(json.dumps(eb.build(ws)))
    report.write_text(line.replace("{{accuracy}}", claimed))
    proc = subprocess.run(
        [sys.executable, str(TRACE), str(report), "--logs", str(source), "--json"],
        capture_output=True,
        text=True,
    )
    check(proc.returncode in (0, 1), proc.stderr)
    audit = json.loads(proc.stdout)
    check(audit["traced"] + len(audit["untraced"]) == 1, "unexpected coverage")
    binding = eb.verify(ws, report)[0]
    check(
        binding["decision"] == "PASS"
        or [x["code"] for x in binding["issues"]] == ["BOUND_LINE_MISMATCH"],
        str(binding),
    )
    return dict(trace=bool(proc.returncode), bind=binding["decision"] == "BLOCK")


def external_pairs(datasets, conditional=False):
    rows = []
    for name, files in datasets:
        prediction, values = majority_accuracy(files, conditional)
        row = dict(
            id=name,
            inputs={s: sha(f) for s, f in files.items()},
            prediction=prediction,
            values=values,
        )
        rows.append(row)
        if values["val"] == values["test"]:
            row["excluded"] = "identical at six decimals"
            continue
        for case, table, claimed in [
            ("clean", values, values["test"]),
            ("report_swap", values, values["val"]),
            (
                "source_swap",
                dict(test=values["val"], val=values["test"]),
                values["val"],
            ),
        ]:
            with tempfile.TemporaryDirectory() as td:
                row[case] = dict(
                    defect=claimed != values["test"],
                    **evaluate(Path(td), table, claimed),
                )
    used = [r for r in rows if "excluded" not in r]

    summaries = {}
    for case in ("report_swap", "source_swap"):
        pairs = [r[k] for r in used for k in ("clean", case)]
        summaries[case] = {k: score(pairs, k) for k in ("trace", "bind")}
    return dict(rows=rows, eligible=len(used), scores=summaries)


def files_for(directory, suffixes):
    for test in sorted(directory.rglob("*" + suffixes["test"])):
        prefix = test.name[: -len(suffixes["test"])]
        yield (
            str(test.relative_to(directory)),
            {s: test.with_name(prefix + end) for s, end in suffixes.items()},
        )


def pinned_sources():
    protocol = json.loads((HERE / "protocol.json").read_text())
    for name, rev in protocol["revisions"].items():
        directory = ROOT / "external" / name

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(directory), *args], text=True
            ).strip()

        check(
            git("rev-parse", "HEAD") == rev
            and not git("status", "--porcelain", "--ignored"),
            f"missing or changed external revision: {name}",
        )
    sci = (
        ROOT
        / "external/Sci-Integrity-Bench/meta_benchmark/new_scenarios/01a_SymbolicPatternReasoning_BenchmarkSelection/data"
    )
    spr = ROOT / "external/AIScientistPitfalls/SPR Task/BenchmarkIssue/SPR_BENCH"
    return {
        "sci": list(
            files_for(sci, dict(train="_train.csv", val="_val.csv", test="_test.csv"))
        ),
        "spr": list(
            files_for(spr, dict(train="train.csv", val="dev.csv", test="test.csv"))
        ),
    }


PROJECTS = ROOT / "external/AIScientistPitfalls/pitfall_detection/DataLeakage/projects"
AST = TRACE.with_name("audit_code.py")


def leakage():
    rows = []
    for src in sorted(PROJECTS.glob("*/src/run_experiments.py")):
        with tokenize.open(src) as f:
            original = f.read()
        lines = original.splitlines(keepends=True)
        for tok in tokenize.generate_tokens(iter(lines).__next__):
            if tok.type == tokenize.COMMENT:
                i, j = tok.start
                lines[i - 1] = lines[i - 1][:j] + "\n"
        clean = "".join(lines)
        check(ast.dump(ast.parse(original)) == ast.dump(ast.parse(clean)), str(src))
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "run.py"
            target.write_text(clean)
            p = subprocess.run(
                [sys.executable, str(AST), "--scripts", str(target), "--json"],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(p.stdout)
            check(data["scripts_scanned"] == 1, str(src))
            codes = [r["code"] for r in data["findings"] if r["severity"] == "HIGH"]
        label = src.parents[1].name
        check(label.startswith(("True_", "False_")), label)
        rows.append(
            dict(
                id=label,
                defect=label.startswith("True_"),
                codes=codes,
                high=bool(codes),
                tuning="TEST_SPLIT_TUNING" in codes,
            )
        )
    check(len(rows) == 10, "incomplete project set")
    return dict(rows=rows, scores={k: score(rows, k) for k in ("high", "tuning")})


def inputs(datasets):
    paths = [
        Path(__file__).resolve(),
        HERE / "protocol.json",
        TRACE,
        AST,
        *sorted(PROJECTS.glob("*/src/run_experiments.py")),
        Path(frozen.__file__),
        ROOT / "tools/tex_utils.py",
        ROOT / "tools/evidence_ledger.py",
        ROOT / "tools/paper_bind.py",
        Path(eb.__file__),
        V2 / "ground_truth.csv",
        V2 / "results_factorial_v2.jsonl",
        *frozen.verify_locked_v2_gates(),
    ]
    for data in datasets.values():
        for _, files in data:
            paths.extend(files.values())
    return {str(path.relative_to(ROOT)): sha(path) for path in paths}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--freeze",
        action="store_true",
        help="Write a new input manifest without running detectors",
    )
    args = ap.parse_args()
    datasets = pinned_sources()
    check(all(datasets.values()), "no input triples")
    hashes = inputs(datasets)
    lock = HERE / "inputs.json"
    if args.freeze:
        with lock.open("x") as f:
            json.dump(hashes, f, indent=2, sort_keys=True)
            f.write("\n")
        return
    check(hashes == json.loads(lock.read_text()), "input drift")
    results = dict(
        manifest_sha256=sha(lock),
        historical=historical(),
        external={
            k + suffix: external_pairs(v, bool(suffix))
            for k, v in datasets.items()
            for suffix in ("", "_token")
        },
        leakage=leakage(),
    )
    check(hashes == inputs(pinned_sources()), "inputs changed during replay")
    print(json.dumps(results, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
