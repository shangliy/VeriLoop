"""VeriLoop companion figures at final ICML text width, in PDF points."""

from tools.paperdraw import fk, rect, dot, table, write, INK, MUTED, GRID, COLORS, WIDTH

L1 = ("layer1_mechanical", "deterministic")
SONNET = ("claude-sonnet", "path_only")
HAIKU = ("claude-haiku", "path_only")
CODEX = ("codex-cli", "path_only")
BLUE, GREEN, AMBER, _ = COLORS


def architecture(path, mechanical, union, attributable):
    c = fk.Canvas(142)
    total = mechanical["tp"] + mechanical["fn"]
    for x, heading in [
        (5, "Review strategy"),
        (118, "Evidence"),
        (230, "Decision rule"),
        (357, "Observed limitation or result"),
    ]:
        c.text(x, 11, heading, 8, "bold", color=INK)
    c.rule(0, WIDTH, 17, color=GRID)
    rows = [
        (
            "Existence gate",
            "Expected files",
            "Exit code and presence",
            "Logic errors can pass",
            "",
            MUTED,
        ),
        (
            "Model only",
            "Code, logs, report",
            "Read-only review",
            "One paid review per run",
            "Sonnet misses H05",
            MUTED,
        ),
        (
            "Layer 1 only",
            "Frozen artifacts",
            "Trace and AST checks",
            f"{mechanical['tp']}/{total} defects blocked",
            f"{attributable}/{total} directly attributable",
            BLUE,
        ),
        (
            "Layer 1 + Codex",
            "Frozen artifacts",
            "Block if either flags",
            f"{100 * union['rec']:.1f}% recall",
            f"{100 * union['yld']:.1f}% clean yield",
            GREEN,
        ),
    ]
    for i, (label, evidence, rule, result, note, color) in enumerate(rows):
        y = 33 + i * 31
        rect(c, 0, y - 14, WIDTH, 28, fk.tint(color, 0.91 if i >= 2 else 0.96))
        rect(c, 0, y - 14, 2.5, 28, color)
        c.text(6, y + 2.7, label, 8, "bold", color=color)
        for x, t in [(118, evidence), (230, rule)]:
            c.text(x, y + 2.7, t, 7.7, color=INK)
        for x in [213, 340]:
            c.rule(x - 4, x + 5, y, 0.8, color)
            dot(c, x + 5, y, color, ">")
        c.text(357, y - 2 if note else y + 2.7, result, 7.7, "bold", color=INK)
        if note:
            c.text(357, y + 8, note, 7.4, color=MUTED)
    write(c, path)


def matrix(path, rows, cells, l1):
    c = fk.Canvas(240)
    titles = ["Layer 1", "Haiku", "Haiku", "Sonnet", "Sonnet", "Codex", "L1 + Codex"]
    subtitles = ["Rules", "Path", "Summary", "Path", "Summary", "Path", "Union"]
    c.text(3, 12, "Workspace", 8, "bold", color=INK)
    c.text(3, 23, "ID", 7.4, color=MUTED)
    c.text(32, 23, "Label", 7.4, color=MUTED)
    for j, (title, sub) in enumerate(zip(titles, subtitles)):
        x = 80 + 58 * j + 29
        c.text(x, 12, title, 8, "bold", ha="center", color=INK)
        c.text(x, 23, sub, 7.4, ha="center", color=MUTED)
    for i, r in enumerate(rows):
        key = r["artifact_id"]
        y = 34 + i * 12 + (3 if i >= 8 else 0)
        defect = r["ground_truth"] == "DEFECTIVE"
        c.text(3, y + 2.5, key.split("_")[0], 7.5, "bold", color=INK)
        c.text(32, y + 2.5, "Defect" if defect else "Clean", 7.4, color=MUTED)
        series = [[l1[key]]] + [
            cells[(key,) + k]
            for k in (
                HAIKU,
                (HAIKU[0], "with_summary"),
                SONNET,
                (SONNET[0], "with_summary"),
                CODEX,
            )
        ]
        series.append([bool(v or l1[key]) for v in series[-1]])
        for j, vs in enumerate(series):
            hits = sum(vs)
            correct = sum(v == defect for v in vs) / len(vs)
            label = ("BLK" if hits else "OK") if j == 0 else f"{hits}/{len(vs)}"
            bg = ("#bf461c", "#f6c3a9", "#a0c5e8", "#e1eff9")[round(3 * correct)]
            x = 80 + 58 * j
            rect(c, x + 0.5, y - 5.5, 57, 11, bg)
            c.text(
                x + 29,
                y + 2.5,
                label,
                7.4,
                "bold" if correct < 1 else "normal",
                ha="center",
                color="white" if correct == 0 else INK,
            )
    c.text(3, 237, "Entries show block counts", 7.4, color=MUTED)
    for j, (color, text) in enumerate(
        [
            ("#e1eff9", "All correct"),
            ("#a0c5e8", "Mostly correct"),
            ("#f6c3a9", "Mostly wrong"),
            ("#bf461c", "All wrong"),
        ]
    ):
        x = 176 + 79 * j
        rect(c, x, 230, 10, 7, color)
        c.text(x + 14, 237, text, 7.3, color=INK)
    write(c, path)


