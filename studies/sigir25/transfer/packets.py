"""Build reproducible anonymous displays. Does not release the source key."""

import hashlib
import itertools
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parent
ARMS = ("plain", "guided", "reference")
N = 50


def lock(name, folder=ROOT):
    for line in (ROOT / name).read_text().splitlines():
        digest, path = line.split()
        if hashlib.sha256((folder / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"changed {path}")


def rows(path, size):
    lines = path.read_text().splitlines()
    if len(lines) != N:
        raise ValueError(f"{path} row count")
    for i, line in enumerate(lines, 1):
        r = line.split("\t")
        if len(r) != size or r[0] != str(i) or any(not v.strip() for v in r):
            raise ValueError(f"{path} row {i}")
        yield r[1:]


def load(folder=ROOT):
    arms = {}
    for k in ARMS:
        arm = []
        for i, (s,) in enumerate(rows(folder / (k + ".tsv"), 2), 1):
            if len(s) != 44 or not s.endswith("。") or any(c.isspace() for c in s):
                raise ValueError((k, i, len(s)))
            arm.append(s)
        arms[k] = arm
    return arms


def orders():
    rng = random.Random(512003)
    values = list(itertools.permutations(ARMS)) * 8
    values.extend([ARMS, ARMS[::-1]])
    rng.shuffle(values)
    mech = [ARMS[:2], ARMS[:2][::-1]] * 25
    rng.shuffle(mech)
    return list(zip(mech, values, strict=True))


def build(w, arms):
    lock("inputs.sha256", w)
    lines = {k: [] for k in ("match", "first", "reverse")}
    bg = (w / "background.txt").read_text().splitlines()
    full = (w / "abstract.txt").read_text().splitlines()
    for j, (b, a, (m, v)) in enumerate(zip(bg, full, orders(), strict=True)):
        if not b.startswith(f"{j + 1} ") or not a.startswith(f"{j + 1} "):
            raise ValueError("order")

        def display(letters, keys):
            return {letter: arms[k][j] for letter, k in zip(letters, keys, strict=True)}

        lines["match"].append(
            dict(
                background=b,
                abstract=a,
                **display("LR", m),
                reference=arms["reference"][j],
            )
        )
        for name, order in (("first", v), ("reverse", v[::-1])):
            lines[name].append(dict(background=b, **display("XYZ", order)))
    return {
        k: "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data)
        for k, data in lines.items()
    }


if __name__ == "__main__":
    w = Path(sys.argv[1])
    for k, text in build(w, load()).items():
        (w / (k + ".jsonl")).write_text(text)
