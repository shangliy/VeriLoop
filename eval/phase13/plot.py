"""Plot question-level complete retrieval and its exact counts."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from tools.paperdraw import WIDTH, INK, MUTED, COLORS, GRID, rect, fk, review, write  # noqa: E402


def render(summary, output):
    fk.use(width=WIDTH)
    c = fk.Canvas(134)
    c.text(3, 13, "Complete evidence retrieval in QASPER papers", 10, "bold", color=INK)
    c.text(483, 13, "Development split", 7.5, ha="right", color=MUTED)
    for x, group, title in [
        (102, "all", "All eligible questions"),
        (301, "multi", "Multiple paragraphs required"),
    ]:
        c.text(x, 32, title, 8, "bold", color=INK)
        for i, (arm, label) in enumerate(
            [
                ("three", "BM25 · top 3"),
                ("six", "BM25 · top 6"),
                ("context", "Top 3 + context"),
            ]
        ):
            y = 48 + 19 * i
            if group == "all":
                c.text(3, y + 2.5, label, 8, color=INK)
            row = summary[group][arm]
            k, n = row["complete"], row["n"]
            rect(c, x, y - 4, 108, 8, "#e9eff3")
            rect(
                c,
                x,
                y - 4,
                108 * k / n,
                8,
                COLORS[0] if arm != "context" else COLORS[1],
            )
            c.text(x + 147, y + 2.5, f"{k}/{n}", 7.5, ha="right", color=MUTED)
            c.text(x + 182, y + 2.5, f"{k / n:.1%}", 7.6, "bold", ha="right", color=INK)
    c.rule(0, WIDTH, 98, color=GRID)
    c.text(
        3,
        112,
        "Both panels show the percentage of questions with at least one complete evidence set on a 0–100% scale.",
        7.4,
        color=MUTED,
    )
    c.text(
        3,
        126,
        "Context adds up to three paragraphs, prioritizing neighboring qualifications and gaps between hits.",
        7.4,
        color=MUTED,
    )
    write(c, output)
    findings = review(output, WIDTH)["findings"]
    if findings:
        raise ValueError(findings)


if __name__ == "__main__":
    import pymupdf

    path = HERE / "coverage.pdf"
    render(json.loads((HERE / "summary.json").read_text())["qasper"], path)
    with pymupdf.open(path) as doc:
        doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).save(HERE / "coverage.png")
