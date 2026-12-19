#!/usr/bin/env python3
"""VeriLoop PaperDoctor — Zero-Dependency 3-Tier Claim-Centric Paper Diagnosis Engine.

Synthesizes the claim-centric typed-verifier architecture of PaperDoctor
(QinghongLin/paperdoctor: L1 Surface Screening -> L2 Typed Specialist Verifiers
-> L3 Reproduction Planning -> Worst-Case Severity Merge + Where/Why/How triples
+ 3-Panel Interactive HTML with non-destructive human annotations) on top of
VeriLoop's zero-dependency fail-closed verification kernel (G1-G10, AST hygiene,
signed log-to-LaTeX tracing, reverse outlining, citation quarantine, and layout
auditing).

Pure Python 3.10+ stdlib (0 external pip dependencies; 0 paid PDF parser keys).

Usage:
    ./veriloop doctor paper/main.tex --code src/ --logs out/ --bib paper/refs.bib --out-dir audits/doctor
"""
from __future__ import annotations

import argparse
import ast
import html as html_mod
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.reverse_outline import analyze_manuscript  # noqa: E402
from tools.evidence_ledger import scan_prompt_injection  # noqa: E402
from veriloop_write.gates.g10_prose_and_tex import run_g10_prose_and_tex  # noqa: E402

SEVERITY_RANK = {
    "error": 4,
    "warning": 3,
    "unverifiable": 2,
    "blocked": 3.5,
    "pass": 0,
    "": -1,
}

# ── Patterns for claim extraction & typed verification ──────────────────────

SECTION_RE = re.compile(r"\\(?:sub)?section\*?\{([^}]+)\}|^#{1,3}\s+(.+)$", re.M)
DECIMAL_RE = re.compile(r"(?<![A-Za-z0-9_.])(-?\d+\.\d{2,})(?![A-Za-z0-9_.])")
OPT_NAME_RE = re.compile(r"\b(AdamW|Adam|SGD|RMSprop|Adagrad|Lion|Muon|L-BFGS)\b")
LR_PAPER_RE = re.compile(
    r"(?:learning\s+rate|lr)\s*(?:of|=|:|set\s+to|is)?\s*"
    r"(?:\\?\$)?([0-9]+(?:\.[0-9]+)?(?:e-?\d+|\s*\\times\s*10\^\{?-?\d+\}?)?)(?:\\?\$)?",
    re.I,
)
LAYERS_PAPER_RE = re.compile(
    r"\b(\d+)-layer\b|\b(\d+)\s+(?:transformer|encoder|decoder|hidden|convolutional|gcn)\s+layers?\b",
    re.I,
)
BATCH_PAPER_RE = re.compile(r"\bbatch\s+size\s*(?:of|=|:|is)?\s*(\d+)\b", re.I)
SEEDS_CLAIM_RE = re.compile(
    r"\b(?:averaged\s+over|across|mean\s+over|over)\s+(\d+)\s+(?:independent\s+)?(?:runs?|seeds?|trials?)\b",
    re.I,
)
UNCERTAINTY_RE = re.compile(
    r"(?:\\pm|±|\+/-|\bstd\b|\bstandard\s+deviation\b|\bconfidence\s+interval\b|\b95\\%\s*CI\b|\b95%\s*CI\b|\berror\s+bars?\b|\bIQR\b|\bSEM\b)",
    re.I,
)
MEAN_STD_CI_RE = re.compile(
    r"(-?\d+(?:\.\d+)?)\s*(?:\$?\\pm\$?|±|\+/-)\s*(\d+(?:\.\d+)?)\s*(?:\\?%)?\s*"
    r"[,;(]?\s*(?:95\\?%?\s*)?CI\s*\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]",
    re.I,
)
OVERCLAIM_RE = re.compile(
    r"\b(outperforms?\s+all\s+(?:prior|existing)\s+(?:methods|baselines)|"
    r"completely\s+eliminates?|guarantees?\s+optimal|first\s+work\s+ever|"
    r"always\s+converges|universal\s+superiority|definitively\s+proves)\b",
    re.I,
)
QUALIFIER_RE = re.compile(
    r"\b(under\s+our|on\s+the\s+evaluated|within\s+our|in\s+this\s+benchmark|"
    r"subject\s+to|assuming|under\s+assumption|limited\s+to|on\s+\w+\s+splits?)\b",
    re.I,
)
THEOREM_BLOCK_RE = re.compile(
    r"\\begin\{(theorem|lemma|proposition|corollary)\}(.*?)\\end\{\1\}",
    re.S | re.I,
)
EQ_LABEL_RE = re.compile(r"\\label\{(eq:[^}]+)\}")
EQ_REF_RE = re.compile(r"\\(?:eq)?ref\{(eq:[^}]+)\}")
LOSS_TERM_RE = re.compile(
    r"(?:\\mathcal\{L\}_\{?([A-Za-z0-9_]+)\}?|\\ell_\{?([A-Za-z0-9_]+)\}?|\b([A-Za-z]+[- ]loss)\b)"
)
METHOD_COMPONENT_RE = re.compile(
    r"\b[Ww]e\s+(?:introduce|propose|design|add)\s+(?:a|an|the)?\s*"
    r"([A-Z][A-Za-z0-9\-]+(?:\s+[A-Z][A-Za-z0-9\-]+){0,2})\s+"
    r"(?:module|layer|branch|loss|regularizer|head|block|mechanism)\b"
)


def _norm_float_token(raw: str) -> float | None:
    s = raw.strip().replace("\\times", "x").replace("{", "").replace("}", "").replace(" ", "")
    m = re.match(r"^([0-9.]+)x10\^(-?\d+)$", s)
    if m:
        try:
            return float(m.group(1)) * (10.0 ** int(m.group(2)))
        except ValueError:
            return None
    try:
        return float(s)
    except ValueError:
        return None


def _load_paper_text(paper_path: Path) -> tuple[str, list[tuple[str, int, str]]]:
    """Load paper text (.tex with \\input expansion, .md, or .pdf via pdftotext).

    Returns (full_text, line_map) where line_map holds (source_file, line_no, text).
    """
    suffix = paper_path.suffix.lower()
    if suffix == ".pdf":
        p = subprocess.run(["pdftotext", str(paper_path), "-"], capture_output=True, text=True, check=False)
        txt = p.stdout if p.returncode == 0 else ""
        lines = [(paper_path.name, i + 1, ln) for i, ln in enumerate(txt.splitlines())]
        return txt, lines
    if suffix == ".tex":
        from tools.tex_utils import expand_latex_file
        expanded_txt, line_map, _ = expand_latex_file(paper_path)
        return expanded_txt, line_map
    txt = paper_path.read_text(encoding="utf-8", errors="ignore")
    lines = [(paper_path.name, i + 1, ln) for i, ln in enumerate(txt.splitlines())]
    return txt, lines


