"""Join retrieved-any and retrieved-all outcomes, preserving paired paper clusters."""

import json

from analyze import HERE, intervals


def paired(split):
    original = json.loads((HERE / (split + ".json")).read_text())["rows"]
    control = json.loads((HERE / (split + "-control.json")).read_text())
    rs = []
    for r, c in zip(original, control["rows"], strict=True):
        if r["id"] != c["id"]:
            raise ValueError("query alignment")
        if not r["multi"]:
            continue
        row = dict(paper=r["paper"], matched=c["matched"] / control["draws"])
        for k in ("six", "context", "plain"):
            if r[k]["hit"] > c[k]:
                raise ValueError("complete implies hit")
            row[k] = r[k]["hit"]
            row[k + "_any"] = c[k]
        rs.append(row)
    matrix = [[0] * 3 for _ in range(3)]
    for r in rs:
        matrix[r["six"] + r["six_any"]][r["context"] + r["context_any"]] += 1

    def first(r):
        return r["context_any"] - r["six_any"]

    def all_hits(r):
        return r["context"] - r["six"]

    fields = {
        "any": first,
        "complete": all_hits,
        "contrast": lambda r: all_hits(r) - first(r),
        "section": lambda r: r["matched"] - r["six"],
        "local": lambda r: r["plain"] - r["matched"],
        "cue": lambda r: r["context"] - r["plain"],
    }
    result = dict(
        n=len(rs),
        matrix=matrix,
        totals={k: sum(r[k] for r in rs) for k in rs[0] if k != "paper"},
    )
    result.update(zip(fields, intervals(rs, list(fields.values()))))
    return result


def render():
    data = {s: paired(s) for s in ["test", "train"]}
    (HERE / "transitions.json").write_text(json.dumps(data, indent=2) + "\n")
    rows = []
    for s, r in data.items():
        for k, label in zip(
            ["any", "complete", "section", "local", "cue"],
            [
                "Any evidence",
                "Complete set",
                "Section sample",
                "Adjacent choice",
                "Cue priority",
            ],
        ):
            a, b = {
                "section": ("six", "matched"),
                "local": ("matched", "plain"),
                "cue": ("plain", "context"),
                "any": ("six_any", "context_any"),
                "complete": ("six", "context"),
            }[k]
            v, lwr, u = [x * 100 for x in r[k]]
            rows.append(
                f"{s.title()} & {label} & {r['totals'][a]:.1f} & {r['totals'][b]:.1f} & ${v:.1f}\\;[{lwr:.1f},{u:.1f}]$"
                + r" \\"
            )
    (HERE / "transitions.tex").write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    render()
