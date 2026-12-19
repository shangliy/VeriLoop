"""Optional rendering checks, run with tools/requirements-paperdraw.txt installed."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(
    all(importlib.util.find_spec(m) for m in ("pymupdf", "PIL", "matplotlib", "numpy")),
    "optional figure dependencies",
)
class PaperDraw(unittest.TestCase):
    def test_source_is_not_a_plot(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/paperdraw.py"), "check", __file__],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("readable figure PDF", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_frozen_figure_replay(self):
        from paper.verify_figures import audit

        expected = json.loads((ROOT / "eval/phase8/figure-data.json").read_text())
        self.assertEqual(audit(), expected)
        self.assertEqual(expected["trial_metrics"]["Haiku"]["tp"], 21)
        self.assertEqual(expected["workspace_majority_hits"]["Haiku"], 7)

    def test_invalid_trials(self):
        from paper.verify_figures import votes, LAYER

        row = json.loads(
            (ROOT / "eval/v2_frozen/results_layer1.jsonl").read_text().splitlines()[0]
        )
        truth = {row["artifact_id"]: row}
        for invalid in (
            [],
            [row, row],
            [dict(row, bundle_sha256="wrong")],
            [dict(row, predicted_defective=None)],
            [dict(row, predicted_defective="False")],
            [dict(row, repeat=True)],
        ):
            with self.assertRaises(ValueError):
                votes(invalid, truth, [LAYER], 1)

    def test_manuscript(self):
        from tools.paperdraw import review

        files = sorted((ROOT / "paper/figures").glob("fig*.pdf"))
        self.assertEqual(len(files), 4)
        for f in files:
            self.assertEqual(review(f, 486)["findings"], [], f.name)
        self.assertTrue(review(files[0], 234)["findings"])

    def test_plot(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "new"
            csv = ROOT / "examples/paperdraw/metrics.csv"
            cmd = [
                sys.executable,
                str(ROOT / "veriloop"),
                "paperdraw",
                "plot",
                str(csv),
                "--out",
                str(out),
            ]
            result = json.loads(subprocess.check_output(cmd, cwd=td))
            self.assertEqual(
                result["csv_sha256"], hashlib.sha256(csv.read_bytes()).hexdigest()
            )
            self.assertEqual(result, json.loads((out / "checks.json").read_text()))
            self.assertEqual([r["findings"] for r in result["plots"]], [[], [], []])
            self.assertEqual(result["selected"], "dots.pdf")
            self.assertEqual(
                (out / "selected.pdf").read_bytes(), (out / "dots.pdf").read_bytes()
            )
            self.assertEqual(
                result["selected_sha256"],
                hashlib.sha256((out / "selected.pdf").read_bytes()).hexdigest(),
            )
            for name in ["compare.png", "matrix.pdf", "dots.pdf", "bars.pdf"]:
                self.assertGreater((out / name).stat().st_size, 1000)
            self.assertNotEqual(
                subprocess.run(cmd, cwd=td, capture_output=True).returncode, 0
            )

    def test_invalid_data(self):
        from tools.paperdraw import parse

        for s in (
            "a,b\nx,nan",
            "a,b\nx,101",
            "a,b\nx,0\nx,1",
            "a,b\nx",
            "a,b,b\nx,0,1",
        ):
            with self.assertRaises(ValueError):
                parse(s.encode())

    def test_pick(self):
        from tools.paperdraw import recommend

        plots = [dict(file=f"{s}.pdf", findings=[]) for s in ("dots", "bars", "matrix")]
        self.assertEqual(recommend(plots, 10, 3, "auto"), "matrix.pdf")
        self.assertEqual(recommend(plots, 3, 1, "auto"), "bars.pdf")
        self.assertEqual(recommend(plots, 3, 2, "matrix"), "matrix.pdf")
        plots[2]["findings"] = [("ERROR", "type", "tiny")]
        self.assertIsNone(recommend(plots, 10, 3, "matrix"))
        self.assertNotEqual(recommend(plots, 10, 3, "auto"), "matrix.pdf")

    def test_placement(self):
        import pymupdf
        from tools.paperdraw import manuscript

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            checked = manuscript(
                ROOT / "paper/main_icml2027.pdf", out / "proof", "Lexend", [3, 5, 6, 7]
            )
            self.assertFalse(checked["findings"])
            self.assertEqual([r["page"] for r in checked["pages"]], [3, 5, 6, 7])
            with (
                pymupdf.open(ROOT / "paper/figures/fig2_main_benchmark.pdf") as src,
                pymupdf.open() as doc,
            ):
                page = doc.new_page()
                page.show_pdf_page(pymupdf.Rect(0, 0, 200, 80), src, 0)
                doc.save(out / "tiny.pdf")
            issues = manuscript(out / "tiny.pdf", out / "tiny", "Lexend", [1, 2])
            self.assertEqual({i[1] for i in issues["findings"]}, {"type", "coverage"})
            self.assertTrue(
                manuscript(out / "tiny.pdf", out / "missing", "Other", [])["findings"]
            )

    def test_reference_pages(self):
        from tools.paperdraw import manuscript, figure_map

        figures = dict(
            zip(
                (3, 5, 6, 7),
                sorted((ROOT / "paper/figures").glob("fig*.pdf")),
                strict=True,
            )
        )
        with tempfile.TemporaryDirectory() as td:
            for name in ("main", "main_icml2027"):
                report = manuscript(
                    ROOT / f"paper/{name}.pdf", Path(td) / name, "Lexend", [], figures
                )
                self.assertFalse(report["findings"])
                self.assertEqual(len(report["figures"]), 4)
        with self.assertRaises(ValueError):
            figure_map(["3=a.pdf", "3=b.pdf"])

    def test_reading_page(self):
        from tools.guide_review import review

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            r = review(ROOT / "paper/main_icml2027.tex", root / "paper")
            self.assertEqual(
                [f["label"] for f in r["floats"] if f["kind"] == "figure"],
                ["fig:arch", "fig:primary", "fig:comp", "fig:decoupling"],
            )
            self.assertEqual(len(r["floats"]), 8)
            self.assertIn("clean runs", r["conclusion"])
            self.assertEqual(
                (root / "paper/index.html").read_text().count("data:image/png;base64,"),
                4,
            )
            (root / "main.tex").write_text(r"""% \begin{figure}\end{figure}