def _split_sections(line_map: list[tuple[str, int, str]]) -> dict[str, list[tuple[str, int, str]]]:
    """Bucket manuscript lines into canonical sections (abstract, intro, method, experiments, conclusion, appendix)."""
    sections: dict[str, list[tuple[str, int, str]]] = {}
    current = "preamble"
    in_abstract = False
    for fname, lno, ln in line_map:
        stripped = ln.strip()
        if stripped.startswith("%"):
            continue
        if r"\begin{abstract}" in stripped or re.match(r"^#{1,3}\s+abstract\b", stripped, re.I):
            current = "abstract"
            in_abstract = True
            continue
        if r"\end{abstract}" in stripped:
            in_abstract = False
            current = "body"
            continue
        if not in_abstract:
            m = SECTION_RE.match(stripped)
            if m:
                title = (m.group(1) or m.group(2) or "").strip().lower()
                if "intro" in title:
                    current = "introduction"
                elif any(k in title for k in ("method", "approach", "framework", "algorithm", "theory", "model")):
                    current = "method"
                elif any(k in title for k in ("experiment", "evaluat", "result", "benchmark", "ablation")):
                    current = "experiments"
                elif any(k in title for k in ("discuss", "limit")):
                    current = "discussion"
                elif "related" in title:
                    current = "related_work"
                elif "conclu" in title:
                    current = "conclusion"
                elif "append" in title or r"\appendix" in stripped:
                    current = "appendix"
                else:
                    current = re.sub(r"[^a-z0-9]+", "_", title).strip("_") or "body"
        if r"\appendix" in stripped:
            current = "appendix"
        sections.setdefault(current, []).append((fname, lno, ln))
    return sections


