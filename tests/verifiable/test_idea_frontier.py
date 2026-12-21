"""Offline unit & adversarial tests for the Live 2025-2026 Frontier Literature Radar & Scoop Scanner."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import idea_frontier  # noqa: E402
import idea_mechanism  # noqa: E402
import idea_workflow  # noqa: E402
from tests.verifiable.test_idea_insightpro import _make_mock_fetcher  # noqa: E402


_MOCK_ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2503.02453v1</id>
    <published>2025-03-04T10:00:00Z</published>
    <title>COBRA: Cascaded Sparse-Dense Representation for Generative Recommendation</title>
    <summary>Cascades discrete semantic IDs with dense continuous embeddings to reduce collision ambiguity.</summary>
    <author><name>Yuhao Yang</name></author>
    <category term="cs.IR"/>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2602.11402v1</id>
    <published>2026-02-18T12:00:00Z</published>
    <title>Order-Free Semantic Tokenization for Billion-Scale Generative Retrieval</title>
    <summary>Replaces coarse-to-fine prefix trees with unordered semantic token sets to mitigate prefix exposure bias.</summary>
    <author><name>Lin Chen</name></author>
    <category term="cs.IR"/>
  </entry>
</feed>
"""

_MOCK_OPENALEX_RECENT = json.dumps(
    {
        "results": [
            {
                "id": "https://openalex.org/W4411223344",
                "title": "COBRA: Cascaded Sparse-Dense Representation for Generative Recommendation",
                "publication_year": 2025,
                "publication_date": "2025-03-04",
                "cited_by_count": 42,
                "doi": "https://doi.org/10.48550/arXiv.2503.02453",
                "primary_location": {
                    "landing_page_url": "https://arxiv.org/abs/2503.02453",
                    "source": {"display_name": "arXiv"},
                },
                "authorships": [{"author": {"display_name": "Yuhao Yang"}}],
                "abstract_inverted_index": {"Cascaded": [0], "sparse-dense": [1], "generative": [2], "recommendation.": [3]},
            },
            {
                "id": "https://openalex.org/W4499887766",
                "title": "RPG: Semantic Graph-Constrained Parallel Decoding for Generative Recommendation",
                "publication_year": 2025,
                "publication_date": "2025-08-03",
                "cited_by_count": 29,
                "doi": "https://doi.org/10.1145/3711896.3736999",
                "primary_location": {
                    "landing_page_url": "https://dl.acm.org/doi/10.1145/3711896.3736999",
                    "source": {"display_name": "KDD 2025"},
                },
                "authorships": [{"author": {"display_name": "Yupeng Hou"}}],
                "abstract_inverted_index": {"Parallel": [0], "semantic": [1], "graph": [2], "decoding.": [3]},
            },
        ]
    }
)

_MOCK_OPENALEX_CLASSIC = json.dumps(
    {
        "results": [
            {
                "id": "https://openalex.org/W2153635508",
                "title": "Product Quantization for Nearest Neighbor Search",
                "publication_year": 2011,
                "publication_date": "2011-01-01",
                "cited_by_count": 4800,
                "primary_location": {"source": {"display_name": "IEEE TPAMI"}},
                "authorships": [{"author": {"display_name": "Herve Jegou"}}],
                "abstract_inverted_index": {"IVFADC": [0], "residual": [1], "quantization.": [2]},
            }
        ]
    }
)


def _mock_frontier_fetcher(url: str) -> tuple[int, str]:
    if "export.arxiv.org" in url:
        return 200, _MOCK_ARXIV_ATOM
    if "to_publication_date" in url:
        return 200, _MOCK_OPENALEX_CLASSIC
    return 200, _MOCK_OPENALEX_RECENT


