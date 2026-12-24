#!/usr/bin/env python3
"""Unit and end-to-end tests for veriloop_write (S8-S9 + G8-G10 self-healing pipeline)."""
from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from veriloop_write.core import stamp_manifest
from veriloop_write.gates.figure_audit import audit_figure_file, audit_palette, render_figure_qa_sheet
from veriloop_write.gates.g8_fact_lock import run_g8_fact_lock
from veriloop_write.gates.g9_citation_verify import run_g9_citation_verify
from veriloop_write.gates.g10_prose_and_tex import parse_latex_log, run_g10_prose_and_tex
from veriloop_write.gates.reporting_checklist import REPORTING_PACKS, audit_reporting_checklist
from veriloop_write.run_pipeline import run_pipeline
from veriloop_write.stages.s8_exemplar_harvest import harvest_exemplars
from veriloop_write.stages.s8_figure_forge import VISUAL_MODES, forge_figure
from veriloop_write.stages.s8_style_card import distill_style_card
from veriloop_write.stages.s9_venue_polish import polish_section
from tools.find_skill import discover_skills, rank_skills


def _sample_manifest() -> dict:
    return stamp_manifest(
        {
            "veriloop_gate": "PASSED",
            "title": "Measuring Oracle Headroom under Neutral Query Paraphrasing",
            "metrics": [
                {
                    "id": "scifact_para_retention",
                    "value": 63.08,
                    "unit": "%",
                    "ci_95": [51.63, 71.99],
                    "p_value": None,
                    "claim_ceiling": "empirical_observation",
                }
            ],
            "claims_allowed": [
                {
                    "id": "C1",
                    "statement": "37-38% of oracle headroom vanishes under neutral paraphrasing",
                    "max_strength": "demonstrates_on_tested_benchmarks",
                    "forbidden_words": ["proves universally", "guarantees"],
                }
            ],
            "figures": ["figures/fig1_headroom.pdf"],
            "tables": ["tables/tab1_main.tex"],
        }
    )


class TestG8FactLock(unittest.TestCase):
    def test_clean_manifest_locked_polish_passes(self):
        manifest = _sample_manifest()
        v0 = (
            "\\section{Experiments}\\label{sec:exp}\n"
            "Prior routing studies report large headroom~\\cite{smith2025}. "
            "On SciFact, retention reaches 63.08\\% (95\\% CI [51.63, 71.99]), indicating that "
            "37-38\\% of oracle headroom vanishes under neutral paraphrasing. "
            "See Figure~\\ref{fig:main}.\n"
        )
        v1 = (
            "\\section{Experiments}\\label{sec:exp}\n"
            "Recent routing benchmarks highlight apparent headroom~\\cite{smith2025}. "
            "Under neutral paraphrasing, SciFact retention measures 63.08\\% (95\\% CI [51.63, 71.99]), "
            "indicating that 37-38\\% of oracle headroom vanishes on the tested benchmark. "
            "Figure~\\ref{fig:main} displays the breakdown.\n"
        )
        res = run_g8_fact_lock(manifest, v1, v0)
        self.assertTrue(res["passed"], f"Expected G8 PASS, got violations: {res['violations']}")

    def test_catches_altered_or_rounded_number_ci_and_fabricated_pvalue(self):
        manifest = _sample_manifest()
        v0 = "Retention is 63.08\\% (95\\% CI [51.63, 71.99])~\\cite{smith2025}."
        # Rounded 63.08 -> 63.1, shifted CI, and invented p < 0.01 when manifest p_value is null
        v1 = "Retention is 63.1\\% (95\\% CI [51.00, 72.00], $p < 0.01$)~\\cite{smith2025}."
        res = run_g8_fact_lock(manifest, v1, v0)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("NUMBER_NOT_IN_MANIFEST", codes)
        self.assertIn("CI_MISMATCH", codes)
        self.assertIn("UNSUPPORTED_P_VALUE", codes)

    def test_catches_citation_added_or_dropped_in_polish(self):
        manifest = _sample_manifest()
        v0 = "Retention is 63.08\\%~\\cite{smith2025,jones2024}."
        v1 = "Retention is 63.08\\%~\\cite{smith2025,hallucinated2026}."
        res = run_g8_fact_lock(manifest, v1, v0)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("CITATION_ADDED_IN_POLISH", codes)
        self.assertIn("CITATION_DROPPED_IN_POLISH", codes)

    def test_catches_claim_strength_escalation_and_forbidden_words(self):
        manifest = _sample_manifest()
        v0 = "These measurements suggest that retention is 63.08\\%."
        v1 = (
            "These measurements proves universally that retention is 63.08\\%, "
            "which guarantees robustness and yields a statistically significant improvement."
        )
        res = run_g8_fact_lock(manifest, v1, v0)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("FORBIDDEN_CLAIM_PHRASE", codes)
        self.assertIn("CLAIM_STRENGTH_ESCALATION", codes)
        self.assertIn("UNSUPPORTED_SIGNIFICANCE_CLAIM", codes)

    def test_fail_closed_on_tampered_manifest_sha256_or_unpassed_gate(self):
        manifest = _sample_manifest()
        manifest["metrics"][0]["value"] = 99.99  # tamper without re-hashing
        res_tamper = run_g8_fact_lock(manifest, "Retention is 99.99\\%.")
        self.assertFalse(res_tamper["passed"])
        self.assertIn("MANIFEST_SHA256_MISMATCH", {v["code"] for v in res_tamper["violations"]})

        unpassed = stamp_manifest({**_sample_manifest(), "veriloop_gate": "BLOCKED"})
        res_gate = run_g8_fact_lock(unpassed, "Retention is 63.08\\%.")
        self.assertFalse(res_gate["passed"])
        self.assertIn("MANIFEST_GATE_NOT_PASSED", {v["code"] for v in res_gate["violations"]})

    def test_adversarial_bypasses_sign_flip_dropped_ci_soft_hyphen_sci_pvalue_and_zh(self):
        manifest = stamp_manifest(
            {
                **_sample_manifest(),
                "metrics": [
                    {
                        "id": "scifact_para_retention",
                        "value": 63.08,
                        "unit": "%",
                        "ci_95": [51.63, 71.99],
                        "p_value": 0.04,
                        "claim_ceiling": "empirical_observation",
                    }
                ],
            }
        )
        v0 = "Retention reaches 63.08\\% (95\\% CI [51.63, 71.99])."
        # 1. Unicode minus sign flip + dropped CI + soft-hyphen macro evasion + LaTeX sci p-value tighter than 0.04
        v1 = "Retention reaches \u221263.08\\% ($p < 10^{-3}$), which \\textbf{prov\\-es} our hypothesis."
        res = run_g8_fact_lock(manifest, v1, v0)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("SIGN_FLIP_IN_POLISH", codes)
        self.assertIn("CI_DROPPED_IN_POLISH", codes)
        self.assertIn("NUMBER_DROPPED_IN_POLISH", codes)
        self.assertIn("P_VALUE_MISMATCH", codes)
        self.assertIn("CLAIM_STRENGTH_ESCALATION", codes)

        # 2. Chinese overclaim & unsupported significance when manifest has p_value: None
        manifest_no_p = _sample_manifest()
        v1_zh = "实验结果绝对证明保留率为 63.08\\%，并且统计显著优于基线。"
        res_zh = run_g8_fact_lock(manifest_no_p, v1_zh)
        self.assertFalse(res_zh["passed"])
        zh_codes = {v["code"] for v in res_zh["violations"]}
        self.assertIn("ZH_CLAIM_STRENGTH_ESCALATION", zh_codes)
        self.assertIn("UNSUPPORTED_SIGNIFICANCE_CLAIM", zh_codes)

    def test_aers_polarity_flip_robustness_gate_and_edit_cap(self):
        manifest = stamp_manifest(
            {
                **_sample_manifest(),
                "robustness_checks": [
                    {"name": "parallel_trends_event_study", "status": "FAILED"},
                    {"name": "placebo_test", "status": "PASSED"},
                ],
            }
        )
        v0 = "The intervention does not reduce error; retention decreases to 63.08\\%."
        v1 = "The intervention yields a causal effect where retention increases to 63.08\\%."
        res = run_g8_fact_lock(manifest, v1, v0, max_edit_ratio=0.10)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("DIRECTION_OR_NEGATION_FLIP", codes)
        self.assertIn("UNSUPPORTED_CAUSAL_CLAIM", codes)
        self.assertIn("SECTION_EDIT_CAP_EXCEEDED", codes)