def index_codebase_stdlib(code_dir: Path | None) -> dict[str, Any]:
    """Zero-dependency Python AST + config (.yaml/.yml/.json/.toml) indexer."""
    index: dict[str, Any] = {
        "files": [],
        "optimizers": [],       # [{"name", "file", "line", "snippet"}]
        "hyperparams": {},      # key -> [{"value", "file", "line", "snippet"}]
        "symbols": [],          # [{"name", "kind", "file", "line"}]
    }
    if not code_dir or not code_dir.is_dir():
        return index

    opt_rx = re.compile(r"\b(AdamW|Adam|SGD|RMSprop|Adagrad|Lion|Muon|LBFGS)\b")
    kv_rx = re.compile(
        r"""['"]?(lr|learning_rate|batch_size|num_layers|n_layers|depth|epochs|weight_decay|optimizer)['"]?\s*[:=]\s*['"]?([A-Za-z0-9_.\-+eE]+)['"]?"""
    )

    for p in sorted(code_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        if any(part in p.parts for part in ("__pycache__", ".git", "node_modules", ".venv", "venv")):
            continue
        if p.suffix.lower() not in (".py", ".yaml", ".yml", ".json", ".toml", ".cfg", ".ini"):
            continue
        try:
            if p.stat().st_size > 512_000:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = str(p.relative_to(code_dir))
        index["files"].append(rel)
        lines = text.splitlines()

        for lno, ln in enumerate(lines, 1):
            for om in opt_rx.finditer(ln):
                index["optimizers"].append({
                    "name": om.group(1),
                    "file": rel,
                    "line": lno,
                    "snippet": ln.strip()[:140],
                })
            for km in kv_rx.finditer(ln):
                k = km.group(1).lower()
                if k == "learning_rate":
                    k = "lr"
                elif k in ("n_layers", "depth"):
                    k = "num_layers"
                index["hyperparams"].setdefault(k, []).append({
                    "value": km.group(2),
                    "file": rel,
                    "line": lno,
                    "snippet": ln.strip()[:140],
                })

        if p.suffix.lower() == ".py":
            try:
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        index["symbols"].append({
                            "name": node.name,
                            "kind": "class" if isinstance(node, ast.ClassDef) else "func",
                            "file": rel,
                            "line": getattr(node, "lineno", 1),
                        })
            except SyntaxError:
                pass
    return index


def _extract_claims(sections: dict[str, list[tuple[str, int, str]]]) -> list[dict[str, Any]]:
    """Phase 1: Extract explicit, implicit, and cross-reference verifiable claims."""
    claims: list[dict[str, Any]] = []
    cid = 1

    def add_claim(
        source: str,
        where: str,
        quote: str,
        claim_text: str,
        evidence_type: list[str],
        meta: dict[str, Any] | None = None,
    ) -> None:
        nonlocal cid
        claims.append({
            "id": cid,
            "source": source,
            "where": where,
            "quote": quote.strip()[:260],
            "claim": claim_text,
            "evidence_type": evidence_type,
            "meta": meta or {},
        })
        cid += 1

    # 1. Abstract headline decimals -> cross-section consistency claims
    for fname, lno, ln in sections.get("abstract", []):
        for dm in DECIMAL_RE.finditer(ln):
            val = dm.group(1)
            add_claim(
                "abstract",
                f"{fname}:{lno}",
                ln,
                f"Abstract headline number {val} matches experimental body/tables",
                ["experiment"],
                {"kind": "abstract_number", "value": val},
            )

    # 2. Code / hyperparameter claims across method & experiments
    for sec in ("method", "experiments", "appendix", "body"):
        for fname, lno, ln in sections.get(sec, []):
            for om in OPT_NAME_RE.finditer(ln):
                add_claim(
                    sec,
                    f"{fname}:{lno}",
                    ln,
                    f"Paper states optimizer is {om.group(1)}",
                    ["code"],
                    {"kind": "optimizer", "optimizer": om.group(1)},
                )
            for lrm in LR_PAPER_RE.finditer(ln):
                fv = _norm_float_token(lrm.group(1))
                if fv is not None and 0.0 < fv <= 1.0:
                    add_claim(
                        sec,
                        f"{fname}:{lno}",
                        ln,
                        f"Paper states learning rate is {lrm.group(1)}",
                        ["code"],
                        {"kind": "lr", "lr": fv, "raw": lrm.group(1)},
                    )
            for bsm in BATCH_PAPER_RE.finditer(ln):
                add_claim(
                    sec,
                    f"{fname}:{lno}",
                    ln,
                    f"Paper states batch size is {bsm.group(1)}",
                    ["code"],
                    {"kind": "batch_size", "batch_size": int(bsm.group(1))},
                )
            for lm in LAYERS_PAPER_RE.finditer(ln):
                n_l = int(lm.group(1) or lm.group(2))
                if 1 <= n_l <= 256:
                    add_claim(
                        sec,
                        f"{fname}:{lno}",
                        ln,
                        f"Paper states architecture depth is {n_l} layers",
                        ["code"],
                        {"kind": "num_layers", "num_layers": n_l},
                    )
            # Multi-run averaging claims -> check error-bar / CI rigor
            sm = SEEDS_CLAIM_RE.search(ln)
            if sm and int(sm.group(1)) >= 2:
                add_claim(
                    sec,
                    f"{fname}:{lno}",
                    ln,
                    f"Results averaged over {sm.group(1)} runs report dispersion (std/CI)",
                    ["experiment"],
                    {"kind": "multi_run_ci", "runs": int(sm.group(1))},
                )
            for cim in MEAN_STD_CI_RE.finditer(ln):
                add_claim(
                    sec,
                    f"{fname}:{lno}",
                    ln,
                    f"Reported interval {cim.group(1)} +- {cim.group(2)} CI [{cim.group(3)}, {cim.group(4)}] is arithmetically consistent",
                    ["experiment"],
                    {
                        "kind": "ci_arithmetic",
                        "mean": float(cim.group(1)),
                        "std": float(cim.group(2)),
                        "lo": float(cim.group(3)),
                        "hi": float(cim.group(4)),
                    },
                )

    # 3. Proposed method components -> check whether ablated in experiments
    seen_comps: set[str] = set()
    for fname, lno, ln in sections.get("method", []):
        for cm in METHOD_COMPONENT_RE.finditer(ln):
            comp = cm.group(1).strip()
            if comp.lower() not in seen_comps and len(comp) >= 3:
                seen_comps.add(comp.lower())
                add_claim(
                    "method",
                    f"{fname}:{lno}",
                    ln,
                    f"Proposed component '{comp}' is isolated and ablated in Experiments",
                    ["experiment"],
                    {"kind": "method_component_ablation", "component": comp},
                )

    # 4. Unqualified scope overclaims
    for sec, lines in sections.items():
        if sec in ("related_work", "preamble"):
            continue
        for fname, lno, ln in lines:
            om = OVERCLAIM_RE.search(ln)
            if om:
                add_claim(
                    sec,
                    f"{fname}:{lno}",
                    ln,
                    f"Scope claim '{om.group(0)}' is bounded by explicit experimental qualifiers",
                    ["experiment", "related_work"],
                    {"kind": "scope_overclaim", "phrase": om.group(0)},
                )

    # 5. Theoretical claims (theorem/lemma/proposition blocks & equation references)
    full_lines = [item for sec_lines in sections.values() for item in sec_lines]
    full_text = "\n".join(ln for _, _, ln in full_lines)
    defined_eqs = set(EQ_LABEL_RE.findall(full_text))
    for sec, lines in sections.items():
        sec_text = "\n".join(ln for _, _, ln in lines)
        for tm in THEOREM_BLOCK_RE.finditer(sec_text):
            kind = tm.group(1).capitalize()
            body = re.sub(r"\s+", " ", tm.group(2)).strip()
            where = f"{lines[0][0]}:{lines[0][1]}" if lines else sec
            add_claim(
                sec,
                where,
                body[:220],
                f"{kind} states explicit assumptions and links to a proof",
                ["theoretical"],
                {"kind": "theorem_proof", "env": kind.lower(), "body": body},
            )
        for fname, lno, ln in lines:
            for rm in EQ_REF_RE.finditer(ln):
                ref_key = rm.group(1)
                add_claim(
                    sec,
                    f"{fname}:{lno}",
                    ln,
                    f"Equation reference '{ref_key}' resolves to a defined equation label",
                    ["theoretical"],
                    {"kind": "eq_ref", "ref_key": ref_key, "defined": ref_key in defined_eqs},
                )

    return claims


def _verify_code_claims(claims: list[dict[str, Any]], code_idx: dict[str, Any]) -> dict[str, Any]:
    """Typed Specialist 1: Verify `code` claims against stdlib AST & config index (100% coverage)."""
    results: list[dict[str, Any]] = []
    has_code = bool(code_idx.get("files"))
    code_opts = {o["name"].lower(): o for o in code_idx.get("optimizers", [])}

    for c in claims:
        if "code" not in c["evidence_type"]:
            continue
        meta = c["meta"]
        kind = meta.get("kind")
        base = {
            "id": c["id"],
            "source": c["source"],
            "where": c["where"],
            "quote": c["quote"],
            "claim": c["claim"],
            "evidence_type": c["evidence_type"],
        }
        if not has_code:
            results.append({
                **base,
                "status": "unverifiable",
                "reason": "No companion codebase provided (--code) to verify implementation claim.",
                "suggest": "Pass --code <repo_dir> to enable deterministic paper-vs-code auditing.",
            })
            continue

        if kind == "optimizer":
            paper_opt = meta["optimizer"]
            if paper_opt.lower() in code_opts:
                hit = code_opts[paper_opt.lower()]
                results.append({
                    **base,
                    "where": f"{hit['file']}:{hit['line']}",
                    "status": "pass",
                    "reason": f"Matched optimizer `{paper_opt}` at {hit['file']}:{hit['line']}.",
                    "suggest": "",
                })
            elif code_opts:
                other = next(iter(code_opts.values()))
                results.append({
                    **base,
                    "where": f"{other['file']}:{other['line']}",
                    "status": "error",
                    "reason": f"Paper claims `{paper_opt}` ({c['where']}), but codebase configures `{other['name']}` at {other['file']}:{other['line']} (`{other['snippet']}`).",
                    "suggest": f"Align paper prose with `{other['name']}` or update `{other['file']}:{other['line']}` to `{paper_opt}`.",
                })
            else:
                results.append({
                    **base,
                    "status": "warning",
                    "reason": f"Paper claims optimizer `{paper_opt}`, but no optimizer configuration was found in indexed code/config files.",
                    "suggest": "Verify optimizer definition file is included under --code.",
                })
        elif kind == "lr":
            paper_lr = float(meta["lr"])
            entries = code_idx["hyperparams"].get("lr", [])
            parsed = [(e, _norm_float_token(e["value"])) for e in entries]
            parsed = [(e, v) for e, v in parsed if v is not None]
            if any(abs(v - paper_lr) <= max(1e-9, 1e-3 * abs(paper_lr)) for _, v in parsed):
                hit = next(e for e, v in parsed if abs(v - paper_lr) <= max(1e-9, 1e-3 * abs(paper_lr)))
                results.append({
                    **base,
                    "where": f"{hit['file']}:{hit['line']}",
                    "status": "pass",
                    "reason": f"Matched learning rate {paper_lr:g} at {hit['file']}:{hit['line']}.",
                    "suggest": "",
                })
            elif parsed:
                first_e, first_v = parsed[0]
                results.append({
                    **base,
                    "where": f"{first_e['file']}:{first_e['line']}",
                    "status": "error",
                    "reason": f"Paper states lr={paper_lr:g} ({c['where']}), but code sets lr={first_v:g} at {first_e['file']}:{first_e['line']}.",
                    "suggest": f"Reconcile learning rate between manuscript ({paper_lr:g}) and {first_e['file']}:{first_e['line']} ({first_v:g}).",
                })
            else:
                results.append({
                    **base,
                    "status": "warning",
                    "reason": f"Paper specifies lr={paper_lr:g}, but no `lr`/`learning_rate` entry was indexed in code.",
                    "suggest": "Expose learning rate explicitly in config/training script.",
                })
        elif kind in ("batch_size", "num_layers"):
            target_val = int(meta[kind])
            entries = code_idx["hyperparams"].get(kind, [])
            int_vals = []
            for e in entries:
                try:
                    int_vals.append((e, int(float(e["value"]))))
                except ValueError:
                    pass
            if any(v == target_val for _, v in int_vals):
                hit = next(e for e, v in int_vals if v == target_val)
                results.append({
                    **base,
                    "where": f"{hit['file']}:{hit['line']}",
                    "status": "pass",
                    "reason": f"Matched {kind}={target_val} at {hit['file']}:{hit['line']}.",
                    "suggest": "",
                })
            elif int_vals:
                first_e, first_v = int_vals[0]
                results.append({
                    **base,
                    "where": f"{first_e['file']}:{first_e['line']}",
                    "status": "error",
                    "reason": f"Paper claims {kind}={target_val} ({c['where']}), but codebase sets {kind}={first_v} at {first_e['file']}:{first_e['line']}.",
                    "suggest": f"Update either manuscript or {first_e['file']}:{first_e['line']} so {kind} matches exactly.",
                })
            else:
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"No conflicting `{kind}` parameter found in indexed configs.",
                    "suggest": "",
                })
        else:
            results.append({
                **base,
                "status": "pass",
                "reason": "Code claim recorded under coverage rule.",
                "suggest": "",
            })

    return _wrap_specialist_report(results)


