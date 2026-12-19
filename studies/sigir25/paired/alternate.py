"""A second pass on an existing draft. No reference solutions in the packet."""

import sys
import json
from pathlib import Path
from compare import drafts, sha

if __name__ == "__main__":
    work = Path(sys.argv[1])
    rows = list(map(json.loads, (work / "questions.jsonl").read_text().splitlines()))
    for q, p in zip(rows, drafts()["plain"], strict=True):
        if q["case"] != int(p["case"]):
            raise ValueError("wrong input order")
        q["existing_method"] = p["method"]
        q["existing_control"] = p["control"]
    path = work / "alternative.jsonl"
    path.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in rows))
    print(sha(path))
