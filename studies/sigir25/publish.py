"""Render frozen answers before exposing the source and retrospective judgment."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text())


def tsv(name):
    with (ROOT / name).open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def sources(rows):
    return [
        dict(
            case=i,
            **{k: r[k] for k in ("title", "doi", "hashed_id", "index", "group")},
            abstract_sha256=hashlib.sha256(r["abstract"].encode()).hexdigest(),
        )
        for i, r in enumerate(rows, 1)
    ]


def verify():
    for part in ("dev", "later", "second"):
        for line in (ROOT / f"{part}.sha256").read_text().splitlines():
            digest, name = line.split()
            if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
                raise ValueError("changed frozen file " + name)
    refs = read("sources.json") + read("second-sources.json")
    for k in ("doi", "index", "hashed_id"):
        if len({r[k] for r in refs}) != 100:
            raise ValueError("missing or repeated paper")


def batch(second=False):
    if second:
        return (
            read("second-sources.json"),
            read("second-background.json"),
            tsv("second.tsv"),
            tsv("second-review.tsv"),
        )
    return (
        read("sources.json"),
        read("background.json")[:10] + read("later.json"),
        tsv("dev.tsv") + tsv("proposals.tsv"),
        tsv("dev_review.tsv") + tsv("review.tsv"),
    )


def render(second=False):
    verify()
    refs, packets, proposals, reviews = batch(second)
    lines = [
        "# SIGIR 2025 逐题推导记录 · " + ("第二批" if second else "第一批"),
        "",
        "[实验边界与结论](README.md) · "
        + (
            "[第二批约定](second-plan.md)"
            if second
            else "[最初计划](plan.md) · [修正步骤](refine.md)"
        ),
        "",
        "A 为问题和关键操作接近，B 为问题或局部思路接近，C 为问题偏离。等级由生成助手自评。所列年份和题名来自 Crossref 引用记录，可能有截断。",
    ]
    counts = Counter(r["grade"] for r in reviews)
    lines.extend(["", " · ".join(f"{k} {counts[k]}/50" for k in "ABC")])
    assert len(refs) == 50
    for i, (s, p, d, r) in enumerate(
        zip(refs, packets, proposals, reviews, strict=True), 1
    ):
        assert i == s["case"] == p["case"] == int(d["case"]) == int(r["case"])
        assert s["group"] == p["group"] and all(t["year"] <= 2023 for t in p["prior"])
        assert r["grade"] in ("A", "B", "C")
        if second:
            note = (
                ("可见摘要开头" if p["prefix_chars"] else "无摘要开头")
                + "。作答时概括为「"
                + d["background"]
                + "」。"
            )
        else:
            note = "背景线索为 " + " / ".join(p.get("cues") or [p["group"]]) + "。"
        lines.extend(
            [
                "",
                f'<a id="case-{i}"></a>',
                f"## {i:02d} · {p['task']} · {r['grade']}",
                "",
                note,
                "",
                *[f"- {t['year']} · {t['title']}" for t in p["prior"]],
                "",
                "**首稿**　" + d["method"] + "。",
                "",
                "**对照**　" + d["control"] + "。",
                "",
                f"**揭题**　[{s['title']}](https://doi.org/{s['doi']}) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper={s['hashed_id']})",
                "",
                r["target"] + "。" + r["gap"] + "。",
            ]
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        for path, prefix in zip(sys.argv[1:], ("", "second-"), strict=True):
            refs = sources(json.loads(Path(path).read_text()))
            result = json.dumps(refs, ensure_ascii=False, indent=2) + "\n"
            dst = ROOT / (prefix + "sources.json")
            if dst.exists() and dst.read_text() != result:
                raise ValueError("unexpected source change")
            dst.write_text(result)
    for second, name in [(False, "cases.md"), (True, "second-cases.md")]:
        (ROOT / name).write_text(render(second))
