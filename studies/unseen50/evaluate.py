"""Build randomized blind review packets, verify SHA-256 locks, and score one-shot unseen 50-paper results."""

from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations, permutations
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parent
GEN_ARMS = ("plain", "derive_v1", "derive_v2")
ALL_ARMS = ("plain", "derive_v1", "derive_v2", "ref")
PAIRS = tuple(f"{a}__{b}" for a, b in combinations(ALL_ARMS, 2))
PAIR_SLOTS = ("WX", "WY", "WZ", "XY", "XZ", "YZ")


def digest(text):
    return sha256(text.encode()).hexdigest()


def lock(file, folder=ROOT):
    for line in (ROOT / file).read_text().splitlines():
        if not line.strip():
            continue
        expected, name = line.split()
        if digest((folder / name).read_text()) != expected:
            raise ValueError(f"hash mismatch: {name}")


def table(name, ncols, folder=ROOT):
    lines = (folder / f"{name}.tsv").read_text().splitlines()
    if len(lines) != 50:
        raise ValueError((name, len(lines)))
    rows = []
    for i, line in enumerate(lines, 1):
        parts = line.split("\t")
        if len(parts) != ncols or parts[0] != str(i) or not all(v.strip() for v in parts):
            raise ValueError((name, i, len(parts)))
        rows.append(parts[1:])
    return rows


def answers(folder=ROOT):
    arms = {name: table(name, 4, folder) for name in ALL_ARMS}
    for name, rows in arms.items():
        for i, row in enumerate(rows, 1):
            for s, (low, high) in zip(row, [(55, 85), (30, 55), (20, 50)], strict=True):
                if not low <= len(s) <= high:
                    raise ValueError((name, i, len(s), low, high))
    return arms


def orders():
    rng = random.Random(20261219)
    gen_perms = (list(permutations(GEN_ARMS)) * 9)[:50]
    all_perms = (list(permutations(ALL_ARMS)) * 3)[:50]
    rng.shuffle(gen_perms)
    rng.shuffle(all_perms)
    return list(zip(gen_perms, all_perms, strict=True))


