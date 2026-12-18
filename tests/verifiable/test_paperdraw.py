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
