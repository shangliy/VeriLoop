"""Exact normalized whole-field overlap. Compare with the pre-study evaluation tree and Phase 9 PDFs."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import io

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval.phase10.predict import clean, pair, read_table, sha  # noqa: E402
from eval.phase9.references import git, index  # noqa: E402

BASE = "0311df9376fcffdf4350351d2ab53490591c63c4"


def project():
    archive = subprocess.check_output(["git", "archive", BASE, "eval"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        for f in files:
            if f.isfile() and not f.name.endswith((".png", ".pdf")):
                yield f.name, files.extractfile(f).read().decode()


def papers():
    files = index()
    records = json.loads(
        subprocess.check_output(
            ["git", "show", BASE + ":eval/phase9/predictions.json"], cwd=ROOT
        )
    )["records"]
    for r in records:
        raw = git("cat-file", "blob", files[r["pdf"]])
        if sha(raw) != r["sha256"]:
            raise ValueError(r["pdf"])
        txt = subprocess.run(
            ["pdftotext", "-", "-"],
            input=raw,
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
        if sha(txt) != r["text_sha256"]:
            raise ValueError("different Poppler extraction")
        yield r["pdf"], txt.decode()


def compare(rows, docs):
    fields = [set(), set()]
    for r in rows:
        for values, text in zip(fields, pair(r), strict=True):
            values.add(text.casefold())
    hits = []
    count = 0
    for name, text in docs:
        count += 1
        normalized = clean(text).casefold()
        for kind, values in zip(("source", "claim"), fields, strict=True):
            for v in sorted(values):
                if v in normalized:
                    hits.append(dict(file=name, field=kind, sha256=sha(v.encode())))
    return dict(
        files=count,
        distinct_sources=len(fields[0]),
        distinct_claims=len(fields[1]),
        hits=hits,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    args = p.parse_args()
    rows = read_table(args.data)
    print(
        json.dumps(
            dict(
                base=BASE,
                project=compare(rows, project()),
                papers=compare(rows, papers()),
            ),
            indent=2,
        )
    )
