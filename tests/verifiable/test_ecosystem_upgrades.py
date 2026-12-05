"""Unit tests for ecosystem upgrades integrated from:
  1. ARIS upstream fixes + cursor-exec MCP bridge
  2. research-lets-go (v1.6.0): lit-search locate / --blocks / --exclude / baseline-hunt / attribution & abstract-only guardrail
  3. google-research/paper-orchestra: monotonic refinement rollback, PDF/TeX layout audit + visual grid pack, ReferenceF1 & blind SxS evaluation
  4. PaperBanana / PlottingAgent: FigureForge intent+domain exemplar retrieval & multi-round SVG visual critic
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.eval_paper import (
    compute_citation_f1,
    load_reference_list,
    prepare_sxs_bundle,
    unblind_sxs_results,
)
from tools.lit_search import (
    acronym_matches_title,
    audit_attribution_text,
    classify_baseline_paradigm,
    compile_openalex_block_filter,
    filter_and_rank_records,
    merge_preserving_user_notes,
    parse_concept_blocks,
    rank_locate_candidates,
)
from tools.pdf_audit import audit_tex_layout, build_visual_layout_pack
from veriloop_write.core import stamp_manifest
from veriloop_write.run_pipeline import evaluate_monotonic_step, run_pipeline, score_section_quality
from veriloop_write.stages.s8_figure_forge import (
    critique_svg_figure,
    forge_figure,
    retrieve_figure_exemplars,
)


def _sample_manifest() -> dict:
    return {
        "veriloop_gate": "PASSED",
        "title": "VeriLoop Monotonic Refinement Test Paper",
        "metrics": [
            {"id": "ndcg_at_10", "label": "NDCG@10", "value": 0.4821, "unit": "", "ci_95": [0.471, 0.493], "p_value": 0.004},
        ],
        "claims_allowed": [
            {
                "id": "C1",
                "statement": "VeriLoop improves NDCG@10 to 0.4821 (95% CI [0.471, 0.493], p=0.004) in ablation Table 1.",
                "max_strength": "demonstrates_on_tested_benchmarks",
            }
        ],
        "figures": [],
        "tables": [],
    }


class TestARISUpstreamSync(unittest.TestCase):
    def test_cursor_exec_mcp_present_and_openalex_redacts_key(self):
        cursor_server = REPO_ROOT / "mcp-servers/cursor-exec/server.py"
        self.assertTrue(cursor_server.is_file())

        # Test OpenAlexClient.redact() in zero-dependency environment by stubbing requests if absent
        import types

        had_requests = "requests" in sys.modules
        if not had_requests:
            stub = types.ModuleType("requests")
            class _StubSession:
                def __init__(self):
                    self.headers = {}
            stub.Session = _StubSession
            stub.exceptions = types.SimpleNamespace(HTTPError=Exception, RequestException=Exception)
            sys.modules["requests"] = stub
        try:
            sys.modules.pop("tools.openalex_fetch", None)
            from tools.openalex_fetch import OpenAlexClient

            client = OpenAlexClient(api_key="SECRET_KEY_999")
            msg = "HTTPError for https://api.openalex.org/works?api_key=SECRET_KEY_999&q=test"
            redacted = client.redact(msg)
            self.assertNotIn("SECRET_KEY_999", redacted)
            self.assertIn("***", redacted)
        finally:
            sys.modules.pop("tools.openalex_fetch", None)
            if not had_requests:
                sys.modules.pop("requests", None)

        # Verify queue_manager exports exact screen_sessions + ScreenError
        qm_path = REPO_ROOT / "skills/experiment-queue/scripts/queue_manager.py"
        spec = importlib.util.spec_from_file_location("aris_qm", qm_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertTrue(hasattr(mod, "screen_sessions"))
        self.assertTrue(hasattr(mod, "ScreenError"))


class TestLitSearchAndAttribution(unittest.TestCase):
    def test_acronym_and_known_item_locate(self):
        self.assertTrue(acronym_matches_title("LoRA", "LoRA: Low-Rank Adaptation of Large Language Models"))
        self.assertTrue(acronym_matches_title("RAG", "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"))
        self.assertFalse(acronym_matches_title("XYZ", "Deep Residual Learning for Image Recognition"))

        cands = [
            {"title": "A Survey of Random Graphs", "authors": ["Smith"], "year": 2020, "cited_by_count": 500},
            {"title": "LoRA: Low-Rank Adaptation of Large Language Models", "authors": ["Edward Hu", "Yelong Shen"], "year": 2021, "cited_by_count": 15000},
        ]
        ranked = rank_locate_candidates("LoRA Low-Rank Adaptation", cands, author_hint="Hu", year_hint=2021, top_k=2)
        self.assertEqual(ranked[0]["title"], "LoRA: Low-Rank Adaptation of Large Language Models")
        self.assertTrue(ranked[0]["acronym_matched"])

    def test_concept_blocks_exclude_and_cutoff_gate(self):
        blocks = parse_concept_blocks(["graph neural;GNN", "quantization;pruning"])
        self.assertEqual(len(blocks), 2)
        oa_filter = compile_openalex_block_filter(blocks)
        self.assertIn("title_and_abstract.search:", oa_filter)

        records = [
            {
                "doi": "10.1000/keep",
                "title": "Post-Training Quantization for Graph Neural Networks",
                "abstract": "We compress GNN layers via integer quantization.",
                "publication_date": "2024-06-15",
                "year": 2024,
                "cited_by_count": 42,
            },
            {
                "doi": "10.1000/future",
                "title": "Future GNN Quantization",
                "abstract": "Graph neural pruning after cutoff.",
                "publication_date": "2025-03-01",
                "year": 2025,
                "cited_by_count": 99,
            },
            {
                "doi": "10.1000/excluded",
                "title": "GNN Quantization for Quantum Chemistry",
                "abstract": "Graph neural network quantization on molecular drugs.",
                "publication_date": "2024-01-10",
                "year": 2024,
                "cited_by_count": 80,
            },
            {
                "doi": "10.1000/partial",
                "title": "Scalable Graph Neural Networks",
                "abstract": "Message passing only, no compression.",
                "publication_date": "2023-05-01",
                "year": 2023,
                "cited_by_count": 100,
            },
            {
                "title": "Undated GNN Quantization Preprint",
                "abstract": "Graph neural quantization with missing date.",
                "cited_by_count": 5,
            },
        ]
        res = filter_and_rank_records(
            records,
            blocks=blocks,
            exclude_terms=["quantum", "molecular"],
            min_block_coverage=1.0,
            cutoff="2024-11",
            strict_cutoff=True,
        )
        self.assertEqual(res["dropped_cutoff"], 2)  # future + undated
        self.assertEqual(res["dropped_exclude"], 1)
        self.assertEqual(res["dropped_coverage"], 1)
        self.assertEqual(len(res["results"]), 1)
        self.assertEqual(res["results"][0]["doi"], "10.1000/keep")
        self.assertEqual(res["results"][0]["block_coverage"], 1.0)

    def test_baseline_paradigm_classification(self):
        res_b = classify_baseline_paradigm(
            "Microgrid control on IEEE 39 bus benchmark in Simulink and PandaPower",
            [{"title": "IEEE 39-bus standard test system", "abstract": "Canonical plant simulation in Simulink."}],
            [],
        )
        self.assertEqual(res_b["paradigm"], "Type-B")

        res_a = classify_baseline_paradigm(
            "Citation graph node classification",
            [{"title": "Planetoid", "abstract": "Code at https://github.com/kimiyoung/planetoid"}],
            [{"title": "Cora Benchmark Dataset", "abstract": "Public dataset on https://huggingface.co/datasets/cora"}],
        )
        self.assertEqual(res_a["paradigm"], "Type-A")
        self.assertTrue(res_a["verified_urls"])

        res_c = classify_baseline_paradigm(
            "Anytime-valid sequential testing",
            [{"title": "Confidence sequences", "abstract": "Monte Carlo closed-form synthetic ground-truth generator."}],
            [],
        )
        self.assertEqual(res_c["paradigm"], "Type-C")

    def test_attribution_and_abstract_only_guardrail_and_user_notes(self):
        bad_abstract = (
            "---\ninput_scope: abstract-only\n---\n"
            "Summary: The method outperforms all baselines by +12.5%.\n"
            "Recommendation: Strong Accept (Overall: 8/10).\n"
        )
        audit = audit_attribution_text(bad_abstract, strict_attribution=True)
        self.assertFalse(audit["passed"])
        codes = {v["code"] for v in audit["violations"]}
        self.assertIn("ABSTRACT_ONLY_PREMATURE_VERDICT", codes)
        self.assertIn("ATTRIBUTION_UNVERIFIED", codes)

        good_abstract = (
            "---\ninput_scope: abstract-only\n---\n"
            "The authors claim +12.5% gain (Attribution Unverified until full-text ablation check).\n"
            "Abstract-only guardrail: defer peer-review verdict until full-text verification.\n"
            "<!-- USER-NOTES-START -->\nStrong Accept? Maybe check L4 memory later.\n<!-- USER-NOTES-END -->\n"
        )
        audit_ok = audit_attribution_text(good_abstract, strict_attribution=True)
        self.assertTrue(audit_ok["passed"], f"Unexpected violations: {audit_ok['violations']}")

        merged = merge_preserving_user_notes(
            "Old body\n<!-- USER-NOTES-START -->\nMy precious human note\n<!-- USER-NOTES-END -->\n",
            "Refreshed automated summary\n",
        )
        self.assertIn("Refreshed automated summary", merged)
        self.assertIn("My precious human note", merged)


class TestPaperOrchestraUpgrades(unittest.TestCase):
    def test_monotonic_step_decision_logic(self):
        s_init = {"overall": 7.0, "axes": {"g8_fact_lock": 7.0, "g9_citation": 10.0, "g10_prose_tex": 7.0, "attribution": 10.0}}
        s_better = {"overall": 9.5, "axes": {"g8_fact_lock": 10.0, "g9_citation": 10.0, "g10_prose_tex": 8.5, "attribution": 10.0}}
        s_worse = {"overall": 4.0, "axes": {"g8_fact_lock": 4.0, "g9_citation": 10.0, "g10_prose_tex": 7.0, "attribution": 10.0}}
        s_tie_drop = {"overall": 7.0, "axes": {"g8_fact_lock": 10.0, "g9_citation": 7.5, "g10_prose_tex": 5.5, "attribution": 10.0}}

        self.assertTrue(evaluate_monotonic_step(None, s_init)["accept"])
        self.assertEqual(evaluate_monotonic_step(s_init, s_better)["outcome"], "ACCEPTED_IMPROVEMENT")
        d_worse = evaluate_monotonic_step(s_init, s_worse)
        self.assertFalse(d_worse["accept"])
        self.assertEqual(d_worse["outcome"], "REJECTED_DEGRADATION")
        d_tie = evaluate_monotonic_step(s_init, s_tie_drop)
        self.assertFalse(d_tie["accept"])
        self.assertEqual(d_tie["outcome"], "REJECTED_SUBAXIS_DEGRADATION")

    def test_pipeline_reverts_when_polish_degrades_section(self):
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            mpath = tdp / "verified_manifest.json"
            mpath.write_text(json.dumps(stamp_manifest(_sample_manifest()), indent=2), encoding="utf-8")

            call_counts: dict[str, int] = {}

            def degrading_polisher(v0, style_card, manifest, current_text=None, violations=None, **kwargs):
                key = v0[:40]
                call_counts[key] = call_counts.get(key, 0) + 1
                if call_counts[key] == 1:
                    # Round 1: minor G10 cliché only (higher score than round 2)
                    return v0 + "\nWe delve into this minor aspect.\n", "round1_minor_cliche"
                # Round 2: introduces severe G8 number fabrication + L4 violation -> should trigger REVERT!
                return v0 + "\nOur model achieved 99.999% accuracy from memory (L4).\n", "round2_severe_regression"

            report = run_pipeline(
                mpath,
                venue="NeurIPS",
                template="neurips",
                out_dir=tdp / "out",
                max_retries=3,
                skip_compile=True,
                notify_dry_run=True,
                monotonic_rollback=True,
                polish_hook=degrading_polisher,
            )
            self.assertTrue(Path(report["refinement_worklog_path"]).is_file())
            worklog = json.loads(Path(report["refinement_worklog_path"]).read_text(encoding="utf-8"))
            self.assertTrue(any(sec_audit.get("reverted_on_degradation") for sec_audit in report["section_audits"].values()))
            # Verify final written v1 reverted to round 1 text (no "99.999%")
            v1_abs = (tdp / "out/sections_v1/abstract.tex").read_text(encoding="utf-8")
            self.assertNotIn("99.999%", v1_abs)
            self.assertTrue(any(e.get("reverted") for entries in worklog.values() for e in entries))

    def test_tex_layout_audit_and_visual_grid_pack(self):
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            bad_tex = tdp / "bad.tex"
            bad_tex.write_text(
                "\\section{Introduction}\nSee Figure~\\ref{fig:good}.\n"
                "\\begin{figure}\\includegraphics[width=0.8\\linewidth,height=4cm]{a.pdf}\\label{fig:good}\\end{figure}\n"
                "\\begin{table}\\label{tab:orphan}\\end{table}\n"
                "\\section{Conclusion}\nDone.\n"
                "\\begin{figure}\\label{fig:late}\\end{figure}\n"
                "\\bibliography{refs}\n",
                encoding="utf-8",
            )
            res = audit_tex_layout(bad_tex)
            issue_codes = {i["code"] for i in res["issues"]}
            warn_codes = {w["code"] for w in res["warnings"]}
            self.assertIn("FLOAT_AFTER_CONCLUSION", issue_codes)
            self.assertIn("UNREFERENCED_FLOAT", warn_codes)
            self.assertIn("FIXED_ASPECT_IMAGE", warn_codes)

            pack = build_visual_layout_pack(tdp / "dummy.pdf", [], tdp / "grid")
            self.assertTrue(Path(pack["layout_sheet_html"]).is_file())
            self.assertTrue(Path(pack["vlm_prompt_json"]).is_file())

    def test_citation_f1_and_blind_sxs_evaluation(self):
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            pred_bib = tdp / "pred.bib"
            gt_bib = tdp / "gt.bib"
            pred_tex = tdp / "paper.tex"
            pred_bib.write_text(
                "@inproceedings{hu2021lora,\n  title={LoRA: Low-Rank Adaptation of Large Language Models},\n  year={2021},\n  eprint={2106.09685}\n}\n"
                "@article{vaswani2017,\n  title={Attention Is All You Need},\n  doi={10.48550/arXiv.1706.03762},\n  year={2017}\n}\n"
                "@article{unused2020,\n  title={Completely Uncited Paper},\n  year={2020}\n}\n"
                "@article{extra2022,\n  title={Unrelated Extra Citation},\n  year={2022}\n}\n",
                encoding="utf-8",
            )
            pred_tex.write_text("We use \\cite{hu2021lora,vaswani2017,extra2022}.\n", encoding="utf-8")
            gt_bib.write_text(
                "@article{lora_gt,\n  title={LoRA Low Rank Adaptation of Large Language Models},\n  eprint={2106.09685}\n}\n"
                "@article{attn_gt,\n  title={Attention Is All You Need},\n  doi={10.48550/arXiv.1706.03762}\n}\n"
                "@article{missed_gt,\n  title={Missing Foundational Reference},\n  year={2019}\n}\n",
                encoding="utf-8",
            )
            pred = load_reference_list(pred_bib, pred_tex)
            gt = load_reference_list(gt_bib)
            self.assertEqual(len(pred), 3)  # unused2020 excluded by pred_tex
            f1_res = compute_citation_f1(pred, gt)
            self.assertEqual(f1_res["matched_count"], 2)
            self.assertAlmostEqual(f1_res["precision"], 2 / 3, places=3)
            self.assertAlmostEqual(f1_res["recall"], 2 / 3, places=3)
            self.assertAlmostEqual(f1_res["f1"], 2 / 3, places=3)

            # Blind SxS test
            pa = tdp / "paper_a.tex"
            pb = tdp / "paper_b.tex"
            pa.write_text("\\section{Intro}\nShort stub with [?] and delve into groundbreaking tapestry.\n", encoding="utf-8")
            pb.write_text(
                "\\section{Introduction}\nDetailed problem framing \\cite{a,b,c}.\n"
                "\\section{Method}\nClear algorithm.\n\\begin{figure}x\\end{figure}\n"
                "\\section{Experiments}\n" + ("Empirical analysis shows consistent gains. " * 60) + "\n"
                "\\section{Conclusion}\nSummary.\n",
                encoding="utf-8",
            )
            sxs = prepare_sxs_bundle(pa, pb, tdp / "sxs", seed=7, render_pages=False, deterministic_judge=True)
            self.assertEqual(sxs["unblinded"]["counts"]["paper_b"], 1)
            self.assertEqual(sxs["unblinded"]["paper_b_win_rate"], 1.0)


class TestFigureForgePaperBananaUpgrades(unittest.TestCase):
    def test_intent_domain_retrieval_and_svg_critic_loop(self):
        retrieved = retrieve_figure_exemplars(
            "pipeline",
            "Autonomous Research Pipeline with Self-Healing Verification Gate",
            domain="agent_reasoning",
            top_k=3,
        )
        self.assertEqual(len(retrieved), 3)
        self.assertEqual(retrieved[0]["mode"], "pipeline")
        self.assertEqual(retrieved[0]["match_reason"], "same_intent+same_domain")

        bad_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="175mm" height="80mm" viewBox="0 0 700 320">'
            '<g id="node-1"><rect x="2" y="20" width="200" height="80"/></g>'
            '<g id="node-2"><rect x="150" y="30" width="200" height="80"/></g>'
            '<text x="20" y="40" font-size="5">Tiny</text>'
            "</svg>"
        )
        crit = critique_svg_figure(bad_svg)
        self.assertFalse(crit["passed"])
        codes = {i["code"] for i in crit["issues"]}
        self.assertIn("SVG_FONT_TOO_SMALL", codes)
        self.assertIn("SVG_MARGIN_CLIPPING", codes)
        self.assertIn("SVG_RECT_OVERLAP", codes)

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            res = forge_figure(
                "pipeline",
                "VeriLoop Autonomous Pipeline",
                tdp / "fig1.svg",
                domain="agent_reasoning",
                cache_dir=tdp / "cache",
                max_critic_rounds=3,
            )
            self.assertTrue(res["passed"])
            self.assertGreaterEqual(res["critic"]["score"], 9.0)
            self.assertEqual(res["critic_rounds_used"], 1)
            self.assertTrue(res["retrieved_exemplars"])


class TestCLISubcommands(unittest.TestCase):
    def test_veriloop_new_subcommands_help(self):
        for sub in ("lit-search", "eval-paper"):
            p = subprocess.run([sys.executable, str(REPO_ROOT / "veriloop"), sub, "--help"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, msg=f"{sub} --help failed: {p.stderr}")


if __name__ == "__main__":
    unittest.main()