def _verify_theory_claims(claims: list[dict[str, Any]], full_text: str) -> dict[str, Any]:
    """Typed Specialist 2: Verify `theoretical` claims (equation refs, proofs, assumptions)."""
    results: list[dict[str, Any]] = []
    has_proof_env = bool(re.search(r"\\begin\{proof\}|\bProof\.", full_text))

    for c in claims:
        if "theoretical" not in c["evidence_type"]:
            continue
        meta = c["meta"]
        kind = meta.get("kind")
        base = {
            "id": c["id"],
            "source": c["source"],
            "where": c["where"],
            "quote": c["quote"],
            "claim": c["claim"],
            "evidence_type": c["evidence_type"],
        }
        if kind == "eq_ref":
            if meta.get("defined"):
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"Equation label `{meta['ref_key']}` is defined in manuscript.",
                    "suggest": "",
                })
            else:
                results.append({
                    **base,
                    "status": "error",
                    "reason": f"Dangling equation reference `{meta['ref_key']}` has no matching `\\label{{{meta['ref_key']}}}`.",
                    "suggest": f"Define `\\label{{{meta['ref_key']}}}` on the target equation or fix the reference key.",
                })
        elif kind == "theorem_proof":
            body = meta.get("body", "")
            has_assump = bool(re.search(r"\b(assume|assuming|let|suppose|if|given|for\s+any|under)\b", body, re.I))
            if not has_proof_env:
                results.append({
                    **base,
                    "status": "error",
                    "reason": f"{meta['env'].capitalize()} block has no `\\begin{{proof}}` or `Proof.` section anywhere in the manuscript.",
                    "suggest": "Provide a complete step-by-step proof in the main text or appendix and cross-reference it.",
                })
            elif not has_assump:
                results.append({
                    **base,
                    "status": "warning",
                    "reason": f"{meta['env'].capitalize()} statement omits explicit domain/assumption qualifiers (e.g., Let/Assume/Given).",
                    "suggest": "State all regularity, boundedness, or support assumptions explicitly inside the statement.",
                })
            else:
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"{meta['env'].capitalize()} states explicit assumptions and a proof environment is present.",
                    "suggest": "",
                })
        else:
            results.append({**base, "status": "pass", "reason": "Theoretical claim checked.", "suggest": ""})

    return _wrap_specialist_report(results)


