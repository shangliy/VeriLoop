"""Audit two historical stress tests without changing their original verdicts."""

import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.idea_generation import challenge  # noqa: E402
from tools.ideate import history  # noqa: E402


def read(root, name, sha):
    raw = (root / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("archive mismatch " + name)
    return list(csv.DictReader(io.StringIO(raw.decode())))


def replay(root):
    h = read(
        root,
        "H/rows.csv",
        "9385b2b600461f80e0cbe5a2ce04a78fdc5b5d55951792301e560c183638e8f3",
    )
    stress = read(
        root,
        "stress.csv",
        "5fc12db6b593b8444b9dcf65f390f47f604494342469a2ffe55c41047bd99bf4",
    )
    m = read(
        root,
        "M/rows.csv",
        "3feeb257ec93c8f44bf26d587321fa6ccf5b195f5ef8cd9c28ca1bbdb8811a61",
    )
    with TemporaryDirectory() as d:
        path = Path(d) / "audit.csv"
        with path.open("w", newline="") as f:
            out = csv.writer(f)
            out.writerow(["unit", "condition", "base", "simple", "alternative"])
            for i, (a, b) in enumerate(zip(h, stress, strict=True)):
                out.writerow([i, "original", a["cap"], b["original_all"], a["true"]])
                out.writerow([i, "expanded", b["cap"], b["all_mentions"], b["true"]])
        retrieval = challenge(path, ["original", "expanded"], 1, 0.02)
        with path.open("w", newline="") as f:
            out = csv.writer(f)
            out.writerow(["unit", "condition", "base", "simple", "alternative"])
            for i, r in enumerate(m):
                if r["match"] != "1":
                    continue
                for scorer in ("cos", "cond"):
                    out.writerow(
                        [
                            i,
                            scorer,
                            r[scorer + "Exp"],
                            r[scorer + "OtherAvg"],
                            r[scorer + "Avg"],
                        ]
                    )
        timing = challenge(path, ["cos", "cond"], 1100, 0.01)
    original = history([root / "M", root / "H"])
    return dict(
        scope="retrospective, additional contrasts only",
        original_brier=original["brier"],
        original_records=original["scored"],
        retrieval=retrieval,
        timing=timing,
    )


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), indent=2))
