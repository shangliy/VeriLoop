"""Tests for Stage 0 Domain Knowledge-Tree builder, cryptographic seal, and Stage 2 audit binding."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import idea_knowledge  # noqa: E402
import idea_workflow  # noqa: E402


def _sample_kt_spec() -> dict:
    return {
        "domain": "Generative Recommendation",
        "survey_scope": "Top-tier GR lineage from TIGER (2023) to 2026 arXiv frontier.",
        "generations": [
            {
                "era": "Gen 1 (2022-2023): Semantic ID Autoregression",
                "representative_papers": ["DSI / SEAL (2022)", "TIGER (NeurIPS 2023)"],
                "prior_limitation_understood": "Atomic item embedding tables scale O(|I|d) and fail on cold-start.",
                "core_mechanism": "RQ-VAE quantizes content embeddings into discrete Semantic IDs for seq2seq prediction.",
                "new_limitation_introduced": "Purely content-based SIDs miss collaborative topology and suffer collisions.",
            },
            {
                "era": "Gen 2 (2024): Behavior-Semantic Alignment",
                "representative_papers": ["LC-Rec (ICDE 2024)", "LETTER (SIGIR 2024)", "EAGER (KDD 2024)"],
                "prior_limitation_understood": "Content-only SIDs misalign with collaborative patterns and collapse codebooks.",
                "core_mechanism": "Injects collaborative regularization and Sinkhorn balancing into discrete tokenization.",
                "new_limitation_introduced": "Discrete quantization loses precision and prefix-sharing couples substitutes.",
            },
            {
                "era": "Gen 3 (2025-2026): Hybrids, Non-AR & Objective/System Fixes",
                "representative_papers": ["COBRA (2025)", "RPG (KDD 2025)", "MSL (2025)", "ZeroGR (2026)", "Cold-SID (2026)"],
                "prior_limitation_understood": "Tree coupling, Lx context bloat, LML suppression, and sum-vs-max pruning.",
                "core_mechanism": "Sparse-dense cascades, parallel set decoding, masked softmax, and GPU trie filtering.",
                "new_limitation_introduced": "Code churn on re-quantization and tree-ultrametric vs low-rank expressivity paradox.",
            },
        ],
        "cross_domain_transfer_limitations": [
            {
                "id": "T1_code_churn",
                "limitation": "Periodic RQ-VAE retraining invalidates downstream Transformer token embeddings.",
                "source_field_technique": "Optimal Transport / Gromov-Wasserstein codebook anchoring",
                "why_transfer_fits": "Aligns new discrete centroids to old centroids via minimum-cost permutation.",
            }
        ],
        "fundamental_problems": [
            {
                "id": "F1_ultrametric_paradox",
                "paradox_title": "Tree Ultrametric Expressivity vs. Factorization Paradox",
                "abstract_contradiction": "Fixed depth-L trees restrict item log-scores to ultrametric additive structure conflicting with low-rank CF.",
                "why_not_incremental_patch": "Cannot be fixed by tuning codebook balance or appending a post-hoc reranker.",
            }
        ],
    }


def test_knowledge_tree_build_tamper_and_audit_grounding(tmp_path: Path):
    kt_spec_p = tmp_path / "kt_spec.json"
    kt_spec_p.write_text(json.dumps(_sample_kt_spec(), indent=2), encoding="utf-8")

    kt_out = tmp_path / "knowledge_tree.json"
    kt_md = tmp_path / "knowledge_tree.md"
    tree = idea_knowledge.build_knowledge_tree(kt_spec_p, output_path=kt_out, brief_path=kt_md)
    assert len(tree["generations"]) == 3
    assert kt_md.is_file()
    assert "F1_ultrametric_paradox" in kt_md.read_text(encoding="utf-8")

    # Shallow <3 generations rejected
    bad_spec = _sample_kt_spec()
    bad_spec["generations"] = bad_spec["generations"][:2]
    bad_p = tmp_path / "bad_kt.json"
    bad_p.write_text(json.dumps(bad_spec), encoding="utf-8")
    with pytest.raises(ValueError, match="at least 3"):
        idea_knowledge.build_knowledge_tree(bad_p, output_path=tmp_path / "x.json")

    # Stage 2 audit with --knowledge-tree verifies target_problem_id & SHA-256
    mech_spec = json.loads((ROOT / "examples/ideation/mechanism.json").read_text(encoding="utf-8"))
    mech_spec["knowledge_tree_provenance"] = {
        "tree_sha256": tree["tree_sha256"],
        "target_problem_id": "F1_ultrametric_paradox",
    }
    m_p = tmp_path / "mech.json"
    m_p.write_text(json.dumps(mech_spec), encoding="utf-8")
    gate_ok = idea_workflow.audit_workflow(m_p, output_path=tmp_path / "gate_ok.json", knowledge_tree_path=kt_out)
    assert gate_ok["status"] == "draft"
    assert gate_ok["knowledge_tree_provenance"]["verified"] is True

    # Unknown target_problem_id blocked!
    mech_spec["knowledge_tree_provenance"]["target_problem_id"] = "FAKE_ID"
    m_p.write_text(json.dumps(mech_spec), encoding="utf-8")
    gate_bad = idea_workflow.audit_workflow(m_p, output_path=tmp_path / "gate_bad.json", knowledge_tree_path=kt_out)
    assert gate_bad["status"] == "inspect"
    assert "KNOWLEDGE_TREE_TARGET_NOT_FOUND" in {f["code"] for f in gate_bad["findings"]}
