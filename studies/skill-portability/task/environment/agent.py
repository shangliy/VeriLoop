import json
import os
from pathlib import Path

from replay import DIGEST, read_registry, replay

task = Path(os.environ["NACRA_TASK_DIR"])
out = Path(os.environ["NACRA_OUTPUT_DIR"])
arm = os.environ["NACRA_MODEL"]
counts, rows = replay(read_registry(task / "environment/registry.json"), arm)
expected = json.loads((task / "tests/expected.json").read_text())[arm]
passed = counts == expected
out.mkdir(parents=True, exist_ok=True)
evidence = dict(
    mode="aggregate_replay", sha256=DIGEST, arm=arm, counts=counts, tasks=rows
)
(out / "evidence.json").write_text(json.dumps(evidence, indent=2))
result = dict(status="completed", passed=passed, reward=float(passed), metrics=counts)
(out / "result.json").write_text(json.dumps(result))
