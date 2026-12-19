"""Post-draft intervention based on a single retrieved mechanism neighbor."""

from pathlib import Path
import sys
import json
from display import table, answers, lock
from materials import tasks, digest, ROOT


def build(w):
    initial = answers()["derive"]
    follow = json.loads((w / "follow.json").read_text())
    records = json.loads((ROOT / "further.json").read_text())
    text = []
    for i, (task, idea, probe, top) in enumerate(
        zip(tasks(), initial, table("probe", 4), follow, strict=True), 1
    ):
        key = probe[1]
        _, title, abstract = next(t for t in top if t[0] == key)
        if not any(
            p["case"] == i
            and p["id"] == key
            and not p["excluded"]
            and p["digest"] == digest(abstract)
            for p in records
        ):
            raise ValueError(i)
        text.append(
            dict(
                case=i,
                task=task[2],
                original=idea[0],
                prior=[title, " ".join(abstract.split())],
            )
        )
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in text)


if __name__ == "__main__":
    lock("extra-reviews.sha256")
    folder = Path(sys.argv[1])
    (folder / "refine.jsonl").write_text(build(folder))
