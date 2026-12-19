"""Synthetic reviewed question for offline pipeline integration tests only."""

import hashlib
import json
from tools.research_question import FILE, template


def reviewed(workspace, idea="Test hypothesis"):
    r = template(idea)
    pilot = workspace / "pilot.txt"
    pilot.write_text("Synthetic validation fixture. Reproducible across seeds.")
    r.update(
        assessment={key: f"Fixture for {key}" for key in r["assessment"]},
        alternatives=[
            dict(question="Repeat the baseline?", tradeoff="Lower information gain")
        ],
        closest_work=[
            dict(
                url="https://example.org/paper",
                overlap="Same baseline",
                gap="No transfer",
            )
        ],
        strongest_objection="Validation noise may dominate",
        kill_criterion="Stop on validation regression",
        pilot=dict(
            outcome="pass",
            path=pilot.name,
            sha256=hashlib.sha256(pilot.read_bytes()).hexdigest(),
            interpretation="Fixture reproduced",
        ),
        decision="go",
        reason="Proceed in test workspace",
    )
    (workspace / FILE).write_text(json.dumps(r))
    return r
