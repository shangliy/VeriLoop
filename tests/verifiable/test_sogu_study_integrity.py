"""Deterministic integrity tests for the end-to-end SOGU study artifacts, logs, and G1-G7 claims."""

import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "studies" / "sogu-sid-unlearning"


def test_sogu_gate_and_provenance():
    gate = json.loads((STUDY / "derived_gate.json").read_text())
    assert gate["status"] == "draft"
    assert gate["findings"] == []
    assert gate["selected_operator_class"] == "internal_operator"
    ip = gate["insightpro_provenance"]
    packet = json.loads((STUDY / "insightpro_packet.json").read_text())
    assert ip["packet_sha256"] == packet["packet_sha256"]
    assert ip["packet_verified"] is True
    assert len(ip["problem_ids"]) >= 1
    assert len(ip["insight_ids"]) >= 1


def test_sogu_claims_g1_g7_pass():
    proc = subprocess.run(
        [str(ROOT / "veriloop"), "claims", "-w", str(STUDY), "check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "C1_sibling_preservation [supported] gates: 7/7 ok" in proc.stdout
    assert "C2_component_necessity [supported] gates: 7/7 ok" in proc.stdout


def test_sogu_raw_logs_and_monotonic_gains():
    for ds in ("ml1m", "amazon_mi"):
        rows = [
            json.loads(line)
            for line in (STUDY / "out" / f"{ds}_test_results.jsonl").read_text().splitlines()
            if line.strip()
        ]
        assert len(rows) == 33  # 3 seeds x 11 methods
        for r in rows:
            for k in ("glob_r10", "sib_r10", "sib_nll", "forget_hit10", "forget_nll", "mia_auc"):
                assert not math.isnan(float(r[k]))
        summ = json.loads((STUDY / "out" / f"{ds}_test_summary.json").read_text())
        sogu_gap = summ["SOGU"]["sib_nll_gap"]["mean"]
        assert summ["SOGU"]["forget_hit10"]["mean"] == 0.0
        for rival in ("GA", "GradDiff", "NPO", "NAU", "GlobalOrtho", "SOGU_noSuffix", "SOGU_noOrtho", "SOGU_noSibKL"):
            assert sogu_gap < summ[rival]["sib_nll_gap"]["mean"], f"{ds}: SOGU >= {rival}"
        for base in ("GA", "GradDiff", "NPO", "NAU", "GlobalOrtho"):
            assert summ["SOGU"]["sib_r10"]["mean"] > summ[base]["sib_r10"]["mean"], f"{ds}: Sib-R@10 SOGU <= {base}"
            assert summ["SOGU"]["oracle_gap"]["mean"] < summ[base]["oracle_gap"]["mean"], f"{ds}: OGap SOGU >= {base}"
