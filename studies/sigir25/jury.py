"""Export anonymized proposal pairs for independent review, with no grades."""

import argparse
import hashlib
import json
import random
from statistics import mean
from pathlib import Path

from publish import batch, verify

AXES = ("importance", "specificity", "falsifiability", "feasibility")
CHOICES = ("left", "right", "tie", "insufficient")


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def form(seed):
    _, packets, drafts, reviews = batch(True)
    rng = random.Random(seed)
    cases = []
    key = {}
    for packet, draft, review in zip(packets, drafts, reviews, strict=True):
        case = draft["case"]
        blind_id = f"{rng.getrandbits(64):016x}"
        arm = rng.choice(("left", "right"))
        key[blind_id] = dict(case=int(case), proposal=arm)
        # Only method statements enter the comparison. Both controls and outcomes
        # are hidden because the original study has no symmetric pilot disclosure.
        pair = {
            arm: draft["method"],
            ("right" if arm == "left" else "left"): review["target"],
        }
        cases.append(
            dict(
                id=blind_id,
                task=packet["task"],
                background=draft["background"],
                left=pair["left"],
                right=pair["right"],
            )
        )
    rng.shuffle(cases)
    token = digest(cases)
    return dict(batch=token, cases=cases), dict(batch=token, answers=key)


def length_audit(packet, key):
    """Organizer only. Never put lengths or side labels into the judge input."""
    if digest(packet["cases"]) != key["batch"] or packet["batch"] != key["batch"]:
        raise ValueError("changed packet")
    rows = []
    for item in packet["cases"]:
        entry = key["answers"][item["id"]]
        side = entry["proposal"]
        other = "right" if side == "left" else "left"
        rows.append(
            dict(
                case=entry["case"], proposal=len(item[side]), reference=len(item[other])
            )
        )
    longer = sum(r["proposal"] > r["reference"] for r in rows)
    shorter = sum(r["proposal"] < r["reference"] for r in rows)
    return dict(
        proposal=mean(r["proposal"] for r in rows),
        reference=mean(r["reference"] for r in rows),
        longer=longer,
        shorter=shorter,
        length_identifies_source=max(longer, shorter) == len(rows),
        cases=sorted(rows, key=lambda r: r["case"]),
    )


def template(packet):
    return dict(
        batch=packet["batch"],
        reviewer="",
        ratings={
            r["id"]: dict(**dict.fromkeys(AXES), reason="") for r in packet["cases"]
        },
    )


def read(path):
    def strict(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("repeated field")
        return obj

    return json.loads(path.read_text(), object_pairs_hook=strict)


def score(packet, key, ratings):
    token = digest(packet["cases"])
    if token != packet["batch"] or token != key["batch"]:
        raise ValueError("changed packet")
    if len(ratings) < 2:
        raise ValueError("need at least two reviewers")
    expected = {r["id"] for r in packet["cases"]}
    if len(expected) != 50 or set(key["answers"]) != expected:
        raise ValueError("incomplete key")
    if set(r["case"] for r in key["answers"].values()) != set(range(1, 51)):
        raise ValueError("repeated case")
    _, packets, drafts, reviews = batch(True)
    for item in packet["cases"]:
        answer = key["answers"][item["id"]]
        arm = answer["proposal"]
        i = answer["case"] - 1
        if (
            arm not in ("left", "right")
            or item[arm] != drafts[i]["method"]
            or item["left" if arm == "right" else "right"] != reviews[i]["target"]
            or item["background"] != drafts[i]["background"]
            or item["task"] != packets[i]["task"]
        ):
            raise ValueError("key mismatch")
    results = {}
    for form_data in ratings:
        name = form_data["reviewer"]
        if (
            not isinstance(name, str)
            or not name.strip()
            or name.strip().casefold() in results
            or form_data["batch"] != token
            or set(form_data["ratings"]) != expected
        ):
            raise ValueError("missing, duplicate, or incompatible review")
        counts = {
            axis: dict(proposal=0, reference=0, tie=0, insufficient=0) for axis in AXES
        }
        for uid, row in form_data["ratings"].items():
            if not isinstance(row["reason"], str) or not row["reason"].strip():
                raise ValueError("explain every comparison")
            for axis in AXES:
                vote = row[axis]
                if vote not in CHOICES:
                    raise ValueError("invalid vote")
                if vote in ("left", "right"):
                    vote = (
                        "proposal"
                        if vote == key["answers"][uid]["proposal"]
                        else "reference"
                    )
                counts[axis][vote] += 1
        results[name.strip().casefold()] = counts
    return results


if __name__ == "__main__":
    verify()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--ratings", nargs="+", type=Path)
    args = parser.parse_args()
    if args.ratings:
        print(
            json.dumps(
                score(
                    read(args.directory / "questions.json"),
                    read(args.directory / "private-key.json"),
                    [read(p) for p in args.ratings],
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        args.directory.mkdir(exist_ok=False)
        packet, key = form(args.seed)
        for file, data in [
            ("questions.json", packet),
            ("private-key.json", key),
            ("private-lengths.json", length_audit(packet, key)),
            ("ballot.json", template(packet)),
        ]:
            (args.directory / file).write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            )
