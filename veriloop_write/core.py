#!/usr/bin/env python3
"""Shared utilities for veriloop_write: config, manifest SHA-256 lock, LLM backend, notifications.

Zero hard external dependencies (stdlib-only; uses PyYAML if available and falls back
to a lightweight built-in YAML subset parser otherwise).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parent
CACHE_DIR = PACKAGE_ROOT / "cache"
STYLE_CARDS_DIR = CACHE_DIR / "style_cards"
DEFAULT_CONFIG_PATH = PACKAGE_ROOT / "config.yaml"

CLAIM_STRENGTH_ORDER = {
    "preliminary_observation": 1,
    "empirical_observation": 1,
    "suggests": 2,
    "correlational": 2,
    "demonstrates_on_tested_benchmarks": 3,
    "empirical_evidence": 3,
    "statistically_significant_improvement": 4,
    "causal_proof": 5,
    "formal_theorem": 5,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if not s or s in ("null", "~", "None"):
        return None
    if s in ("true", "True"):
        return True
    if s in ("false", "False"):
        return False
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in inner.split(",")]
    try:
        if "." in s:
            return float(s)
        return int(s)
    except ValueError:
        return s


def _simple_yaml_load(text: str) -> dict[str, Any]:
    """Minimal indentation-based YAML loader for config.yaml when PyYAML is absent."""
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        raw_line = lines[idx]
        idx += 1
        # Strip inline comments outside quotes
        cleaned = re.sub(r"\s+#.*$", "", raw_line) if '"' not in raw_line and "'" not in raw_line else raw_line
        if not cleaned.strip() or cleaned.strip().startswith("#"):
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        stripped = cleaned.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if stripped.startswith("- "):
            val = _parse_scalar(stripped[2:])
            if isinstance(parent, list):
                parent.append(val)
            continue
        if ":" in stripped:
            key, rest = stripped.split(":", 1)
            key = key.strip()
            rest = rest.strip()
            if rest:
                if isinstance(parent, dict):
                    parent[key] = _parse_scalar(rest)
            else:
                # Peek next non-empty line to decide dict vs list
                next_is_list = False
                for nxt in lines[idx:]:
                    ns = nxt.strip()
                    if not ns or ns.startswith("#"):
                        continue
                    next_is_list = ns.startswith("- ")
                    break
                child: Any = [] if next_is_list else {}
                if isinstance(parent, dict):
                    parent[key] = child
                stack.append((indent, child))
    return root


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = deepcopy(v)
    return out


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    def _read_one(path: Path) -> dict[str, Any]:
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            return json.loads(text)
        try:
            import yaml  # type: ignore

            data = yaml.safe_load(text)
            return data if isinstance(data, dict) else {}
        except ImportError:
            return _simple_yaml_load(text)

    cfg = _read_one(DEFAULT_CONFIG_PATH) if DEFAULT_CONFIG_PATH.is_file() else {}
    if config_path:
        p = Path(config_path)
        if p.is_file():
            cfg = deep_merge(cfg, _read_one(p))
    return cfg


def compute_manifest_sha256(manifest: dict[str, Any]) -> str:
    """Compute canonical SHA-256 digest of a verified_manifest.json payload (excluding manifest_sha256)."""
    payload = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def stamp_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(manifest)
    out["manifest_sha256"] = compute_manifest_sha256(out)
    return out


def verify_manifest_integrity(
    manifest: dict[str, Any],
    *,
    require_passed: bool = True,
    verify_sha256: bool = True,
) -> list[dict[str, Any]]:
    """Fail-closed validation of the VeriLoop G7 -> G8 verified_manifest.json contract."""
    errors: list[dict[str, Any]] = []
    if not isinstance(manifest, dict):
        return [{"code": "MANIFEST_INVALID", "message": "Manifest root must be a JSON object."}]

    gate_status = str(manifest.get("veriloop_gate", "")).upper()
    if require_passed and gate_status != "PASSED":
        errors.append(
            {
                "code": "MANIFEST_GATE_NOT_PASSED",
                "message": f"veriloop_gate must be 'PASSED', got {manifest.get('veriloop_gate')!r}.",
            }
        )

    declared_sha = manifest.get("manifest_sha256")
    if verify_sha256:
        if not declared_sha or not isinstance(declared_sha, str):
            errors.append(
                {
                    "code": "MANIFEST_SHA256_MISSING",
                    "message": "manifest_sha256 is required for fail-closed fact locking.",
                }
            )
        else:
            expected = compute_manifest_sha256(manifest)
            if declared_sha != expected:
                errors.append(
                    {
                        "code": "MANIFEST_SHA256_MISMATCH",
                        "message": f"manifest_sha256 mismatch (declared={declared_sha[:12]}..., expected={expected[:12]}...).",
                    }
                )

    if not isinstance(manifest.get("metrics", []), list):
        errors.append({"code": "MANIFEST_METRICS_INVALID", "message": "metrics must be a list."})
    if not isinstance(manifest.get("claims_allowed", []), list):
        errors.append({"code": "MANIFEST_CLAIMS_INVALID", "message": "claims_allowed must be a list."})
    return errors


def load_manifest(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8"))


METRIC_INPUTS = (
    "paper/bound/provenance_manifest.json", "bound/provenance_manifest.json",
    "artifacts/result.json", "artifacts/results_summary.json", "result.json",
    "paper/bound/manifest.json", "out/metrics.json",
)


def metric_input_hashes(ws: Path) -> dict[str, str]:
    """Include additions and deletions in the comparison at export time."""
    return {name: hashlib.sha256((ws / name).read_bytes()).hexdigest()
            for name in METRIC_INPUTS if (ws / name).is_file()}


def evidence_is_current(ws: Path, claim: dict) -> bool:
    for evidence in claim.get("evidence", []):
        path = ws / evidence["log"]
        if not path.is_file():
            return False
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != evidence.get("sha256"):
            return False
    return bool(claim.get("evidence"))


def export_manifest_from_workspace(
    workspace: str | Path,
    out_path: str | Path | None = None,
    *,
    gate_report_path: str | Path | None = None,
) -> dict[str, Any]:
    """Export a SHA-256-locked verified_manifest.json from a VeriLoop G1-G7 workspace."""
    ws = Path(workspace).resolve()
    candidates = [Path(gate_report_path)] if gate_report_path else [
        ws / "audits/veriloop_gate.json", ws / "out/gate_report.json", ws / "gate_report.json",
    ]
    gate = next((load_manifest(p) for p in candidates if p.is_file()), {})
    claims_file = ws / "claims.json"
    raw = claims_file.read_bytes() if claims_file.is_file() and not claims_file.is_symlink() else b""
    ledger = gate.get("checks", {}).get("claims_ledger", {})
    entries = ledger.get("entries") or {}
    report = Path(gate.get("report") or ws)
    gate_passed = bool(
        gate.get("blocked") is False and raw and report.is_file()
        and gate.get("workspace") == str(ws)
        and gate.get("claims_sha256") == hashlib.sha256(raw).hexdigest()
        and gate.get("report_sha256") == hashlib.sha256(report.read_bytes()).hexdigest()
        and gate.get("metric_inputs") == metric_input_hashes(ws)
        and ledger.get("returncode") == 0 and entries
    )
    if gate_passed and report.suffix.lower() == ".tex":
        from tools.tex_utils import expand_latex_file
        expanded, _, _ = expand_latex_file(report)
        gate_passed = gate.get("manuscript_sha256") == hashlib.sha256(expanded.encode()).hexdigest()[:16]

    from tools import evidence_binding, recompute_gate, source_audit
    binding = gate.get("checks", {}).get("evidence_binding")
    if gate_passed and (binding is not None or evidence_binding.enabled(ws)):
        current, _ = evidence_binding.verify(ws, report)
        gate_passed = current["decision"] == "PASS" and current == binding

    independent = gate.get("checks", {}).get("recompute")
    if gate_passed and (independent is not None or recompute_gate.enabled(ws)):
        fresh = recompute_gate.verify(ws, binding)
        gate_passed = fresh["decision"] == "PASS" and fresh == independent

    sources = gate.get("checks", {}).get("source_audit")
    if gate_passed and (sources is not None or source_audit.enabled(ws)):
        current = source_audit.verify(ws, report)
        gate_passed = current["decision"] == "PASS" and current == sources

    claims_allowed: list[dict[str, Any]] = []
    if gate_passed:
        claims = json.loads(raw)["claims"]
        for cid, cl in claims.items():
            entry = entries.get(cid, {})
            stmt = cl.get("text") or cl.get("statement") or cl.get("claim")
            if cl.get("status") == "supported" and not evidence_is_current(ws, cl):
                claims_allowed.clear()
                break
            if (cl.get("status") == "supported" and entry.get("status") == "supported"
                    and entry.get("flag") == "ok" and entry.get("waived") is False
                    and isinstance(stmt, str) and stmt.strip()):
                claims_allowed.append({
                    "id": cid,
                    "statement": stmt,
                    "max_strength": cl.get("max_strength", "demonstrates_on_tested_benchmarks"),
                    "forbidden_words": cl.get("forbidden_words", ["proves universally", "guarantees"]),
                })
        gate_passed = bool(claims_allowed)

    metrics: list[dict[str, Any]] = []
    # 1. Native VeriLoop paper_bind.py provenance_manifest.json support
    for prov_cand in (ws / "paper/bound/provenance_manifest.json", ws / "bound/provenance_manifest.json"):
        if prov_cand.is_file():
            pdata = json.loads(prov_cand.read_text(encoding="utf-8"))
            summary = pdata.get("summary") if isinstance(pdata, dict) else None
            if isinstance(summary, dict):
                for key, row in sorted(summary.items()):
                    if not isinstance(row, dict) or not isinstance(row.get("mean"), (int, float)):
                        continue
                    mean_v = round(float(row["mean"]), 4)
                    ci_lo = row.get("ci_lo")
                    ci_hi = row.get("ci_hi")
                    ci_pair = (
                        [round(float(ci_lo), 4), round(float(ci_hi), 4)]
                        if isinstance(ci_lo, (int, float)) and isinstance(ci_hi, (int, float))
                        else None
                    )
                    extras: list[float] = []
                    if isinstance(row.get("std"), (int, float)):
                        extras.append(round(float(row["std"]), 4))
                    if isinstance(row.get("n_seeds"), (int, float)):
                        extras.append(float(row["n_seeds"]))
                    if 0.0 <= mean_v <= 1.0:
                        extras.append(round(mean_v * 100.0, 2))
                    metrics.append(
                        {
                            "id": key.replace("::", "_"),
                            "value": mean_v,
                            "unit": "",
                            "ci_95": ci_pair,
                            "p_value": row.get("p_value"),
                            "extra_numbers": extras,
                            "claim_ceiling": "empirical_observation",
                        }
                    )

    # 2. AERS / StatsPAI Step 8.5 empirical/causal result.json bridge
    robustness_checks: list[dict[str, Any]] = []
    for aers_cand in (ws / "artifacts/result.json", ws / "artifacts/results_summary.json", ws / "result.json"):
        if aers_cand.is_file():
            adata = json.loads(aers_cand.read_text(encoding="utf-8"))
            if isinstance(adata, dict) and isinstance(adata.get("estimate"), (int, float)):
                est_name = str(adata.get("estimand") or "main_estimate")
                ci = adata.get("ci95") or adata.get("ci_95")
                ci_pair = (
                    [float(ci[0]), float(ci[1])]
                    if isinstance(ci, list) and len(ci) == 2 and all(isinstance(x, (int, float)) for x in ci)
                    else None
                )
                extras: list[float] = []
                for fld in ("std_error", "se", "n_obs", "nobs", "first_stage_f", "r2"):
                    if isinstance(adata.get(fld), (int, float)):
                        extras.append(float(adata[fld]))
                metrics.append(
                    {
                        "id": re.sub(r"[^a-zA-Z0-9_]+", "_", est_name).strip("_").lower() or "main_estimate",
                        "value": float(adata["estimate"]),
                        "unit": str(adata.get("unit") or ""),
                        "ci_95": ci_pair,
                        "std_error": float(adata["std_error"]) if isinstance(adata.get("std_error"), (int, float)) else None,
                        "n_obs": int(adata["n_obs"]) if isinstance(adata.get("n_obs"), (int, float)) else None,
                        "p_value": float(adata["p_value"]) if isinstance(adata.get("p_value"), (int, float)) else None,
                        "extra_numbers": extras,
                        "claim_ceiling": str(adata.get("claim_ceiling") or "demonstrates_on_tested_benchmarks"),
                    }
                )
                if isinstance(adata.get("robustness_checks"), list):
                    for rc in adata["robustness_checks"]:
                        if isinstance(rc, dict):
                            robustness_checks.append(rc)

    # 3. Generic manifest/metrics JSON fallbacks
    for candidate in (ws / "paper/bound/manifest.json", ws / "out/metrics.json"):
        if candidate.is_file():
            mdata = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(mdata, dict) and isinstance(mdata.get("metrics"), list):
                metrics.extend(mdata["metrics"])
            elif isinstance(mdata, dict):
                for k, v in mdata.items():
                    if isinstance(v, (int, float)):
                        metrics.append(
                            {
                                "id": k,
                                "value": v,
                                "unit": "",
                                "ci_95": None,
                                "p_value": None,
                                "claim_ceiling": "empirical_observation",
                            }
                        )

    figures = sorted(
        str(p.relative_to(ws))
        for p in ws.rglob("*.pdf")
        if "figures" in p.parts or "bound" in p.parts
    )
    tables = sorted(
        str(p.relative_to(ws))
        for p in ws.rglob("*.tex")
        if "tables" in p.parts or "tab" in p.name.lower()
    )

    if gate_passed and gate["metric_inputs"] != metric_input_hashes(ws):
        gate_passed = False
        claims_allowed.clear()

    if gate_passed and binding:
        # Only displayed, verified slots can enter the writing whitelist in binding mode.
        metrics = [
            {"id": key, "value": float(item["display_value"]), "unit": item["display_unit"],
             "claim_ceiling": "empirical_observation", "evidence": item}
            for key, item in binding["metrics"].items()
        ]

    manifest = stamp_manifest(
        {
            "veriloop_gate": "PASSED" if gate_passed else "UNVERIFIED",
            **({"source_audit_sha256": sources["spec_sha256"]} if gate_passed and sources else {}),
            **({"recompute_sha256": independent["spec_sha256"]} if gate_passed and independent else {}),
            **({"evidence_lock_sha256": binding["lock_sha256"]} if gate_passed and binding else {}),
            "exported_utc": utc_now(),
            "workspace": str(ws),
            "metrics": metrics,
            "claims_allowed": claims_allowed,
            "robustness_checks": robustness_checks,
            "figures": figures,
            "tables": tables,
        }
    )
    if out_path:
        op = Path(out_path)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def call_llm_backend(
    prompt: str,
    *,
    provider: str = "deterministic",
    model: str = "default",
    system_prompt: str = "",
    timeout: int = 180,
    cwd: Path | None = None,
) -> str | None:
    """Invoke an optional CLI/API LLM backend. Returns None in deterministic mode or on unavailability."""
    prov = (provider or "deterministic").strip().lower()
    if prov in ("none", "deterministic", "offline"):
        return None

    full_prompt = f"{system_prompt.strip()}\n\n{prompt}" if system_prompt.strip() else prompt

    if prov == "claude-cli":
        if not shutil.which("claude"):
            return None
        cmd = ["claude", "-p", full_prompt, "--output-format", "text"]
        if model and model != "default":
            cmd.extend(["--model", model])
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None

    if prov == "codex-cli":
        if not shutil.which("codex"):
            return None
        cmd = ["codex", "exec", full_prompt]
        if model and model != "default":
            cmd.extend(["-m", model])
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None

    if prov == "gemini-cli":
        if not shutil.which("gemini"):
            return None
        cmd = ["gemini", "-p", full_prompt]
        if model and model != "default":
            cmd.extend(["-m", model])
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None

    if prov == "openai-compat":
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        if not api_key:
            return None
        payload = {
            "model": model if model != "default" else os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [
                *([] if not system_prompt else [{"role": "system", "content": system_prompt}]),
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
        except Exception:
            return None

    return None


def send_notification(
    title: str,
    message: str,
    *,
    ntfy_url: str = "",
    telegram_bot_token: str = "",
    telegram_chat_id: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Best-effort push notification for Orca-Lite / ntfy / Telegram delivery hooks."""
    report: dict[str, Any] = {"title": title, "channels": [], "dry_run": dry_run}
    ntfy = (ntfy_url or os.environ.get("VERILOOP_NTFY_URL", "")).strip()
    tg_tok = (telegram_bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    tg_chat = (telegram_chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")).strip()

    if ntfy:
        if dry_run:
            report["channels"].append({"channel": "ntfy", "status": "dry_run", "target": ntfy})
        else:
            try:
                req = urllib.request.Request(
                    ntfy,
                    data=message.encode("utf-8"),
                    headers={"Title": title},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    report["channels"].append({"channel": "ntfy", "status": f"http_{resp.status}"})
            except Exception as exc:
                report["channels"].append({"channel": "ntfy", "status": f"error:{exc}"})

    if tg_tok and tg_chat:
        if dry_run:
            report["channels"].append({"channel": "telegram", "status": "dry_run", "chat_id": tg_chat})
        else:
            try:
                url = f"https://api.telegram.org/bot{tg_tok}/sendMessage"
                body = json.dumps({"chat_id": tg_chat, "text": f"{title}\n\n{message}"}).encode("utf-8")
                req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    report["channels"].append({"channel": "telegram", "status": f"http_{resp.status}"})
            except Exception as exc:
                report["channels"].append({"channel": "telegram", "status": f"error:{exc}"})

    return report
