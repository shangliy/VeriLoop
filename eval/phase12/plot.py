"""Plot complete and partial retrieval without discarding no-match pairs."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from tools.paperdraw import fk, rect, write, review, INK, GRID, MUTED, COLORS, WIDTH  # noqa: E402


def plot(report, pdf):
    fk.use(width=WIDTH)
    c = fk.Canvas(156)
    c.text(3, 13, "Evidence retrieval within the cited abstract", 10, "bold", color=INK)
    for x, label, col in [
        (3, "Complete set", COLORS[0]),
        (100, "Partial only", "#96c4de"),
        (186, "No evidence hit", "#e7edf1"),
    ]:
        rect(c, x, 22, 10, 7, col)
        c.text(x + 14, 29, label, 7.5, color=INK)
    c.text(WIDTH - 3, 29, "Labels show complete sets", 7.5, ha="right", color=MUTED)
    c.rule(0, WIDTH, 36, color=GRID)
    for name, x, title in [
        ("all", 95, "All pairs"),
        ("multi", 295, "Multi-sentence subset"),
    ]:
        group = report[name]
        n = group["pairs"]
        c.text(x, 50, f"{title} (n = {n})", 8, "bold", color=INK)
        for i, (arm, label) in enumerate(
            [("lead", "Opening three"), ("single", "Top one"), ("three", "Top three")]
        ):
            y = 66 + i * 20
            row = group[arm]
            if name == "all":
                c.text(3, y + 2.5, label, 8, color=INK)
            for k, color in [
                (n, "#e7edf1"),
                (row["any"], "#96c4de"),
                (row["complete"], COLORS[0]),
            ]:
                if k:
                    rect(c, x, y - 5, 144 * k / n, 10, color)
            c.text(
                x + 185,
                y + 2.5,
                f"{row['complete']}/{n}",
                7.5,
                "bold",
                ha="right",
                color=INK,
            )
    c.rule(0, WIDTH, 119, color=GRID)
    c.text(
        3,
        133,
        "A complete hit contains every sentence in at least one annotated rationale.",
        7.6,
        color=MUTED,
    )
    c.text(
        3,
        147,
        "The subset requires multiple sentences for every valid rationale. Both panels use a 0–100% scale.",
        7.6,
        color=MUTED,
    )
    write(c, pdf)
    findings = review(pdf, WIDTH)["findings"]
    if findings:
        raise ValueError(findings)


if __name__ == "__main__":
    import pymupdf

    path = HERE / "retrieval.pdf"
    plot(json.loads((HERE / "summary.json").read_text()), path)
    with pymupdf.open(path) as doc:
        doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).save(HERE / "retrieval.png")
