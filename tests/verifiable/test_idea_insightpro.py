"""Offline unit tests for the InsightPro public API -> derive_v2 upstream bridge."""

import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import idea_insightpro  # noqa: E402
import idea_mechanism  # noqa: E402


def _make_mock_fetcher():
    calls = []

    def fetcher(method: str, url: str, payload, timeout: int):
        calls.append((method, url, payload))
        if "/api/v1/domains/search" in url:
            return 200, {
                "ok": True,
                "data": [
                    {
                        "id": "generative-llm-rec",
                        "name": "Generative recommendation and LLM-based recommendation",
                        "score": 1.03,
                        "counts": {"problems": 82, "insights": 79, "papers": 286},
                    },
                    {
                        "id": "machine-unlearning",
                        "name": "Machine unlearning",
                        "score": 0.91,
                        "counts": {"problems": 85, "insights": 113, "papers": 508},
                    },
                ],
            }
        if "/api/v1/domains/generative-llm-rec/overview" in url:
            return 200, {
                "ok": True,
                "data": {
                    "id": "generative-llm-rec",
                    "name": "Generative recommendation and LLM-based recommendation",
                    "counts": {"problems": 82, "insights": 79, "papers": 286},
                    "problems": [
                        {
                            "id": "generative-llm-rec-P0084",
                            "kind": "problem",
                            "unit": "generative-llm-rec",
                            "unit_name": "Generative recommendation",
                            "statement": "Shared prefixes in hierarchical semantic IDs couple distinct items.",
                            "mechanism": "Flattening tree codes into 1D sequences ignores prefix sharing.",
                            "scope": "Discrete semantic ID recommendation",
                            "paper_count": 34,
                            "supporting_papers": [101, 102],
                        }
                    ],
                    "insights": [
                        {
                            "id": "generative-llm-rec-I0034",
                            "kind": "insight",
                            "unit": "generative-llm-rec",
                            "unit_name": "Generative recommendation",
                            "statement": "Joint hierarchical semantics improve tokenization.",
                            "mechanism": "Residual quantization preserves coarse-to-fine structure.",
                            "scope": "Tokenization",
                            "paper_count": 44,
                            "supporting_papers": [101],
                        }
                    ],
                },
            }
        if "/api/v1/search" in url:
            return 200, {
                "ok": True,
                "data": [
                    {
                        "id": "generative-llm-rec-I0034",
                        "kind": "insight",
                        "unit": "generative-llm-rec",
                        "unit_name": "Generative recommendation",
                        "statement": "In-domain duplicate should be filtered out.",
                        "mechanism": "Should not appear in cross_domain_insights.",
                        "scope": "In-domain",
                        "paper_count": 44,
                        "supporting_papers": [101],
                    },
                    {
                        "id": "instruction-following-I0155",
                        "kind": "insight",
                        "unit": "instruction-following",
                        "unit_name": "Instruction tuning",
                        "statement": "Projecting shared gradients onto the orthogonal complement preserves old tasks.",
                        "mechanism": "Orthogonal complement projection removes interference in shared layers.",
                        "scope": "Continual learning",
                        "paper_count": 5,
                        "supporting_papers": [205],
                    },
                ],
            }
        if "/api/v1/papers/batch" in url:
            ids = (payload or {}).get("ids") or []
            return 200, {
                "ok": True,
                "data": {
                    "papers": [
                        {
                            "id": pid,
                            "title": f"Mock Paper {pid}",
                            "year": 2025,
                            "arxiv": f"2501.{pid:05d}",
                            "abstract": f"Abstract for paper {pid}.",
                        }
                        for pid in ids
                    ]
                },
            }
        raise AssertionError(f"Unexpected URL: {url}")

    return fetcher, calls