def _strict_base_spec(frontier_sha: str, frontier_path: str) -> dict:
    base = json.loads((ROOT / "examples/ideation/mechanism.json").read_text(encoding="utf-8"))
    return {
        **base,
        "domain_physics_gap": {
            "abstract_model_assumption": "Independent flat codebook tokens with zero sequence exposure drift.",
            "target_system_physics": "Prefix-conditioned autoregressive exposure bias and dynamic catalog drift in Semantic-ID GR.",
            "why_mechanism_needs_target_physics": "Uses prefix-conditional calibration specifically triggered by multi-level Semantic-ID tree decoding.",
        },
        "prior_art_audit": {
            "classic_foundations": ["Jegou et al. (TPAMI 2011) IVF-PQ"],
            "frontier_2025_2026": [
                "COBRA (arXiv:2503.02453, 2025): cascades sparse semantic IDs with dense continuous embeddings.",
                "Order-Free Semantic Tokenization (arXiv:2602.11402, 2026): replaces prefix trees with unordered token sets.",
            ],
            "explicit_differentiation": "Directly preserves autoregressive prefix trees while eliminating intra-bucket calibration drift without COBRA's two-stage dense index.",
        },
        "matched_control_plan": "Compare against COBRA dense-leaf cascade and RPG parallel decoding under matched latency and embedding bytes.",
        "algebraic_invariance_check": "Verified non-cancellation under bucket softmax: per-bucket scaling varies across candidates and avoids L2-norm near-centroid amplification.",
        "frontier_provenance": {
            "packet_path": frontier_path,
            "frontier_sha256": frontier_sha,
            "cited_paper_ids": ["arXiv:2503.02453", "arXiv:2602.11402"],
        },
    }


def test_frontier_harvest_dedupe_seal_and_scoop_scan(tmp_path: Path):
    pkt = idea_frontier.harvest_frontier(
        "generative recommendation semantic id",
        since_year=2025,
        limit=10,
        fetcher=_mock_frontier_fetcher,
    )
    # COBRA appeared in both arXiv and OpenAlex -> deduplicated to 3 unique papers with merged citations
    assert pkt["paper_count"] == 3
    assert pkt["year_counts"] == {"2025": 2, "2026": 1}
    cobra = next(p for p in pkt["papers"] if p["arxiv_id"] == "2503.02453")
    assert cobra["cited_by_count"] == 42
    assert set(cobra["sources"]) == {"arxiv", "openalex"}

    out_p = tmp_path / "frontier_papers.json"
    brief_p = tmp_path / "frontier_brief.md"
    idea_frontier.write_frontier_packet(pkt, out_p, brief_p)
    verified = idea_frontier.verify_frontier_packet(out_p)
    assert verified["frontier_sha256"] == pkt["frontier_sha256"]
    assert "2602.11402" in brief_p.read_text(encoding="utf-8")

    # Tamper detection
    bad = json.loads(out_p.read_text(encoding="utf-8"))
    bad["papers"][0]["title"] = "Tampered"
    out_p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="Tampered frontier packet SHA-256"):
        idea_frontier.verify_frontier_packet(out_p)

    # Scoop scan fetches BOTH classic (2011) and frontier (2025-2026)
    scoop = idea_frontier.scan_mechanism_scoop(
        "residual quantization leaf scoring",
        cross_field_queries=["IVF-PQ nearest neighbor"],
        fetcher=_mock_frontier_fetcher,
    )
    assert any(p["year"] == 2011 for p in scoop["classic_papers"])
    assert any(p["year"] == 2026 for p in scoop["frontier_papers"])