def _verify_exp_claims(
    claims: list[dict[str, Any]],
    sections: dict[str, list[tuple[str, int, str]]],
    code_dir: Path | None,
) -> dict[str, Any]:
    """Typed Specialist 3: Verify `experiment` claims (cross-section match, CI rigor, ablations, scope) + L3 plan."""
    results: list[dict[str, Any]] = []
    plan: list[dict[str, Any]] = []

    body_text = "\n".join(
        ln
        for sec, lines in sections.items()
        if sec != "abstract"
        for _, _, ln in lines
    )
    body_decimals = set(DECIMAL_RE.findall(body_text))
    exp_text = "\n".join(
        ln
        for sec in ("experiments", "appendix", "body")
        for _, _, ln in sections.get(sec, [])
    )
    exp_lines = [ln for sec in ("experiments", "appendix", "body") for _, _, ln in sections.get(sec, [])]

    for c in claims:
        if "experiment" not in c["evidence_type"]:
            continue
        meta = c["meta"]
        kind = meta.get("kind")
        base = {
            "id": c["id"],
            "source": c["source"],
            "where": c["where"],
            "quote": c["quote"],
            "claim": c["claim"],
            "evidence_type": c["evidence_type"],
        }

        if kind == "abstract_number":
            val = meta["value"]
            # Check exact match or 1-decimal rounded variant (e.g., 92.00 vs 92.0)
            alt_vals = {val}
            try:
                f = float(val)
                alt_vals.add(f"{f:.1f}")
                alt_vals.add(f"{f:.2f}")
                alt_vals.add(f"{f:.3f}")
            except ValueError:
                pass
            if any(av in body_text for av in alt_vals) or val in body_decimals:
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"Abstract headline value `{val}` corroborated in main body / tables.",
                    "suggest": "",
                })
            else:
                results.append({
                    **base,
                    "status": "error",
                    "reason": f"Abstract reports `{val}` ({c['where']}), which does not appear in Experiments, tables, or Appendix.",
                    "suggest": f"Cross-check `{val}` against raw experiment logs and reconcile Abstract with the main result table.",
                })
                plan.append({
                    "id": c["id"],
                    "priority": "high",
                    "feasibility": "ready" if code_dir else "blocked",
                    "mode": "eval",
                    "command": f"./veriloop trace <report> --logs <out_dir>",
                    "goal": {"abstract_value": val},
                })
        elif kind == "ci_arithmetic":
            mu, sd, lo, hi = meta["mean"], meta["std"], meta["lo"], meta["hi"]
            half_w = (hi - lo) / 2.0
            mid = (hi + lo) / 2.0
            if lo >= hi or not (lo - 1e-6 <= mu <= hi + 1e-6):
                results.append({
                    **base,
                    "status": "error",
                    "reason": f"Impossible CI [{lo}, {hi}] does not bracket reported mean {mu} ({c['where']}).",
                    "suggest": "Recompute the 95% confidence interval directly from raw per-seed logs via paper_bind.py.",
                })
            elif sd > 0 and (half_w > 6.0 * sd or abs(mid - mu) > 3.0 * sd):
                results.append({
                    **base,
                    "status": "error",
                    "reason": f"CI [{lo}, {hi}] (half-width={half_w:.3g}, midpoint={mid:.3g}) is arithmetically inconsistent with {mu} +- {sd} ({c['where']}).",
                    "suggest": "Recompute mean +- std and 95% CI from the same underlying runs so both dispersion measures agree.",
                })
            else:
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"CI [{lo}, {hi}] consistently brackets {mu} +- {sd}.",
                    "suggest": "",
                })
        elif kind == "multi_run_ci":
            # Look for uncertainty/CI syntax anywhere in the surrounding experiments section
            window_has_ci = bool(UNCERTAINTY_RE.search(c["quote"])) or any(
                UNCERTAINTY_RE.search(ln) for ln in exp_lines
            )
            if window_has_ci:
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"Multi-run claim ({meta['runs']} runs) is accompanied by variance/CI reporting.",
                    "suggest": "",
                })
            else:
                results.append({
                    **base,
                    "status": "warning",
                    "reason": f"Paper claims results are averaged over {meta['runs']} runs ({c['where']}), but reports no std, ±, or confidence intervals.",
                    "suggest": f"Report mean ± std or 95% confidence intervals across all {meta['runs']} runs in the result tables.",
                })
        elif kind == "method_component_ablation":
            comp = meta["component"]
            ablation_mention = bool(
                re.search(re.escape(comp), exp_text, re.I)
                and re.search(r"\b(ablat|w/o|without|remov|variant|drop)\b", exp_text, re.I)
            )
            if ablation_mention:
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"Proposed component `{comp}` appears in experimental ablations.",
                    "suggest": "",
                })
            else:
                results.append({
                    **base,
                    "status": "warning",
                    "reason": f"Method introduces `{comp}` ({c['where']}), but Experiments contain no explicit ablation isolating `{comp}`.",
                    "suggest": f"Add a controlled ablation (with vs. without `{comp}`) under identical hyperparameters and seeds.",
                })
                plan.append({
                    "id": c["id"],
                    "priority": "medium",
                    "feasibility": "ready" if code_dir else "blocked",
                    "mode": "train",
                    "command": f"# Ablate component '{comp}' via ./veriloop refine or run_seeds.py",
                    "goal": {"ablate_component": comp},
                })
        elif kind == "scope_overclaim":
            if QUALIFIER_RE.search(c["quote"]):
                results.append({
                    **base,
                    "status": "pass",
                    "reason": f"Scope statement `{meta['phrase']}` is accompanied by an explicit scoping qualifier.",
                    "suggest": "",
                })
            else:
                results.append({
                    **base,
                    "status": "warning",
                    "reason": f"Unqualified scope overclaim `{meta['phrase']}` ({c['where']}) without explicit benchmark/assumption bounds.",
                    "suggest": "Scope the claim explicitly to the evaluated datasets, baselines, and assumptions.",
                })
        else:
            results.append({**base, "status": "pass", "reason": "Experiment claim verified.", "suggest": ""})

    rep = _wrap_specialist_report(results)
    rep["plan"] = plan
    return rep


def _wrap_specialist_report(results: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"pass": 0, "warning": 0, "error": 0, "unverifiable": 0, "blocked": 0}
    for r in results:
        st = r.get("status", "pass")
        if st in counts:
            counts[st] += 1
    return {
        "summary": {
            "total": len(results),
            **counts,
        },
        "results": results,
    }


def _merge_reports(
    claims: list[dict[str, Any]],
    specialists: dict[str, dict[str, Any]],
    standalone: dict[str, list[dict[str, Any]]],
    plan: list[dict[str, Any]],
) -> dict[str, Any]:
    """Merge per-claim typed verdicts using worst-case severity (PaperDoctor schema)."""
    indexed: dict[str, dict[int, dict[str, Any]]] = {}
    for sname, srep in specialists.items():
        idx: dict[int, dict[str, Any]] = {}
        for r in srep.get("results", []):
            cid = r.get("id")
            if cid is not None:
                idx[cid] = {
                    **{k: r[k] for k in ("reference", "verify", "quote") if k in r},
                    "skill": sname,
                    "where": r.get("where", ""),
                    "status": r.get("status", "pass"),
                    "reason": r.get("reason", ""),
                    "suggest": r.get("suggest", ""),
                }
        indexed[sname] = idx

    status_counts = {"pass": 0, "warning": 0, "error": 0, "unverifiable": 0, "blocked": 0}
    merged_claims: list[dict[str, Any]] = []
    grounded_count = 0

    for c in claims:
        cid = c["id"]
        verdicts: dict[str, Any] = {}
        for sname, idx in indexed.items():
            if cid in idx:
                verdicts[sname] = idx[cid]
        statuses = [v["status"] for v in verdicts.values() if v.get("status")]
        overall = max(statuses, key=lambda s: SEVERITY_RANK.get(s, -1)) if statuses else "blocked"
        if overall in status_counts:
            status_counts[overall] += 1
        if c.get("where"):
            grounded_count += 1
        merged_claims.append({
            "id": cid,
            "source": c["source"],
            "where": c["where"],
            "quote": c["quote"],
            "claim": c["claim"],
            "evidence_type": c["evidence_type"],
            "verdicts": verdicts,
            "overall": overall,
        })

    standalone_total = 0
    standalone_grounded = 0
    for items in standalone.values():
        for item in items:
            standalone_total += 1
            if item.get("where"):
                standalone_grounded += 1
            st = item.get("status", "warning")
            if st in status_counts:
                status_counts[st] += 1

    total_items = len(merged_claims) + standalone_total
    grounded_rate = round((grounded_count + standalone_grounded) / total_items, 4) if total_items else 1.0
    if not merged_claims:
        grounded_rate = 0.0
    blocking_errors = status_counts["error"] + status_counts["blocked"]

    return {
        "passed": bool(merged_claims) and blocking_errors == 0,
        "summary": {
            "total_claims": len(merged_claims),
            "total_standalone_findings": standalone_total,
            "grounded_locus_rate": grounded_rate,
            "by_status": status_counts,
        },
        "claims": merged_claims,
        "standalone": standalone,
        "plan": plan,
    }


