"""Freeze new cases without reading target methods."""

import sys
import json
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare import pool, sortkey
from round2 import prefix
from publish import read


def choose(html, program):
    used = {r["doi"] for f in ("sources.json", "second-sources.json") for r in read(f)}
    candidates = [
        p
        for group in pool(html, program).values()
        for p in group
        if p["doi"] not in used
        and prefix(p["abstract"])
        and not re.search(r"attack|poison|backdoor|malicious", p["title"], re.I)
    ]
    result = sorted(candidates, key=sortkey)[:50]
    assert len({r["doi"] for r in result}) == 50
    return result


if __name__ == "__main__":
    rows = choose(*(Path(f).read_bytes() for f in sys.argv[1:3]))
    Path(sys.argv[3]).write_text(json.dumps(rows))
