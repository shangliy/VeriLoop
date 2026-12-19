"""Audit rediscovery using a second, post-generation retrieval round."""

import json
import sys
from pathlib import Path
from materials import sources, norm, digest
from display import answers, orders, lock


def build(w):
    omitted = {norm(r["title"]) for r in sources()}
    drafts = answers()
    alt = json.loads((w / "follow.json").read_text())
    records = []
    packets = {"probe": [], "bare": [], "flip": []}
    for i, (top, (_, v)) in enumerate(zip(alt, orders(), strict=True)):
        eligible = []
        for key, title, text in top:
            excluded = norm(title) in omitted
            records.append(
                dict(
                    case=i + 1,
                    id=key,
                    title=title,
                    digest=digest(text),
                    excluded=excluded,
                )
            )
            if not excluded:
                eligible.append([key, title, " ".join(text.split())])
        packets["probe"].append(
            dict(case=i + 1, proposal=drafts["derive"][i][0], prior=eligible)
        )
        for name, order in (("bare", v), ("flip", v[::-1])):
            packets[name].append(
                dict(
                    case=i + 1,
                    **{
                        letter: drafts[k][i][0]
                        for letter, k in zip("XYZ", order, strict=True)
                    },
                )
            )
    return {
        **{
            k + ".jsonl": "".join(
                json.dumps(r, ensure_ascii=False) + "\n" for r in values
            )
            for k, values in packets.items()
        },
        "further.json": json.dumps(records, indent=2, ensure_ascii=False) + "\n",
    }


if __name__ == "__main__":
    lock("design.sha256")
    lock("drafts.sha256")
    work = Path(sys.argv[1])
    for name, text in build(work).items():
        (work / name).write_text(text)