def test_frontier_provenance_and_pitch_grounding_adversarial_probes(tmp_path: Path):
    pkt = idea_frontier.harvest_frontier(
        "generative recommendation",
        since_year=2025,
        limit=10,
        fetcher=_mock_frontier_fetcher,
    )
    fp = tmp_path / "frontier_papers.json"
    idea_frontier.write_frontier_packet(pkt, fp)
    sha = pkt["frontier_sha256"]

    pitch_ok = tmp_path / "pitch_ok.md"
    pitch_ok.write_text(
        "# Idea\nUnlike COBRA (arXiv:2503.02453) and Order-Free Semantic Tokenization (arXiv:2602.11402), we do X.\n",
        encoding="utf-8",
    )
    pitch_ungrounded = tmp_path / "pitch_bad.md"
    pitch_ungrounded.write_text("# Idea\nWe improve TIGER (2023) with a novel module.\n", encoding="utf-8")

    # 1. Valid frontier-grounded spec + pitch passes cleanly
    spec_ok = _strict_base_spec(sha, fp.name)
    res_ok = idea_mechanism.derive(
        spec_ok, base_dir=tmp_path, strict_novelty=True, frontier_packet_path=fp, pitch_path=pitch_ok
    )
    assert res_ok["status"] == "draft", res_ok["findings"]
    assert res_ok["frontier_provenance"]["packet_verified"] is True
    assert len(res_ok["frontier_provenance"]["matched_in_pitch"]) == 2

    # 2. Pitch omitting 2025-2026 frontier citations is caught!
    res_pitch_bad = idea_mechanism.derive(
        spec_ok, base_dir=tmp_path, strict_novelty=True, frontier_packet_path=fp, pitch_path=pitch_ungrounded
    )
    assert res_pitch_bad["status"] == "inspect"
    assert "PITCH_MISSING_FRONTIER_GROUNDING" in {f["code"] for f in res_pitch_bad["findings"]}

    # 3. Fabricated arXiv ID + wrong SHA + missing algebraic check all caught!
    spec_fake = _strict_base_spec("f" * 64, fp.name)
    spec_fake["frontier_provenance"]["cited_paper_ids"] = ["arXiv:2699.99999"]
    spec_fake["prior_art_audit"]["frontier_2025_2026"] = ["Unverified vague paper (2025)"]
    spec_fake.pop("algebraic_invariance_check")
    res_fake = idea_mechanism.derive(
        spec_fake, base_dir=tmp_path, strict_novelty=True, frontier_packet_path=fp
    )
    codes = {f["code"] for f in res_fake["findings"]}
    assert "FRONTIER_SHA256_MISMATCH" in codes
    assert "FRONTIER_ID_NOT_IN_PACKET" in codes
    assert "UNVERIFIED_FRONTIER_CITATION" in codes
    assert "MISSING_ALGEBRAIC_SANITY_CHECK" in codes


def test_prepare_workflow_pins_frontier_bundle(tmp_path: Path):
    ip_fetcher, _ = _make_mock_fetcher()
    bundle = idea_workflow.prepare_workflow(
        "semantic id generative recommendation",
        workspace=tmp_path,
        cross_query="orthogonal projection",
        frontier_query="generative recommendation semantic id",
        frontier_since_year=2025,
        fetcher=ip_fetcher,
        frontier_fetcher=_mock_frontier_fetcher,
    )
    assert bundle["frontier_papers_path"] == "frontier_papers.json"
    assert bundle["frontier_papers_sha256"]
    assert bundle["frontier_year_counts"] == {"2025": 2, "2026": 1}
    assert (tmp_path / "frontier_brief.md").is_file()


def test_ideate_frontier_gr_study_archive_verified():
    import idea_panel

    study = ROOT / "studies/ideate_frontier_gr"
    fp = idea_frontier.verify_frontier_packet(study / "stage1/frontier_papers.json")
    assert fp["paper_count"] == 30
    assert fp["year_counts"].get("2026", 0) >= 20

    gate = json.loads((study / "gate.json").read_text(encoding="utf-8"))
    assert gate["status"] == "draft"
    assert gate["findings"] == []
    assert gate["frontier_provenance"]["packet_verified"] is True
    assert len(gate["frontier_provenance"]["matched_in_pitch"]) >= 2

    panel = idea_panel.verify_panel_receipt(study / "panel_receipt.json")
    assert panel["n_reviewers"] == 3
    assert panel["mean_scores"]["soundness"] == 4.0
    assert panel["mean_scores"]["significance"] == 5.0

