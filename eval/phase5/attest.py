"""Pin the local worker runtime, replay, and sign a detached Ed25519 receipt."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

if __package__:
    from . import replay
else:
    import replay

HERE = Path(__file__).resolve().parent
LOCK = HERE / "environment.json"
REFERENCE = HERE / "receipts.json"
DOMAIN = b"veriloop.phase5.replay.v1\x00"


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sources():
    paths = sorted(HERE.rglob("*.py"))
    files = {p.relative_to(HERE).as_posix(): replay.sha(p.read_bytes()) for p in paths}
    return dict(files=files, sha256=replay.sha(canonical(files)))


def runtime(destination=None):
    """Only these files are available under the worker's read-only root."""
    lib = Path("/usr/lib/python3.12")
    native = Path("/usr/lib/x86_64-linux-gnu")
    files = {
        "usr/bin/python3": Path(replay.PYTHON),
        "lib64/ld-linux-x86-64.so.2": native / "ld-linux-x86-64.so.2",
    }
    for name in ("libc.so.6", "libexpat.so.1", "libm.so.6", "libz.so.1"):
        files["lib/x86_64-linux-gnu/" + name] = native / name
    for path in [
        *lib.rglob("*.py"),
        lib / "lib-dynload/_json.cpython-312-x86_64-linux-gnu.so",
    ]:
        if not path.is_symlink():
            files[str(path.relative_to("/"))] = path
    hashes = {}
    for name, path in sorted(files.items()):
        raw = path.read_bytes()
        hashes[name] = replay.sha(raw)
        if destination:
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            target.chmod(0o555 if os.access(path, os.X_OK) else 0o444)
    return dict(
        files=len(hashes),
        sha256=replay.sha(canonical(hashes)),
        bwrap_sha256=replay.sha(Path(replay.BWRAP).read_bytes()),
    )


def material():
    return dict(
        code=sources(),
        protocol_sha256=replay.sha((HERE / "protocol.json").read_bytes()),
        reference_sha256=replay.sha(REFERENCE.read_bytes()),
    )


def validate_inputs(data):
    require(data["material"] == material(), "replay code, protocol or reference drift")
    pins = json.loads((HERE / "protocol.json").read_bytes())["sha256"]
    for key, name in [
        ("manifest", "phase3/inputs.json"),
        ("tasks", "phase3/results.json"),
        ("reference", "phase4/classification.json"),
    ]:
        replay.pinned(HERE.parent / name, pins[key])


def write_new(path, raw):
    with path.open("xb") as f:
        f.write(raw)
    require(path.read_bytes() == raw, "output changed after writing")


def execute(lock):
    validate_inputs(lock)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        require(runtime(root) == lock["worker_runtime"], "worker runtime drift")
        original = replay.ISOLATION
        try:
            replay.ISOLATION = [
                replay.BWRAP,
                "--unshare-all",
                "--die-with-parent",
                "--new-session",
                "--clearenv",
                "--ro-bind",
                str(root),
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
            result = replay.replay()
        finally:
            replay.ISOLATION = original
        require(result == json.loads(REFERENCE.read_bytes()), "frozen receipt mismatch")
        require(runtime() == lock["worker_runtime"], "runtime changed during execution")
    validate_inputs(lock)
    return result


def statement(raw_lock, receipt):
    return dict(
        schema="veriloop.phase5.replay.v1",
        trust="T0",
        environment_sha256=replay.sha(raw_lock),
        receipt_sha256=replay.sha(receipt),
    )


def verify(raw_lock, receipt, envelope, public):
    data = statement(raw_lock, receipt)
    require(data == envelope["statement"], "signed input mismatch")
    key = serialization.load_pem_public_key(public)
    require(isinstance(key, Ed25519PublicKey), "expected Ed25519 public key")
    key.verify(bytes.fromhex(envelope["signature"]), DOMAIN + canonical(data))
    lock = json.loads(raw_lock)
    validate_inputs(lock)
    require(
        replay.sha(receipt) == lock["material"]["reference_sha256"], "reference changed"
    )
    return data


def sign(raw_lock, key, output):
    require(isinstance(key, Ed25519PrivateKey), "expected Ed25519 signing key")
    result = execute(json.loads(raw_lock))
    require(raw_lock == LOCK.read_bytes(), "environment lock changed")
    receipt = REFERENCE.read_bytes()
    require(result == json.loads(receipt), "receipt changed")
    data = statement(raw_lock, receipt)
    envelope = dict(statement=data, signature=key.sign(DOMAIN + canonical(data)).hex())
    write_new(output, canonical(envelope) + b"\n")
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    verify(
        LOCK.read_bytes(),
        REFERENCE.read_bytes(),
        json.loads(output.read_bytes()),
        public,
    )
    return public


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("freeze")
    run = sub.add_parser("run")
    keys = run.add_mutually_exclusive_group(required=True)
    keys.add_argument("--key", type=Path)
    keys.add_argument(
        "--demo-public",
        type=Path,
        help="generate a one-use local key and save only the public key",
    )
    run.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--public", type=Path, required=True)
    check.add_argument("--signature", type=Path, required=True)
    check.add_argument("--check-runtime", action="store_true")
    a = parser.parse_args()
    try:
        if a.action == "freeze":
            lock = dict(material=material(), worker_runtime=runtime())
            write_new(
                LOCK, (json.dumps(lock, indent=2, sort_keys=True) + "\n").encode()
            )
        elif a.action == "run":
            key = (
                serialization.load_pem_private_key(a.key.read_bytes(), password=None)
                if a.key
                else Ed25519PrivateKey.generate()
            )
            public = sign(LOCK.read_bytes(), key, a.output)
            if a.demo_public:
                write_new(a.demo_public, public)
        else:
            raw = LOCK.read_bytes()
            verify(
                raw,
                REFERENCE.read_bytes(),
                json.loads(a.signature.read_bytes()),
                a.public.read_bytes(),
            )
            if a.check_runtime:
                require(
                    runtime() == json.loads(raw)["worker_runtime"],
                    "worker runtime drift",
                )
        print(json.dumps(dict(action=a.action, decision="PASS", trust="T0")))
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        InvalidSignature,
        subprocess.TimeoutExpired,
    ) as exc:
        print(
            json.dumps(dict(decision="BLOCK", error=str(exc) or type(exc).__name__)),
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
