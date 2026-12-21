"""Unit & adversarial tests for Local 2025-2026 InsightPro Card Distillation and Stage 1.5 Diverge-Kill Tournament."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import idea_frontier  # noqa: E402
import idea_tournament  # noqa: E402
from tests.verifiable.test_idea_frontier import _mock_frontier_fetcher  # noqa: E402


def test_distill_frontier_cards_cryptographic_binding(tmp_path: Path):
    pkt = idea_frontier.harvest_frontier(
        "generative recommendation", since_year=2025, limit=10, fetcher=_mock_frontier_fetcher
    )
    fp = tmp_path / "frontier_papers.json"
    idea_frontier.write_frontier_packet(pkt, fp)

    out_cards = tmp_path / "frontier_cards.json"
    out_brief = tmp_path / "frontier_cards_brief.md"
    cards = idea_frontier.distill_frontier_cards(fp, output_path=out_cards, brief_path=out_brief, min_year=2025)
    assert cards["source_frontier_sha256"] == pkt["frontier_sha256"]
    assert cards["card_count"] == 3
    assert all(c["problem_statement"] and c["hidden_assumptions"] for c in cards["cards"])
    assert out_brief.is_file()
    assert "arXiv:2602.11402" in out_brief.read_text(encoding="utf-8")


def test_tournament_kills_frankenstein_scoop_trivial_and_algebraic_flaws(tmp_path: Path):
    cfg = {
        "domain": "GR",
        "candidates": [
            {
                "id": "C1_frankenstein",
                "title": "MSL plus moment-matched two-tower leaf scorer",
                "axis": "supervision_loss_rewrite",
                "single_core_principle": "Combine MSL with a two-stage fusion moment-matched dense scorer on top of the trie.",
                "new_component_count": 2,
                "is_reassembly_combo": True,
                "scoop_risk_pct": 70,
                "nearest_classic_and_2025_2026_prior": "MSL (2025) + GZSL calibrated stacking (2016) + COBRA (2025)",
                "strongest_trivial_baseline": "Warm-AR + direct cold two-tower merge",
                "why_trivial_baseline_provably_fails": "Still uncertain without experiments.",
                "beatable_by_trivial_baseline": True,
                "algebraic_stress_test": "Overwrite makes MSL unused on cold leaves.",
                "unresolved_algebraic_flaw": True,
                "redteam_novelty_est": 4.0,
                "redteam_soundness_est": 4.0,
                "redteam_significance_est": 5.0,
            },
            {
                "id": "C2_scooped",
                "title": "Trie weight pushing for dynamic catalogs",
                "axis": "decoding_index_rewrite",
                "single_core_principle": "Push exact surviving subtree probability mass bottom-up before beam search.",
                "new_component_count": 1,
                "scoop_risk_pct": 75,
                "nearest_classic_and_2025_2026_prior": "Mohri (2002) WFST weight pushing + Park (NeurIPS 2024) GAD",
                "strongest_trivial_baseline": "Unrenormalized trie beam search",
                "why_trivial_baseline_provably_fails": "Unrenormalized beam search suffers dead-branch leakage when subtrees are pruned online.",
                "algebraic_stress_test": "Exact chain-rule factorization over surviving trie leaves verified.",
                "redteam_novelty_est": 3.0,
                "redteam_soundness_est": 6.0,
                "redteam_significance_est": 4.5,
            },
            {
                "id": "C3_algebra_bug",
                "title": "Residual leaf anchoring with centroid subtraction",
                "axis": "representation_transform",
                "single_core_principle": "Subtract shared prefix reconstruction from item embedding before bucket-local softmax.",
                "new_component_count": 1,
                "scoop_risk_pct": 40,
                "nearest_classic_and_2025_2026_prior": "IVF-PQ (2011)",
                "strongest_trivial_baseline": "Unnormalized DenseLeaf head",
                "why_trivial_baseline_provably_fails": "Fails due to shift invariance.",
                "beatable_by_trivial_baseline": True,
                "algebraic_stress_test": "Prefix reconstruction is constant inside bucket so subtraction cancels identically.",
                "unresolved_algebraic_flaw": True,
                "redteam_novelty_est": 4.0,
                "redteam_soundness_est": 2.0,
                "redteam_significance_est": 4.0,
            },
            {
                "id": "C4_clean_winner",
                "title": "Order-Invariant Prefix-Reversible Quantization",
                "axis": "representation_transform",
                "single_core_principle": "Train a single bijective symmetric quantization operator whose prefix order is strictly permutation-invariant at every decoding step.",
                "new_component_count": 1,
                "is_reassembly_combo": False,
                "scoop_risk_pct": 25,
                "nearest_classic_and_2025_2026_prior": "Distinct from fixed coarse-to-fine RQ-VAE and parallel unordered diffusion.",
                "strongest_trivial_baseline": "Multi-order data augmentation over fixed RQ-VAE codes",
                "why_trivial_baseline_provably_fails": "Data augmentation cannot invert asymmetric coarse-to-fine residual variance where level-3 norms are 10x smaller than level-1 norms, causing irreversible branching bottlenecks.",
                "beatable_by_trivial_baseline": False,
                "algebraic_stress_test": "Verified non-cancellation: symmetric Jacobian determinant is strictly positive and invariant under all L! permutations.",
                "unresolved_algebraic_flaw": False,
                "redteam_novelty_est": 7.0,
                "redteam_soundness_est": 6.5,
                "redteam_significance_est": 7.0,
            },
        ],
    }
    cfg_p = tmp_path / "tourn.json"
    cfg_p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    out_p = tmp_path / "receipt.json"
    sum_p = tmp_path / "summary.md"

    rec = idea_tournament.run_tournament(cfg_p, output_path=out_p, summary_path=sum_p)
    assert rec["status"] == "draft"
    assert rec["kill_rate"] == 0.75
    assert rec["winner_id"] == "C4_clean_winner"
    by_id = {c["id"]: c for c in rec["candidates"]}
    assert "ANTI_FRANKENSTEIN_COMBO" in {k["code"] for k in by_id["C1_frankenstein"]["kill_reasons"]}
    assert "CROSS_FIELD_SCOOP_KILL" in {k["code"] for k in by_id["C2_scooped"]["kill_reasons"]}
    assert "ALGEBRAIC_DEGENERACY" in {k["code"] for k in by_id["C3_algebra_bug"]["kill_reasons"]}
    assert idea_tournament.verify_tournament_receipt(out_p)["winner_id"] == "C4_clean_winner"
    assert sum_p.is_file()


def test_ideate_tournament_gr_archive_verified():
    import idea_panel

    study = ROOT / "studies/ideate_tournament_gr"
    tr = idea_tournament.verify_tournament_receipt(study / "tournament_receipt.json")
    assert tr["kill_rate"] == 0.8
    assert tr["winner_id"] == "S5_tropgr"

    gate = json.loads((study / "gate.json").read_text(encoding="utf-8"))
    assert gate["status"] == "draft"
    assert gate["findings"] == []

    res = json.loads((study / "tropgr_results.json").read_text(encoding="utf-8"))
    assert res["synthetic_theorem"]["tropgr_beam1_exact_optimal"] is True
    assert res["summary"]["TropGR_Unif"]["beam1_vs_exact_top1_match"] == 1.0
    assert res["summary"]["TropGR_Unif"]["beam10_pruned_target_rate"] == 0.0

    panel = idea_panel.verify_panel_receipt(study / "panel_receipt.json")
    assert panel["n_reviewers"] == 3

