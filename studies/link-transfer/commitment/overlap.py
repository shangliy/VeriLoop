"""Export only set differences, verifying the archived rows in order."""

import json
import sys
from pathlib import Path
from pilot import pilot

if __name__ == "__main__":
    archive = Path(__file__).with_name("rows.jsonl")
    current = (
        r
        for site in ("mu", "wi", "hot")
        for r in pilot(site, Path(sys.argv[1]), include_overlap=True)
    )
    for old, row in zip(
        map(json.loads, archive.read_text().splitlines()), current, strict=True
    ):
        overlap = {k: row.pop(k) for k in ("pool_only", "sum_only", "changed")}
        if old != row:
            raise ValueError("pilot mismatch")
        if old["single"]:
            print(
                json.dumps(
                    dict(unit=old["unit"], site=old["site"], **overlap),
                    separators=(",", ":"),
                )
            )
