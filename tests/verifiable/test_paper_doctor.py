#!/usr/bin/env python3
"""Unit tests for VeriLoop PaperDoctor (`tools/paper_doctor.py`, `./veriloop doctor`)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.paper_doctor import run_paper_doctor  # noqa: E402


class TestPaperDoctor(unittest.TestCase):
    def test_clean_paper_and_matching_code_passes_with_100_percent_grounding(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            code_dir = root / "src"
            code_dir.mkdir()
            (code_dir / "config.yaml").write_text(
                "optimizer: AdamW\nlr: 0.0003\nbatch_size: 64\nnum_layers: 12\n",
                encoding="utf-8",
            )
            (code_dir / "train.py").write_text(
                "def train(x):\n    return sum(x) / max(1, len(x))\n",
                encoding="utf-8",
            )
            paper = root / "paper.tex"
            paper.write_text(
                r"""\begin{abstract}
Our Spectral Gate improves top-1 accuracy to 91.42\% across benchmarks.
\end{abstract}
\section{Method}
We introduce a Spectral Gate module to stabilize gradient norms.
\begin{equation}\label{eq:loss}
\mathcal{L} = \ell_{\text{ce}}
\end{equation}
\begin{theorem}
Assuming Lipschitz gradients, the objective in \eqref{eq:loss} decreases monotonically.
\end{theorem}
\begin{proof}
Standard descent lemma on Eq.~\eqref{eq:loss}.
\end{proof}
We train a 12-layer transformer with AdamW, learning rate 0.0003, and batch size 64.
\section{Experiments}
Results are averaged over 5 independent runs (91.42 $\pm$ 0.18\%, 95\% CI [91.20, 91.64]).
Ablation studies without Spectral Gate confirm its contribution under our benchmark splits.
""",
                encoding="utf-8",
            )
            out_dir = root / "out_doctor"
            rev = run_paper_doctor(paper, code_dir=code_dir, out_dir=out_dir, strict=True)
            self.assertTrue(rev["passed"], msg=json.dumps(rev["summary"], indent=2))
            self.assertEqual(rev["summary"]["by_status"]["error"], 0)
            self.assertEqual(rev["summary"]["by_status"]["warning"], 0)
            self.assertEqual(rev["summary"]["grounded_locus_rate"], 1.0)
            self.assertTrue((out_dir / "review.json").is_file())
            self.assertTrue((out_dir / "paper_doctor.html").is_file())
            html_txt = (out_dir / "paper_doctor.html").read_text(encoding="utf-8")
            self.assertIn("config.yaml:1", html_txt)

    def test_detects_code_mismatch_abstract_drift_dangling_eq_missing_ci_and_unablated_component(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            code_dir = root / "src"
            code_dir.mkdir()
            (code_dir / "train.yaml").write_text(
                "optimizer: SGD\nlr: 0.01\nbatch_size: 32\nnum_layers: 6\n",
                encoding="utf-8",
            )
            paper = root / "bad_paper.tex"
            paper.write_text(
                r"""\begin{abstract}
Our method reaches 94.88\% accuracy and outperforms all existing baselines.
\end{abstract}
\section{Method}
We propose a HyperGraph Fusion module with a 12-layer encoder using AdamW, lr=0.0005, and batch size 128.
See \eqref{eq:missing_eq} for details.
\begin{theorem}
Every iteration reduces empirical risk strictly.
\end{theorem}
\section{Experiments}
Results are averaged over 5 runs and yield 88.12\% accuracy.
""",
                encoding="utf-8",
            )
            rev = run_paper_doctor(paper, code_dir=code_dir, strict=True)
            self.assertFalse(rev["passed"])
            self.assertGreaterEqual(rev["summary"]["by_status"]["error"], 5)
            self.assertGreaterEqual(rev["summary"]["by_status"]["warning"], 3)
            self.assertEqual(rev["summary"]["grounded_locus_rate"], 1.0)
            self.assertGreaterEqual(len(rev["plan"]), 2)

            # Verify CLI fails closed with exit code 2
            p = subprocess.run(
                [sys.executable, str(REPO_ROOT / "veriloop"), "doctor", str(paper), "--code", str(code_dir)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p.returncode, 2, msg=p.stdout + p.stderr)
            self.assertIn("PAPER_DOCTOR: BLOCKED", p.stdout)

    def test_catches_arithmetically_inconsistent_confidence_interval(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad_ci.tex"
            p.write_text(
                r"""\begin{abstract}
Our method reaches 85.12\% accuracy.
\end{abstract}
\section{Experiments}
Results are averaged over 5 runs (85.12 $\pm$ 0.14\%, 95\% CI [84.90, 94.10]).
""",
                encoding="utf-8",
            )
            rev = run_paper_doctor(p, strict=True)
            self.assertFalse(rev["passed"])
            self.assertGreaterEqual(rev["summary"]["by_status"]["error"], 1)


if __name__ == "__main__":
    unittest.main()
