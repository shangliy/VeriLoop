"""Post-hoc paired position intervention. Never score a reordered paper as factual prose."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.phase13.predict import body, clean, papers  # noqa: E402
from tools.evidence_sentences import context, locate  # noqa: E402


def placements(sections, a, b):
    if sections[a] != sections[b]:
        return
    indexes = [i for i, v in enumerate(sections) if v == sections[a]]
    rest = [i for i in indexes if i not in (a, b)]
    for k in range(len(indexes) - 3):
        for gap in (1, 3):
            new = rest.copy()
            new.insert(k, a)
            new.insert(k + gap, b)
            order = list(range(len(sections)))
            order[indexes[0] : indexes[-1] + 1] = new
            yield gap, order, {indexes[k], indexes[k + gap]}


def run(data):
    truths = json.loads((HERE / "labels.json").read_text())["sets"]
    rows = []
    for pid, paper in data.items():
        sections, texts = body(paper)
        for q in paper["qas"]:
            qid = q["question_id"]
            choices = {tuple(x) for x in truths[qid]}
            if len(choices) != 1 or len(next(iter(choices))) != 2:
                continue
            results = {s: [] for s in ("six_1", "six_3", "context_1", "context_3")}
            for gap, order, targets in placements(sections, *next(iter(choices))):
                candidates = [texts[i] for i in order]
                query = clean(q["question"])
                ranked = locate(candidates, query, 6)
                expanded = [m["index"] for m in context(candidates, query, sections)]
                for name, ids in (("six", ranked), ("context", expanded)):
                    results[f"{name}_{gap}"].append(int(targets.issubset(ids)))
            if results["six_1"]:
                rows.append(
                    dict(
                        paper=pid,
                        id=qid,
                        starts=len(results["six_1"]),
                        hits={k: sum(v) for k, v in results.items()},
                    )
                )
    means = {
        k: sum(Fraction(r["hits"][k], r["starts"]) for r in rows) / len(rows)
        for k in results
    }
    delta = means["context_1"] - means["six_1"] - means["context_3"] + means["six_3"]
    return dict(
        questions=len(rows),
        papers=len({r["paper"] for r in rows}),
        starts=sum(r["starts"] for r in rows),
        rates={k: round(float(v), 6) for k, v in means.items()},
        interaction=round(float(delta), 6),
        rows=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    print(json.dumps(run(papers(p.parse_args().archive)), indent=2))
