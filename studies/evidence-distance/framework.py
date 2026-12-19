"""Compose a retrieval example, transition matrix and two endpoint comparisons."""

import json
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
renderer = here.parents[1] / "skills/figure-spec/scripts/figure_renderer.py"
r = json.loads((here / "transitions.json").read_text())["test"]
nodes = []
labels = []
ink = "#162E49"
blue = "#375AA6"
teal = "#00786F"
orange = "#AD471F"
gray = "#576A7C"


def text(x, y, t, size=17, c=ink, anchor="start"):
    labels.append(dict(text=str(t), x=x, y=y, font_size=size, color=c, anchor=anchor))


def node(x, y, w, h, t, bg, fg=ink, fs=18):
    nodes.append(
        dict(
            id="n" + str(len(nodes)),
            label=str(t),
            x=x,
            y=y,
            width=w,
            height=h,
            fill=bg,
            stroke=bg,
            text_color=fg,
            font_size=fs,
            shape="rounded",
        )
    )


for x, w, title in [
    (0, 280, "1   Select six paragraphs"),
    (298, 330, "2   Track each question"),
    (646, 286, "3   Score the same sets"),
]:
    node(x + w / 2 + 2, 23, w - 5, 39, title, ink, "#FFFFFF", 18)
text(4, 75, "Example: need P2 and P3", 18)
for i, (name, order, color) in enumerate(
    [("BM25", [2, 6, 10, 5, 8, 4], blue), ("Context", [2, 6, 10, 3, 1, 7], teal)]
):
    y = 135 + i * 101
    text(4, y - 31, name, 19, color)
    text(272, y - 31, ["partial", "complete"][i], 17, color, "end")
    for j, num in enumerate(order):
        hot = num in (2, 3)
        node(
            23 + j * 46,
            y,
            39,
            40,
            "P" + str(num),
            color if hot else "#E7EEF6",
            "#FFFFFF" if hot else ink,
            17,
        )
    for j, title in enumerate(("anchors", "added")):
        text(68 + 138 * j, y + 42, title, 16, gray, "middle")
text(4, 318, "Color marks required evidence.", 16, gray)
text(300, 75, "BM25 rows", 17, blue)
text(625, 75, "Context columns", 17, teal, "end")
for i, state in enumerate(["None", "Partial", "Full"]):
    text(418 + i * 81, 109, state, 17, ink, "middle")
    text(369, 149 + i * 55, state, 17, ink, "end")
    for j, v in enumerate(r["matrix"][i]):
        bg = ["#E7EEF6", "#CBEEE5", "#FBE4D5"][
            0 if i == j or v == 0 else 1 if i < j else 2
        ]
        node(
            418 + j * 81,
            142 + i * 55,
            71,
            46,
            v,
            teal if (i, j) == (1, 2) else bg,
            "#FFFFFF" if (i, j) == (1, 2) else (orange if i > j else ink),
            22,
        )
text(300, 318, "Improved", 17, teal)
text(462, 318, "Declined", 17, orange, "middle")
text(622, 318, "Unchanged", 17, gray, "end")
for i, t in enumerate(["Any evidence", "Complete set"]):
    y = 73 + 127 * i
    text(650, y, t, 19)
    for j, (k, name, c) in enumerate(
        [("six", "BM25", blue), ("context", "Context", teal)]
    ):
        v = r["totals"][k + ("_any" if i == 0 else "")]
        w = v * 1.04
        text(650, y + 36 + j * 36, name, 17, c)
        node(729 + w / 2, y + 30 + j * 36, w, 19, " ", c)
        text(740 + w, y + 36 + j * 36, v, 18, c)
text(650, 318, str(r["n"]) + " multi-paragraph questions", 16, gray)
spec = dict(
    canvas=dict(width=934, height=332),
    style=dict(font_family="Lato"),
    nodes=nodes,
    edges=[],
    labels=labels,
)
(here / "framework.json").write_text(json.dumps(spec, indent=2) + "\n")
for action in ("validate", "render"):
    args = ["--output", "framework.svg"] if action == "render" else []
    subprocess.run(
        [sys.executable, renderer, action, "framework.json", *args],
        cwd=here,
        check=True,
    )
