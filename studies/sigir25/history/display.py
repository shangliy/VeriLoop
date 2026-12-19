"""Build randomized anonymous displays using only frozen drafts."""

import json
import random
import sys
from itertools import permutations
from pathlib import Path
from materials import ROOT, digest, tasks

ARMS = ("direct", "derive", "ref")


def lock(file, folder=ROOT):
    for line in (ROOT / file).read_text().splitlines():
        expected, name = line.split()
        if digest((folder / name).read_text()) != expected:
            raise ValueError("changed " + name)


def table(name, n, folder=ROOT):
    lines = (folder / (name + ".tsv")).read_text().splitlines()
    if len(lines) != 50:
        raise ValueError((name, len(lines)))
    result = []
    for i, line in enumerate(lines, 1):
        parts = line.split("\t")
        if len(parts) != n or parts[0] != str(i) or not all(v.strip() for v in parts):
            raise ValueError((name, i))
        result.append(parts[1:])
    return result


def answers(folder=ROOT):
    arms = {name: table(name, 4, folder) for name in ARMS}
    for name, rows in arms.items():
        for i, row in enumerate(rows, 1):
            for s, (low, high) in zip(row, [(55, 85), (30, 55), (20, 50)], strict=True):
                if not low <= len(s) <= high:
                    raise ValueError((name, i, len(s)))
    return arms


def orders():
    rng = random.Random(512966)
    values = list(permutations(ARMS)) * 8 + [ARMS, ARMS[::-1]]
    mech = [ARMS[:2], ARMS[:2][::-1]] * 25
    rng.shuffle(values)
    rng.shuffle(mech)
    return list(zip(mech, values, strict=True))


def build(folder):
    lock("packets.sha256", folder)
    arms = answers()

    def read(k):
        return map(json.loads, (folder / (k + ".jsonl")).read_text().splitlines())

    output = {k: [] for k in ("mechanism", "first", "second")}
    for j, (t, q, p, (m, v)) in enumerate(
        zip(tasks(), read("prior"), read("target"), orders(), strict=True)
    ):
        if (
            int(t[0]) != j + 1
            or q["task"] != t[2]
            or not p["case"] == q["case"] == j + 1
        ):
            raise ValueError("misaligned sources")
        output["mechanism"].append(
            dict(
                **p,
                task=t[2],
                L=arms[m[0]][j][0],
                R=arms[m[1]][j][0],
                reference=arms["ref"][j][0],
            )
        )
        for name, order in (("first", v), ("second", v[::-1])):
            options = {x: arms[k][j][:2] for x, k in zip("XYZ", order, strict=True)}
            output[name].append(dict(**q, **options))
    return {
        k: "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        for k, records in output.items()
    }


if __name__ == "__main__":
    w = Path(sys.argv[1])
    for k, v in build(w).items():
        (w / (k + ".jsonl")).write_text(v)
