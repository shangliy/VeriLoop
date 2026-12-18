"""Predict from PDF text before comparing with archived LaTeX diagnostics."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from tools.pdf_audit import UNRESOLVED_RE  # noqa: E402
from eval.phase6.inventory import REV, UP, WORKFLOWS  # noqa: E402

SETS = {
    "DataLeakage": ("workflow_comparison/results.json", 20),
    "MetricMisuse": ("phase6/archive.json", 33),
}
METHODS = ("literal", "veriloop")
OUTPUT = re.compile(
    rb"Output written on [^\n]*?\.pdf\s*\(\s*(\d+)\s+pages?,\s*(\d+)\s+bytes\)\."
)
WARN = re.compile(
    rb"(?:LaTeX|Package natbib) Warning: (?:There were undefined (?:references|citations)|(?:Citation|Reference) [^\n]*?undefined)",
    re.I,
)


def git(*args):
    return subprocess.check_output(["git", "-C", str(UP), *args])


def index():
    files = {}
    for line in git("ls-tree", "-rz", REV).decode().rstrip("\0").split("\0"):
        info, path = line.split("\t", 1)
        mode, kind, oid = info.split()
        if mode in ("100644", "100755") and kind == "blob":
            files[path] = oid
    return files


def cases():
    for group, (source, n) in SETS.items():
        old = json.loads((HERE.parent / source).read_text())
        if old["revision"] != REV or len(old["tasks"]) != n:
            raise ValueError(group)
        for pair, task in sorted(old["tasks"].items()):
            for i, workflow in enumerate(WORKFLOWS):
                item = task[workflow]
                folder = f"{workflow}/generated_research/{group}/{pair}/"
                pdf = folder + ("tex/" if i else "") + item["pdf"]
                log = folder + ("tex/temp.log" if i else "latex/template.log")
                yield group, pair, workflow, pdf, log, item
    for i in range(1, 8):
        base = f"AgentLaboratory/generated_research/BenchmarkIssue/research_dir/research_dir_0_lab_{i}/tex/temp."
        yield "BenchmarkIssue", str(i), WORKFLOWS[1], base + "pdf", base + "log", {}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def predict():
    files = index()
    overlap = {
        oid for name, oid in files.items() if name.startswith("pitfall_detection/")
    }
    records = []
    for group, pair, w, pdf, log, old in cases():
        raw = git("cat-file", "blob", files[pdf])
        if old and sha(raw) != old["pdf_sha256"]:
            raise ValueError(pdf)
        text = subprocess.run(
            ["pdftotext", "-", "-"],
            input=raw,
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout.decode()
        if not text.strip():
            raise ValueError(pdf)
        hits = len(UNRESOLVED_RE.findall(text))
        if old and hits != old["unresolved"]:
            raise ValueError("prior extraction differs: " + pdf)
        records.append(
            dict(
                group=group,
                pair=pair,
                workflow=w,
                pdf=pdf,
                sha256=sha(raw),
                text_sha256=sha(text.encode()),
                size=len(raw),
                pages=text.count("\f"),
                overlap=files[pdf] in overlap,
                literal="??" in text,
                veriloop=bool(hits),
            )
        )
    freq = Counter(r["sha256"] for r in records)
    for r in records:
        r["duplicate"] = freq[r["sha256"]] > 1
    return dict(revision=REV, records=records)


def diagnostic(row, raw):
    if raw is None:
        return "missing"
    outputs = OUTPUT.findall(raw)
    if len(outputs) != 1:
        return "no_unique_output"
    pages, size = map(int, outputs[0])
    if (pages, size) != (row["pages"], row["size"]):
        return "mismatch"
    return "warning" if WARN.search(raw) else "clear"


def score(predictions):
    if predict() != predictions:
        raise ValueError("frozen predictions differ")
    files = index()
    records = []
    for r, (_, _, _, _, path, old) in zip(predictions["records"], cases(), strict=True):
        raw = git("cat-file", "blob", files[path]) if path in files else None
        if old and (raw is None or sha(raw) != old["compile_sha256"]):
            raise ValueError(path)
        records.append(
            dict(
                **r,
                log=path,
                log_sha256=sha(raw) if raw else None,
                status=diagnostic(r, raw),
            )
        )
    return dict(summary=summarize(records), records=records)


def eligible(r):
    return (
        r["status"] in ("warning", "clear") and not r["overlap"] and not r["duplicate"]
    )


def summarize(rows):
    pairs = Counter((r["group"], r["pair"]) for r in rows if eligible(r))
    result = {}
    for group, w in sorted({(r["group"], r["workflow"]) for r in rows}):
        subset = [r for r in rows if (r["group"], r["workflow"]) == (group, w)]
        usable = [r for r in subset if eligible(r)]
        cells = {}
        for method in METHODS:
            cells[method] = dict(
                Counter(
                    ("flag" if r[method] else "pass") + "_" + r["status"]
                    for r in usable
                )
            )
        result[group + "/" + w] = dict(
            total=len(subset),
            status=dict(Counter(r["status"] for r in subset)),
            eligible=len(usable),
            paired=sum(pairs[group, r["pair"]] == 2 for r in usable),
            methods=cells,
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("predict", "score"))
    mode = p.parse_args().mode
    result = (
        predict()
        if mode == "predict"
        else score(json.loads((HERE / "predictions.json").read_text()))
    )
    print(json.dumps(result, indent=2, sort_keys=True))
