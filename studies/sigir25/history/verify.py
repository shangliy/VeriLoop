"""Verify the locked historical exercise and audit proposal overlap."""

from collections import Counter
import json
from pathlib import Path
import sys

from display import answers, build, lock, orders, table
from extension import build as extra
from materials import sources, build as inputs, ROOT, norm
from score import PAIRS, agree, decode, score, render


def analyze():
    refs = json.loads((ROOT / "further.json").read_text())
    rows = []
    for i, ((_, order), a, b, probe, first) in enumerate(
        zip(
            orders(),
            table("bare", 3),
            table("flip", 3),
            table("probe", 4),
            score()["cases"],
            strict=True,
        ),
        1,
    ):

        def pref(keys, slot):
            return decode(keys, ("UUU", slot[0], slot[1]))["preference"]

        v1 = pref(order, a)
        v2 = pref(order[::-1], b)
        grade, key, reason = probe
        candidates = {r["id"]: r for r in refs if r["case"] == i and not r["excluded"]}
        if grade not in {"H", "P", "N", "U"} or key not in candidates:
            raise ValueError((i, grade, key))
        rows.append(
            dict(
                case=i,
                first=v1,
                second=v2,
                joint=agree(v1, v2),
                previous=first["joint"]["preference"],
                nearest=key,
                overlap=grade,
                reason=reason,
            )
        )
    return dict(
        preference={k: Counter(r["joint"][k] for r in rows) for k in PAIRS},
        changes={
            k: Counter(r["previous"][k] + " -> " + r["joint"][k] for r in rows)
            for k in PAIRS
        },
        overlap=Counter(r["overlap"] for r in rows),
        cases=rows,
    )


def audit():
    for f in ("design", "rubric", "drafts", "reviews", "followup", "extra-reviews"):
        lock(f + ".sha256")
    keys = sources()
    if len(keys) != 50 or len({r["doi"] for r in keys}) != 50:
        raise ValueError("source count")
    used = {norm(r["title"]) for r in keys}
    for f in ("neighbors", "further"):
        rows = json.loads((ROOT / f"{f}.json").read_text())
        if Counter(r["case"] for r in rows) != Counter(
            {i: (2 if f == "neighbors" else 3) for i in range(1, 51)}
        ):
            raise ValueError("neighbor counts")
        for row in rows:
            if row["id"][:4] > "2406" or (norm(row["title"]) in used) != row.get(
                "excluded", False
            ):
                raise ValueError("date or overlap")
    if render(score()) != (ROOT / "cases.md").read_text() or score() != json.loads(
        (ROOT / "results.json").read_text()
    ):
        raise ValueError("stale report")


def archive(folder, program):
    for f in ("displays", "packets", "extension"):
        lock(f + ".sha256", folder)
    for name, s in {
        **inputs(folder, program),
        **{k + ".jsonl": v for k, v in build(folder).items()},
        **extra(folder),
    }.items():
        where = ROOT if name.endswith(".json") else folder
        if s != (where / name).read_text():
            raise ValueError("display mismatch " + name)
    if answers(folder) != answers():
        raise ValueError("drafts changed")


if __name__ == "__main__":
    audit()
    text = json.dumps(analyze(), ensure_ascii=False, indent=2) + "\n"
    if sys.argv[1:] == ["--render"]:
        (ROOT / "extra.json").write_text(text)
    elif text != (ROOT / "extra.json").read_text():
        raise ValueError("stale secondary audit")
    elif len(sys.argv) > 1:
        archive(*map(Path, sys.argv[1:]))
    print("50 distinct full papers, source checks and follow-up decoded.")