def build_displays(work_dir):
    w = Path(work_dir)
    arms = answers()
    with (ROOT / "tasks.tsv").open() as f:
        tasks = list(csv.reader(f, delimiter="\t"))
    targets = [json.loads(l) for l in (w / "targets.jsonl").read_text().splitlines()]

    mech_rows = []
    bare_one = []
    bare_two = []
    for j, (t, tgt, (gp, ap)) in enumerate(zip(tasks, targets, orders(), strict=True)):
        case_id = j + 1
        if int(t[0]) != case_id or tgt["case"] != case_id:
            raise ValueError(f"misaligned case {case_id}")
        mech_rows.append(
            dict(
                case=case_id,
                task=t[2],
                abstract=tgt["abstract"],
                L=arms[gp[0]][j][0],
                M=arms[gp[1]][j][0],
                R=arms[gp[2]][j][0],
                reference=arms["ref"][j][0],
            )
        )
        for out_list, perm in ((bare_one, ap), (bare_two, ap[::-1])):
            out_list.append(
                dict(
                    case=case_id,
                    task=t[2],
                    W=arms[perm[0]][j][0],
                    X=arms[perm[1]][j][0],
                    Y=arms[perm[2]][j][0],
                    Z=arms[perm[3]][j][0],
                )
            )
    return {
        "mechanism.jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in mech_rows),
        "bare_one.jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in bare_one),
        "bare_two.jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in bare_two),
    }


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def mcnemar_exact(b, c):
    """Exact two-sided binomial McNemar p-value for discordant counts (b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    m = min(b, c)
    tail = sum(math.comb(n, k) for k in range(m + 1)) / (2 ** n)
    return round(min(1.0, 2.0 * tail), 6)


def decode_bare(perm, votes):
    if len(votes) != 6:
        raise ValueError(f"bad votes length: {votes}")
    slot_map = dict(zip("WXYZ", perm, strict=True))
    res = {}
    for pair_letters, ch in zip(PAIR_SLOTS, votes, strict=True):
        a_let, b_let = pair_letters[0], pair_letters[1]
        if ch not in (a_let, b_let, "T", "U"):
            raise ValueError(f"invalid vote {ch} for {pair_letters}")
        arm_a, arm_b = slot_map[a_let], slot_map[b_let]
        # Canonical pair key ordered by ALL_ARMS index
        if ALL_ARMS.index(arm_a) < ALL_ARMS.index(arm_b):
            key = f"{arm_a}__{arm_b}"
        else:
            key = f"{arm_b}__{arm_a}"
        winner = slot_map[ch] if ch in (a_let, b_let) else ch
        res[key] = winner
    return res


def score():
    mech_rows = table("mechanism", 10)
    b1_rows = table("bare_one", 3)
    b2_rows = table("bare_two", 3)
    sources = json.loads((ROOT / "sources.json").read_text())

    cases = []
    for i, ((gp, ap), mr, r1, r2, src) in enumerate(
        zip(orders(), mech_rows, b1_rows, b2_rows, sources, strict=True), 1
    ):
        grades_raw = mr[0:3]
        types_raw = mr[3:6]
        hint, faithful, reason = mr[6], mr[7], mr[8]
        for g in grades_raw:
            if g not in ("A", "B", "C", "U"):
                raise ValueError((i, "grade", g))
        for t in types_raw:
            if t not in ("OP", "WR", "MS"):
                raise ValueError((i, "type", t))
        if hint not in ("yes", "no", "unclear") or faithful not in ("yes", "no", "unclear"):
            raise ValueError((i, "hint/faithful", hint, faithful))
        grades = dict(zip(gp, grades_raw, strict=True))
        op_types = dict(zip(gp, types_raw, strict=True))
        v1 = decode_bare(ap, r1[0])
        v2 = decode_bare(ap[::-1], r2[0])
        joint = {k: (v1[k] if v1[k] == v2[k] else "split") for k in PAIRS}
        cases.append(
            dict(
                case=i,
                group=src["group"],
                arxiv_id=src["arxiv_id"],
                grades=grades,
                op_types=op_types,
                hint=hint,
                faithful=faithful,
                bare_one=v1,
                bare_two=v2,
                bare_joint=joint,
                mech_reason=reason,
            )
        )

    def summarize(subset):
        n = len(subset)
        grade_counts = {
            arm: dict(Counter(c["grades"][arm] for c in subset)) for arm in GEN_ARMS
        }
        type_counts = {
            arm: dict(Counter(c["op_types"][arm] for c in subset)) for arm in GEN_ARMS
        }
        a_ci = {
            arm: dict(
                hits=grade_counts[arm].get("A", 0),
                n=n,
                rate=round(grade_counts[arm].get("A", 0) / max(n, 1), 4),
                wilson95=wilson(grade_counts[arm].get("A", 0), n),
            )
            for arm in GEN_ARMS
        }
        op_ci = {
            arm: dict(
                op=type_counts[arm].get("OP", 0),
                wr=type_counts[arm].get("WR", 0),
                ms=type_counts[arm].get("MS", 0),
                n=n,
                op_rate=round(type_counts[arm].get("OP", 0) / max(n, 1), 4),
                op_wilson95=wilson(type_counts[arm].get("OP", 0), n),
            )
            for arm in GEN_ARMS
        }
        # Exact McNemar for derive_v2 vs derive_v1 and derive_v2 vs plain on A-hits and OP-rewrites
        tests = {}
        for other in ("plain", "derive_v1"):
            a_win = sum(1 for c in subset if c["grades"]["derive_v2"] == "A" and c["grades"][other] != "A")
            a_loss = sum(1 for c in subset if c["grades"]["derive_v2"] != "A" and c["grades"][other] == "A")
            op_win = sum(1 for c in subset if c["op_types"]["derive_v2"] == "OP" and c["op_types"][other] != "OP")
            op_loss = sum(1 for c in subset if c["op_types"]["derive_v2"] != "OP" and c["op_types"][other] == "OP")
            tests[f"derive_v2_vs_{other}"] = dict(
                A_discordant=[a_win, a_loss],
                A_mcnemar_p=mcnemar_exact(a_win, a_loss),
                OP_discordant=[op_win, op_loss],
                OP_mcnemar_p=mcnemar_exact(op_win, op_loss),
            )
        bare_joint = {k: dict(Counter(c["bare_joint"][k] for c in subset)) for k in PAIRS}
        bare_one = {k: dict(Counter(c["bare_one"][k] for c in subset)) for k in PAIRS}
        bare_two = {k: dict(Counter(c["bare_two"][k] for c in subset)) for k in PAIRS}
        return dict(
            n=n,
            hint=dict(Counter(c["hint"] for c in subset)),
            faithful=dict(Counter(c["faithful"] for c in subset)),
            grades=grade_counts,
            a_rates=a_ci,
            op_types=type_counts,
            op_rates=op_ci,
            mcnemar=tests,
            bare_joint=bare_joint,
            bare_one=bare_one,
            bare_two=bare_two,
        )

    arms = answers()
    chars = {
        arm: [
            round(sum(len(r[0]) for r in rows) / 50, 2),
            round(sum(len(r[1]) for r in rows) / 50, 2),
        ]
        for arm, rows in arms.items()
    }
    return dict(
        all=summarize(cases),
        screened=summarize([c for c in cases if c["hint"] == "no"]),
        by_group={
            g: summarize([c for c in cases if c["group"] == g])
            for g in sorted({c["group"] for c in cases})
        },
        mean_chars=chars,
        cases=cases,
    )


if __name__ == "__main__":
    lock("design.sha256")
    if sys.argv[1:2] == ["--display"]:
        lock("drafts.sha256")
        out_dir = Path(sys.argv[2])
        for name, text in build_displays(out_dir).items():
            (out_dir / name).write_text(text)
        print("Displays generated.")
    elif sys.argv[1:] == ["--render"]:
        lock("drafts.sha256")
        lock("reviews.sha256")
        data = json.dumps(score(), ensure_ascii=False, indent=2) + "\n"
        (ROOT / "results.json").write_text(data)
        print("Rendered results.json.")
    else:
        lock("drafts.sha256")
        lock("reviews.sha256")
        expected = json.dumps(score(), ensure_ascii=False, indent=2) + "\n"
        if expected != (ROOT / "results.json").read_text():
            raise ValueError("results.json out of sync")
        print("50 unseen 2026 papers verified.")
