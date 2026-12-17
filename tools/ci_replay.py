"""Recompute the pinned Phase 5 baseline before a separate CI attestation job."""

import argparse
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.phase5 import attest, replay  # noqa: E402


def compare(actual, reference):
    # Host executable digests travel with the new receipt. All scientific fields must match.
    def science(r):
        return {k: v for k, v in r.items() if k != "runtime"}

    if not actual.get("runtime") or science(actual) != science(reference):
        raise ValueError("replay differs from frozen predictions or training receipts")


def docker_command(root):
    # Import only the audited interpreter snapshot. No base image, workspace or credentials.
    with tempfile.TemporaryFile() as stream:
        with tarfile.open(fileobj=stream, mode="w") as archive:
            for child in sorted(root.iterdir()):
                archive.add(child, arcname=child.name)
        stream.seek(0)
        image = subprocess.check_output(
            ["/usr/bin/docker", "image", "import", "-"],
            stdin=stream,
            text=True,
            timeout=60,
        ).strip()
    attest.require(image.startswith("sha256:"), "unexpected image identifier")
    return [
        "/usr/bin/docker",
        "run",
        "--rm",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=64",
        "--memory=256m",
        image,
        replay.PYTHON,
        "-I",
        "-S",
        "-B",
        "-X",
        "utf8",
        "-c",
    ]


def run(backend="bwrap"):
    lock = json.loads(attest.LOCK.read_bytes())
    attest.validate_inputs(lock)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        runtime = attest.runtime(root)
        command = [
            replay.BWRAP,
            "--unshare-all",
            "--uid",
            "65534",
            "--gid",
            "65534",
            "--die-with-parent",
            "--new-session",
            "--clearenv",
            "--ro-bind",
            td,
            "/",
            "--",
            replay.PYTHON,
            "-I",
            "-S",
            "-B",
            "-X",
            "utf8",
            "-c",
        ]
        if backend == "docker":
            command = docker_command(root)
        probe = subprocess.check_output(
            [*command, "import os; print(os.geteuid(),os.getegid())"],
            env={},
            timeout=15,
        )
        attest.require(probe.strip() == b"65534 65534", "unexpected namespace identity")
        original = replay.ISOLATION
        try:
            replay.ISOLATION = command
            result = replay.replay()
        finally:
            replay.ISOLATION = original
        staged = {
            str(p.relative_to(root)): replay.sha(p.read_bytes())
            for p in root.rglob("*")
            if p.is_file()
        }
        attest.require(
            runtime["sha256"] == replay.sha(attest.canonical(staged))
            and attest.runtime() == runtime,
            "runtime drift",
        )
    attest.validate_inputs(lock)
    compare(result, json.loads(attest.REFERENCE.read_bytes()))
    return dict(
        schema="veriloop.ci.replay.v1",
        source=os.environ.get("GITHUB_SHA", "local"),
        namespace_uid=65534,
        backend=backend,
        driver_sha256=replay.sha(Path(__file__).read_bytes()),
        runtime=runtime,
        material=lock["material"],
        replay=result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--backend", choices=["docker", "bwrap"], default="bwrap")
    args = parser.parse_args()
    record = run(args.backend)
    attest.write_new(args.output, attest.canonical(record) + b"\n")
    print(
        json.dumps(
            {
                "decision": "PASS",
                "tasks": record["replay"]["tasks"],
                "source": record["source"],
            }
        )
    )
