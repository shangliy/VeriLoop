import sys
import json
import hashlib
from pathlib import Path
from round2 import prefix
from background import build

if __name__ == "__main__":
    papers = json.loads(Path(sys.argv[1]).read_text())
    packet = build(papers, Path(sys.argv[2]))
    for r, p in zip(packet, papers, strict=True):
        context = prefix(p["abstract"])
        r["prefix_chars"] = len(context)
        r["prefix_sha256"] = hashlib.sha256(context.encode()).hexdigest()
        r["prior"] = r["prior"][:3]
        if int(sys.argv[3]) <= r["case"] <= int(sys.argv[4]):
            print(
                r["case"],
                r["group"],
                r["task"],
                context,
                "|",
                " / ".join(t["title"][:75] for t in r["prior"]),
            )
    path = Path("second-background.json")
    body = json.dumps(packet, ensure_ascii=False, indent=2)
    if path.exists():
        assert body == path.read_text()
    else:
        path.write_text(body)