def test_harvest_cross_domain_and_determinism(tmp_path: Path):
    fetcher, calls = _make_mock_fetcher()
    p1 = idea_insightpro.harvest(
        "semantic id unlearning",
        cross_query="orthogonal gradient projection",
        fetcher=fetcher,
    )
    p2 = idea_insightpro.harvest(
        "semantic id unlearning",
        cross_query="orthogonal gradient projection",
        fetcher=fetcher,
    )
    assert p1["primary_domains"][0]["id"] == "generative-llm-rec"
    assert len(p1["problems"]) == 1
    assert p1["problems"][0]["id"] == "generative-llm-rec-P0084"
    # Strictly excludes primary domain from cross_domain_insights
    assert [e["id"] for e in p1["cross_domain_insights"]] == ["instruction-following-I0155"]
    assert all(e["unit"] != "generative-llm-rec" for e in p1["cross_domain_insights"])
    assert len(p1["papers"]) == 3
    assert len(p1["packet_sha256"]) == 64
    assert p1["packet_sha256"] == p2["packet_sha256"]
    assert "generative-llm-rec-P0084" in p1["derive_v2_brief"]
    assert "instruction-following-I0155" in p1["derive_v2_brief"]
    assert len(p1["search_log"]) == 4

    out_json = tmp_path / "packet.json"
    out_md = tmp_path / "brief.md"
    idea_insightpro.write_packet(p1, out_json, out_md)
    assert json.loads(out_json.read_text())["packet_sha256"] == p1["packet_sha256"]
    assert "derive_v2" in out_md.read_text()
    assert len(calls) == 8


def test_derive_accepts_and_validates_insightpro_provenance(tmp_path: Path):
    base_spec = json.loads((ROOT / "examples" / "ideation" / "mechanism.json").read_text())
    fetcher, _ = _make_mock_fetcher()
    pkt = idea_insightpro.harvest(
        "semantic id unlearning",
        cross_query="orthogonal gradient projection",
        fetcher=fetcher,
    )
    pkt_path = tmp_path / "insightpro_packet.json"
    idea_insightpro.write_packet(pkt, pkt_path)

    # 1. Valid real packet + matching SHA-256 + real entry IDs -> passes as draft with packet_verified=True
    good_spec = {
        **base_spec,
        "insightpro_provenance": {
            "packet_path": str(pkt_path),
            "packet_sha256": pkt["packet_sha256"],
            "problem_ids": ["generative-llm-rec-P0084"],
            "insight_ids": ["instruction-following-I0155"],
        },
    }
    res = idea_mechanism.derive(good_spec)
    assert res["status"] == "draft", res["findings"]
    assert res["insightpro_provenance"]["packet_verified"] is True

    # 2. Adversarial Probe 5a: fabricated hash + fake IDs without packet_path -> BLOCKED
    forged_no_pkt = {
        **base_spec,
        "insightpro_provenance": {
            "packet_sha256": "a" * 64,
            "problem_ids": ["fake-P9999"],
            "insight_ids": ["fake-I9999"],
        },
    }
    res_forged = idea_mechanism.derive(forged_no_pkt)
    assert res_forged["status"] == "inspect"
    assert "UNVERIFIED_INSIGHTPRO_PACKET" in {f["code"] for f in res_forged["findings"]}
    assert res_forged["insightpro_provenance"]["packet_verified"] is False

    # 3. Adversarial Probe 5b: real packet path but wrong SHA-256 and nonexistent entry IDs -> BLOCKED
    forged_with_pkt = {
        **base_spec,
        "insightpro_provenance": {
            "packet_path": str(pkt_path),
            "packet_sha256": "a" * 64,
            "problem_ids": ["fake-P9999"],
            "insight_ids": ["fake-I9999"],
        },
    }
    res_mismatch = idea_mechanism.derive(forged_with_pkt)
    assert res_mismatch["status"] == "inspect"
    codes_m = {f["code"] for f in res_mismatch["findings"]}
    assert "INSIGHTPRO_SHA256_MISMATCH" in codes_m
    assert "INSIGHTPRO_ID_NOT_IN_PACKET" in codes_m
    assert res_mismatch["insightpro_provenance"]["packet_verified"] is False

    # 4. Syntax-invalid hash and empty ID list -> BLOCKED
    bad_spec = {
        **base_spec,
        "insightpro_provenance": {
            "packet_sha256": "not-a-sha",
            "problem_ids": [],
            "insight_ids": ["instruction-following-I0155"],
        },
    }
    res_bad = idea_mechanism.derive(bad_spec)
    assert res_bad["status"] == "inspect"
    codes = {f["code"] for f in res_bad["findings"]}
    assert "INVALID_INSIGHTPRO_SHA256" in codes
    assert "MISSING_INSIGHTPRO_PROBLEM_IDS" in codes
    assert "UNVERIFIED_INSIGHTPRO_PACKET" in codes


def test_harvest_rejects_bad_inputs():
    with pytest.raises(ValueError):
        idea_insightpro.harvest("   ")
    with pytest.raises(ValueError):
        idea_insightpro.harvest("test", lang="fr")
