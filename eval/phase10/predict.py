"""Predict on the two text fields only. No labels or row positions reach a detector."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from tools.source_audit import judge, digest  # noqa: E402

DATA = "01e9ab2337cafb3fa1c590311cd082a7628a3e239fbcd0ad2757a0e9aaa71b40"
MODEL = "6c749ce3425cd33b46d187e45b92bbf96ee12ec7"
LABELS = ["contradiction", "entailment", "neutral"]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_table(path):
    raw = path.read_bytes()
    if sha(raw) != DATA:
        raise ValueError("unexpected dataset digest")
    rows = list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))
    if len(rows) != 1034:
        raise ValueError("unexpected size")
    return rows


def clean(t):
    return " ".join(t.split())


def pair(row):
    return clean(row["Cited_content"]), clean(row["Citation_context"])


def key(texts):
    return sha(json.dumps(texts, ensure_ascii=False).encode())


def screen(source, claim):
    # Exercise the existing wording checks after a hypothetical positive review.
    item = dict(
        text=claim,
        quote=source,
        line=1,
        source_line=1,
        source_sha256=digest(source.encode()),
        relation="supports",
        reviewer="simulation",
        rationale="assumed support for wording stress test",
    )
    result, reason = judge(item, [claim], source.encode())
    if result not in ("PASS", "REVIEW"):
        raise ValueError(reason)
    return result == "REVIEW"


def check_model(folder):
    for line in (HERE / "model.sha256").read_text().splitlines():
        expected, name = line.split()
        with (folder / name).open("rb") as f:
            h = hashlib.sha256()
            for data in iter(lambda: f.read(1024 * 1024), b""):
                h.update(data)
        if h.hexdigest() != expected:
            raise ValueError(name)


def run(path, folder, out):
    import torch
    import transformers
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    pairs = sorted(set(map(pair, read_table(path))), key=key)
    check_model(folder)
    torch.set_num_threads(5)
    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        folder, local_files_only=True, use_safetensors=True
    ).eval()
    if model.config.id2label != dict(enumerate(LABELS)):
        raise ValueError("unexpected classifier")
    encoded = []
    for source, claim in pairs:
        tokens = tokenizer(source, claim, truncation=False, verbose=False)
        length = len(tokens["input_ids"])
        if length > 512:
            tokens = tokenizer(
                source, claim, truncation="longest_first", max_length=512
            )
        encoded.append((key((source, claim)), screen(source, claim), length, tokens))
    encoded.sort(key=lambda r: len(r[3]["input_ids"]))
    with torch.inference_mode(), out.open("x") as f:
        print(
            json.dumps(
                dict(
                    data=DATA,
                    model=MODEL,
                    torch=str(torch.__version__),
                    transformers=transformers.__version__,
                )
            ),
            file=f,
            flush=True,
        )
        for i in range(0, len(encoded), 4):
            batch = encoded[i : i + 4]
            tokens = tokenizer.pad([r[3] for r in batch], return_tensors="pt")
            logits = model(**tokens).logits
            if not torch.isfinite(logits).all():
                raise ValueError("invalid scores")
            for (k, rule, length, _), scores in zip(
                batch, logits.tolist(), strict=True
            ):
                print(
                    json.dumps(dict(key=k, rule=rule, length=length, logits=scores)),
                    file=f,
                    flush=True,
                )
    check_model(folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("data", "model", "out"):
        p.add_argument(k, type=Path)
    args = p.parse_args()
    run(args.data, args.model, args.out)