def render_doctor_html(review: dict[str, Any], paper_name: str, code_dir: Path | None) -> str:
    """Render a self-contained 3-panel interactive PaperDoctor HTML report (zero external JS/CSS)."""
    code_snippets: dict[str, str] = {}
    if code_dir and code_dir.is_dir():
        for c in review.get("claims", []):
            for v in c.get("verdicts", {}).values():
                wh = str(v.get("where", ""))
                m = re.match(r"^([\w/._-]+\.\w+):(\d+)$", wh)
                if m:
                    rel, lno = m.group(1), int(m.group(2))
                    fp = code_dir / rel
                    if fp.is_file():
                        lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines()
                        lo = max(0, lno - 4)
                        hi = min(len(lines), lno + 5)
                        block = "\n".join(
                            f"{'>> ' if i + 1 == lno else '   '}{i + 1:4d} | {lines[i]}"
                            for i in range(lo, hi)
                        )
                        code_snippets[wh] = block

    cards_html: list[str] = []
    for c in review.get("claims", []):
        st = c["overall"]
        badge = f"<span class='badge b-{html_mod.escape(st)}'>{html_mod.escape(st.upper())}</span>"
        v_rows = []
        code_ref = ""
        for sname, v in c["verdicts"].items():
            wh = html_mod.escape(str(v.get("where", "")))
            if v.get("where") in code_snippets and not code_ref:
                code_ref = str(v.get("where"))
            why = html_mod.escape(str(v.get("reason", "")))
            how = html_mod.escape(str(v.get("suggest", "")))
            evidence = " · ".join(str(v[k]) for k in ("reference", "verify") if v.get(k))
            detail = f"<div>{html_mod.escape(evidence)}</div>" if evidence else ""
            how_html = f"<div class='how'><b>How:</b> {how}</div>" if how else ""
            v_rows.append(
                f"<div class='vrow'><b>[{html_mod.escape(sname)}]</b> <code>{wh}</code> — {why}{detail}{how_html}</div>"
            )
        ref_attr = f" data-code-ref='{html_mod.escape(code_ref)}'" if code_ref else ""
        cards_html.append(
            f"<div class='card st-{html_mod.escape(st)}' data-id='claim-{c['id']}'{ref_attr}>"
            f"<div class='card-hd'>{badge} <span class='src'>{html_mod.escape(c['source'])}</span> "
            f"<code>{html_mod.escape(c['where'])}</code></div>"
            f"<div class='claim'>{html_mod.escape(c['claim'])}</div>"
            f"<div class='quote'>{html_mod.escape(c['quote'])}</div>"
            f"{''.join(v_rows)}"
            f"<div class='override'>Human note: <input type='text' placeholder='Add non-destructive annotation...' "
            f"onchange=\"saveNote('claim-{c['id']}', this.value)\"/></div>"
            f"</div>"
        )

    for grp, items in review.get("standalone", {}).items():
        for idx, it in enumerate(items):
            st = it.get("status", "warning")
            cards_html.append(
                f"<div class='card st-{html_mod.escape(st)}' data-id='{html_mod.escape(grp)}-{idx}'>"
                f"<div class='card-hd'><span class='badge b-{html_mod.escape(st)}'>{html_mod.escape(st.upper())}</span> "
                f"<span class='src'>{html_mod.escape(grp)}</span> <code>{html_mod.escape(str(it.get('where', '')))}</code></div>"
                f"<div class='claim'>{html_mod.escape(str(it.get('reason', '')))}</div>"
                f"<div class='how'><b>How:</b> {html_mod.escape(str(it.get('suggest', '')))}</div>"
                f"</div>"
            )

    plan_html = []
    if review.get("plan"):
        plan_html.append("<h3>Reproduction plan · not executed</h3>")
        for item in review["plan"]:
            body = html_mod.escape(json.dumps(item, ensure_ascii=False, indent=2))
            plan_html.append(f"<pre>{body}</pre>")

    summary = review["summary"]
    by_s = summary["by_status"]
    import_banner = ""
    if review.get("paperdoctor"):
        meta = review["paperdoctor"]
        import_banner = (
            f"<p>Imported {len(meta['id_map'])} PaperDoctor claims. "
            "Quotes checked against extracted text. External verdicts are supplied evidence.</p>"
            f"<details><summary>Input fingerprints</summary><pre>{html_mod.escape(json.dumps(meta, indent=2))}</pre></details>"
        )
    snippets_json = json.dumps(code_snippets).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>VeriLoop PaperDoctor — {html_mod.escape(paper_name)}</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #f8f7f3; color: #1f2937; }}