class TestG9CitationVerify(unittest.TestCase):
    def test_4layer_verification_and_auto_quarantine(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            bib_p = td_p / "refs.bib"
            bib_p.write_text(
                "@inproceedings{real2025,\n"
                "  title={Query Routing under Neutral Paraphrasing},\n"
                "  author={Alice Smith and Bob Lee},\n"
                "  year={2025},\n"
                "  eprint={2501.01234}\n"
                "}\n\n"
                "@article{fake2026,\n"
                "  title={Hallucinated Perfect Routing Theorem},\n"
                "  author={Nobody Fake},\n"
                "  year={2026},\n"
                "  doi={10.9999/nonexistent.2026}\n"
                "}\n\n"
                "@article{polar2025,\n"
                "  title={Limits of Query Routing},\n"
                "  author={Carol Chen},\n"
                "  year={2025},\n"
                "  doi={10.1145/123456}\n"
                "}\n",
                encoding="utf-8",
            )
            tex = (
                "Recent work analyzes query routing under neutral paraphrasing~\\cite{real2025}. "
                "Another study claims perfect routing~\\cite{fake2026}. "
                "Prior work improves accuracy substantially on query routing~\\cite{polar2025}.\n"
            )

            def fake_resolver(entry: dict):
                t = entry.get("title", "")
                if "Neutral Paraphrasing" in t:
                    return (
                        {
                            "exists": True,
                            "source": "arxiv",
                            "title": "Query Routing under Neutral Paraphrasing",
                            "authors": ["Alice Smith", "Bob Lee"],
                            "year": "2025",
                            "abstract": "We analyze query routing under neutral paraphrasing across benchmarks.",
                            "retracted": False,
                        },
                        "L1_ARXIV",
                    )
                if "Hallucinated" in t:
                    return ({"exists": False, "source": "semantic_scholar", "error": "not found"}, "L3_UNRESOLVED")
                return (
                    {
                        "exists": True,
                        "source": "crossref_doi",
                        "title": "Limits of Query Routing",
                        "authors": ["Carol Chen"],
                        "year": "2025",
                        "abstract": "We show query routing fails to improve accuracy and yields no significant improvement.",
                        "retracted": False,
                    },
                    "L2_CROSSREF_DOI",
                )

            q_bib = td_p / "quarantined.bib"
            clean_bib = td_p / "verified.bib"
            res = run_g9_citation_verify(
                tex,
                bib_path=bib_p,
                online=True,
                quarantine_out=q_bib,
                clean_bib_out=clean_bib,
                resolver=fake_resolver,
            )
            self.assertFalse(res["passed"])
            self.assertEqual(res["quarantined_keys"], ["fake2026", "polar2025"])
            self.assertIn("real2025", res["verified"])
            self.assertTrue(q_bib.is_file())
            q_txt = q_bib.read_text(encoding="utf-8")
            self.assertIn("@article{fake2026", q_txt)
            self.assertIn("@article{polar2025", q_txt)
            self.assertNotIn("@inproceedings{real2025", q_txt)
            clean_txt = clean_bib.read_text(encoding="utf-8")
            self.assertIn("@inproceedings{real2025", clean_txt)
            self.assertNotIn("@article{fake2026", clean_txt)


class TestG10ProseAndTex(unittest.TestCase):
    def test_clean_varied_academic_prose_passes(self):
        tex = (
            "\\section{Analysis}\n"
            "Query routing degrades under neutral lexical rewrites. "
            "When surface templates are normalized across benchmark queries, "
            "observed retention drops to 63.08\\% with a 95\\% confidence interval of [51.63, 71.99]. "
            "This contraction stems from brittle lexical cues rather than core semantic difficulty. "
            "Consequently, post-hoc calibration alone cannot recover the missing headroom without invariant feature representations.\n"
        )
        res = run_g10_prose_and_tex(tex)
        self.assertTrue(res["passed"], f"Expected G10 PASS, got: {res['violations']}")

    def test_catches_en_ai_cliches_and_consecutive_mechanical_openers(self):
        tex = (
            "In this study, we delve into the pivotal tapestry of query routing and leverage a comprehensive beacon. "
            "Moreover, our method operates in the realm of neural retrieval. "
            "Furthermore, it fosters seamless alignment across datasets. "
            "Additionally, these results underscore the value of routing.\n"
        )
        res = run_g10_prose_and_tex(tex)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("EN_AI_CLICHE_OVERUSE", codes)
        self.assertIn("CONSECUTIVE_MECHANICAL_CONNECTORS", codes)
        self.assertIn("MECHANICAL_CONNECTOR_RATIO_HIGH", codes)

    def test_catches_zh_mechanical_blacklist(self):
        tex = (
            "首先，我们在基准集上评测了路由策略的稳定性。"
            "其次，实验记录了改写后的保留率变化。"
            "再次，该方法展示了跨数据集的一致行为。"
            "综上所述，值得注意的是不可否认这一现象非常关键。\n"
        )
        res = run_g10_prose_and_tex(tex)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("ZH_AI_CLICHE_OVERUSE", codes)
        self.assertIn("CONSECUTIVE_MECHANICAL_CONNECTORS", codes)

    def test_catches_low_sentence_variance_and_prose_bullets(self):
        tex = (
            "Alpha tests run fast on small sets. "
            "Beta runs stay fast on clean sets. "
            "Gamma checks stay fast on real sets. "
            "Delta tasks run fast on full sets.\n\n"
            "- Residual bullet item left in body prose.\n"
        )
        res = run_g10_prose_and_tex(tex)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("LOW_SENTENCE_LENGTH_VARIANCE", codes)
        self.assertIn("PROSE_BULLET_RESIDUAL", codes)

    def test_catches_em_dash_overuse_and_workflow_trace_leaks(self):
        tex = (
            "Routing degrades — sharply — under rewrites — across splits. "
            "See verified_manifest.json and [TODO: add ablation].\n"
            "<!-- POLISH_DIFF: tightened sentences -->\n"
        )
        res = run_g10_prose_and_tex(tex)
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("EM_DASH_OVERUSE", codes)
        self.assertIn("WORKFLOW_TRACE_LEAK", codes)

    def test_catches_invisible_homoglyphs_runon_and_expanded_zh_aigc(self):
        long_sent = " ".join(["benchmark"] * 48) + "."
        tex_en = f"Clean p\u0430per text\u200b with hidden marks. {long_sent}\n"
        res_en = run_g10_prose_and_tex(tex_en)
        self.assertFalse(res_en["passed"])
        en_codes = {v["code"] for v in res_en["violations"]}
        self.assertIn("INVISIBLE_OR_HOMOGLYPH_CHAR", en_codes)
        self.assertIn("RUN_ON_SENTENCE", en_codes)

        tex_zh = "在当今数字经济背景下，该研究具有重要意义，不仅如此，还成为赋能产业发展的核心抓手。\n"
        res_zh = run_g10_prose_and_tex(tex_zh)
        self.assertFalse(res_zh["passed"])
        self.assertIn("ZH_AI_CLICHE_OVERUSE", {v["code"] for v in res_zh["violations"]})

    def test_latex_log_parser_and_real_compile(self):
        fake_log = (
            "LaTeX Warning: Reference `sec:missing' on page 1 undefined on input line 12.\n"
            "LaTeX Warning: Citation `ghost2026' on page 1 undefined on input line 14.\n"
            "Overfull \\hbox (14.75pt too wide) in paragraph at lines 20--25\n"
            "! Undefined control sequence.\nl.33 \\boguscmd\n"
            "! Missing $ inserted.\nl.40 foo_bar\n"
        )
        viols = parse_latex_log(fake_log, max_overfull_hbox_pt=10.0)
        codes = {v["code"] for v in viols}
        self.assertEqual(
            codes,
            {
                "LATEX_UNDEFINED_REFERENCE",
                "LATEX_UNDEFINED_CITATION",
                "LATEX_SEVERE_OVERFULL_HBOX",
                "LATEX_UNDEFINED_CONTROL_SEQ",
                "LATEX_MATH_MODE_ERROR",
            },
        )

        if not (shutil.which("latexmk") or shutil.which("pdflatex")):
            self.skipTest("No LaTeX compiler available on PATH")

        with tempfile.TemporaryDirectory() as td:
            good_tex = Path(td) / "good.tex"
            good_body = (
                "\\documentclass{article}\n\\begin{document}\n"
                "\\section{Intro}\\label{sec:i}\n"
                "Short opening claim. "
                "Section~\\ref{sec:i} verifies clean LaTeX compilation with varied sentence length and zero warnings.\n"
                "\\end{document}\n"
            )
            good_tex.write_text(good_body, encoding="utf-8")
            res_ok = run_g10_prose_and_tex(good_body, compile_tex_path=good_tex)
            self.assertTrue(res_ok["passed"], f"Expected clean compile PASS, got: {res_ok['violations']}")
            self.assertTrue(res_ok["metrics"]["compile"]["pdf_exists"])

            bad_tex = Path(td) / "bad.tex"
            bad_body = (
                "\\documentclass{article}\n\\begin{document}\n"
                "Section~\\ref{sec:does_not_exist} triggers an undefined reference.\n"
                "\\end{document}\n"
            )
            bad_tex.write_text(bad_body, encoding="utf-8")
            res_bad = run_g10_prose_and_tex(bad_body, compile_tex_path=bad_tex)
            self.assertFalse(res_bad["passed"])
            self.assertIn("LATEX_UNDEFINED_REFERENCE", {v["code"] for v in res_bad["violations"]})


class TestVeriLoopWritePipelineEndToEnd(unittest.TestCase):
    def test_style_card_distillation_and_cache_hit(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            bundle = harvest_exemplars(
                "SIGIR",
                "query routing, oracle headroom",
                [2025, 2026],
                count=10,
                online=False,
                cache_dir=td_p / "ex_cache",
            )
            self.assertGreaterEqual(len(bundle["papers"]), 8)
            p1, txt1, cached1 = distill_style_card(
                "SIGIR", [2025, 2026], bundle["papers"], cache_dir=td_p / "style_cards"
            )
            self.assertFalse(cached1)
            self.assertEqual(p1.name, "sigir_2025_2026.md")
            self.assertIn("## Lexical Register", txt1)

            p2, txt2, cached2 = distill_style_card(
                "SIGIR", [2025, 2026], bundle["papers"], cache_dir=td_p / "style_cards"
            )
            self.assertTrue(cached2)
            self.assertEqual(p1, p2)
            self.assertEqual(txt1, txt2)

    def test_self_healing_loop_repairs_g8_g9_g10_and_builds_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            manifest_p = td_p / "verified_manifest.json"
            manifest_p.write_text(json.dumps(_sample_manifest(), indent=2), encoding="utf-8")

            bib_p = td_p / "refs.bib"
            bib_p.write_text(
                "@inproceedings{valid2025,\n"
                "  title={Oracle Headroom in Conversational Search},\n"
                "  author={Dana Park},\n"
                "  year={2025},\n"
                "  eprint={2502.00001}\n"
                "}\n\n"
                "@article{fabricated2026,\n"
                "  title={Nonexistent Paper},\n"
                "  author={Ghost Author},\n"
                "  year={2026},\n"
                "  doi={10.9999/ghost}\n"
                "}\n",
                encoding="utf-8",
            )

            seen_rounds = {"count": 0}

            def faulty_then_healing_polisher(
                draft_v0, style_card_md, manifest, *, current_text=None, violations=None, provider="deterministic", model="default"
            ):
                # Inject simultaneous G8 + G10 faults on the very first attempt of the experiments section
                if "\\section{Experiments}" in draft_v0 and violations is None and seen_rounds["count"] == 0:
                    seen_rounds["count"] += 1
                    bad_tex = (
                        "\\section{Experiments}\\label{sec:experiments}\n"
                        "We delve into the pivotal tapestry of headroom~\\cite{valid2025, fabricated2026}. "
                        "Moreover, retention reaches 64.99\\% which proves universally our claim. "
                        "Furthermore, this guarantees success on Figure~\\ref{fig:main} and Table~\\ref{tab:main}.\n"
                    )
                    return bad_tex, "injected round-1 G8/G9/G10 violations"
                return polish_section(
                    draft_v0,
                    style_card_md,
                    manifest,
                    current_text=current_text,
                    violations=violations,
                    provider=provider,
                    model=model,
                )

            def mock_resolver(entry: dict):
                if "Oracle Headroom" in entry.get("title", ""):
                    return (
                        {
                            "exists": True,
                            "source": "arxiv",
                            "title": "Oracle Headroom in Conversational Search",
                            "authors": ["Dana Park"],
                            "year": "2025",
                            "abstract": (
                                "We evaluate reliable empirical benchmark evaluation, structural improvements, "
                                "dataset cues, oracle headroom, query routing, conversational search, "
                                "retrieval calibration, and audited execution logs under neutral paraphrasing."
                            ),
                            "retracted": False,
                        },
                        "L1_ARXIV",
                    )
                return ({"exists": False, "source": "semantic_scholar", "error": "404"}, "L3_UNRESOLVED")

            has_tex = bool(shutil.which("latexmk") or shutil.which("pdflatex"))
            report = run_pipeline(
                manifest_p,
                venue="SIGIR",
                keywords="query routing, oracle headroom",
                template="sigir_sigconf",
                mode="full-auto",
                max_retries=3,
                out_dir=td_p / "out",
                bib_path=bib_p,
                style_cache_dir=td_p / "style_cache",
                skip_compile=not has_tex,
                notify_dry_run=True,
                polish_hook=faulty_then_healing_polisher,
                citation_resolver=mock_resolver,
            )
            self.assertEqual(report["status"], "PASSED", f"Pipeline failed: {json.dumps(report, indent=2)}")
            # Experiments section must have failed round 1 and healed on round 2
            exp_audit = report["section_audits"]["experiments"]
            self.assertTrue(exp_audit["passed"])
            self.assertEqual(exp_audit["rounds_used"], 2)
            self.assertFalse(exp_audit["history"][0]["g8_passed"])
            self.assertFalse(exp_audit["history"][0]["g9_passed"])
            self.assertFalse(exp_audit["history"][0]["g10_passed"])
            self.assertTrue((td_p / "out/violations/experiments_round1.json").is_file())
            self.assertTrue((td_p / "out/quarantined.bib").is_file())
            self.assertIn("fabricated2026", (td_p / "out/quarantined.bib").read_text(encoding="utf-8"))
            self.assertTrue(Path(report["overleaf_main_tex"]).is_file())
            self.assertTrue(Path(report["overleaf_zip"]).is_file())
            self.assertTrue((td_p / "out/AUDIT_REPORT.md").is_file())
            self.assertTrue((td_p / "out/orca_event.json").is_file())
            with zipfile.ZipFile(report["overleaf_zip"], "r") as zf:
                names = set(zf.namelist())
                self.assertIn("main.tex", names)
                self.assertIn("sections/experiments.tex", names)
                self.assertFalse(any(n.endswith(".aux") or n.endswith(".log") for n in names))
            if has_tex:
                self.assertTrue(report["pdf_path"] and Path(report["pdf_path"]).is_file())

    def test_post_compile_self_healing_escapes_stray_underscore(self):
        if not (shutil.which("latexmk") or shutil.which("pdflatex")):
            self.skipTest("No LaTeX compiler available on PATH")
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            manifest_p = td_p / "verified_manifest.json"
            manifest_p.write_text(json.dumps(_sample_manifest(), indent=2), encoding="utf-8")

            def underscore_polisher(
                draft_v0, style_card_md, manifest, *, current_text=None, violations=None, provider="deterministic", model="default"
            ):
                txt, diff = polish_section(
                    draft_v0, style_card_md, manifest, current_text=current_text, violations=violations, provider=provider, model=model
                )
                if "\\section{Methodology}" in txt:
                    txt = txt.replace("manifest", "locked_manifest_id", 1)
                return txt, diff

            report = run_pipeline(
                manifest_p,
                venue="SIGIR",
                mode="full-auto",
                max_retries=2,
                out_dir=td_p / "out",
                style_cache_dir=td_p / "style_cache",
                skip_compile=False,
                notify_dry_run=True,
                polish_hook=underscore_polisher,
            )
            self.assertEqual(report["status"], "PASSED", f"Compile self-heal failed: {json.dumps(report, indent=2)}")
            self.assertEqual(report["compile_gate"]["repair_rounds"], 1)
            self.assertTrue(report["pdf_path"] and Path(report["pdf_path"]).is_file())

    def _verify_fixture(self, ws, statement):
        cli = [sys.executable, str(REPO_ROOT / "skills/research-loop/scripts/claims.py"), "-w", str(ws)]
        (ws / "out/run.log").write_text(statement)
        (ws / "report.md").write_text(statement)
        subprocess.run([*cli, "add", "paper_claim", "--text", statement, "--seeds", "1",
                        "--metric", "estimate", "--kill", "estimate missing"], check=True)
        subprocess.run([*cli, "evidence", "paper_claim", "--log", "out/run.log", "--selected-on",
                        "valid", "--seeds", "1", "--changes", "1"], check=True)
        subprocess.run([*cli, "status", "paper_claim", "supported", "--by", "reviewer"], check=True)
        subprocess.run([sys.executable, str(REPO_ROOT / "tools/verifiable_gate.py"), "-w", str(ws),
                        "--report", "report.md", "--logs", "out/run.log",
                        "--out-json", "audits/veriloop_gate.json"], check=True)

    def test_stale_export_is_unverified(self):
        from veriloop_write.core import export_manifest_from_workspace
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "out").mkdir()
            (ws / "out/metrics.json").write_text('{"estimate": 0.842}')
            self._verify_fixture(ws, "Measured 0.842")
            self.assertEqual(export_manifest_from_workspace(ws)["veriloop_gate"], "PASSED")
            for name in ("out/metrics.json", "out/run.log", "report.md", "claims.json"):
                with self.subTest(name=name):
                    path = ws / name
                    original = path.read_bytes()
                    path.write_bytes(original + b" ")
                    data = export_manifest_from_workspace(ws)
                    self.assertEqual(data["veriloop_gate"], "UNVERIFIED")
                    self.assertFalse(data["claims_allowed"])
                    path.write_bytes(original)

    def test_export_manifest_from_g7_paper_bind_workspace_and_write(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            (ws / "out").mkdir(parents=True)
            (ws / "paper/bound").mkdir(parents=True)
            (ws / "paper/bound/provenance_manifest.json").write_text(
                json.dumps(
                    {
                        "summary": {
                            "ours::val_acc": {
                                "mean": 0.842,
                                "std": 0.011,
                                "ci_lo": 0.821,
                                "ci_hi": 0.863,
                                "n_seeds": 5,
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            self._verify_fixture(ws, "Adaptive routing improves held-out accuracy to 0.842")
            manifest_out = ws / "artifacts/verified_manifest.json"
            p_exp = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "veriloop"),
                    "export-manifest",
                    "-w",
                    str(ws),
                    "-o",
                    str(manifest_out),
                    "--require-passed",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_exp.returncode, 0, msg=p_exp.stdout + p_exp.stderr)
            exported = json.loads(manifest_out.read_text(encoding="utf-8"))
            self.assertEqual(exported["veriloop_gate"], "PASSED")
            self.assertEqual(exported["claims_allowed"][0]["id"], "paper_claim")
            self.assertEqual(exported["claims_allowed"][0]["statement"], "Adaptive routing improves held-out accuracy to 0.842")
            self.assertEqual(exported["metrics"][0]["id"], "ours_val_acc")
            self.assertEqual(exported["metrics"][0]["ci_95"], [0.821, 0.863])

            rep = run_pipeline(
                manifest_out,
                venue="ICML",
                mode="full-auto",
                out_dir=ws / "write_out",
                style_cache_dir=ws / "style_cache",
                skip_compile=True,
                notify_dry_run=True,
            )
            self.assertEqual(rep["status"], "PASSED")

    def test_aers_step85_result_bridge_gate_draft_and_idempotent_human_resume(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "aers_ws"
            (ws / "out").mkdir(parents=True)
            (ws / "artifacts").mkdir(parents=True)
            (ws / "artifacts/result.json").write_text(
                json.dumps(
                    {
                        "statspai": "0.9.0",
                        "seed": 42,
                        "n_obs": 1480,
                        "estimand": "ATT_DID",
                        "estimate": 0.145,
                        "std_error": 0.032,
                        "ci95": [0.082, 0.208],
                        "p_value": 0.001,
                        "robustness_checks": [
                            {"name": "parallel_trends", "status": "PASSED"},
                            {"name": "oster_bound", "status": "PASSED"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            self._verify_fixture(ws, "Estimated effect is 0.145")
            manifest_out = ws / "artifacts/verified_manifest.json"
            p_exp = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "veriloop"),
                    "export-manifest",
                    "-w",
                    str(ws),
                    "-o",
                    str(manifest_out),
                    "--require-passed",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_exp.returncode, 0, msg=p_exp.stdout + p_exp.stderr)
            exported = json.loads(manifest_out.read_text(encoding="utf-8"))
            self.assertEqual(exported["metrics"][0]["id"], "att_did")
            self.assertEqual(exported["metrics"][0]["n_obs"], 1480)
            self.assertEqual(len(exported["robustness_checks"]), 2)

            out_dir = ws / "ssci_out"
            r_pause = run_pipeline(
                manifest_out,
                venue="AER",
                template="ssci_journal",
                mode="gate-draft",
                out_dir=out_dir,
                style_cache_dir=ws / "style_cache",
                skip_compile=True,
                notify_dry_run=True,
            )
            self.assertEqual(r_pause["status"], "PAUSED_AT_DRAFT")

            # Simulate human editing ONLY `conclusion.tex` on disk (with an accidental zero-width char \u200b)
            concl_p = out_dir / "sections_v1/conclusion.tex"
            concl_txt = concl_p.read_text(encoding="utf-8")
            concl_p.write_text(concl_txt + "% human edit\nAdditional context\u200b remains scoped.\n", encoding="utf-8")

            r_resumed = run_pipeline(
                manifest_out,
                venue="AER",
                template="ssci_journal",
                mode="gate-draft",
                approve_draft=True,
                resume=True,
                out_dir=out_dir,
                style_cache_dir=ws / "style_cache",
                skip_compile=True,
                notify_dry_run=True,
            )
            self.assertEqual(r_resumed["status"], "PASSED", msg=json.dumps(r_resumed, indent=2))
            # Untouched sections reused verified checkpoint without re-running polish
            self.assertTrue(r_resumed["section_audits"]["abstract"]["resumed_from_checkpoint"])
            self.assertEqual(r_resumed["section_audits"]["abstract"]["rounds_used"], 0)
            # Human-edited conclusion was detected, re-audited, scrubbed of \u200b, and passed!
            self.assertFalse(r_resumed["section_audits"]["conclusion"]["resumed_from_checkpoint"])
            self.assertGreaterEqual(r_resumed["section_audits"]["conclusion"]["rounds_used"], 2)
            self.assertNotIn("\u200b", concl_p.read_text(encoding="utf-8"))

    def test_gate_outline_mode_pauses_and_resumes(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            manifest_p = td_p / "verified_manifest.json"
            manifest_p.write_text(json.dumps(_sample_manifest(), indent=2), encoding="utf-8")
            out_dir = td_p / "out"

            r1 = run_pipeline(
                manifest_p,
                venue="ACL",
                mode="gate-outline",
                out_dir=out_dir,
                style_cache_dir=td_p / "style_cache",
                skip_compile=True,
                notify_dry_run=True,
            )
            self.assertEqual(r1["status"], "PAUSED_AT_OUTLINE")
            self.assertTrue(Path(r1["outline_path"]).is_file())

            r2 = run_pipeline(
                manifest_p,
                venue="ACL",
                mode="gate-outline",
                approve_outline=True,
                out_dir=out_dir,
                style_cache_dir=td_p / "style_cache",
                skip_compile=True,
                notify_dry_run=True,
            )
            self.assertEqual(r2["status"], "PASSED")

    def test_veriloop_cli_write_subcommand(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            manifest_p = td_p / "verified_manifest.json"
            manifest_p.write_text(json.dumps(_sample_manifest(), indent=2), encoding="utf-8")
            out_dir = td_p / "cli_out"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "veriloop"),
                    "write",
                    "--manifest",
                    str(manifest_p),
                    "--venue",
                    "SIGIR",
                    "--keywords",
                    "query routing, oracle headroom",
                    "--template",
                    "sigir_sigconf",
                    "--mode",
                    "full-auto",
                    "--max-retries",
                    "3",
                    "--out-dir",
                    str(out_dir),
                    "--skip-compile",
                    "--notify-dry-run",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            self.assertIn("VERILOOP_WRITE: PASSED", proc.stdout)
            self.assertTrue((out_dir / "audit_report.json").is_file())


def _make_png_bytes(
    width: int,
    height: int,
    *,
    dpi: int = 300,
    alpha: bool = False,
    text_chunks: list[bytes] | None = None,
    border_clipped: bool = False,
    include_idat: bool = False,
) -> bytes:
    def _chunk(ctype: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(ctype + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + ctype + body + struct.pack(">I", crc)

    color_type = 6 if alpha else 2
    bpp = 4 if alpha else 3
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    ppm = int(round(dpi / 0.0254))
    phys = struct.pack(">IIB", ppm, ppm, 1)
    out = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"pHYs", phys)
    if include_idat:
        white_px = b"\xff\xff\xff\xff" if alpha else b"\xff\xff\xff"
        dark_px = b"\x10\x20\x30\xff" if alpha else b"\x10\x20\x30"
        rows = []
        for y in range(height):
            if border_clipped:
                row = dark_px * width
            else:
                # White outer margins (10px), dark box in center
                if 10 <= y < height - 10:
                    row = (white_px * 10) + (dark_px * max(0, width - 20)) + (white_px * 10)
                else:
                    row = white_px * width
            rows.append(b"\x00" + row[: width * bpp])
        out += _chunk(b"IDAT", zlib.compress(b"".join(rows)))
    for tc in text_chunks or []:
        out += _chunk(b"tEXt", tc)
    out += _chunk(b"IEND", b"")
    return out


class TestFigureAuditAndReportingChecklist(unittest.TestCase):
    def test_png_pdf_svg_figure_compliance_and_metadata_hygiene(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            good_png = td_p / "clean.png"
            good_png.write_bytes(_make_png_bytes(1200, 800, dpi=300, alpha=False))
            r_good = audit_figure_file(good_png, profile="ml_venue", check_anonymity=True)
            self.assertTrue(r_good["passed"], msg=r_good["violations"])

            bad_png = td_p / "bad.png"
            bad_png.write_bytes(
                _make_png_bytes(
                    400,
                    300,
                    dpi=72,
                    alpha=True,
                    text_chunks=[b"Software\x00Midjourney C2PA", b"Author\x00Real Researcher"],
                )
            )
            r_bad = audit_figure_file(bad_png, profile="nature", check_anonymity=True)
            self.assertFalse(r_bad["passed"])
            codes = {v["code"] for v in r_bad["violations"]}
            self.assertIn("FIGURE_FORMAT_NONCOMPLIANT", codes)
            self.assertIn("FIGURE_LOW_DPI", codes)
            self.assertIn("FIGURE_FORBIDDEN_ALPHA", codes)
            self.assertIn("FIGURE_AI_OR_C2PA_METADATA", codes)
            self.assertIn("FIGURE_ANONYMITY_METADATA_LEAK", codes)

            bad_pdf = td_p / "bad.pdf"
            bad_pdf.write_bytes(
                b"%PDF-1.7\n1 0 obj << /MediaBox [0 0 900 500] /Subtype /Type3 /Author (Jane Doe) >> endobj\n%%EOF\n"
            )
            r_pdf = audit_figure_file(bad_pdf, profile="ml_venue", check_anonymity=True)
            self.assertFalse(r_pdf["passed"])
            pdf_codes = {v["code"] for v in r_pdf["violations"]}
            self.assertIn("FIGURE_WIDTH_EXCEEDS_COLUMN", pdf_codes)
            self.assertIn("FIGURE_TYPE3_FONT", pdf_codes)
            self.assertIn("FIGURE_ANONYMITY_METADATA_LEAK", pdf_codes)

            bad_svg = td_p / "pale.svg"
            bad_svg.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="85mm" height="60mm">'
                '<rect fill="#FFFFAA" width="50" height="50"/></svg>',
                encoding="utf-8",
            )
            r_svg = audit_figure_file(bad_svg, profile="ml_venue")
            self.assertFalse(r_svg["passed"])
            self.assertIn("FIGURE_LOW_WCAG_CONTRAST", {v["code"] for v in r_svg["violations"]})

            # Palette audit passes on high-contrast Okabe-Ito subset
            pal_ok = audit_palette(["#0072B2", "#D55E00", "#1F2937"], background="#FFFFFF", role="graphical")
            self.assertTrue(pal_ok["passed"])

    def test_reporting_checklist_packs_and_strict_mode(self):
        self.assertTrue({"ml_venue", "empirical_aer", "consort", "consort_ai", "strobe", "prisma"} <= set(REPORTING_PACKS))

        ml_tex = (
            "We evaluate this benchmark hypothesis with 95\\% CI [51.63, 71.99]. "
            "Our baseline protocol includes an ablation study. "
            "Limitations and future work remain scoped to tested splits, and reproducible execution logs are audited.\n"
        )
        r_ml = audit_reporting_checklist(ml_tex, "ml_venue", strict=True)
        self.assertTrue(r_ml["passed"], msg=r_ml["violations"])
        self.assertEqual(r_ml["summary"]["missing"], 0)

        thin_aer = "We run an OLS regression on a sample of firms.\n"
        r_adv = audit_reporting_checklist(thin_aer, "empirical_aer", strict=False)
        self.assertTrue(r_adv["passed"])
        self.assertGreater(r_adv["summary"]["missing"], 0)

        r_strict = audit_reporting_checklist(thin_aer, "empirical_aer", strict=True)
        self.assertFalse(r_strict["passed"])
        self.assertIn("REPORTING_TOPIC_MISSING", {v["code"] for v in r_strict["violations"]})

    def test_pipeline_blocks_on_bad_real_figure_and_cli_commands_work(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            (td_p / "figures").mkdir()
            bad_fig = td_p / "figures/fig1_headroom.png"
            bad_fig.write_bytes(_make_png_bytes(300, 200, dpi=72, text_chunks=[b"Software\x00C2PA"]))
            m = stamp_manifest({**_sample_manifest(), "figures": ["figures/fig1_headroom.png"]})
            mp = td_p / "verified_manifest.json"
            mp.write_text(json.dumps(m, indent=2), encoding="utf-8")

            rep = run_pipeline(
                mp,
                venue="SIGIR",
                mode="full-auto",
                out_dir=td_p / "out",
                style_cache_dir=td_p / "style_cache",
                skip_compile=True,
                notify_dry_run=True,
            )
            self.assertEqual(rep["status"], "BLOCKED")
            self.assertFalse(rep["figure_audit"]["passed"])
            self.assertIn("## Figure Compliance & Metadata Hygiene", (td_p / "out/AUDIT_REPORT.md").read_text(encoding="utf-8"))
            self.assertIn("## Reporting-Guideline Coverage", (td_p / "out/AUDIT_REPORT.md").read_text(encoding="utf-8"))

            # CLI smoke check for `./veriloop audit-figures` & `./veriloop checklist`
            p_fig = subprocess.run(
                [sys.executable, str(REPO_ROOT / "veriloop"), "audit-figures", str(bad_fig), "--profile", "ml_venue"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_fig.returncode, 2)
            self.assertIn("FIGURE_AUDIT: BLOCKED", p_fig.stdout)

            draft_p = td_p / "draft.tex"
            draft_p.write_text("Minimal note without required CONSORT items.\n", encoding="utf-8")
            p_chk = subprocess.run(
                [sys.executable, str(REPO_ROOT / "veriloop"), "checklist", "--tex", str(draft_p), "--pack", "consort", "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_chk.returncode, 2)
            self.assertIn("REPORTING_CHECKLIST (consort): BLOCKED", p_chk.stdout)

    def test_border_ink_aspect_qa_sheet_and_figure_forge_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            clean_png = td_p / "clean_margin.png"
            clean_png.write_bytes(_make_png_bytes(240, 220, dpi=300, include_idat=True, border_clipped=False))
            r_clean = audit_figure_file(clean_png, profile="ml_venue")
            self.assertTrue(r_clean["passed"], msg=r_clean["violations"])
            self.assertEqual(r_clean["metadata"]["border_ink"]["clipped_sides"], [])

            clipped_png = td_p / "clipped.png"
            clipped_png.write_bytes(_make_png_bytes(240, 220, dpi=300, include_idat=True, border_clipped=True))
            r_clip = audit_figure_file(clipped_png, profile="ml_venue")
            self.assertFalse(r_clip["passed"])
            self.assertIn("FIGURE_BORDER_CLIPPED", {v["code"] for v in r_clip["violations"]})

            tiny_wide = td_p / "tiny_wide.png"
            tiny_wide.write_bytes(_make_png_bytes(1000, 120, dpi=300))
            r_tw = audit_figure_file(tiny_wide, profile="ml_venue")
            tw_codes = {v["code"] for v in r_tw["violations"]}
            self.assertIn("FIGURE_BAD_ASPECT_RATIO", tw_codes)
            self.assertIn("FIGURE_TOO_SMALL", tw_codes)

            # FigureForge two-stage SVG generation across modes passes figure_audit WCAG + dimensions
            self.assertEqual(len(VISUAL_MODES), 8)
            svg_out = td_p / "fig1_framework.svg"
            ff1 = forge_figure(
                "framework",
                "VeriLoop Evidence-Locked Research Architecture",
                svg_out,
                venue="NeurIPS",
                manifest=_sample_manifest(),
                cache_dir=td_p / "fc",
            )
            self.assertTrue(ff1["passed"], msg=ff1["audit"]["violations"])
            self.assertFalse(ff1["style_card_from_cache"])
            self.assertTrue(svg_out.is_file())

            # Second call hits cached figure style card
            ff2 = forge_figure(
                "framework",
                "VeriLoop Evidence-Locked Research Architecture",
                td_p / "fig1_framework_2.svg",
                venue="NeurIPS",
                manifest=_sample_manifest(),
                cache_dir=td_p / "fc",
            )
            self.assertTrue(ff2["style_card_from_cache"])

            # Render static zero-build QA contact sheet
            qa_html = render_figure_qa_sheet([r_clean, r_clip, ff1["audit"]], td_p / "figure_qa_sheet.html")
            qa_txt = qa_html.read_text(encoding="utf-8")
            self.assertIn("VeriLoop Figure Compliance", qa_txt)
            self.assertIn("FIGURE_BORDER_CLIPPED", qa_txt)
            self.assertIn("<svg", qa_txt)

    def test_unified_bilingual_skill_router_and_external_mounts(self):
        with tempfile.TemporaryDirectory() as td:
            ext_dir = Path(td) / "aers_mock/skills/staggered-did"
            ext_dir.mkdir(parents=True)
            (ext_dir / "SKILL.md").write_text(
                "---\nname: staggered-did\ndescription: Staggered difference-in-differences event study with Callaway-Sant'Anna estimator.\n---\n# DiD\n",
                encoding="utf-8",
            )
            skills = discover_skills(extra_dirs=[Path(td) / "aers_mock/skills"])
            zh_hits = rank_skills("降低中文论文 AIGC 顶刊润色", skills, top_k=3)
            self.assertEqual(zh_hits[0]["qualified_name"], "veriloop::venue-polish")

            did_hits = rank_skills("staggered difference-in-differences event study", skills, top_k=3)
            self.assertEqual(did_hits[0]["name"], "staggered-did")
            self.assertEqual(did_hits[0]["tier"], "external")

            # CLI test
            p_fs = subprocess.run(
                [sys.executable, str(REPO_ROOT / "veriloop"), "find-skill", "citation verification bibtex", "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_fs.returncode, 0, msg=p_fs.stdout + p_fs.stderr)
            payload = json.loads(p_fs.stdout)
            self.assertGreater(payload["count"], 0)
            self.assertTrue(any(r["name"] == "verifiable-gate" for r in payload["results"]))


if __name__ == "__main__":
    unittest.main()
