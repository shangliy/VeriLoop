"""Render the three referral rates with the sample sizes beside each class."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from tools.paperdraw import (  # noqa: E402
    fk,
    WIDTH,
    INK,
    MUTED,
    GRID,
    COLORS,
    dot,
    rect,
    write,
    review,
)
from eval.phase10.score import METHODS  # noqa: E402


def plot(report, path):
    fk.use(width=WIDTH)
    c = fk.Canvas(261)
    c.text(3, 13, "Citations sent for review", 10, "bold", color=INK)
    c.text(483, 13, "SciCiteVal", 8, ha="right", color=MUTED)
    # Place estimates on common fixed axes. Never rank the detectors by row order.
    panels = [
        ("row_rate", "Each citation equally weighted", 164),
        ("source_rate", "Each passage equally weighted", 334),
    ]
    for _, heading, x in panels:
        c.text(x, 30, heading, 7.5, "bold", color=INK)
        for val in (0, 50, 100):
            c.text(x + val * 1.1, 43, f"{val}%", 7.3, ha="center", color=MUTED)
            rect(c, x + val * 1.1 - 0.25, 48, 0.5, 183, GRID)
    c.text(3, 43, "Citation group", 7.5, "bold", color=MUTED)
    c.text(98, 43, "Screen", 7.5, "bold", color=MUTED)
    for i, (label, heading) in enumerate(
        [("correct", "Correct"), ("incorrect", "Distorted"), ("unrelated", "Unrelated")]
    ):
        group = report["classes"][label]
        top = 48 + 61 * i
        c.rule(0, WIDTH, top, color=GRID)
        c.text(3, top + 16, heading, 8, "bold", color=INK)
        c.text(3, top + 32, f"{group['rows']} citations", 7.5, color=MUTED)
        c.text(3, top + 46, f"{group['sources']} passages", 7.5, color=MUTED)
        for j, (method, name) in enumerate(
            zip(METHODS, ("Wording", "NLI", "Either"), strict=True)
        ):
            y = top + 13 + j * 17
            c.text(98, y + 2.5, name, 7.7, color=INK)
            for field, _, x in panels:
                rate = group["methods"][method][field]
                c.rule(x, x + 110, y, 1, color="#e6ebee")
                c.rule(x, x + 110 * rate, y, 1.35, color=COLORS[j])
                dot(c, x + 110 * rate, y, COLORS[j], ("o", "s", "D")[j])
                c.text(x + 148, y + 2.5, f"{rate:.1%}", 7.6, ha="right", color=INK)
    c.rule(0, WIDTH, 231, color=GRID)
    c.text(
        3,
        244,
        "Lower is better for correct citations. Higher is better for distorted and unrelated citations.",
        7.5,
        color=INK,
    )
    c.text(
        3,
        256,
        "Passages are grouped by normalized text within each class. Distortions were created by annotators.",
        7.3,
        color=MUTED,
    )
    write(c, path)
    check = review(path, WIDTH)
    if check["findings"]:
        raise ValueError(check["findings"])


if __name__ == "__main__":
    import pymupdf

    pdf = HERE / "referrals.pdf"
    plot(json.loads((HERE / "summary.json").read_text()), pdf)
    with pymupdf.open(pdf) as doc:
        doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).save(HERE / "referrals.png")