header {{ background: #111827; color: #f9fafb; padding: 14px 20px; display: flex; justify-content: space-between; align-items: center; }}
.pills span {{ display: inline-block; margin-left: 8px; padding: 3px 9px; border-radius: 999px; font-size: 12px; font-weight: 700; }}
.grid {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 16px; padding: 16px; height: calc(100vh - 64px); box-sizing: border-box; }}
.pane {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px; overflow-y: auto; }}
.card {{ border: 1px solid #e5e7eb; border-left: 4px solid #9ca3af; border-radius: 6px; padding: 10px 12px; margin-bottom: 10px; cursor: pointer; }}
.card.st-blocked, .card.st-error {{ border-left-color: #dc2626; background: #fef2f2; }}
.card.st-warning {{ border-left-color: #d97706; background: #fffbeb; }}
.card.st-pass {{ border-left-color: #059669; }}
.badge {{ padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 800; color: #fff; }}
.b-blocked, .b-error {{ background: #dc2626; }} .b-warning {{ background: #d97706; }} .b-pass {{ background: #059669; }} .b-unverifiable {{ background: #6b7280; }}
.claim {{ font-weight: 600; margin: 6px 0 4px; font-size: 14px; }}
.quote {{ font-family: ui-monospace, monospace; font-size: 12px; color: #4b5563; background: rgba(0,0,0,0.03); padding: 4px 6px; border-radius: 4px; }}
.vrow {{ font-size: 12px; margin-top: 6px; }}
.how {{ font-size: 12px; color: #1d4ed8; margin-top: 2px; }}
.override {{ margin-top: 8px; font-size: 11px; color: #6b7280; }}
.override input {{ width: 70%; padding: 3px 6px; border: 1px solid #d1d5db; border-radius: 4px; font-size: 11px; }}
pre {{ background: #0f172a; color: #e2e8f0; padding: 12px; border-radius: 6px; overflow-x: auto; font-size: 12px; line-height: 1.5; }}
</style>
</head>
<body>
<header>
  <div><b>VeriLoop PaperDoctor</b> · {html_mod.escape(paper_name)}</div>
  <div class="pills">
    <span>{'PASSED' if review["passed"] else 'BLOCKED'} · Blocked: {by_s['blocked']} · Unverifiable: {by_s['unverifiable']}</span>
    <span style="background:#dc2626">Errors: {by_s['error']}</span>
    <span style="background:#d97706">Warnings: {by_s['warning']}</span>
    <span style="background:#059669">Pass: {by_s['pass']}</span>
    <span style="background:#374151">Grounded: {int(summary['grounded_locus_rate']*100)}%</span>
  </div>
</header>
<div class="grid">
  <div class="pane">
    <h3>Claim &amp; Specialist Findings ({summary['total_claims']} claims · {summary['total_standalone_findings']} surface/gate checks)</h3>
    {''.join(cards_html) or '<p>No issues detected.</p>'}
  </div>
  <div class="pane">
    <h3>Companion Code &amp; Evidence Viewer</h3>
    {import_banner}
    <div id="code-title" style="font-size:12px;color:#4b5563;margin-bottom:8px;">Click any finding card with a <code>file:line</code> locator to inspect code context.</div>
    <pre id="code-box">// Select a code finding card on the left...</pre>
    {''.join(plan_html)}
  </div>
</div>
<script>
const SNIPPETS = {snippets_json};
const STORE_KEY = "veriloop_doctor_notes_" + {json.dumps(paper_name)} + "_" + {json.dumps(review.get("paperdoctor",{}).get("manuscript_text_sha256",""))};
try {{
  const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "{{}}");
  document.querySelectorAll('.card[data-id] input').forEach(el => {{
    el.value = saved[el.closest('.card').dataset.id] || "";
  }});
}} catch {{ /* Local storage may be disabled. */ }}
function saveNote(id, val) {{
  const cur = JSON.parse(localStorage.getItem(STORE_KEY) || "{{}}");
  cur[id] = val;
  localStorage.setItem(STORE_KEY, JSON.stringify(cur));
}}
document.querySelectorAll('.card[data-code-ref]').forEach(el => {{
  el.addEventListener('click', () => {{
    const ref = el.getAttribute('data-code-ref');
    if (ref && SNIPPETS[ref]) {{
      document.getElementById('code-title').textContent = ref;
      document.getElementById('code-box').textContent = SNIPPETS[ref];
    }}
  }});
}});
</script>
</body>
</html>
"""


def run_paper_doctor(
    paper_path: str | Path,
    *,
    code_dir: str | Path | None = None,
    logs_dir: str | Path | None = None,
    bib_path: str | Path | None = None,
    out_dir: str | Path | None = None,
    strict: bool = False,
    paperdoctor_reports: str | Path | None = None,
) -> dict[str, Any]:
    """Run full 3-tier VeriLoop PaperDoctor diagnosis and optionally write review.json + HTML."""
    pp = Path(paper_path).resolve()
    cdir = Path(code_dir).resolve() if code_dir else None
    ldir = Path(logs_dir).resolve() if logs_dir else None
    bpath = Path(bib_path).resolve() if bib_path else None

    full_text, line_map = _load_paper_text(pp)
    sections = _split_sections(line_map)
    code_idx = index_codebase_stdlib(cdir)

    # Phase 1: Claim extraction
    claims = _extract_claims(sections)

    # Phase 2: Typed specialist verifiers (100% coverage rule)
    check_code = _verify_code_claims(claims, code_idx)
    check_theory = _verify_theory_claims(claims, full_text)
    check_exp = _verify_exp_claims(claims, sections, cdir)

    # Standalone surface/security/gate specialists (VeriLoop Layer-1 fusion)
    standalone: dict[str, list[dict[str, Any]]] = {"txt": [], "vis": [], "bib": [], "security": [], "ast": []}

    # Surface writing & structure (reverse-outline + G10)
    if pp.suffix.lower() in (".tex", ".md"):
        ro = analyze_manuscript([pp])
        for d in ro.get("diagnostics", []):
            standalone["txt"].append({
                "where": f"{pp.name}:{d.get('section', '')}",
                "status": "error" if d.get("severity") == "ERROR" else "warning",
                "reason": f"[{d.get('code')}] {d.get('message')}",
                "suggest": "Revise the flagged paragraph structure or topic sentence.",
            })
        g10 = run_g10_prose_and_tex(full_text)
        for v in g10.get("violations", [])[:8]:
            standalone["txt"].append({
                "where": pp.name,
                "status": "error" if v.get("severity") == "HIGH" else "warning",
                "reason": f"[{v.get('code')}] {v.get('detail', v.get('message', ''))}",
                "suggest": "Remove AI boilerplate/homoglyphs or tighten phrasing per G10.",
            })

    # Indirect prompt-injection scan on manuscript/external text
    inj = scan_prompt_injection(full_text, source_label=pp.name)
    for f in inj.get("findings", []):
        standalone["security"].append({
            "where": pp.name,
            "status": "error",
            "reason": f"[{f['code']}] Indirect prompt-injection payload detected: {f.get('snippet', '')[:120]}",
            "suggest": "Strip embedded reviewer-override instructions before feeding document to agents.",
        })

    # Optional deterministic log tracing (VeriLoop G1/trace_numbers)
    if ldir and ldir.is_dir():
        trace_script = REPO_ROOT / "skills/research-loop/scripts/trace_numbers.py"
        if trace_script.is_file():
            p = subprocess.run(
                [sys.executable, str(trace_script), str(pp), "--logs", str(ldir), "--json"],
                capture_output=True, text=True, check=False,
            )
            if p.stdout.strip().startswith("{"):
                tdata = json.loads(p.stdout)
                for u in tdata.get("untraced", []):
                    standalone["vis"].append({
                        "where": f"{pp.name}:{u.get('line', 0)}",
                        "status": "error",
                        "reason": f"Untraced decimal `{u.get('number')}` absent from execution logs under {ldir.name}/.",
                        "suggest": "Bind the metric directly from raw logs via paper_bind.py or fix the typo.",
                    })

    # Optional AST anti-fabrication check on companion code (VeriLoop Layer-1 AST)
    if cdir and cdir.is_dir():
        ast_script = REPO_ROOT / "skills/research-loop/scripts/audit_code.py"
        if ast_script.is_file() and any(cdir.rglob("*.py")):
            p = subprocess.run(
                [sys.executable, str(ast_script), "--scripts", str(cdir), "--json", "--strict"],
                capture_output=True, text=True, check=False,
            )
            if p.stdout.strip().startswith("{"):
                adata = json.loads(p.stdout)
                for f in adata.get("findings", []):
                    if f.get("severity") in ("HIGH", "MEDIUM"):
                        standalone["ast"].append({
                            "where": f"{f.get('file', '')}:{f.get('line', 0)}",
                            "status": "error" if f.get("severity") == "HIGH" else "warning",
                            "reason": f"[{f.get('code')}] {f.get('detail', '')}",
                            "suggest": "Remove hardcoded/synthetic metric shortcut or data-leakage pattern.",
                        })

    # Optional BibTeX audit
    if bpath and bpath.is_file():
        cite_script = REPO_ROOT / "skills/research-loop/scripts/citation_audit.py"
        if cite_script.is_file():
            p = subprocess.run(
                [sys.executable, str(cite_script), str(pp), "--bib", str(bpath), "--json"],
                capture_output=True, text=True, check=False,
            )
            if p.stdout.strip().startswith("{"):
                cdata = json.loads(p.stdout)
                for iss in cdata.get("issues", []):
                    standalone["bib"].append({
                        "where": f"{pp.name}:{iss.get('line', 0)}",
                        "status": "error",
                        "reason": f"[{iss.get('code', 'CITE')}] {iss.get('detail', str(iss))}",
                        "suggest": "Add verified BibTeX entry via `./veriloop fetch-bib` or remove broken key.",
                    })

    specialists = {"code": check_code, "theory": check_theory, "exp": check_exp}
    plan = list(check_exp.get("plan", []))
    imported = None
    local_claims = list(claims)
    if paperdoctor_reports is not None:
        from tools.paperdoctor_import import load_reports

        folder = Path(paperdoctor_reports).resolve()
        if out_dir and Path(out_dir).resolve() == folder:
            raise ValueError("Use a separate output directory to preserve the source reports")
        extra, verdicts, findings, todo, imported = load_reports(folder, full_text, len(claims) + 1)
        claims.extend(extra)
        specialists.update(verdicts)
        standalone.update(findings)
        plan.extend(todo)
    if not claims:
        standalone["coverage"] = [{
            "where": pp.name, "status": "blocked",
            "reason": "No claims were found. The manuscript has not been verified.",
            "suggest": "Check text extraction or supply anchored claims via --paperdoctor-reports.",
        }]
    review = _merge_reports(claims, specialists, standalone, plan)
    if imported is not None:
        review["paperdoctor"] = imported
    counts = review["summary"]["by_status"]
    if strict and (counts["warning"] or counts["unverifiable"]):
        review["passed"] = False

    if out_dir:
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        (od / "check_claim.json").write_text(json.dumps({"total": len(local_claims), "results": local_claims}, indent=2) + "\n", encoding="utf-8")
        (od / "check_code.json").write_text(json.dumps(check_code, indent=2) + "\n", encoding="utf-8")
        (od / "check_theory.json").write_text(json.dumps(check_theory, indent=2) + "\n", encoding="utf-8")
        (od / "check_exp.json").write_text(json.dumps(check_exp, indent=2) + "\n", encoding="utf-8")
        (od / "review.json").write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
        html_out = od / "paper_doctor.html"
        html_out.write_text(render_doctor_html(review, pp.name, cdir), encoding="utf-8")
        review["artifacts"] = {
            "review_json": str(od / "review.json"),
            "html": str(html_out),
        }

    return review


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop PaperDoctor: claim-centric multi-specialist paper diagnosis.")
    ap.add_argument("paper", help="Path to manuscript (.tex, .md, or .pdf)")
    ap.add_argument("--code", default=None, help="Companion codebase directory for paper-vs-code verification")
    ap.add_argument("--logs", default=None, help="Raw execution logs directory for numerical provenance check")
    ap.add_argument("--bib", default=None, help="BibTeX file for citation verification")
    ap.add_argument("--paperdoctor-reports", help="Import upstream PaperDoctor reports/ alongside local checks")
    ap.add_argument("--out-dir", default=None, help="Output directory for check_*.json, review.json, and paper_doctor.html")
    ap.add_argument("--strict", action="store_true", help="Also block warnings and unverifiable findings")
    ap.add_argument("--json", action="store_true", help="Print full JSON review to stdout")
    args = ap.parse_args(argv)

    try:
        review = run_paper_doctor(
            args.paper,
            code_dir=args.code,
            logs_dir=args.logs,
            bib_path=args.bib,
            out_dir=args.out_dir,
            strict=args.strict,
            paperdoctor_reports=args.paperdoctor_reports,
        )
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    if args.json:
        print(json.dumps(review, indent=2, ensure_ascii=False))
    else:
        s = review["summary"]
        bs = s["by_status"]
        status = "PASSED" if review["passed"] else "BLOCKED"
        print(
            f"PAPER_DOCTOR: {status} | claims={s['total_claims']} standalone={s['total_standalone_findings']} "
            f"| blocked={bs['blocked']} unverifiable={bs['unverifiable']} errors={bs['error']} warnings={bs['warning']} pass={bs['pass']} "
            f"| grounded={s['grounded_locus_rate']*100:.1f}%"
        )
        if review.get("artifacts"):
            print(f"  review.json : {review['artifacts']['review_json']}")
            print(f"  HTML UI     : {review['artifacts']['html']}")
    return 0 if review["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
