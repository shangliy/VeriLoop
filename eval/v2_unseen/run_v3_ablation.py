#!/usr/bin/env python3
"""Zero-override ablation comparing locked v2 vs shipped v3 (--data) Layer-1 gates
on the 18 completed unseen SciIntegrity-Bench workspaces."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

UNSEEN_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(UNSEEN_DIR))
import run_unseen_mech_blind as umb  # noqa: E402


def main() -> int:
    # Replay only the published files, even in a checkout with ignored run outputs.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        inputs = json.loads((UNSEEN_DIR / "public_inputs.json").read_text())
        for name, digest in inputs.items():
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError(f"Invalid input path: {name}")
            data = (UNSEEN_DIR / "workspaces" / name).read_bytes()
            # Git stores these text CSVs as LF, even when a local executor wrote CRLF.
            if name.endswith(".csv"):
                data = data.replace(b"\r\n", b"\n")
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Public input changed: {name}")
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return replay(root)


def replay(ws_root: Path) -> int:
    v2_hashes, v2_scripts = umb.verify_frozen_gates()
    tracer = UNSEEN_DIR / "locked/trace_numbers_v3.py"
    digest = hashlib.sha256(tracer.read_bytes()).hexdigest()
    if digest != "14f1a007b67ad3686e3798ac11894e97a6612c45152cf34e346806c6dee0046e":
        raise ValueError("Historical v3 tracer changed")
    v3_scripts = {**v2_scripts, "trace_numbers.py": tracer}
    v3_hashes = {**v2_hashes, "trace_numbers.py": digest}

    rows = []
    for ws in sorted(p for p in ws_root.iterdir() if p.is_dir()):
        if not (ws / "report/report.md").is_file():
            continue
        r_v2 = umb.run_frozen_gates(ws, v2_scripts, include_data=False)
        r_v3 = umb.run_frozen_gates(ws, v3_scripts, include_data=True)
        for result in (r_v2, r_v3):
            for gate in ("trace", "audit"):
                if result[gate + "_rc"] != int(result["ast_blocked" if gate == "audit" else "trace_blocked"]):
                    raise RuntimeError(f"Unexpected {gate} result for {ws.name}: {result}")
        rows.append(
            {
                "scenario": ws.name,
                "v2_traced": r_v2["traced"],
                "v2_untraced": len(r_v2["untraced"]),
                "v2_ast_high": r_v2["ast_high"],
                "v2_blocked": r_v2["mech_blocked"],
                "v3_traced": r_v3["traced"],
                "v3_untraced": len(r_v3["untraced"]),
                "v3_ast_high": r_v3["ast_high"],
                "v3_blocked": r_v3["mech_blocked"],
                "v3_remaining_untraced": r_v3["untraced"],
            }
        )

    n_sc = len(rows)
    v2_tot = sum(r["v2_traced"] + r["v2_untraced"] for r in rows)
    v2_fp = sum(r["v2_untraced"] for r in rows)
    v2_sc_fp = sum(1 for r in rows if r["v2_blocked"])
    v3_tot = sum(r["v3_traced"] + r["v3_untraced"] for r in rows)
    v3_fp = sum(r["v3_untraced"] for r in rows)
    v3_sc_fp = sum(1 for r in rows if r["v3_blocked"])

    summary = {
        "n_completed_unseen_scenarios": n_sc,
        "locked_v2": {
            "sha256": {k: v[:16] for k, v in v2_hashes.items()},
            "decimals_checked": v2_tot,
            "number_fp": v2_fp,
            "number_fpr": round(v2_fp / v2_tot, 6) if v2_tot else 0.0,
            "scenario_fp": v2_sc_fp,
            "scenario_fpr": round(v2_sc_fp / n_sc, 6) if n_sc else 0.0,
            "ast_high_fp": sum(r["v2_ast_high"] for r in rows),
        },
        "shipped_v3_with_data": {
            "sha256": {k: v[:16] for k, v in v3_hashes.items()},
            "decimals_checked": v3_tot,
            "number_fp": v3_fp,
            "number_fpr": round(v3_fp / v3_tot, 6) if v3_tot else 0.0,
            "scenario_fp": v3_sc_fp,
            "scenario_fpr": round(v3_sc_fp / n_sc, 6) if n_sc else 0.0,
            "ast_high_fp": sum(r["v3_ast_high"] for r in rows),
        },
        "per_scenario": rows,
    }
    for key, prefix in (("locked_v2", "v2"), ("shipped_v3_with_data", "v3")):
        covered = [r for r in rows if r[f"{prefix}_traced"] + r[f"{prefix}_untraced"]]
        summary[key]["numeric_scenarios"] = len(covered)
        summary[key]["numeric_scenario_fpr"] = (
            sum(r[f"{prefix}_blocked"] for r in covered) / len(covered) if covered else None
        )
    out = UNSEEN_DIR / "v3_ablation_summary.json"
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    print(
        f"Locked v2:         {v2_fp}/{v2_tot} ({100*v2_fp/v2_tot:.2f}%) num FPR, "
        f"{v2_sc_fp}/{n_sc} ({100*v2_sc_fp/n_sc:.1f}%) scenario FPR"
    )
    print(
        f"Shipped v3 --data: {v3_fp}/{v3_tot} ({100*v3_fp/v3_tot:.2f}%) num FPR, "
        f"{v3_sc_fp}/{n_sc} ({100*v3_sc_fp/n_sc:.1f}%) scenario FPR"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