\input{part}
""")
            (root / "part.tex").write_text(r"""\begin{figure}
\caption[Short]{\textbf{Nested} 50\% <script>alert(1)</script>}
\includegraphics{missing.pdf}
\end{figure}
""")
            rep = review(root / "main.tex", root / "out")
            (f,) = rep["floats"]
            self.assertEqual((f["source"], f["line"]), ("part.tex", 1))
            self.assertTrue(f["caption"].startswith("Nested 50%"))
            self.assertIn("Missing label", f["notes"])
            self.assertNotIn("<script>", (root / "out/index.html").read_text())

    def test_intervals(self):
        from tools.paperdraw import parse, table, wilson, review

        self.assertAlmostEqual(wilson(0, 2)[2], 0.65761977)
        self.assertAlmostEqual(wilson(7, 7)[1], 0.64566956)
        for pair in ("0,0", "3,2", "1.0,2", "-1,2", "1,2e2"):
            with self.assertRaises(ValueError):
                parse(f"Method,Successes,Total\nA,{pair}".encode())
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "interval.pdf"
            data = parse((ROOT / "examples/paperdraw/counts.csv").read_bytes())
            table(*data, pdf, "interval")
            self.assertFalse(review(pdf, 486)["findings"])

    def test_same_labels_changed_graphics(self):
        import pymupdf
        from tools.paperdraw import manuscript

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name, end in [("original", 150), ("shorter", 100)]:
                with pymupdf.open() as doc:
                    page = doc.new_page(width=250, height=100)
                    page.insert_text((10, 25), "A", fontsize=10)
                    page.draw_rect((10, 40, end, 60), fill=(0, 0, 1))
                    doc.save(root / f"{name}.pdf")
            report = manuscript(
                root / "shorter.pdf",
                root / "proof",
                "Helvetica",
                [1],
                {1: root / "original.pdf"},
            )
            self.assertEqual([f[1] for f in report["findings"]], ["graphics"])
            self.assertFalse(report["figures"][0]["matched"])

    def test_stale_plot(self):
        import pymupdf
        from tools.paperdraw import manuscript, review, table

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with pymupdf.open() as doc:
                doc.new_page(width=486, height=160)
                doc.save(root / "blank.pdf")
            self.assertTrue(review(root / "blank.pdf", 486)["findings"])
            for name, values in [("old", [60, 90]), ("new", [90, 60])]:
                table(
                    ["Alpha", "Beta"],
                    ["Recall"],
                    [[x] for x in values],
                    root / f"{name}.pdf",
                )
            with pymupdf.open(root / "old.pdf") as src, pymupdf.open() as doc:
                page = doc.new_page()
                page.show_pdf_page(src[0].rect + (40, 50, 40, 50), src, 0)
                doc.save(root / "draft.pdf")
            for name in ("old", "new"):
                report = manuscript(
                    root / "draft.pdf",
                    root / name,
                    "Lexend",
                    [1],
                    {1: root / f"{name}.pdf"},
                )
                self.assertEqual(report["figures"][0]["matched"], name == "old")
                self.assertEqual(
                    [x[1] for x in report["findings"]],
                    [] if name == "old" else ["placement"],
                )
