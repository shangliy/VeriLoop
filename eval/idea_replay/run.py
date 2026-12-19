"""Development audit only. The author of the drafts has seen the reference set."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from tools import ideate, idea_spark, research_question as rq  # noqa: E402
from eval.question_review.replay import replay  # noqa: E402

STUDIES = ROOT / "studies"
PROFILE = STUDIES / "idea-origins/taste.csv"


DRAFTS = HERE / "drafts.tsv"


def problems():
    idea_spark.profile(PROFILE)
    with PROFILE.open(encoding="utf8") as f:
        refs = list(csv.DictReader(f))
    return refs


def masked():
    return [dict(case=i, problem=r["why"]) for i, r in enumerate(problems(), 1)]


def load(path=DRAFTS):
    refs = problems()
    with path.open(encoding="utf8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames != ["case", "approach", "probe", "stop"]:
            raise ValueError("expected case, approach, probe and stop")
        drafts = list(reader)
    if len(refs) != 50 or [d["case"] for d in drafts] != [
        str(i + 1) for i in range(50)
    ]:
        raise ValueError("expected exactly 50 aligned cases")
    for d in drafts:
        if (
            None in d
            or d["approach"] not in idea_spark.HOW
            or not all(v and v.strip() for v in d.values())
        ):
            raise ValueError("invalid draft")
    return refs, drafts


def grams(s):
    s = "".join(c for c in s.casefold() if c.isalnum())
    return set(zip(s, s[1:]))


def rank(query, targets, i, pool):
    q = grams(query)
    scores = {k: len(q & targets[k]) / max(1, len(q | targets[k])) for k in pool}
    # Conservative ties. A missing overlap cannot win by file order.
    return sum(v >= scores[i] for v in scores.values())


def paper_audit(refs, drafts):
    targets = [grams(r["how"]) for r in refs]
    labels = [r["approach"] for r in refs]
    rows = []
    for i, (ref, d) in enumerate(zip(refs, drafts, strict=True)):
        same = [j for j, y in enumerate(labels) if y == labels[i]]
        rows.append(
            dict(
                case=i + 1,
                reference=labels[i],
                proposal=d["approach"],
                majority=Counter(labels[:i] + labels[i + 1 :]).most_common(1)[0][0],
                ranks={
                    group: {
                        name: rank(query, targets, i, pool)
                        for name, query in [
                            ("why", ref["why"]),
                            ("probe", d["probe"]),
                            ("prefix", d["probe"][: len(ref["why"])]),
                        ]
                    }
                    for group, pool in [("all", range(len(refs))), ("within", same)]
                },
            )
        )

    def summary(group, k, field="probe"):
        pairs = Counter(
            (r["ranks"][group]["why"] <= k, r["ranks"][group][field] <= k) for r in rows
        )
        return dict(
            both=pairs[True, True],
            why_only=pairs[True, False],
            probe_only=pairs[False, True],
            neither=pairs[False, False],
        )

    return dict(
        n=len(rows),
        approach_matches={
            key: sum(r[key] == r["reference"] for r in rows)
            for key in ["proposal", "majority"]
        },
        by_approach={
            y: [
                sum(r["reference"] == y == r["proposal"] for r in rows),
                labels.count(y),
            ]
            for y in idea_spark.HOW
        },
        prefix_top1=summary("all", 1, "prefix"),
        prefix_top5=summary("all", 5, "prefix"),
        top1=summary("all", 1),
        top5=summary("all", 5),
        within_top1=summary("within", 1),
        cases=rows,
    )


def benchmarks():
    results = {}
    for study, groups in [
        (
            "link-transfer/allocation",
            {"mu": "MuSiQue", "wi": "2Wiki", "hot": "HotpotQA"},
        ),
        ("evidence-distance", {"test": "QASPER"}),
    ]:
        root = STUDIES / study
        seed = ideate.read(root / "spark.json")
        raw = (root / seed["source"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != seed["sha256"]:
            raise ValueError("archive changed")
        for group, label in groups.items():
            spec = dict(seed, group=group, group_label=label)
            draft = idea_spark.spark(spec, raw)
            c = draft["counts"]
            if group == "test":
                original = ideate.read(root / "transitions.json")[group]
                matrix = original["matrix"]
                expected = [
                    original["n"],
                    sum(row[2] for row in matrix[:2]),
                    sum(matrix[2][:2]),
                ]
            else:
                original = ideate.read(root / "result.json")[group]
                expected = [600, original["only_B"], original["only_A"]]
            actual = [c[k] for k in ["n", "gain", "loss"]]
            if actual != expected or c["oracle_extra"] != min(expected[1:]):
                raise ValueError("unexpected archive count")
            results[label] = dict(
                counts=c,
                pattern=draft.get("pattern"),
                status=draft["status"],
                question=draft.get("depth", {}).get("question"),
                floor_sensitivity={
                    str(n): idea_spark.spark(dict(spec, minimum_extra=n), raw).get(
                        "pattern", "inspect"
                    )
                    for n in (1, 3, 6, 9)
                },
            )
    review = ROOT / "eval/question_review"
    if replay() != ideate.read(review / "pilot.json"):
        raise ValueError("pilot changed")
    return dict(
        paired=results,
        decisions={
            name: rq.check(path)["decision"]
            for name, path in [("retired", review / "retired"), ("replacement", review)]
        },
    )


def run(path=DRAFTS):
    return dict(
        scope="seen development annotations, assistant-authored drafts, lexical diagnostic only",
        inputs={p.name: ideate.digest(p) for p in (PROFILE, path)},
        papers=paper_audit(*load(path)),
        benchmarks=benchmarks(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--questions", action="store_true")
    mode.add_argument("--drafts", type=Path, default=DRAFTS)
    args = parser.parse_args()
    print(
        json.dumps(
            masked() if args.questions else run(args.drafts),
            ensure_ascii=False,
            indent=2,
        )
    )
