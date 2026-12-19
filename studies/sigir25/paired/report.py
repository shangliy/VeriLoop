"""Rebuild paired reports. No title/abstract needed to score already frozen ballots."""

import hashlib
import json
from pathlib import Path
from compare import ROOT, NUMBERS, sha, read_tsv, scoring, drafts
import sys
sys.path.insert(0, str(ROOT.parent))
from publish import read, sources


def lock(name):
    for line in (ROOT / name).read_text().splitlines():
        digest, filename = line.split()
        actual = sha(ROOT / filename)
        if name == "judge.sha256" and filename == "compare.py":
            previous = (
                (ROOT / filename)
                .read_bytes()
                .replace(b"ensure_ascii=False, sort_keys=True", b"ensure_ascii=False")
            )
            actual = hashlib.sha256(previous).hexdigest()
        if name == "alternative.sha256" and filename == "alternate.py":
            previous = (
                (ROOT / filename)
                .read_bytes()
                .replace(b"import sys\nimport json", b"import sys, json")
            )
            actual = hashlib.sha256(previous).hexdigest()
        if actual != digest:
            raise ValueError("file changed " + filename)


def verify_sources():
    targets = json.loads((ROOT / "sources.json").read_text())
    all_sources = targets + read("sources.json") + read("second-sources.json")
    if len(targets) != 50 or any(
        len({p[key] for p in all_sources}) != 150
        for key in ("doi", "hashed_id", "index")
    ):
        raise ValueError("duplicate or missing source")
    return targets


def render():
    for filename in (
        "protocol.sha256",
        "amendment.sha256",
        "judge.sha256",
        "drafts.sha256",
        "reviews.sha256",
    ):
        lock(filename)
    targets = verify_sources()
    marks = scoring()
    answers = drafts()
    match = read_tsv(ROOT / "match.tsv", "case left right hint target reason")
    value = read_tsv(ROOT / "value.tsv", "case better reason")
    from compare import order

    pref = dict(plain="普通", guided="技能", tie="平手", U="信息不足")
    lines = [
        "# 同一背景下的 50 组提案",
        "",
        "[试验说明](README.md) · [逐题汇总](results.json)",
        "",
        "两种评审使用不同的随机顺序。下文为每条评语注明其左侧方案。A 表示问题与机制接近，B 表示问题或局部接近，C 表示偏离，U 表示信息不足。",
    ]
    for i, t, r, m, v, ms, vs in zip(
        NUMBERS,
        targets,
        marks["cases"],
        match,
        value,
        order(10987),
        order(78129),
        strict=True,
    ):
        if i != t["case"]:
            raise ValueError("index mismatch")
        lines.extend(
            [
                "",
                f'<a id="case-{i}"></a>',
                f"## {i:02d} · [{t['title']}](https://doi.org/{t['doi']})",
                "",
                f"[大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper={t['hashed_id']})　{m['target']}",
                "",
            ]
        )
        for arm in ("plain", "guided"):
            d = answers[arm][i - 1]
            lines.extend(
                [f"**{pref[arm]} · {r[arm]}**　{d['method']}　{d['control']}", ""]
            )
        lines.extend(
            [
                f"机制评语（左为{'普通' if ms == 'L' else '技能'}）　{m['reason']}",
                "",
                f"价值评审选{pref[r['better']]}（左为{'普通' if vs == 'L' else '技能'}）　{v['reason']}",
            ]
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official", type=Path, nargs=2)
    args = parser.parse_args()
    if args.official:
        from select_set import choose
        expected = sources(choose(*(path.read_bytes() for path in args.official)))
        if expected != verify_sources():
            raise ValueError("official records changed")
    print(render(), end="")
