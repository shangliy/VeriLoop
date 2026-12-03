#!/usr/bin/env python3
"""Export a SHA-256-locked `verified_manifest.json` from a VeriLoop G1-G7 workspace.

Bridges `tools/paper_bind.py` (`provenance_manifest.json`), `claims.json`,
and `tools/verifiable_gate.py` (`gate_report.json`) into the immutable read-only
input contract consumed by `veriloop_write`.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from veriloop_write.core import export_manifest_from_workspace


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Export verified_manifest.json from a VeriLoop G1-G7 workspace")
    ap.add_argument("--workspace", "-w", required=True, help="VeriLoop workspace directory")
    ap.add_argument("--out", "-o", required=True, help="Output path for verified_manifest.json")
    ap.add_argument("--gate-report", default=None, help="Optional explicit gate_report.json path")
    ap.add_argument("--require-passed", action="store_true", help="Exit with code 2 if veriloop_gate != PASSED")
    args = ap.parse_args(argv)

    manifest = export_manifest_from_workspace(
        args.workspace,
        args.out,
        gate_report_path=args.gate_report,
    )
    status = manifest["veriloop_gate"]
    print(
        f"VERILOOP_EXPORT_MANIFEST: {status} | metrics={len(manifest['metrics'])} "
        f"| claims={len(manifest['claims_allowed'])} | sha256={manifest['manifest_sha256'][:16]}... | out={args.out}"
    )
    if args.require_passed and status != "PASSED":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
