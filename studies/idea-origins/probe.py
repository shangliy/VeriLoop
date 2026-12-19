"""Input ablation for the deterministic CLI. No generation-model evaluation."""

import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import ideate, idea_generation as gen  # noqa: E402


def attempt(fn, brief):
    try:
        result = fn(brief)
    except ValueError as exc:
        return {"blocked": str(exc)}
    return {"outputs": list(result)}


def run():
    lines = Path(__file__).with_name("papers.md").read_text().splitlines()
    rows = [
        line.split("|")
        for line in lines
        if line.startswith("|") and line.split("|")[1].isdigit()
    ]
    assert [int(r[1]) for r in rows] == list(range(1, 51))
    assert len({r[2].split("](")[1].split(")")[0] for r in rows}) == len(rows)
    full = ideate.read(ROOT / "examples/ideation/coverage.json")
    partial = {
        k: v
        for k, v in full.items()
        if k
        not in {
            "mechanism",
            "rival",
            "perturbation",
            "prediction_if_mechanism",
            "prediction_if_rival",
        }
    }
    report = {
        "manual_categories": dict(Counter(r[3] for r in rows)),
        "withhold_explanations_and_probe": {
            fn.__name__: attempt(fn, partial) for fn in [gen.discover, gen.generate]
        },
        "complete_brief": attempt(gen.generate, full),
    }
    drafts = gen.generate(full)
    assert drafts["mechanism"]["rival_predictions"] == [
        full["prediction_if_mechanism"],
        full["prediction_if_rival"],
    ]
    report["predictions_verbatim_from_brief"] = True
    with TemporaryDirectory() as tmp:
        first = ideate.mine_table(
            ROOT / "studies/evidence-distance/coverage.table.json", Path(tmp) / "out"
        )
        lead = ideate.read(Path(tmp) / "out/lead-1.json")
        report["archived_reversal"] = {
            "leads": len(first["leads"]),
            "mechanism": lead["mechanism"],
            "rival": lead["rival"],
        }
    sample = full["discovery"]["findings"]
    examples = {
        "reversal": ["up", "down"],
        "both_improve": ["up", "up"],
        "tie_and_gain": ["uncertain", "up"],
    }
    report["synthetic_direction_control"] = {}
    for name, directions in examples.items():
        pair = [
            dict(r, finding="synthetic direction check", direction=d)
            for r, d in zip(sample, directions, strict=True)
        ]
        compared = gen.compare_findings(pair)[1][0]
        report["synthetic_direction_control"][name] = compared["opposite"]
    return report


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
