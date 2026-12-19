import sys
import json
from pathlib import Path
from compare import drafts

work = Path(sys.argv[1])
rows = list(map(json.loads, (work / "questions.jsonl").read_text().splitlines()))
for bg, answer in zip(rows, drafts()["plain"], strict=True):
    for k in ("method", "control"):
        bg[k + "_max"] = len(answer[k])
(work / "limited.jsonl").write_text(
    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
)
