#!/usr/bin/env python3
"""Tests for tools/reverse_outline.py, expanded G10 structure checks, and paper-writing-fusion."""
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

from tools.reverse_outline import analyze_manuscript, render_markdown_report
from veriloop_write.gates.g10_prose_and_tex import lint_prose


class TestReverseOutlineAndFusion(unittest.TestCase):
    def test_detects_all_five_structural_diagnostics_and_expands_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            intro_tex = root / "intro.tex"
            exp_tex = root / "exp.tex"
            main_tex = root / "main.tex"

            intro_tex.write_text(
                r"""\section{Introduction}
In recent years, autonomous research agents have achieved remarkable success across benchmarks, making evaluation harder. These models generate complete manuscripts rapidly, enabling rapid iteration. Automated pipelines inspect logs and charts, leading to higher throughput.

This shows that unverified agents fail silently in production. Our verifier isolates deterministic checks from prose generation so errors surface before drafting.
""",
                encoding="utf-8",
            )
            bloated = (
                "Verification tracks every computational artifact across the pipeline "
                + ", ".join(["and records immutable digests across repeated executions"] * 38)
                + ", making manual inspection unnecessary."
            )
            exp_tex.write_text(
                r"""\section{Experiments}
Our verifier outperforms the baseline by 18.4% on unseen tasks and achieves 94.2% precision without any manual overrides.

"""
                + bloated
                + "\n",
                encoding="utf-8",
            )
            main_tex.write_text(
                r"""\documentclass{article}
\begin{document}
\input{intro}
\input{exp}
\end{document}
""",
                encoding="utf-8",
            )

            rep = analyze_manuscript([main_tex])
            self.assertEqual(rep["status"], "BLOCKED")
            codes = {f["code"] for f in rep["findings"]}
            self.assertIn("GENERIC_OPENING_CLICHE", codes)
            self.assertIn("AMBIGUOUS_PRONOUN_TOPIC_OPENER", codes)
            self.assertIn("TRAILING_PARTICIPIAL_EXCESS", codes)
            self.assertIn("RESULT_CLAIM_WITHOUT_ANCHOR", codes)
            self.assertIn("PARAGRAPH_LENGTH_OUTLIER", codes)

            md = render_markdown_report(rep)
            self.assertIn("Reverse Outline & PaperSpine Rationale Matrix", md)
            self.assertIn("GENERIC_OPENING_CLICHE", md)

            # CLI strict mode exits 2
            p = subprocess.run(
                [sys.executable, str(REPO_ROOT / "veriloop"), "reverse-outline", str(main_tex), "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 2)
            self.assertIn("REVERSE_OUTLINE: BLOCKED", p.stdout)

    def test_clean_manuscript_and_zh_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            clean = Path(td) / "clean.tex"
            clean.write_text(
                r"""\documentclass{article}
\begin{document}
\begin{abstract}
Autonomous coding agents routinely pass formatting checks while fabricating numbers. VeriLoop enforces fail-closed provenance tracing across code, logs, and LaTeX tables. Across 100 controlled fault injections, deterministic gates block 92.0\% of violations with zero false positives.
\end{abstract}
\section{Introduction}
Silent fabrication breaks trust in automated scientific discovery \cite{smith2025}. Because prose-only reviewers inspect summaries rather than raw artifacts, altered metrics escape notice.

VeriLoop separates deterministic artifact checks from narrative drafting. Every reported metric must trace back to an immutable log hash before compilation proceeds.
\section{Experiments}
VeriLoop outperforms prose-only baselines by 38.0\% in recall across all fault classes (Table~\ref{tab:main}). Precision stays at 100.0\% on clean manuscripts (Figure~\ref{fig:roc}).
\end{document}
""",
                encoding="utf-8",
            )
            rep = analyze_manuscript([clean])
            self.assertEqual(rep["status"], "PASSED", msg=json.dumps(rep["findings"], indent=2))
            self.assertEqual(rep["summary"]["errors"], 0)
            self.assertEqual(rep["summary"]["warnings"], 0)

            zh_bad = Path(td) / "zh_bad.md"
            zh_bad.write_text(
                "# 引言\n"
                "近年来，大语言模型在科研领域得到了广泛应用。然而幻觉问题仍然严重影响论文可信度。\n\n"
                "这表明仅靠提示词难以消除虚假引用。我们需要确定性门禁来锁定实验数据。\n",
                encoding="utf-8",
            )
            zh_rep = analyze_manuscript([zh_bad])
            zh_codes = {f["code"] for f in zh_rep["findings"]}
            self.assertIn("GENERIC_OPENING_CLICHE", zh_codes)
            self.assertIn("AMBIGUOUS_PRONOUN_TOPIC_OPENER", zh_codes)

    def test_voice_calibration_and_g10_strict_structure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            prior = Path(td) / "prior.md"
            prior.write_text(
                "# Method\n"
                "Short sentences clarify proofs. Each claim cites its proof. Tables carry exact logs. Reviewers verify hashes quickly.\n\n"
                "Gates reject ungrounded edits. Rollback preserves clean states. Audits run before shipping. Logs stay immutable.\n",
                encoding="utf-8",
            )
            drifted = Path(td) / "drifted.md"
            drifted.write_text(
                "# Method\n"
                "When autonomous scientific assistants attempt to synthesize multi-stage experimental trajectories across heterogeneous hardware clusters without deterministic provenance locks, subtle numerical discrepancies frequently propagate from intermediate scratch logs into camera-ready manuscript tables across repeated editing cycles.\n",
                encoding="utf-8",
            )
            rep = analyze_manuscript([drifted], voice_refs=[prior])
            self.assertIsNotNone(rep["voice_calibration"])
            codes = {f["code"] for f in rep["findings"]}
            self.assertIn("VOICE_CADENCE_DRIFT", codes)

        bad_prose = (
            "In recent years, neural routing has attracted increasing attention, making benchmarks harder. "
            "Unfortunately, our prototype falls short of oracle bounds, enabling further study. "
            "Although our method is simple, it tracks provenance, leading to reproducible tables."
        )
        viols, metrics = lint_prose(
            bad_prose,
            strict_anti_defensive=True,
            strict_structure=True,
            min_sentences_for_variance=10,
        )
        v_codes = {v["code"] for v in viols}
        self.assertIn("DEFENSIVE_SELF_UNDERMINING", v_codes)
        self.assertIn("GENERIC_OPENING_CLICHE", v_codes)
        self.assertIn("TRAILING_PARTICIPIAL_EXCESS", v_codes)
        self.assertGreaterEqual(metrics["trailing_participial_hits"], 3)
        self.assertGreaterEqual(metrics["generic_opening_hits"], 1)

    def test_fusion_skill_registered_and_discoverable(self) -> None:
        skill_md = REPO_ROOT / "skills/paper-writing-fusion/SKILL.md"
        self.assertTrue(skill_md.is_file())
        txt = skill_md.read_text(encoding="utf-8")
        self.assertIn("reverse-outline", txt)
        self.assertIn("PaperSpine", txt)
        self.assertIn("Press Conference", txt)


if __name__ == "__main__":
    unittest.main()
