"""Decode all three pairwise judgments in each displayed order."""

from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys
from packets import ARMS, ROOT, orders, rows, load, lock, build

PAIRS = {"_".join(pair): pair for pair in combinations(ARMS, 2)}
DISPLAY = {
    "plain": "普通",
    "guided": "技能",
    "reference": "论文概括",
    "T": "平手",
    "U": "弃权",
    "split": "分歧",
}


def decode(votes, arms):
    mapping = dict(zip("XYZ", arms, strict=True))
    result = {}
    for letters, choice in zip(("XY", "XZ", "YZ"), votes, strict=True):
        if choice not in letters + "TU":
            raise ValueError(f"bad choice {choice} for {letters}")
        pair = {mapping[x] for x in letters}
        k = next(k for k, v in PAIRS.items() if pair == set(v))
        result[k] = mapping.get(choice, choice)
    return result


def summary(items):
    out = {"n": len(items)}
    for arm in ARMS[:2]:
        out[arm] = Counter(r[arm] for r in items)
    out["both_A"] = sum(r["plain"] == r["guided"] == "A" for r in items)
    for name in ("first", "reverse", "joint"):
        out[name] = {k: Counter(r[name][k] for r in items) for k in PAIRS}
    return out


def evaluate(folder=ROOT):
    marks = rows(folder / "match.tsv", 6)
    first = rows(folder / "first.tsv", 3)
    second = rows(folder / "reverse.tsv", 3)
    cases = []
    for i, ((m, v), mech, a, b) in enumerate(
        zip(orders(), marks, first, second, strict=True), 1
    ):
        left, right, hint, faithful, reason = mech
        if not {left, right} <= {"A", "B", "C", "U"} or not {hint, faithful} <= {
            "yes",
            "no",
            "unclear",
        }:
            raise ValueError(f"invalid flags {i}")
        p = decode(a[0], v)
        q = decode(b[0], v[::-1])
        joint = {k: p[k] if p[k] == q[k] else "split" for k in PAIRS}
        cases.append(
            dict(
                case=i,
                **dict(zip(m, [left, right], strict=True)),
                hint=hint,
                faithful=faithful,
                first=p,
                reverse=q,
                joint=joint,
            )
        )
    return dict(
        all=summary(cases),
        screened=summary(
            [r for r in cases if r["hint"] == "no" and r["faithful"] == "yes"]
        ),
        cases=cases,
    )


def sources():
    items = json.loads((ROOT / "sources.json").read_text())
    old = [
        p
        for f in ("sources.json", "second-sources.json", "paired/sources.json")
        for p in json.loads((ROOT.parent / f).read_text())
    ]
    if [p["case"] for p in items] != list(range(1, 51)) or any(
        len({p[k] for p in old + items}) != 200 for k in ("doi", "hashed_id")
    ):
        raise ValueError("unexpected source overlap or order")
    return items


def render(data, folder=ROOT, arms=None):
    if arms is None:
        arms = load()
    lines = [
        "# 50 篇短文逐题对照",
        "",
        "[试验说明](README.md) · [评分结果](results.json)",
        "",
        "A 为问题和机制相近，B 为问题或局部相近，C 为偏题，U 为证据不足。价值判断表示两次评审的一致选择。分歧包括一次平手或弃权、另一次有明确偏好的情况。",
        "",
    ]

    def labels(keys):
        return " / ".join(DISPLAY[k] for k in keys)

    for i, (s, r, (m, v), mark, a, b) in enumerate(
        zip(
            sources(),
            data["cases"],
            orders(),
            rows(folder / "match.tsv", 6),
            rows(folder / "first.tsv", 3),
            rows(folder / "reverse.tsv", 3),
            strict=True,
        )
    ):
        n = i + 1
        lines.extend(
            [
                f'<a id="case-{n}"></a>',
                f"## {n:02} · [{s['title']}](https://doi.org/{s['doi']})",
                "",
                f"[大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper={s['hashed_id']}) · 背景明示解法 {r['hint']} · 概括忠实 {r['faithful']}",
                "",
            ]
        )
        for arm in ARMS:
            grade = " · " + r[arm] if arm in r else ""
            lines.extend([f"**{DISPLAY[arm]}{grade}**　{arms[arm][i]}", ""])
        lines.extend(
            [
                f"机制评语（L / R 为 {labels(m)}）　{mark[-1]}",
                "",
                " · ".join(
                    f"{labels(pair)} 选{DISPLAY[r['joint'][key]]}"
                    for key, pair in PAIRS.items()
                ),
                "",
                f"初评（X / Y / Z 为 {labels(v)}）　{a[1]}",
                "",
                f"换位（X / Y / Z 为 {labels(v[::-1])}）　{b[1]}",
                "",
            ]
        )
    return "\n".join(lines)


def verify():
    for name in ("design", "rubric", "drafts", "reviews"):
        lock(name + ".sha256")
    data = evaluate()
    if (
        data != json.loads((ROOT / "results.json").read_text())
        or render(data) != (ROOT / "cases.md").read_text()
    ):
        raise ValueError("stale results")


def verify_archive(folder, html, program):
    from sample import choose, public

    chosen = choose(html.read_bytes(), program.read_bytes())
    if public(chosen) != sources():
        raise ValueError("official association changed")
    for field in ("background", "abstract"):
        expected = "".join(
            f"{r['case']} {r['group']} " + " ".join(r[field].split()) + "\n"
            for r in chosen
        )
        if expected != (folder / (field + ".txt")).read_text():
            raise ValueError("changed " + field)
    if load(folder) != load():
        raise ValueError("different drafts")
    for name, text in build(folder, load()).items():
        if text != (folder / (name + ".jsonl")).read_text():
            raise ValueError("changed " + name)
    lock("displays.sha256", folder)


if __name__ == "__main__":
    if sys.argv[1:] == ["--render"]:
        data = evaluate()
        (ROOT / "results.json").write_text(json.dumps(data, indent=2) + "\n")
        (ROOT / "cases.md").write_text(render(data))
    else:
        verify()
        if len(sys.argv) > 1:
            verify_archive(*map(Path, sys.argv[1:]))
        print("50 short papers verified.")
