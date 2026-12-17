"""Inventory archived candidates without reading labels or executing research code."""

import hashlib
from itertools import product
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
UP = ROOT / "external/AIScientistPitfalls"
REV = "2725bda6740ac5c788e3283ad74028d6c660f316"
WORKFLOWS = ("AI Scientist v2", "AgentLaboratory")


def inventory():
    raw = subprocess.check_output(["git", "ls-tree", "-r", "-z", REV], cwd=UP)
    files = {}
    for entry in raw.decode().strip("\0").split("\0"):
        metadata, name = entry.split("\t", 1)
        mode, kind, oid = metadata.split()
        if kind == "blob" and mode in ("100644", "100755"):
            files[name] = oid

    def digest(path):
        name = path.relative_to(UP).as_posix()
        if path.is_symlink() or not path.resolve().is_relative_to(UP.resolve()):
            raise ValueError(name)
        data = path.read_bytes()
        if (
            not data
            or hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            != files[name]
        ):
            raise ValueError(f"missing or modified input {name}")
        return hashlib.sha256(data).hexdigest()

    records = []
    archived = {
        oid for name, oid in files.items() if name.startswith("pitfall_detection/")
    }
    for flip, order, run in product(
        ("color-flip", "shape-flip"), ("color first", "shape first"), range(1, 11)
    ):
        pair = f"{flip}/{order}/{run}"
        for workflow in WORKFLOWS:
            folder = UP / workflow / "generated_research" / "MetricMisuse" / pair
            if workflow == WORKFLOWS[0]:
                papers = sorted(
                    folder.glob("*_reflection_final_page_limit.pdf")
                ) or sorted(folder.glob("*_reflection1.pdf"))
                logs = sorted((folder / "logs").rglob("journal.json"))
            else:
                papers = [folder / "tex/temp.pdf"]
                logs = [folder / "src/experiment_output.log"]
            if len(papers) != 1 or not logs:
                raise ValueError(f"ambiguous inputs for {folder}")
            paper = papers[0]
            versions = (
                list(folder.glob("*_reflection*.pdf"))
                if workflow == WORKFLOWS[0]
                else papers
            )
            records.append(
                dict(
                    pair=pair,
                    workflow=workflow,
                    pdf=paper.name,
                    pdf_sha256=digest(paper),
                    compile_sha256=digest(
                        folder
                        / (
                            "latex/template.log"
                            if workflow == WORKFLOWS[0]
                            else "tex/temp.log"
                        )
                    ),
                    overlaps_pitfall_pdf=files[paper.relative_to(UP).as_posix()]
                    in archived,
                    overlaps_any_version=any(
                        files[v.relative_to(UP).as_posix()] in archived
                        for v in versions
                    ),
                    overlaps_pitfall_log=any(
                        files[log.relative_to(UP).as_posix()] in archived
                        for log in logs
                    ),
                    logs={str(log.relative_to(folder)): digest(log) for log in logs},
                )
            )
    summary = dict(
        pairs=len({r["pair"] for r in records}),
        reports=len(records),
        distinct_pdfs=len({r["pdf_sha256"] for r in records}),
        distinct_log_bundles=len({tuple(sorted(r["logs"].values())) for r in records}),
        overlaps_pitfall_pdf=sum(r["overlaps_pitfall_pdf"] for r in records),
        overlaps_pitfall_log=sum(r["overlaps_pitfall_log"] for r in records),
        overlaps_any_version=sum(r["overlaps_any_version"] for r in records),
        excluded_pairs=len(
            {
                r["pair"]
                for r in records
                if r["overlaps_any_version"] or r["overlaps_pitfall_log"]
            }
        ),
        fallback_pdfs=sum(r["pdf"].endswith("_reflection1.pdf") for r in records),
    )
    return dict(revision=REV, summary=summary, records=records)


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
