"""Separate fidelity to the target, distinction from supplied priors and preference."""

from collections import Counter
from itertools import combinations
from statistics import mean
from display import ARMS, answers, orders, table, lock
from materials import ROOT, sources, tasks
import json
import sys

PAIRS = {"_".join(p): p for p in combinations(ARMS, 2)}
LABEL = dict(direct="普通", derive="推导", ref="论文", T="平手", U="不明", split="分歧")


def decode(arm, ballot):
    delta, votes, _ = ballot
    if set(delta) - set("DRU"):
        raise ValueError(delta)
    distinct = dict(zip(arm, delta, strict=True))
    mapping = dict(zip("XYZ", arm, strict=True))
    result = {}
    for letters, choice in zip(("XY", "XZ", "YZ"), votes, strict=True):
        if choice not in letters + "TU":
            raise ValueError((choice, letters))
        p = {mapping[x] for x in letters}
        k = next(k for k, v in PAIRS.items() if set(v) == p)
        result[k] = mapping.get(choice, choice)
    return dict(contrast=distinct, preference=result)


def agree(a, b):
    return {k: a[k] if a[k] == b[k] else "split" for k in a}


def summary(rows):
    out = dict(n=len(rows), both_A=sum(r["direct"] == r["derive"] == "A" for r in rows))
    for k in ("direct", "derive", "hint", "faithful"):
        out[k] = Counter(r[k] for r in rows)
    for field in ("first", "second", "joint"):
        out[field] = {
            t: {k: Counter(r[field][t][k] for r in rows) for k in keys}
            for t, keys in (("contrast", ARMS), ("preference", PAIRS))
        }
    return out


def score():
    d = answers()
    rows = []
    for i, ((m, v), grade, a, b) in enumerate(
        zip(
            orders(),
            table("mechanism", 6),
            table("first", 4),
            table("second", 4),
            strict=True,
        ),
        1,
    ):
        left, r, h, f, _ = grade
        if not {left, r} <= {"A", "B", "C", "U"} or not {h, f} <= {
            "yes",
            "no",
            "unclear",
        }:
            raise ValueError(i)
        one = decode(v, a)
        two = decode(v[::-1], b)
        joint = {k: agree(one[k], two[k]) for k in one}
        rows.append(
            dict(
                case=i,
                **{m[0]: left, m[1]: r},
                hint=h,
                faithful=f,
                first=one,
                second=two,
                joint=joint,
            )
        )
    return dict(
        all=summary(rows),
        screened=summary(
            [r for r in rows if r["hint"] == "no" and r["faithful"] == "yes"]
        ),
        characters={k: [mean(len(r[j]) for r in d[k]) for j in (0, 1)] for k in ARMS},
        cases=rows,
    )


def render(data):
    d = answers()
    lines = [
        "# 历史背景练习逐题记录",
        "",
        "[读法与限制](README.md) · [原始计数](results.json)",
        "",
        "每题论文栏的验证方案是根据贡献补写的实验设想。所有验证均未经执行。D 表示相对两份输入摘要有具体差别，R 为已经覆盖，U 为不明。分歧保留两份原始判断。",
        "",
    ]
    neighbors = json.loads((ROOT / "neighbors.json").read_text())

    def labels(keys):
        return " / ".join(LABEL[k] for k in keys)

    for j, (p, t, r, (m, v), grade, a, b) in enumerate(
        zip(
            sources(),
            tasks(),
            data["cases"],
            orders(),
            table("mechanism", 6),
            table("first", 4),
            table("second", 4),
            strict=True,
        )
    ):
        n = j + 1
        old = neighbors[2 * j : 2 * j + 2]
        if any(x["case"] != n for x in old) or len(old) != 2 or p["case"] != n:
            raise ValueError(n)
        lines.extend(
            [
                f'<a id="case-{n}"></a>',
                f"## {n:02} · [{p['title']}](https://doi.org/{p['doi']})",
                "",
                t[2],
                "",
                " · ".join(
                    f"[{x['title']}](https://arxiv.org/abs/{x['id']})" for x in old
                ),
                "",
            ]
        )
        for arm in ARMS:
            method, test, gap = d[arm][j]
            contrast = r["joint"]["contrast"][arm]
            tag = " · " + r[arm] if arm != "ref" else ""
            lines.extend(
                [
                    f"**{LABEL[arm]}{tag} · {LABEL.get(contrast, contrast)}**　{method}",
                    "",
                    f"待解问题　{gap}",
                    "",
                    f"验证设计　{test}",
                    "",
                ]
            )
        lines.extend(
            [
                f"[大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper={p['hashed_id']}) · 任务明示 {r['hint']} · 参考忠实 {r['faithful']}",
                "",
                f"机制评语（L / R 为 {labels(m)}）　{grade[-1]}",
                "",
                " · ".join(
                    f"{labels(pair)} 选{LABEL[r['joint']['preference'][k]]}"
                    for k, pair in PAIRS.items()
                ),
                "",
                f"初评（X / Y / Z 为 {labels(v)}）　{a[-1]}",
                "",
                f"换位（X / Y / Z 为 {labels(v[::-1])}）　{b[-1]}",
                "",
            ]
        )
    return "\n".join(lines)


if __name__ == "__main__":
    for f in ("design", "rubric", "drafts", "reviews"):
        lock(f + ".sha256")
    data = score()
    for name, text in (
        ("results.json", json.dumps(data, indent=2) + "\n"),
        ("cases.md", render(data)),
    ):
        if sys.argv[1:] == ["--render"]:
            (ROOT / name).write_text(text)
        elif (ROOT / name).read_text() != text:
            raise ValueError("stale " + name)
    print("50 historical comparisons verified.")