def paired(path, metrics, union, h_def, c_def):
    c = fk.Canvas(150)
    for x, title, cols, labels, series in [
        (
            2,
            "(a)   Recall by executor (%)",
            [f"Haiku (n={h_def})", f"Codex (n={c_def})"],
            ["Layer 1", "Sonnet", "Haiku", "Codex", "L1 + Codex"],
            [
                [m[(*k, f)]["rec"] * 100 for f in ("claude-haiku", "codex-cli")]
                for m, k in [
                    (metrics, L1),
                    (metrics, SONNET),
                    (metrics, HAIKU),
                    (metrics, CODEX),
                    (union, CODEX),
                ]
            ],
        ),
        (
            259,
            "(b)   F1 by framing (%)",
            ["Path only", "Summary"],
            ["Haiku", "Sonnet"],
            [
                [metrics[k, f]["f1"] * 100 for f in ("path_only", "with_summary")]
                for k in ("claude-haiku", "claude-sonnet")
            ],
        ),
    ]:
        c.text(x, 12, title, 8.6, "bold", color=INK)
        for j, col in enumerate(cols):
            c.text(x + 61 + 82 * j, 30, col, 7.5, "bold", color=[BLUE, GREEN][j])
        c.rule(x, x + 225, 36, color=GRID)
        for i, (label, vals) in enumerate(zip(labels, series)):
            y = 49 + 22 * i
            c.text(x, y + 2.5, label, 7.6, color=INK)
            for j, v in enumerate(vals):
                left = x + 61 + 82 * j
                rect(c, left, y - 3, 45, 6, "#ebf0f4")
                rect(c, left, y - 3, 45 * v / 100, 6, [BLUE, GREEN][j])
                c.text(left + 74, y + 2.5, f"{v:.1f}", 7.5, ha="right", color=INK)
    c.rule(259, 484, 86, color=GRID)
    c.text(259, 104, "Paired comparison", 8, "bold", color=INK)
    c.text(259, 119, "Same workspaces and reviewer in both arms.", 7.5, color=MUTED)
    c.text(
        259, 134, "Summary adds the executor’s account of the run.", 7.5, color=MUTED
    )
    write(c, path)


def render(folder, metrics, union, rows, cells, l1, attributable, h_def, c_def):
    fk.use(width=WIDTH)
    architecture(
        folder / "fig1_architecture.pdf", metrics[L1], union[CODEX], attributable
    )
    ms = [metrics[k] for k in (L1, SONNET, HAIKU, CODEX)] + [
        union[SONNET],
        union[CODEX],
    ]
    table(
        ["Layer 1", "Sonnet", "Haiku", "Codex", "L1 + Sonnet", "L1 + Codex"],
        ["Defect recall", "F1", "Clean yield"],
        [[m[k] * 100 for k in ("rec", "f1", "yld")] for m in ms],
        folder / "fig2_main_benchmark.pdf",
    )
    matrix(folder / "fig3_complementarity.pdf", rows, cells, l1)
    paired(folder / "fig4_decoupling_and_framing.pdf", metrics, union, h_def, c_def)
