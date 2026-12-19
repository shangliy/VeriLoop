import json
import sys
from pathlib import Path


def read(name):
    return json.loads(Path(__file__).with_name(name).read_text())


rows = read("background.json")[:10] + read("later.json")
for r in rows[int(sys.argv[1]) - 1 : int(sys.argv[2])]:
    print(
        r["case"],
        r["group"],
        r["task"],
        ",".join(r.get("cues", [])),
        " | ".join(t["title"] for t in r["prior"]),
    )
