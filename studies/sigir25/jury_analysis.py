"""Rebuild the second-set comparison and account for the reversed display."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from jury import AXES, form, template, score, length_audit

ROOT = Path(__file__).resolve().parent / "jury-study"


def display(packet, reverse):
    for j, r in enumerate(packet["cases"], 1):
        a, b = r["left"], r["right"]
        if reverse:
            a, b = b, a
        yield f"{j} {r['task']} {r['background']} L {a} R {b}\n"


def read_ballot(packet, number):
    ballot = template(packet)
    ballot["reviewer"] = f"context-{number}"
    labels = dict(L="left", R="right", T="tie", U="insufficient")
    if number == 2:
        labels.update(L="right", R="left")
    with (ROOT / f"jury{number}.tsv").open() as f:
        for i, (case, row) in enumerate(
            zip(packet["cases"], csv.reader(f, delimiter="\t"), strict=True), 1
        ):
            pos, votes, reason = row
            if pos != str(i):
                raise ValueError("case order changed")
            rating = ballot["ratings"][case["id"]]
            for axis, vote in zip(AXES, votes, strict=True):
                rating[axis] = labels[vote]
            rating["reason"] = reason
    return ballot


def analyze():
    packet, key = form(62345)
    digests = dict(
        line.split()[::-1]
        for line in (ROOT / "packets.sha256").read_text().splitlines()
    )
    for name, data in [
        ("jury.txt", (ROOT / "jury.txt").read_bytes()),
        ("jury1.txt", "".join(display(packet, False)).encode()),
        ("jury2.txt", "".join(display(packet, True)).encode()),
    ]:
        if hashlib.sha256(data).hexdigest() != digests[name]:
            raise ValueError("changed packet")
    ballots = [read_ballot(packet, i) for i in (1, 2)]
    summary = score(packet, key, ballots)
    lengths = length_audit(packet, key)
    lengths.pop("cases")
    consensus = {a: Counter() for a in AXES}
    cases = {}
    for pos, row in enumerate(packet["cases"], 1):
        uid = row["id"]
        answer = key["answers"][uid]
        side = answer["proposal"]
        other = "right" if side == "left" else "left"
        result = {"position": pos, "first_proposal_side": side}
        for axis in AXES:
            votes = [b["ratings"][uid][axis] for b in ballots]
            choice = votes[0] if votes[0] == votes[1] else "disagree"
            label = {side: "proposal", other: "reference"}.get(choice, choice)
            consensus[axis][label] += 1
            result[axis] = label
        cases[answer["case"]] = result
    return dict(
        lengths=lengths,
        summary=summary,
        agreement=consensus,
        cases=dict(sorted(cases.items())),
    )


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2))
