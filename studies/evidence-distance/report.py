"""Bind all display rows and headline counts to per-query outcomes."""

import json
from analyze import HERE, intervals

summary = json.loads((HERE / "results.json").read_text())
natural = []
controlled = []
extra = {}
macros = {}


def fmt(x):
    return f"{100 * x:.1f}"


def ci(d):
    v, low, h = map(fmt, d)
    return f"${v}\\;[{low},{h}]$"


for split, s in summary.items():
    rows = json.loads((HERE / (split + ".json")).read_text())["rows"]
    one = [r for r in rows if not r["multi"]]
    a, b = s["all"], s["multi"]
    d = intervals(one, [lambda r: r["context"]["hit"] - r["six"]["hit"]])[0]
    e = extra[split] = dict(single=d, first=[])
    for multi in (False, True):
        sub = [r for r in rows if r["first_multi"] == multi]
        e["first"].append([len(sub), sum(r["first_delta"] for r in sub)])
    single = (
        a["hit"]["win"] - a["hit"]["loss"] - b["hit"]["win"] + b["hit"]["loss"]
    ) / len(one)
    many = (b["hit"]["win"] - b["hit"]["loss"]) / b["n"]
    e["threshold"] = -single / (many - single)
    print(split, e)
    for group, label in [(a, "All"), (b, "Multi")]:
        for k, cap in [("hit", "6"), ("cap", "6 + 500w")]:
            methods = ["six", "plain", "context"]
            natural.append(
                " & ".join(
                    [
                        split.title(),
                        label,
                        str(group["n"]),
                        cap,
                        *[str(group[m][k]) for m in methods],
                        str(group[k]["win"]),
                        str(group[k]["loss"]),
                        ci(group[k]["delta"]),
                    ]
                )
                + r" \\"
            )
    c = s["controlled"]
    for name, label in [("full", "Original"), ("reduced", "Reduced")]:
        cond = c[name]
        controlled.append(
            " & ".join(
                [
                    split.title(),
                    label,
                    str(c["n"]),
                    "/".join(str(z[0]) for z in cond["strata"]),
                    *[fmt(x) for x in [cond["base"], cond["near"][0], cond["far"][0]]],
                    ci(cond["effect"]),
                ]
            )
            + r" \\"
        )
    if split == "test":
        macros = dict(
            Eligible=a["n"],
            Multi=b["n"],
            Wins=a["hit"]["win"],
            Losses=a["hit"]["loss"],
            MultiWins=b["hit"]["win"],
            MultiLosses=b["hit"]["loss"],
            GapCI=ci(c["full"]["effect"]),
            OverallCI=ci(a["hit"]["delta"]),
            MultiCI=ci(b["hit"]["delta"]),
            BreakEven=fmt(e["threshold"]),
        )
for stem, table in [("natural", natural), ("controlled", controlled)]:
    (HERE / (stem + ".tex")).write_text("\n".join(table) + "\n")
(HERE / "values.tex").write_text(
    "".join("\\newcommand{\\" + k + "}{" + str(v) + "}\n" for k, v in macros.items())
)
(HERE / "sensitivity.json").write_text(json.dumps(extra, indent=2) + "\n")
