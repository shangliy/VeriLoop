"""Offline receipt consistency and opt-in compiler diagnostics."""

from collections import Counter
import json
from pathlib import Path
import unittest

from eval.phase9 import references as ref
from tools.pdf_audit import check_compile_log


class ReferenceAudit(unittest.TestCase):
    def test_predictions_preserved(self):
        base = Path(__file__).resolve().parents[2] / "eval/phase9"
        frozen = json.loads((base / "predictions.json").read_text())
        scored = json.loads((base / "results.json").read_text())
        rows = scored["records"]
        self.assertEqual(len(rows), 113)
        self.assertEqual(len({r["pdf"] for r in rows}), 113)
        for a, b in zip(frozen["records"], rows, strict=True):
            self.assertEqual(a, {k: b[k] for k in a})
        self.assertEqual(ref.summarize(rows), scored["summary"])
        self.assertEqual(
            Counter(
                (r["literal"], r["veriloop"], r["status"])
                for r in rows
                if ref.eligible(r)
            ),
            {
                (False, False, "clear"): 29,
                (True, True, "warning"): 26,
                (False, True, "warning"): 20,
                (False, False, "warning"): 8,
            },
        )

    def test_archive_exclusions(self):
        row = dict(pages=1, size=123)
        footer = b"Output written on test.pdf (1 page, 123 bytes)."
        self.assertEqual(ref.diagnostic(row, None), "missing")
        self.assertEqual(ref.diagnostic(row, footer * 2), "no_unique_output")
        self.assertEqual(
            ref.diagnostic(row, footer.replace(b"123", b"321")), "mismatch"
        )
        self.assertEqual(ref.diagnostic(row, footer), "clear")
        self.assertEqual(
            ref.diagnostic(
                row, b"LaTeX Warning: There were undefined references.\n" + footer
            ),
            "warning",
        )
        for overlap, duplicate in ((True, False), (False, True)):
            self.assertFalse(
                ref.eligible(
                    dict(status="warning", overlap=overlap, duplicate=duplicate)
                )
            )

    def test_explicit_log(self):
        footer = "Output written on main.pdf (2 pages,\n123 bytes).\n"

        def check(text):
            return check_compile_log(text, "main.pdf", 2, 123)

        self.assertIsNone(check(footer))
        for text in ("", footer * 2, footer + "Output written on broken"):
            self.assertEqual(check(text)["code"], "COMPILE_LOG_UNVERIFIED")
        for field in ("main", "123", "2 pages"):
            self.assertEqual(
                check(
                    footer.replace(field, "9 pages" if field == "2 pages" else "456")
                )["code"],
                "COMPILE_LOG_MISMATCH",
            )
        for msg in (
            "Package natbib Warning: Citation 'a' on page 1 undefined",
            "LaTeX Warning: There were undefined references.",
            "Package biblatex Warning: Citation 'a' not found",
        ):
            self.assertEqual(
                check(msg + "\n" + footer)["code"], "COMPILE_UNRESOLVED_REF"
            )
