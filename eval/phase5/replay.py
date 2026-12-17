"""Offline T0 replay of the pinned Sci and SPR first-token baseline on Linux."""

import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BWRAP = "/usr/bin/bwrap"
PYTHON = "/usr/bin/python3"
ISOLATION = [
    BWRAP,
    "--unshare-all",
    "--die-with-parent",
    "--new-session",
    "--clearenv",
    "--ro-bind",
    "/usr/lib",
    "/usr/lib",
    "--ro-bind",
    "/usr/lib64",
    "/usr/lib64",
    "--ro-bind",
    PYTHON,
    PYTHON,
    "--symlink",
    "usr/lib",
    "/lib",
    "--symlink",
    "usr/lib64",
    "/lib64",
    "--remount-ro",
    "/",
    "--",
    PYTHON,
    "-I",
    "-S",
    "-B",
    "-X",
    "utf8",
    "-c",
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, digest):
    raw = path.read_bytes()
    if sha(raw) != digest:
        raise ValueError(f"hash mismatch: {path.name}")
    return raw


def run(source, stage, payload):
    raw = json.dumps(payload, separators=(",", ":")).encode()
    proc = subprocess.run(
        [*ISOLATION, source, stage], input=raw, capture_output=True, env={}, timeout=30
    )
    if proc.returncode:
        raise ValueError(
            f"{stage} failed: {proc.stderr.decode(errors='replace')[:500]}"
        )
    return proc.stdout, dict(input_sha256=sha(raw), output_sha256=sha(proc.stdout))


def prepare(raw, training):
    reader = csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
    )
    rows = []
    for i, row in enumerate(reader):
        token = row.get("token_0") or row["sequence"].split()[0]
        rows.append(
            [token, row["label"]] if training else [row.get("id", str(i)), token]
        )
    if not rows:
        raise ValueError("empty split")
    return rows


def replay():
    config = (HERE / "protocol.json").read_bytes()
    pins = json.loads(config)["sha256"]
    source = pinned(HERE / "worker.py", pins["worker"]).decode()
    pinned(HERE / "replay.py", pins["runner"])
    manifest = json.loads(pinned(ROOT / "eval/phase3/inputs.json", pins["manifest"]))
    original = json.loads(pinned(ROOT / "eval/phase3/results.json", pins["tasks"]))[
        "external"
    ]
    reference = json.loads(
        pinned(ROOT / "eval/phase4/classification.json", pins["reference"])
    )
    paths = {
        digest: ROOT / name
        for name, digest in manifest.items()
        if name.startswith("external/") and name.endswith(".csv")
    }
    rows = []
    for suite in ("sci", "spr"):
        targets = {r["id"]: r for r in reference[suite]}
        tasks = original[suite + "_token"]["rows"]
        if (
            len(tasks) != 20
            or len(targets) != 20
            or set(targets) != {t["id"] for t in tasks}
        ):
            raise ValueError("unexpected task set")
        for task in tasks:
            train, test = [task["inputs"][s] for s in ("train", "test")]
            training = prepare(pinned(paths[train], train), True)
            model, fit_receipt = run(source, "fit", training)
            inputs = prepare(pinned(paths[test], test), False)
            predictions, predict_receipt = run(
                source, "predict", dict(model=json.loads(model), inputs=inputs)
            )
            expected = targets[task["id"]]
            if (
                len(inputs) != expected["total"]
                or sha(predictions) != expected["predictions_sha256"]
            ):
                raise ValueError(f"prediction mismatch for {task['id']}")
            rows.append(
                dict(
                    suite=suite,
                    id=task["id"],
                    train_sha256=train,
                    test_sha256=test,
                    train_rows=len(training),
                    test_rows=len(inputs),
                    fit=fit_receipt,
                    predict=predict_receipt,
                )
            )
    return dict(
        decision="PASS",
        trust="T0",
        protocol_sha256=sha(config),
        worker_sha256=pins["worker"],
        runtime={p: sha(Path(p).read_bytes()) for p in [BWRAP, PYTHON]},
        tasks=len(rows),
        test_rows=sum(r["test_rows"] for r in rows),
        receipts=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        help="write a new receipt file only after all comparisons pass",
    )
    args = parser.parse_args()
    try:
        result = replay()
        if args.output:
            with args.output.open("x") as f:
                json.dump(result, f, indent=2, sort_keys=True)
                f.write("\n")
            del result["receipts"]
        print(json.dumps(result, sort_keys=True))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        csv.Error,
        subprocess.TimeoutExpired,
    ) as exc:
        print(json.dumps(dict(decision="BLOCK", error=str(exc))), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
