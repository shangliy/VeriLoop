"""Repeat the same mapping with an alternative generation prompt."""

import json
from pathlib import Path
import sys
from packets import ROOT, rows, load, lock, build
from evaluate import evaluate, render, verify

REV = ROOT / "revision"


def replacement():
    arms = load()
    values = [s for (s,) in rows(REV / "choice.tsv", 2)]
    if any(
        len(s) != 44 or not s.endswith("。") or any(c.isspace() for c in s)
        for s in values
    ):
        raise ValueError("format")
    arms["guided"] = values
    return arms


def displays(work, write):
    lock("revision/inputs.sha256", work)
    for k, text in build(work, replacement()).items():
        p = work / f"new-{k}.jsonl"
        if write:
            p.write_text(text)
        elif p.read_text() != text:
            raise ValueError("changed " + k)


def reports():
    data = evaluate(REV)
    original = evaluate()
    data["plain_grade_changes"] = [
        b["case"]
        for a, b in zip(original["cases"], data["cases"], strict=True)
        if a["plain"] != b["plain"]
    ]
    data["plain_reference_preference_changes"] = [
        b["case"]
        for a, b in zip(original["cases"], data["cases"], strict=True)
        if a["joint"]["plain_reference"] != b["joint"]["plain_reference"]
    ]
    text = (
        render(data, REV, replacement())
        .replace(
            "# 50 篇短文逐题对照", "# 输出类型选择复试\n\n技能列为事后开发的修订稿。"
        )
        .replace("](README.md)", "](plan.md)")
    )
    return {"results.json": json.dumps(data, indent=2) + "\n", "cases.md": text}


if __name__ == "__main__":
    verify()
    lock("revision/plan.sha256")
    lock("revision/draft.sha256")
    if sys.argv[1:2] == ["--display"]:
        displays(Path(sys.argv[2]), True)
    else:
        lock("revision/reviews.sha256")
        for k, text in reports().items():
            if sys.argv[1:] == ["--render"]:
                (REV / k).write_text(text)
            elif (REV / k).read_text() != text:
                raise ValueError("stale " + k)
        if len(sys.argv) > 1 and sys.argv[1] != "--render":
            work = Path(sys.argv[1])
            displays(work, False)
            lock("revision/displays.sha256", work)
        print("Revision verified.")
