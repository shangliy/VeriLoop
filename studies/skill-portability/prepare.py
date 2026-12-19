"""Check the plan and data, cross-check all arms and stage a fresh task."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

from task.environment.replay import MODELS, read_registry, replay
from task.tests.reference import reference

ROOT = Path(__file__).resolve().parent


def prepare(registry, dest):
    if (
        hashlib.sha256((ROOT / "plan.md").read_bytes()).hexdigest()
        != (ROOT / "plan.sha256").read_text().split()[0]
    ):
        raise ValueError("Plan changed")
    data = read_registry(registry)
    counts = {arm: replay(data, arm)[0] for arm in MODELS}
    if counts != reference(registry) or counts != json.loads(
        (ROOT / "task/tests/expected.json").read_text()
    ):
        raise ValueError("Replay disagreement")
    dest.mkdir()
    for name in (
        "task.toml",
        "instruction.md",
        "environment/agent.py",
        "environment/replay.py",
        "tests/expected.json",
        "tests/reference.py",
    ):
        path = dest / "task" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "task" / name, path)
    shutil.copyfile(registry, dest / "task/environment/registry.json")
    shutil.copyfile(ROOT / "campaign.yaml", dest / "campaign.yaml")
    print(json.dumps(counts))


if __name__ == "__main__":
    registry, dest = map(Path, sys.argv[1:])
    prepare(registry, dest)
