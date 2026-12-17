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
            self.assertEqual([r["findings"] for r in result["plots"]], [[], []])
            for name in ["compare.png", "dots.pdf", "bars.pdf"]:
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
