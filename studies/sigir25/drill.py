"""Cue practice. Show a design question before an optional worked example."""

import argparse
import json
from publish import batch, tsv, verify


def practice(trigger, reveal=False):
    verify()
    sources, _, drafts, reviews = batch(True)
    result = []
    for exercise, source, draft, review in zip(
        tsv("exercises.tsv"), sources, drafts, reviews, strict=True
    ):
        if int(exercise["case"]) != source["case"]:
            raise ValueError("misaligned exercises")
        if trigger != exercise["trigger"]:
            continue
        row = {"question": exercise["question"]}
        if reveal:
            row.update(
                example=exercise["transfer"],
                first_attempt=draft["method"],
                gap=review["gap"],
                source=source["doi"],
            )
        result.append(row)
    if not result:
        raise ValueError("unknown trigger")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "trigger", choices=sorted({r["trigger"] for r in tsv("exercises.tsv")})
    )
    p.add_argument("--reveal", action="store_true")
    a = p.parse_args()
    print(json.dumps(practice(a.trigger, a.reveal), indent=2, ensure_ascii=False))
