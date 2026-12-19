"""Build an identical packet for two generators. Do not include target titles."""

import hashlib
import json
import sys
from pathlib import Path
from select_set import prefix
from background import build


def make(key, folder):
    rows = json.loads(key.read_text())
    result = []
    for row, p in zip(build(rows, folder), rows, strict=True):
        context = prefix(p["abstract"])
        if not context or p["title"].casefold() in context.casefold():
            raise ValueError("recheck prefix")
        result.append(
            dict(
                case=row["case"],
                task=row["task"],
                background=context,
                prior=[r["title"] for r in row["prior"][:3]],
            )
        )
    return result


if __name__ == "__main__":
    rows = make(Path(sys.argv[1]), Path(sys.argv[2]))
    raw = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    Path(sys.argv[3]).write_text(raw)
    print(len(rows), hashlib.sha256(raw.encode()).hexdigest())
