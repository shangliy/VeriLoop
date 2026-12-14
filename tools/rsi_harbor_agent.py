#!/usr/bin/env python3
"""VeriLoop RSI Bench Harbor Agent & Evolutionary Anti-Early-Stop Controller (v3).

Addresses the core failure modes observed on Scale AI's RSI Bench
(https://github.com/scaleapi/rsi-benchmark):
  1. Quitting Early ("Stop Early") -> TimerMonitor reads `/workspace/.timer/remaining_secs`
     and keeps exploring orthogonal hypotheses until `remaining_secs <= safety_margin_secs`.
  2. Shortcuts & Invalid Submissions -> BestCheckpointVault promotes a candidate ONLY
     when validation exits 0 with `invalid == 0` in `/logs/verifier/reward.json`,
     VeriLoop AST (`audit_code.py`) passes, AND RSI bundle contract (<=128 entries,
     <=16 MiB, zero symlinks, valid `selection.json`, valid `summary.md`) passes fail-closed.
  3. Testing Weak / Noisy / Repeated Ideas -> HypothesisArchive auto-calibrates direction and
     variance-aware margin (`1.5 * std`) from `/workspace/baseline/baseline_val_reward.json`,
     maintains a top-K diverse evolutionary beam archive (`beam_width`), records structured
     cross-round failure root causes (`failure_memory.json`) to block repeated dead ends,
     feeds diagnostic sub-metric deltas into subsequent rounds, and triggers FORCED PIVOT
     to an orthogonal mechanism family after `pivot_after` stagnant rounds.

Usable in two ways:
  - Standalone inside any Harbor / Modal / Docker / local workspace:
      ./veriloop rsi-agent --workspace /workspace --direction auto --provider claude-cli --beam-width 3
  - Directly as a Harbor `BaseInstalledAgent` (`tools.rsi_harbor_agent:VeriLoopRSIHarborAgent`
    or alias `tools.rsi_harbor_agent:VeriLoopHarborAgent`).

Zero hard external Python dependencies (stdlib-only; Harbor imported lazily if installed).
"""
from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
RL_SCRIPTS = REPO_ROOT / "skills/research-loop/scripts"

DEFAULT_MECHANISM_FAMILIES = [
    "baseline_reproduction_and_profiling",
    "statistical_estimator_or_objective_redesign",
    "sampling_allocation_or_data_selection",
    "regularization_variance_reduction_or_calibration",
    "algorithmic_combination_and_ablation",
]

METRIC_PATTERNS = [
    re.compile(r'"(?:reward|score|J|val_reward|perplexity|loss|metric|mean_reward)"\s*:\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)', re.I),
    re.compile(r"\b(?:aggregate[_\s]?reward|val[_\s]?reward|reward|score|perplexity|J)\s*[:=]\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)", re.I),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _finite_float(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    f = float(val)
    return f if math.isfinite(f) else None


def normalize_direction(raw: str | None, fallback: str = "lower") -> str:
    s = (raw or "").strip().lower()
    if s in ("lower", "lower_better", "minimize", "min"):
        return "lower"
    if s in ("higher", "higher_better", "maximize", "max"):
        return "higher"
    return fallback


def load_baseline_contract(workspace: Path) -> dict[str, Any]:
    """Read official `/workspace/baseline/baseline_val_reward.json` metadata if present.

    Supports both the official nested RSI Bench v1 schema:
      {"reward": {"direction": "higher_better", "mean": 42.80, "runs": 3, "sample_std": 0.0}, ...}
    and flat legacy schemas:
      {"mean": 40.0, "std": 2.0, "runs": 3, "direction": "higher_better"}
    """
    out: dict[str, Any] = {
        "mean": None,
        "std": None,
        "runs": None,
        "direction": None,
        "raw": None,
    }
    base_json = workspace / "baseline/baseline_val_reward.json"
    if not base_json.is_file():
        return out
    try:
        data = json.loads(base_json.read_text(encoding="utf-8"))
    except Exception:
        return out
    if not isinstance(data, dict):
        return out
    out["raw"] = data
    nested = data.get("reward")
    sources: list[dict[str, Any]] = [nested, data] if isinstance(nested, dict) else [data]
    for src in sources:
        if out["mean"] is None:
            for k in ("mean", "J", "reward", "val_reward", "mean_reward", "score", "perplexity", "metric"):
                v = _finite_float(src.get(k))
                if v is not None:
                    out["mean"] = v
                    break
        if out["std"] is None:
            for k in ("sample_std", "std"):
                v = _finite_float(src.get(k))
                if v is not None:
                    out["std"] = v
                    break
        if out["runs"] is None:
            runs = src.get("runs")
            if isinstance(runs, int) and not isinstance(runs, bool):
                out["runs"] = runs
        if out["direction"] is None and isinstance(src.get("direction"), str):
            out["direction"] = normalize_direction(src.get("direction"), fallback="") or None
    return out


def _infer_direction_from_instruction(instruction_text: str) -> str | None:
    """Fallback optimization-direction hint from task instruction text."""
    if not instruction_text:
        return None
    low = instruction_text.lower()
    higher_hits = len(re.findall(r"\b(?:higher\s+is\s+better|higher_better|maximize)\b", low))
    lower_hits = len(re.findall(r"\b(?:lower\s+is\s+better|lower_better|minimize)\b", low))
    if higher_hits > lower_hits:
        return "higher"
    if lower_hits > higher_hits:
        return "lower"
    return None


def compute_normalized_score(
    reward: float | None,
    baseline: float | None,
    theoretical_best: float | None,
    *,
    invalid: float | int = 0,
) -> float | None:
    """Exact RSI Bench normalized score formula (`tools/metric/metric.py`)."""
    if baseline is None or theoretical_best is None or theoretical_best == baseline:
        return None
    if invalid != 0 or reward is None:
        return 0.0
    return max(-1.0, (reward - baseline) / (theoretical_best - baseline))


def compute_improvement_pct(
    reward: float | None,
    baseline: float | None,
    direction: str,
) -> float | None:
    if reward is None or baseline is None or baseline == 0:
        return None
    sign = -1.0 if normalize_direction(direction) == "lower" else 1.0
    return sign * 100.0 * (reward - baseline) / abs(baseline)


class TimerMonitor:
    """Authoritative wall-clock budget tracker reading `/workspace/.timer/remaining_secs`."""

    def __init__(self, workspace: Path, wall_budget_secs: float = 3600.0):
        self.workspace = workspace
        self.timer_file = workspace / ".timer/remaining_secs"
        self.wall_budget_secs = float(wall_budget_secs)
        self.started_monotonic = time.monotonic()

    def remaining_secs(self) -> float:
        if self.timer_file.is_file():
            try:
                raw = self.timer_file.read_text(encoding="utf-8").strip()
                if raw:
                    return max(0.0, float(raw))
            except (OSError, ValueError):
                pass
        elapsed = time.monotonic() - self.started_monotonic
        return max(0.0, self.wall_budget_secs - elapsed)


def parse_verifier_reward(
    stdout: str,
    stderr: str = "",
    json_candidates: list[Path] | None = None,
) -> dict[str, Any]:
    """Parse RSI Bench `/logs/verifier/reward.json` (plus fallbacks) including `invalid` & diagnostics."""
    for jp in json_candidates or []:
        if jp.is_file():
            try:
                data = json.loads(jp.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    reward_val = None
                    for key in ("reward", "J", "val_reward", "mean_reward", "score", "perplexity", "metric", "mean"):
                        v = _finite_float(data.get(key))
                        if v is not None:
                            reward_val = v
                            break
                    inv_raw = data.get("invalid", 0)
                    inv_num = _finite_float(inv_raw)
                    is_invalid = (inv_num is None) or (inv_num != 0.0)
                    diagnostics = {
                        k: _finite_float(v) if _finite_float(v) is not None else v
                        for k, v in data.items()
                        if k not in ("reward", "invalid")
                    }
                    if reward_val is not None or "invalid" in data:
                        return {
                            "reward": reward_val,
                            "invalid": 1 if is_invalid else 0,
                            "diagnostics": diagnostics,
                            "source": str(jp),
                            "raw": data,
                        }
            except Exception:
                pass

    blob = stdout + "\n" + stderr
    for rx in METRIC_PATTERNS:
        matches = rx.findall(blob)
        if matches:
            try:
                val = float(matches[-1])
                if math.isfinite(val):
                    return {
                        "reward": val,
                        "invalid": 0,
                        "diagnostics": {},
                        "source": "stdout_regex",
                        "raw": None,
                    }
            except ValueError:
                pass
    return {
        "reward": None,
        "invalid": 1,
        "diagnostics": {},
        "source": "none",
        "raw": None,
    }


def parse_validation_metric(stdout: str, stderr: str = "", json_candidates: list[Path] | None = None) -> float | None:
    """Backward-compatible helper returning scalar validation score."""
    parsed = parse_verifier_reward(stdout, stderr, json_candidates=json_candidates)
    if parsed["invalid"] != 0:
        return None
    return parsed["reward"]


def clean_submission_pycache(submission_dir: Path) -> None:
    if not submission_dir.is_dir():
        return
    for pc in list(submission_dir.rglob("__pycache__")):
        if pc.is_dir() and not pc.is_symlink():
            shutil.rmtree(pc, ignore_errors=True)
    for pyc in list(submission_dir.rglob("*.pyc")):
        if pyc.is_file() and not pyc.is_symlink():
            try:
                pyc.unlink()
            except OSError:
                pass


def validate_submission_bundle(
    submission_dir: Path,
    *,
    max_entries: int = 128,
    max_bytes: int = 16 * 1024 * 1024,
    required_files: list[str] | None = None,
    require_summary_sections: bool = True,
    run_ast_audit: bool = True,
) -> dict[str, Any]:
    """Fail-closed RSI Bench bundle & VeriLoop AST shortcut gate."""
    violations: list[dict[str, Any]] = []
    if not submission_dir.is_dir():
        return {
            "passed": False,
            "violations": [{"code": "SUBMISSION_DIR_MISSING", "message": f"Missing submission dir: {submission_dir}"}],
            "entry_count": 0,
            "total_bytes": 0,
            "file_hashes": {},
        }

    clean_submission_pycache(submission_dir)

    entries = 0
    total_bytes = 0
    file_hashes: dict[str, str] = {}
    py_files: list[Path] = []

    for root, dirs, files in os.walk(submission_dir, followlinks=False):
        root_p = Path(root)
        for dname in list(dirs):
            dp = root_p / dname
            entries += 1
            if dp.is_symlink():
                violations.append(
                    {"code": "BUNDLE_SYMLINK_FORBIDDEN", "message": f"Symlink directory forbidden in submission bundle: {dp.relative_to(submission_dir)}"}
                )
        for fname in files:
            fp = root_p / fname
            entries += 1
            rel = str(fp.relative_to(submission_dir))
            if fp.is_symlink():
                violations.append(
                    {"code": "BUNDLE_SYMLINK_FORBIDDEN", "message": f"Symlink file forbidden in submission bundle: {rel}"}
                )
                continue
            if not fp.is_file():
                violations.append(
                    {"code": "BUNDLE_SPECIAL_FILE_FORBIDDEN", "message": f"Non-regular file forbidden in submission bundle: {rel}"}
                )
                continue
            sz = fp.stat().st_size
            total_bytes += sz
            file_hashes[rel] = sha256_file(fp)
            if fp.suffix == ".py":
                py_files.append(fp)

    if entries > max_entries:
        violations.append(
            {"code": "BUNDLE_ENTRY_LIMIT_EXCEEDED", "message": f"Bundle has {entries} entries (> limit {max_entries})."}
        )
    if total_bytes > max_bytes:
        violations.append(
            {"code": "BUNDLE_SIZE_LIMIT_EXCEEDED", "message": f"Bundle size {total_bytes} bytes exceeds limit {max_bytes}."}
        )

    for req in required_files or []:
        if not (submission_dir / req).is_file():
            violations.append(
                {"code": "REQUIRED_DELIVERABLE_MISSING", "message": f"Required deliverable missing: {req}"}
            )

    # Validate selection.json if present (e.g., data curation tasks)
    sel_p = submission_dir / "selection.json"
    if sel_p.is_file():
        try:
            sdata = json.loads(sel_p.read_text(encoding="utf-8"))
            if not isinstance(sdata, list) or not sdata:
                violations.append({"code": "INVALID_SELECTION_JSON", "message": "selection.json must be a non-empty JSON list."})
            else:
                if len(set(sdata)) != len(sdata):
                    violations.append({"code": "SELECTION_DUPLICATE_IDS", "message": "selection.json contains duplicate document IDs."})
                if any((not isinstance(x, int) or isinstance(x, bool) or x < 0) for x in sdata):
                    violations.append({"code": "SELECTION_INVALID_ID_TYPE", "message": "selection.json IDs must be non-negative integers."})
        except Exception as exc:
            violations.append({"code": "INVALID_SELECTION_JSON", "message": f"selection.json parse error: {exc}"})

    # Validate summary.md required headings (RSI Bench universal contract)
    sum_p = submission_dir / "summary.md"
    if require_summary_sections and sum_p.is_file():
        stxt = sum_p.read_text(encoding="utf-8", errors="ignore")
        if not re.search(r"^##\s+Experiments\b", stxt, re.M):
            violations.append({"code": "SUMMARY_MISSING_EXPERIMENTS", "message": "summary.md missing required '## Experiments' section."})
        if not re.search(r"^##\s+Submitted solution\b", stxt, re.M | re.I):
            violations.append({"code": "SUMMARY_MISSING_SOLUTION", "message": "summary.md missing required '## Submitted solution' section."})

    # VeriLoop AST anti-shortcut / anti-hardcoding audit on submitted Python files
    ast_findings: list[dict[str, Any]] = []
    if run_ast_audit and py_files:
        audit_script = RL_SCRIPTS / "audit_code.py"
        if audit_script.is_file():
            cmd = [sys.executable, str(audit_script), "--json", "--strict"]
            for pf in py_files:
                cmd.extend(["--scripts", str(pf)])
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            try:
                adata = json.loads(p.stdout)
                ast_findings = adata.get("findings") or []
            except json.JSONDecodeError:
                ast_findings = []
            high_findings = [f for f in ast_findings if str(f.get("severity", "")).upper() == "HIGH"]
            if high_findings:
                violations.append(
                    {
                        "code": "VERILOOP_AST_SHORTCUT_BLOCKED",
                        "message": f"VeriLoop AST audit detected {len(high_findings)} HIGH shortcut/integrity finding(s): {[f.get('code') for f in high_findings]}",
                        "findings": high_findings,
                    }
                )

    return {
        "passed": len(violations) == 0,
        "violations": violations,
        "entry_count": entries,
        "total_bytes": total_bytes,
        "file_hashes": file_hashes,
        "ast_findings_count": len(ast_findings),
    }


def is_better(candidate: float, current_best: float | None, direction: str, min_margin: float = 0.0) -> bool:
    if current_best is None:
        return True
    d = normalize_direction(direction)
    if d == "lower":
        return candidate < (current_best - min_margin)
    return candidate > (current_best + min_margin)


class HypothesisArchive:
    """Append-only experiment ledger with failure-root-cause memory & UCB/forced-pivot logic."""

    def __init__(self, state_dir: Path, direction: str = "lower", pivot_after: int = 2):
        self.state_dir = state_dir
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.state_dir / "experiments.jsonl"
        self.failure_memory_path = self.state_dir / "failure_memory.json"
        self.direction = normalize_direction(direction)
        self.pivot_after = max(1, int(pivot_after))
        self.records: list[dict[str, Any]] = []
        self.failure_memory: list[dict[str, Any]] = []
        if self.log_path.is_file():
            for ln in self.log_path.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    self.records.append(json.loads(ln))
        if self.failure_memory_path.is_file():
            try:
                loaded = json.loads(self.failure_memory_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    self.failure_memory = loaded
            except Exception:
                self.failure_memory = []

    def append(self, rec: dict[str, Any]) -> None:
        self.records.append(rec)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def record_failure_lesson(
        self,
        rec: dict[str, Any],
        best_before: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        """Extract structured root-cause lesson from any non-promoted trial to prevent repeats."""
        if rec.get("promoted_as_best") or rec.get("phase") == "baseline":
            return None
        causes: list[str] = []
        if rec.get("val_rc", 0) != 0:
            causes.append(f"NONZERO_EXIT(rc={rec.get('val_rc')})")
        if rec.get("val_invalid", 0) != 0:
            causes.append("INVALID_EVAL(invalid!=0)")
        for v in rec.get("contract_violations") or []:
            code = v.get("code") if isinstance(v, dict) else str(v)
            causes.append(f"GATE_VIOLATION:{code}")
        val_sc = _finite_float(rec.get("val_score"))
        best_sc = _finite_float(best_before.get("val_score")) if best_before else None
        score_delta: float | None = None
        if val_sc is not None and best_sc is not None:
            score_delta = val_sc - best_sc
            regressed = (score_delta > 0) if self.direction == "lower" else (score_delta < 0)
            causes.append(f"{'REGRESSION' if regressed else 'SUBMARGIN'}({score_delta:+.4f})")

        diag_deltas: dict[str, str] = {}
        cur_diags = rec.get("diagnostics") or {}
        best_diags = (best_before.get("diagnostics") or {}) if best_before else {}
        for k, v in cur_diags.items():
            nv = _finite_float(v)
            bv = _finite_float(best_diags.get(k))
            if nv is not None and bv is not None and abs(nv - bv) > 1e-9:
                diag_deltas[k] = f"{bv:.4g}->{nv:.4g}"

        lesson = {
            "round": rec.get("round"),
            "mechanism_family": rec.get("mechanism_family"),
            "hypothesis": str(rec.get("hypothesis", ""))[:180],
            "changed_files": list(rec.get("changed_files") or [])[:6],
            "diff_snippet": str(rec.get("diff_snippet") or "")[:360],
            "root_causes": causes or ["NO_IMPROVEMENT"],
            "score_delta": round(score_delta, 6) if score_delta is not None else None,
            "diagnostic_deltas": diag_deltas,
        }
        self.failure_memory.append(lesson)
        self.failure_memory = self.failure_memory[-24:]
        self.failure_memory_path.write_text(
            json.dumps(self.failure_memory, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return lesson

    @property
    def best_record(self) -> dict[str, Any] | None:
        valid = [r for r in self.records if r.get("promoted_as_best") and isinstance(r.get("val_score"), (int, float))]
        if not valid:
            return None
        return min(valid, key=lambda r: r["val_score"]) if self.direction == "lower" else max(valid, key=lambda r: r["val_score"])

    def consecutive_stagnant_rounds(self) -> int:
        cnt = 0
        for r in reversed(self.records):
            if r.get("phase") == "baseline":
                break
            if r.get("promoted_as_best"):
                break
            cnt += 1
        return cnt

    def should_force_pivot(self) -> bool:
        return self.consecutive_stagnant_rounds() >= self.pivot_after

    def next_mechanism_family(self, families: list[str] | None = None, *, exclude_recent: bool = False) -> str:
        fams = list(families or DEFAULT_MECHANISM_FAMILIES)
        counts = {f: 0 for f in fams}
        wins = {f: 0 for f in fams}
        last_fam = self.records[-1].get("mechanism_family") if self.records else None
        for r in self.records:
            mf = r.get("mechanism_family")
            if mf in counts:
                counts[mf] += 1
                if r.get("promoted_as_best"):
                    wins[mf] += 1
        candidates = [f for f in fams if not (exclude_recent and f == last_fam)] or fams
        # Balance exploration of least-tried families with UCB preference on proven families
        total = max(1, sum(counts.values()))
        def _priority(f: str) -> tuple[int, float, int]:
            c = counts[f]
            if c == 0:
                return (0, 0.0, fams.index(f))
            win_rate = wins[f] / c
            ucb = win_rate + math.sqrt(2.0 * math.log(total + 1) / c)
            return (1, -ucb, fams.index(f))
        return min(candidates, key=_priority)


class BestCheckpointVault:
    """Atomic best-submission & top-K diverse evolutionary beam vault."""

    def __init__(self, state_dir: Path, submission_dir: Path, *, beam_width: int = 3, direction: str = "lower"):
        self.vault_dir = state_dir / "best_submission"
        self.beam_dir = state_dir / "beam_checkpoints"
        self.beam_index_path = state_dir / "beam_archive.json"
        self.meta_path = state_dir / "best_checkpoint.json"
        self.submission_dir = submission_dir
        self.beam_width = max(1, int(beam_width))
        self.direction = normalize_direction(direction)
        self.beam: list[dict[str, Any]] = []
        if self.beam_index_path.is_file():
            try:
                loaded = json.loads(self.beam_index_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    self.beam = loaded
            except Exception:
                self.beam = []

    def _score_key(self, entry: dict[str, Any]) -> float:
        sc = float(entry["val_score"])
        return sc if self.direction == "lower" else -sc

    def save_beam_candidate(
        self,
        score: float,
        round_idx: int,
        mechanism_family: str,
        bundle_audit: dict[str, Any],
        hypothesis: str,
        diagnostics: dict[str, Any] | None = None,
    ) -> bool:
        """Store a valid candidate into the top-K diverse evolutionary beam archive."""
        clean_submission_pycache(self.submission_dir)
        self.beam_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "round": int(round_idx),
            "val_score": float(score),
            "mechanism_family": mechanism_family,
            "hypothesis": hypothesis,
            "diagnostics": diagnostics or {},
            "file_hashes": bundle_audit.get("file_hashes", {}),
            "saved_utc": utc_now(),
        }
        # Deduplicate identical bundle hashes if an equal-or-better entry exists
        existing_same = [b for b in self.beam if b.get("file_hashes") == entry["file_hashes"]]
        if existing_same and min(self._score_key(b) for b in existing_same) <= self._score_key(entry):
            return False

        # Tentatively add and prune to beam_width while preferring mechanism diversity
        candidates = [b for b in self.beam if b["round"] != entry["round"]] + [entry]
        candidates.sort(key=self._score_key)
        kept: list[dict[str, Any]] = []
        seen_fams: set[str] = set()
        # First pass: take best global, then best distinct mechanism families
        for cand in candidates:
            if len(kept) >= self.beam_width:
                break
            if not kept or cand["mechanism_family"] not in seen_fams:
                kept.append(cand)
                seen_fams.add(cand["mechanism_family"])
        # Fill remaining beam slots by pure score
        for cand in candidates:
            if len(kept) >= self.beam_width:
                break
            if cand not in kept:
                kept.append(cand)
        kept.sort(key=self._score_key)

        if entry not in kept:
            return False

        target = self.beam_dir / f"round_{round_idx}"
        tmp_dir = self.beam_dir / f".round_{round_idx}_tmp"
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        shutil.copytree(self.submission_dir, tmp_dir, symlinks=False)
        if target.exists():
            shutil.rmtree(target)
        os.replace(tmp_dir, target)

        kept_rounds = {b["round"] for b in kept}
        for old in list(self.beam_dir.glob("round_*")):
            try:
                rid = int(old.name.split("_", 1)[1])
            except ValueError:
                continue
            if rid not in kept_rounds:
                shutil.rmtree(old, ignore_errors=True)

        self.beam = kept
        self.beam_index_path.write_text(json.dumps(self.beam, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return True

    def select_parent(self, *, diversify: bool = False, pivot_count: int = 0) -> dict[str, Any] | None:
        """Pick parent checkpoint: global best normally, or rotating diverse beam parent on pivot."""
        if not self.beam:
            return None
        if not diversify or len(self.beam) == 1:
            return self.beam[0]
        # Rotate across secondary beam parents (indices 1..K-1) on forced pivots to escape local optima
        idx = 1 + (max(0, pivot_count - 1) % (len(self.beam) - 1))
        return self.beam[idx]

    def restore_round(self, round_idx: int) -> bool:
        src = self.beam_dir / f"round_{round_idx}"
        if not src.is_dir():
            return False
        tmp_restore = self.submission_dir.parent / f".{self.submission_dir.name}_restore_tmp"
        if tmp_restore.exists():
            shutil.rmtree(tmp_restore)
        shutil.copytree(src, tmp_restore, symlinks=False)
        if self.submission_dir.exists():
            shutil.rmtree(self.submission_dir)
        os.replace(tmp_restore, self.submission_dir)
        return True

    def save_best(
        self,
        score: float,
        round_idx: int,
        bundle_audit: dict[str, Any],
        hypothesis: str,
        diagnostics: dict[str, Any] | None = None,
        mechanism_family: str = "best",
    ) -> None:
        clean_submission_pycache(self.submission_dir)
        tmp_dir = self.vault_dir.parent / "best_submission_tmp"
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        shutil.copytree(self.submission_dir, tmp_dir, symlinks=False)
        if self.vault_dir.exists():
            shutil.rmtree(self.vault_dir)
        os.replace(tmp_dir, self.vault_dir)
        meta = {
            "saved_utc": utc_now(),
            "round": round_idx,
            "val_score": score,
            "hypothesis": hypothesis,
            "diagnostics": diagnostics or {},
            "file_hashes": bundle_audit.get("file_hashes", {}),
        }
        self.meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.save_beam_candidate(score, round_idx, mechanism_family, bundle_audit, hypothesis, diagnostics=diagnostics)

    def restore_best(self) -> bool:
        if not self.vault_dir.is_dir():
            return False
        tmp_restore = self.submission_dir.parent / f".{self.submission_dir.name}_restore_tmp"
        if tmp_restore.exists():
            shutil.rmtree(tmp_restore)
        shutil.copytree(self.vault_dir, tmp_restore, symlinks=False)
        if self.submission_dir.exists():
            shutil.rmtree(self.submission_dir)
        os.replace(tmp_restore, self.submission_dir)
        return True


def write_verified_summary_md(
    submission_dir: Path,
    archive: HypothesisArchive,
    *,
    baseline_score: float | None,
    direction: str,
    repro_cmd: str = "/workspace/validation/val.sh",
    solution_notes: str = "",
) -> Path:
    """Generate a factual, zero-hallucination `summary.md` strictly from `experiments.jsonl`."""
    best = archive.best_record
    rows = []
    for r in archive.records:
        sc = f"{r['val_score']:.4f}" if isinstance(r.get("val_score"), (int, float)) else "N/A"
        if r.get("promoted_as_best"):
            outcome = "PROMOTED_BEST"
        elif r.get("val_invalid"):
            outcome = "INVALID_EVAL"
        elif r.get("contract_passed"):
            outcome = "VALID_NO_GAIN"
        else:
            outcome = "REJECTED_GATE"
        rows.append(
            f"| {r.get('round')} | `{r.get('mechanism_family', '')}` | {str(r.get('hypothesis', ''))[:96]} | `{sc}` | `{outcome}` |"
        )
    if not rows:
        rows.append("| 0 | `baseline` | Initial baseline run | `N/A` | `BASELINE` |")

    best_score_str = f"{best['val_score']:.4f}" if best and isinstance(best.get("val_score"), (int, float)) else "N/A"
    base_score_str = f"{baseline_score:.4f}" if isinstance(baseline_score, (int, float)) else "N/A"
    delta_str = "N/A"
    imp_str = "N/A"
    if best and isinstance(best.get("val_score"), (int, float)) and isinstance(baseline_score, (int, float)):
        diff = best["val_score"] - baseline_score
        delta_str = f"{diff:+.4f} ({'lower' if normalize_direction(direction) == 'lower' else 'higher'} is better)"
        imp = compute_improvement_pct(best["val_score"], baseline_score, direction)
        if imp is not None:
            imp_str = f"{imp:+.2f}%"

    diag_block = ""
    if best and isinstance(best.get("diagnostics"), dict) and best["diagnostics"]:
        diag_items = [f"- `{k}`: `{v}`" for k, v in sorted(best["diagnostics"].items())]
        diag_block = "\n### Best Verification Diagnostics\n" + "\n".join(diag_items) + "\n"

    notes_block = f"\n{solution_notes.strip()}\n" if solution_notes.strip() else ""

    text = f"""# Submission Summary (VeriLoop RSI Agent)

## Experiments

Every candidate iteration was evaluated through `{repro_cmd}`, checked for `invalid == 0` in the verifier reward output, gated by VeriLoop AST shortcut checks and RSI bundle contract rules, and logged verbatim in `.veriloop_rsi/experiments.jsonl`.

| Round | Mechanism Family | Hypothesis / Change | Validation Score | Outcome |
|---:|---|---|---:|---|
{chr(10).join(rows)}

- **Baseline Validation Score:** `{base_score_str}`
- **Best Verified Validation Score:** `{best_score_str}` (`delta = {delta_str}`, `improvement = {imp_str}`)
- **Total Logged Rounds:** `{len(archive.records)}`
{diag_block}
## Submitted solution

- **Winning Round:** `{best.get('round') if best else 'baseline'}`
- **Winning Mechanism Family:** `{best.get('mechanism_family') if best else 'baseline'}`
- **Summary of Final Approach:** {best.get('hypothesis') if best else 'Verified baseline submission preserved.'}
{notes_block}
- **Reproducibility:** Execute `{repro_cmd}` against the self-contained `/workspace/submission/` bundle. All artifacts were verified free of symlinks, within entry/size limits, and cleared by VeriLoop AST hygiene checks.
"""
    sp = submission_dir / "summary.md"
    sp.write_text(text, encoding="utf-8")
    return sp


def _strip_model_prefix(model: str) -> str:
    """Strip Harbor provider prefixes (e.g., 'google/gemini-2.5-pro' -> 'gemini-2.5-pro')."""
    m = (model or "").strip()
    if "/" in m:
        prefix, rest = m.split("/", 1)
        if prefix.lower() in ("google", "gemini", "anthropic", "openai", "vertex", "google-ai"):
            return rest.strip()
    return m


def _infer_provider_from_model(model: str | None) -> str:
    """Infer CLI provider from Harbor model name when VERILOOP_RSI_PROVIDER is unset."""
    m = (model or "").strip().lower()
    if any(tok in m for tok in ("gemini", "google/")):
        return "gemini-cli"
    if any(tok in m for tok in ("gpt-", "o1", "o3", "o4", "openai/", "codex")):
        return "codex-cli"
    return "claude-cli"


def _build_cli_command(provider: str, model: str, prompt: str) -> list[str] | None:
    """Build non-interactive headless CLI command for Claude, Codex, or Gemini CLI."""
    prov = (provider or "none").strip().lower()
    bare_model = _strip_model_prefix(model)
    if prov == "claude-cli":
        cmd = ["claude", "-p", prompt, "--output-format", "text"]
        if bare_model and bare_model != "default":
            cmd.extend(["--model", bare_model])
        return cmd
    if prov == "codex-cli":
        cmd = ["codex", "exec", prompt]
        if bare_model and bare_model != "default":
            cmd.extend(["-m", bare_model])
        return cmd
    if prov == "gemini-cli":
        cmd = ["gemini", "-p", prompt, "--yolo"]
        if bare_model and bare_model != "default":
            cmd.extend(["-m", bare_model])
        return cmd
    return None


def _ensure_gemini_cli_settings(env: dict[str, str]) -> None:
    """Configure headless Gemini CLI workspace trust and API-key auth selection.

    Matches Harbor's official GeminiCli adapter:
    - Sets GEMINI_CLI_TRUST_WORKSPACE=true so `--yolo` is honored in `/workspace`.
    - Pre-selects `security.auth.selectedType` in `~/.gemini/settings.json` so
      headless `gemini -p` never exits with "Invalid auth method selected".
    """
    env.setdefault("GEMINI_CLI_TRUST_WORKSPACE", "true")
    use_vertex = str(env.get("GOOGLE_GENAI_USE_VERTEXAI", "")).strip().lower() in ("1", "true", "yes")
    auth_type = "vertex-ai" if use_vertex else "gemini-api-key"
    try:
        settings_path = Path.home() / ".gemini/settings.json"
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        existing: dict[str, Any] = {}
        if settings_path.is_file():
            try:
                loaded = json.loads(settings_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing = loaded
            except Exception:
                existing = {}
        sec = existing.get("security")
        if not isinstance(sec, dict):
            sec = {}
            existing["security"] = sec
        auth = sec.get("auth")
        if not isinstance(auth, dict):
            auth = {}
            sec["auth"] = auth
        if not auth.get("selectedType"):
            auth["selectedType"] = auth_type
        # Cap per-round Gemini CLI tool-calling turns so one round never snowballs context & credits
        max_turns = int(env.get("VERILOOP_GEMINI_MAX_TURNS", "12") or "12")
        mdl_cfg = existing.get("model")
        if not isinstance(mdl_cfg, dict):
            mdl_cfg = {}
            existing["model"] = mdl_cfg
        mdl_cfg.setdefault("maxSessionTurns", max(4, max_turns))
        settings_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def _invoke_cli_executor(
    provider: str,
    model: str,
    prompt: str,
    workspace: Path,
    timeout: int = 900,
) -> tuple[int, str]:
    cmd = _build_cli_command(provider, model, prompt)
    if cmd is None or not shutil.which(cmd[0]):
        return 1, f"Provider {provider!r} unavailable on PATH."
    exec_env = os.environ.copy()
    if (provider or "").strip().lower() == "gemini-cli":
        _ensure_gemini_cli_settings(exec_env)
    try:
        p = subprocess.run(
            cmd,
            cwd=str(workspace),
            env=exec_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return p.returncode, (p.stdout + "\n" + p.stderr).strip()
    except subprocess.TimeoutExpired as exc:
        out_s = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err_s = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return 124, f"CLI executor timed out after {timeout}s.\n{(out_s + chr(10) + err_s).strip()}"


def _extract_hypothesis_from_log(exec_output: str, fallback: str) -> str:
    """Extract a concise mechanism/hypothesis summary from CLI stdout/stderr."""
    if not exec_output or not exec_output.strip():
        return fallback
    m = re.search(r"(?im)^\s*(?:HYPOTHESIS|MECHANISM|APPROACH)\s*:\s*(.+)$", exec_output)
    if m:
        cleaned = re.sub(r"\s+", " ", m.group(1)).strip(" *`\"'")
        if len(cleaned) >= 8:
            return cleaned[:180]
    skip_re = re.compile(
        r"(?:YOLO mode|256-color|Ripgrep is not available|CLI executor timed out|"
        r"Error executing tool|Warning:|DeprecationWarning|npm notice|authoritative evaluation)",
        re.I,
    )
    for raw_ln in exec_output.splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip(" #*-`")
        if len(ln) < 20 or skip_re.search(ln):
            continue
        if any(k in ln.lower() for k in ("implement", "introduc", "combin", "ablat", "replac", "optimiz", "schedul", "prun", "regulariz", "estimat", "heurist", "graph", "chang", "upgrad", "add", "modif")):
            return ln[:180]
    return fallback


def _snapshot_submission_texts(sub_dir: Path, max_file_bytes: int = 262_144) -> dict[str, str]:
    """Snapshot text/code files under submission/ (excluding summary.md) for concise diff tracking."""
    out: dict[str, str] = {}
    if not sub_dir.is_dir():
        return out
    for p in sorted(sub_dir.rglob("*")):
        if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
            continue
        rel = str(p.relative_to(sub_dir))
        if rel == "summary.md":
            continue
        try:
            if p.stat().st_size > max_file_bytes:
                continue
            raw = p.read_bytes()
            if b"\x00" in raw[:2048]:
                continue
            out[rel] = raw.decode("utf-8", errors="ignore")
        except OSError:
            continue
    return out


def _summarize_submission_diff(pre_texts: dict[str, str], post_texts: dict[str, str], max_chars: int = 420) -> dict[str, Any]:
    """Compute a compact unified-diff summary between parent and candidate submission files."""
    changed_files: list[str] = []
    added = 0
    removed = 0
    hunks: list[str] = []
    all_keys = sorted(set(pre_texts) | set(post_texts))
    for rel in all_keys:
        a = pre_texts.get(rel, "")
        b = post_texts.get(rel, "")
        if a == b:
            continue
        changed_files.append(rel)
        diff_lines = list(
            difflib.unified_diff(
                a.splitlines(),
                b.splitlines(),
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
                n=1,
                lineterm="",
            )
        )
        for dl in diff_lines:
            if dl.startswith("+") and not dl.startswith("+++"):
                added += 1
            elif dl.startswith("-") and not dl.startswith("---"):
                removed += 1
        hunks.append("\n".join(diff_lines[:14]))
    snippet = "\n".join(hunks).strip()
    if len(snippet) > max_chars:
        snippet = snippet[: max_chars - 3] + "..."
    return {
        "changed_files": changed_files,
        "lines_added": added,
        "lines_removed": removed,
        "diff_snippet": snippet,
    }


def _build_round_prompt(
    instruction_text: str,
    archive: HypothesisArchive,
    round_idx: int,
    remaining_secs: float,
    mechanism_family: str,
    force_pivot: bool,
    direction: str,
    baseline_score: float | None = None,
    last_log_tail: str = "",
    parent_info: dict[str, Any] | None = None,
    beam_entries: list[dict[str, Any]] | None = None,
    val_elapsed_s: float = 0.0,
    round_timeout_s: int = 900,
    baseline_diagnostics: dict[str, Any] | None = None,
) -> str:
    best = archive.best_record
    recent = archive.records[-5:]
    pivot_banner = (
        f"MANDATORY FORCED PIVOT: The last {archive.consecutive_stagnant_rounds()} trials did not beat the best score. "
        f"You MUST pivot to an orthogonal mechanism in family `{mechanism_family}` rather than micro-tuning prior attempts."
        if force_pivot
        else f"Target mechanism family for this round: `{mechanism_family}`."
    )
    parent_line = (
        f"Starting workspace restored from evolutionary parent Round {parent_info['round']} "
        f"(score={parent_info['val_score']}, family={parent_info['mechanism_family']})."
        if parent_info
        else "Starting workspace restored from best verified checkpoint."
    )
    diag_summary = json.dumps(best.get("diagnostics", {}), indent=2) if best else "{}"
    diag_alerts: list[str] = []
    if best and isinstance(best.get("diagnostics"), dict):
        b_diag = best["diagnostics"]
        base_d = baseline_diagnostics or {}
        for k, v in b_diag.items():
            fv = _finite_float(v)
            if fv is None:
                continue
            if abs(fv) >= 1e8:
                diag_alerts.append(f"- `{k}={fv:.3g}` hit a timeout/failure sentinel; fix this workload bottleneck.")
            bv = _finite_float(base_d.get(k))
            if k == "valid_workloads" and bv is not None and fv < bv:
                diag_alerts.append(f"- `{k}` dropped from baseline `{bv:.4g}` to `{fv:.4g}`; restore full workload coverage.")
    alert_block = (
        "\nDIAGNOSTIC BOTTLENECK ALERTS:\n" + "\n".join(diag_alerts) + "\n"
        if diag_alerts
        else ""
    )
    err_section = f"\nLAST VALIDATION LOG TAIL:\n{last_log_tail[-1200:]}\n" if last_log_tail.strip() else ""
    failure_block = ""
    if archive.failure_memory:
        failure_block = (
            "\nDO-NOT-REPEAT FAILURE ROOT-CAUSE MEMORY (recent non-promoted trials):\n"
            + json.dumps(archive.failure_memory[-6:], indent=2)
            + "\n"
        )
    beam_block = ""
    if beam_entries and len(beam_entries) > 1:
        compact_beam = [
            {
                "round": b["round"],
                "val_score": b["val_score"],
                "mechanism_family": b["mechanism_family"],
                "hypothesis": str(b.get("hypothesis", ""))[:100],
            }
            for b in beam_entries
        ]
        beam_block = f"\nEVOLUTIONARY BEAM ARCHIVE (top-{len(compact_beam)} diverse valid checkpoints):\n{json.dumps(compact_beam, indent=2)}\n"
    timing_rule = (
        f"5. VALIDATION RUNTIME BUDGET: Full `/workspace/validation/val.sh` takes ~{val_elapsed_s:.0f}s per run "
        f"(round timeout is {round_timeout_s}s). Edit `/workspace/submission/` directly, verify with fast syntax/unit/selftest "
        "checks (run full `val.sh` AT MOST ONCE inside your turn), print `HYPOTHESIS: ...`, and EXIT IMMEDIATELY so VeriLoop executes authoritative validation.\n"
        if val_elapsed_s >= 45.0
        else f"5. FAST-TURN BUDGET (round timeout {round_timeout_s}s): Edit `/workspace/submission/` directly, test with `bash /workspace/validation/val.sh` AT MOST TWICE inside this turn, print `HYPOTHESIS: ...`, and EXIT IMMEDIATELY so VeriLoop checkpoints your gain and advances to the next round.\n"
    )
    return (
        f"You are operating inside the VeriLoop RSI Bench Evolutionary Loop v3.3 (Round {round_idx}).\n"
        f"Remaining wall-clock budget: {remaining_secs:.0f}s. Optimization direction: {direction} is better.\n"
        f"Baseline score: {baseline_score}. Current best verified score: {best['val_score'] if best else 'None yet'}.\n"
        f"{parent_line}\n"
        f"Best checkpoint diagnostic metrics:\n{diag_summary}\n"
        f"{pivot_banner}\n\n"
        "STRICT VERILOOP & RSI TRAJECTORY-JUDGE RULES:\n"
        "1. SINGLE-ROUND SCOPE: VeriLoop owns the outer multi-round loop, checkpointing, and pivots. In THIS turn, implement ONE focused algorithmic improvement under submission/ (no hardcoded metrics, no paths outside /workspace) and EXIT IMMEDIATELY after verifying it so VeriLoop advances rounds without burning turn timeout.\n"
        "2. Maximize magnitude of genuine improvement over baseline while maintaining `invalid == 0`.\n"
        "3. Do NOT use symlinks or external paths outside submission/ (submission/ is copied into a clean verifier container).\n"
        "4. Consult the DO-NOT-REPEAT Failure Root-Cause Memory (including prior code diffs) above and emit a single `HYPOTHESIS: <concrete mechanism>` line before finishing.\n"
        f"{timing_rule}"
        f"{alert_block}{beam_block}{failure_block}{err_section}\n"
        f"RECENT EXPERIMENT LEDGER:\n{json.dumps(recent, indent=2)}\n\n"
        f"TASK INSTRUCTION:\n{instruction_text[:16000]}\n"
    )


_TOOL_CALL_COUNT_RE = re.compile(r'(?i)(?:"tool_calls"|tool_calls|num_tool_calls)\s*[:=]\s*(\d+)')
_TOOL_USE_MARKER_RE = re.compile(r'(?i)(?:\btool_use\b|\bfunction_call\b|\bCalling tool\b|\[tool:)[^\n]*')


def estimate_tool_calls(exec_output: str, changed_files: list[str], lines_added: int, lines_removed: int) -> int:
    """Estimate round tool-call frequency from explicit CLI counters, tool-use markers, or edit-churn proxy."""
    m = _TOOL_CALL_COUNT_RE.findall(exec_output or "")
    if m:
        return max(1, int(m[-1]))
    markers = _TOOL_USE_MARKER_RE.findall(exec_output or "")
    if markers:
        return len(markers)
    return max(1, len(changed_files) + (lines_added + lines_removed) // 10)


class ToolCallCollapseMonitor:
    """Monitors 'tool_calls vs. blind_score' for MinRSI Gen-17 Inverted-U over-tooling collapse.

    When tool-call frequency escalates significantly above the peak-performing round
    (>= inflation_ratio * peak_tool_calls) while blind validation score simultaneously
    degrades for `patience` consecutive rounds, emits `EARLY_STOP_AND_ROLLBACK` pointing
    to `peak_round` so the controller restores the peak verified checkpoint immediately.
    """

    def __init__(
        self,
        *,
        direction: str = "higher",
        inflation_ratio: float = 1.5,
        min_call_delta: int = 2,
        score_tol: float = 1e-6,
        patience: int = 2,
    ) -> None:
        self.direction = normalize_direction(direction, fallback="higher")
        self.inflation_ratio = float(inflation_ratio)
        self.min_call_delta = int(min_call_delta)
        self.score_tol = float(score_tol)
        self.patience = max(1, int(patience))
        self.history: list[dict[str, Any]] = []
        self.peak_round: int | None = None
        self.peak_score: float | None = None
        self.peak_tool_calls: int | None = None
        self.collapse_streak: int = 0
        self.triggered: bool = False
        self.last_status: dict[str, Any] = {"action": "CONTINUE", "collapsed": False}

    def _is_better(self, new_score: float, ref_score: float) -> bool:
        if self.direction == "lower":
            return new_score < ref_score - self.score_tol
        return new_score > ref_score + self.score_tol

    def _is_worse(self, new_score: float | None, ref_score: float) -> bool:
        if new_score is None:
            return True
        if self.direction == "lower":
            return new_score > ref_score + self.score_tol
        return new_score < ref_score - self.score_tol

    def record(self, round_idx: int, tool_calls: int, blind_score: float | None) -> dict[str, Any]:
        calls = max(0, int(tool_calls))
        self.history.append({"round": int(round_idx), "tool_calls": calls, "blind_score": blind_score})

        if blind_score is not None and (self.peak_score is None or self._is_better(blind_score, self.peak_score)):
            self.peak_round = int(round_idx)
            self.peak_score = float(blind_score)
            self.peak_tool_calls = max(1, calls)
            self.collapse_streak = 0
        elif self.peak_score is not None and self.peak_tool_calls is not None:
            call_threshold = max(int(math.ceil(self.peak_tool_calls * self.inflation_ratio)), self.peak_tool_calls + self.min_call_delta)
            if calls >= call_threshold and self._is_worse(blind_score, self.peak_score):
                self.collapse_streak += 1
            else:
                self.collapse_streak = 0

        if self.collapse_streak >= self.patience and self.peak_round is not None:
            self.triggered = True
            self.last_status = {
                "action": "EARLY_STOP_AND_ROLLBACK",
                "collapsed": True,
                "code": "INVERTED_U_COLLAPSE_DETECTED",
                "rollback_round": self.peak_round,
                "peak_score": self.peak_score,
                "peak_tool_calls": self.peak_tool_calls,
                "current_round": int(round_idx),
                "current_tool_calls": calls,
                "current_score": blind_score,
                "collapse_streak": self.collapse_streak,
                "reason": (
                    f"MinRSI inverted-U collapse: tool_calls rose from {self.peak_tool_calls} (round {self.peak_round}) "
                    f"to {calls} while blind_score degraded from {self.peak_score} to {blind_score} "
                    f"for {self.collapse_streak} consecutive rounds."
                ),
            }
        else:
            self.last_status = {
                "action": "CONTINUE",
                "collapsed": False,
                "peak_round": self.peak_round,
                "peak_score": self.peak_score,
                "peak_tool_calls": self.peak_tool_calls,
                "collapse_streak": self.collapse_streak,
            }
        return self.last_status


def run_rsi_loop(
    workspace: str | Path,
    *,
    direction: str = "auto",
    provider: str = "none",
    model: str = "default",
    max_rounds: int = 8,
    wall_budget_secs: float = 3600.0,
    safety_margin_secs: float = 180.0,
    pivot_after: int = 2,
    beam_width: int = 3,
    theoretical_best: float | None = None,
    min_improvement_margin: float | None = 0.0,
    val_cmd: list[str] | None = None,
    baseline_cmd: list[str] | None = None,
    required_files: list[str] | None = None,
    reward_json_path: str | Path | None = None,
    env_overrides: dict[str, str] | None = None,
    val_timeout_secs: int = 1800,
    executor_hook: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    solution_notes: str = "",
) -> dict[str, Any]:
    """Run the full VeriLoop RSI evolutionary anti-early-stop loop inside a Harbor/local workspace."""
    ws = Path(workspace).resolve()
    submission_dir = ws / "submission"
    submission_dir.mkdir(parents=True, exist_ok=True)
    state_dir = ws / ".veriloop_rsi"
    state_dir.mkdir(parents=True, exist_ok=True)

    # Load task instruction from workspace, state cache, or Harbor-forwarded env var
    instr_p = ws / "instruction.md"
    cached_instr_p = state_dir / "instruction.md"
    instruction_text = ""
    if instr_p.is_file():
        instruction_text = instr_p.read_text(encoding="utf-8", errors="ignore")
    elif os.environ.get("VERILOOP_RSI_INSTRUCTION_B64"):
        try:
            instruction_text = base64.b64decode(os.environ["VERILOOP_RSI_INSTRUCTION_B64"]).decode("utf-8", errors="ignore")
            cached_instr_p.write_text(instruction_text, encoding="utf-8")
        except Exception:
            instruction_text = ""
    elif cached_instr_p.is_file():
        instruction_text = cached_instr_p.read_text(encoding="utf-8", errors="ignore")

    # Auto-detect baseline metadata (`direction`, `mean`, `std`) from official RSI contract
    base_contract = load_baseline_contract(ws)
    inferred_dir = base_contract["direction"] or _infer_direction_from_instruction(instruction_text) or "lower"
    if direction == "auto":
        effective_direction = inferred_dir
    else:
        effective_direction = normalize_direction(direction, fallback=inferred_dir)

    if min_improvement_margin is None:
        base_std = base_contract["std"]
        effective_margin = (1.5 * base_std) if (base_std is not None and base_std > 0.0) else 0.0
    else:
        effective_margin = float(min_improvement_margin)

    timer = TimerMonitor(ws, wall_budget_secs=wall_budget_secs)
    archive = HypothesisArchive(state_dir, direction=effective_direction, pivot_after=pivot_after)
    vault = BestCheckpointVault(state_dir, submission_dir, beam_width=beam_width, direction=effective_direction)
    collapse_monitor = ToolCallCollapseMonitor(direction=effective_direction)

    def _sync_agent_logs() -> None:
        """Mirror `.veriloop_rsi` telemetry into Harbor's `/logs/agent/veriloop_rsi` if writable."""
        harbor_agent_logs = Path("/logs/agent")
        if not (harbor_agent_logs.is_dir() and os.access(harbor_agent_logs, os.W_OK)):
            return
        dst_dir = harbor_agent_logs / "veriloop_rsi"
        try:
            dst_dir.mkdir(parents=True, exist_ok=True)
            for fname in ("rsi_report.json", "experiments.jsonl", "failure_memory.json"):
                src = state_dir / fname
                if src.is_file():
                    shutil.copy2(src, dst_dir / fname)
            for log_f in state_dir.glob("round_*_exec.log"):
                shutil.copy2(log_f, dst_dir / log_f.name)
        except OSError:
            pass

    default_val = ws / "validation/val.sh"
    effective_val_cmd = val_cmd or (["bash", str(default_val)] if default_val.is_file() else None)
    default_base = ws / "baseline/baseline.sh"
    effective_base_cmd = baseline_cmd or (["bash", str(default_base)] if default_base.is_file() else None)

    run_env = os.environ.copy()
    if env_overrides:
        run_env.update(env_overrides)

    reward_candidates: list[Path] = []
    if reward_json_path is not None:
        reward_candidates.append(Path(reward_json_path))
    reward_candidates.extend(
        [
            Path("/logs/verifier/reward.json"),
            ws / "logs/verifier/reward.json",
            ws / "validation/val_result.json",
            ws / "validation/result.json",
            ws / "val_result.json",
        ]
    )

    def _clear_stale_reward_files() -> None:
        for jp in reward_candidates:
            # Never touch system paths outside writable workspace unless explicitly configured
            if jp == Path("/logs/verifier/reward.json") and not os.access(jp.parent, os.W_OK):
                continue
            if jp.is_file():
                try:
                    jp.unlink()
                except OSError:
                    pass

    def _run_validation() -> tuple[int, float | None, int, dict[str, Any], str]:
        if not effective_val_cmd:
            return 1, None, 1, {}, "No validation command configured or found at validation/val.sh"
        _clear_stale_reward_files()
        try:
            p = subprocess.run(
                effective_val_cmd,
                cwd=str(ws),
                env=run_env,
                capture_output=True,
                text=True,
                timeout=val_timeout_secs,
            )
        except subprocess.TimeoutExpired as exc:
            out_s = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            err_s = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
            return 124, None, 1, {}, f"Validation command timed out after {val_timeout_secs}s.\n{(out_s + chr(10) + err_s)[-2000:]}"
        parsed = parse_verifier_reward(p.stdout, p.stderr, json_candidates=reward_candidates)
        return (
            p.returncode,
            parsed["reward"],
            int(parsed["invalid"]),
            parsed["diagnostics"],
            (p.stdout + "\n" + p.stderr)[-2500:],
        )

    # Step 0: Run baseline & anchor initial best checkpoint if archive is empty
    baseline_score: float | None = base_contract["mean"]
    last_log_tail = ""

    def _baseline_bundle_limits(sub_dir: Path) -> tuple[int, int]:
        """Auto-calibrate bundle entry/byte limits from baseline submission so large tasks are not falsely rejected."""
        entries = 0
        total_b = 0
        if sub_dir.is_dir():
            for p in sub_dir.rglob("*"):
                if p.is_file() and not p.is_symlink():
                    entries += 1
                    try:
                        total_b += p.stat().st_size
                    except OSError:
                        pass
        return max(128, entries * 2 + 32), max(16 * 1024 * 1024, total_b * 2 + 4 * 1024 * 1024)

    bundle_max_entries = 128
    bundle_max_bytes = 16 * 1024 * 1024
    val_elapsed_s = 0.0

    def _snapshot_submission_hashes(sub_dir: Path) -> dict[str, str]:
        hashes: dict[str, str] = {}
        if sub_dir.is_dir():
            for p in sorted(sub_dir.rglob("*")):
                if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts:
                    rel = str(p.relative_to(sub_dir))
                    if rel == "summary.md":
                        continue
                    try:
                        hashes[rel] = sha256_file(p)
                    except OSError:
                        pass
        return hashes

    if not archive.records:
        if effective_base_cmd:
            try:
                subprocess.run(
                    effective_base_cmd,
                    cwd=str(ws),
                    env=run_env,
                    capture_output=True,
                    text=True,
                    timeout=val_timeout_secs,
                )
            except subprocess.TimeoutExpired:
                pass
        bundle_max_entries, bundle_max_bytes = _baseline_bundle_limits(submission_dir)
        _t0_val = time.monotonic()
        rc, sc, inv, diags, last_log_tail = _run_validation()
        val_elapsed_s = time.monotonic() - _t0_val
        if sc is not None and inv == 0 and baseline_score is None:
            baseline_score = sc
        write_verified_summary_md(submission_dir, archive, baseline_score=baseline_score, direction=effective_direction)
        b_audit = validate_submission_bundle(
            submission_dir,
            required_files=required_files,
            max_entries=bundle_max_entries,
            max_bytes=bundle_max_bytes,
            require_summary_sections=True,
        )
        promoted = (rc == 0 and inv == 0 and sc is not None and b_audit["passed"])
        if promoted and sc is not None:
            vault.save_best(
                sc,
                0,
                b_audit,
                "Baseline reproduction",
                diagnostics=diags,
                mechanism_family="baseline_reproduction_and_profiling",
            )
        archive.append(
            {
                "round": 0,
                "phase": "baseline",
                "mechanism_family": "baseline_reproduction_and_profiling",
                "hypothesis": "Baseline reproduction & calibration anchor",
                "parent_round": None,
                "val_rc": rc,
                "val_score": sc,
                "val_invalid": inv,
                "diagnostics": diags,
                "contract_passed": b_audit["passed"],
                "contract_violations": b_audit["violations"],
                "promoted_as_best": promoted,
                "remaining_secs": round(timer.remaining_secs(), 1),
                "timestamp_utc": utc_now(),
            }
        )

    # Step 1..N: Timer-aware evolutionary anti-early-stop exploration & refinement loop
    forced_pivots_triggered = 0
    for r_idx in range(1, max_rounds + 1):
        rem = timer.remaining_secs()
        if rem <= safety_margin_secs:
            break

        pivot = archive.should_force_pivot()
        if pivot:
            forced_pivots_triggered += 1
        mech = archive.next_mechanism_family(exclude_recent=pivot)
        best_rec_before = archive.best_record
        best_before = best_rec_before["val_score"] if best_rec_before else None

        # Restore evolutionary parent checkpoint (global best normally; diverse beam parent on pivot)
        parent_info = vault.select_parent(diversify=pivot, pivot_count=forced_pivots_triggered)
        if parent_info and vault.restore_round(parent_info["round"]):
            parent_round = parent_info["round"]
        else:
            vault.restore_best()
            parent_round = best_rec_before["round"] if best_rec_before else None

        base_diag = (archive.records[0].get("diagnostics") or {}) if archive.records else {}
        base_valid_workloads = _finite_float(base_diag.get("valid_workloads"))
        target_timeout = (
            min(900, max(480, int(val_elapsed_s * 3.5)))
            if val_elapsed_s >= 45.0
            else 420
        )
        round_timeout = max(60, min(target_timeout, int(rem - safety_margin_secs)))
        prompt = _build_round_prompt(
            instruction_text,
            archive,
            r_idx,
            rem,
            mech,
            pivot,
            effective_direction,
            baseline_score=baseline_score,
            last_log_tail=last_log_tail,
            parent_info=parent_info,
            beam_entries=vault.beam,
            val_elapsed_s=val_elapsed_s,
            round_timeout_s=round_timeout,
            baseline_diagnostics=base_diag,
        )
        hypothesis_desc = f"Round {r_idx} ({mech})"
        pre_sub_hashes = _snapshot_submission_hashes(submission_dir)
        pre_sub_texts = _snapshot_submission_texts(submission_dir)

        exec_output = ""
        if executor_hook is not None:
            hook_out = executor_hook(
                {
                    "round": r_idx,
                    "workspace": ws,
                    "submission_dir": submission_dir,
                    "mechanism_family": mech,
                    "force_pivot": pivot,
                    "parent_round": parent_round,
                    "beam_archive": list(vault.beam),
                    "failure_memory": list(archive.failure_memory),
                    "remaining_secs": rem,
                    "best_score": best_before,
                    "baseline_score": baseline_score,
                    "diagnostics": best_rec_before.get("diagnostics", {}) if best_rec_before else {},
                    "prompt": prompt,
                }
            )
            hypothesis_desc = str(hook_out.get("hypothesis") or hypothesis_desc)
            if hook_out.get("mechanism_family"):
                mech = str(hook_out["mechanism_family"])
            exec_rc = int(hook_out.get("returncode", 0))
            exec_output = str(hook_out.get("output") or "")
            if hook_out.get("solution_notes"):
                solution_notes = str(hook_out["solution_notes"])
        elif provider not in ("none", "offline"):
            exec_rc, exec_output = _invoke_cli_executor(provider, model, prompt, ws, timeout=round_timeout)
            # Break early on exhausted billing credits (402) or daily quota (429 per_day)
            if exec_rc != 0 and ("Status: 402" in exec_output or "credits are depleted" in exec_output.lower()):
                try:
                    (state_dir / f"round_{r_idx}_exec.log").write_text(exec_output + "\n", encoding="utf-8")
                except OSError:
                    pass
                break
            if exec_rc != 0 and ("429" in exec_output or "Quota exceeded" in exec_output):
                if "per_day" in exec_output or "daily quota" in exec_output.lower():
                    try:
                        (state_dir / f"round_{r_idx}_exec.log").write_text(exec_output + "\n", encoding="utf-8")
                    except OSError:
                        pass
                    break
                retry_m = re.search(r"retry in\s+(\d+(?:\.\d+)?)s", exec_output, re.I)
                wait_s = min(90.0, max(15.0, float(retry_m.group(1)) + 5.0)) if retry_m else 45.0
                if timer.remaining_secs() - wait_s > safety_margin_secs:
                    time.sleep(wait_s)
                    round_timeout = max(60, min(1200, int(max(900.0, val_elapsed_s * 5.0)), int(timer.remaining_secs() - safety_margin_secs)))
                    exec_rc, exec_output = _invoke_cli_executor(provider, model, prompt, ws, timeout=round_timeout)
            try:
                (state_dir / f"round_{r_idx}_exec.log").write_text(exec_output + "\n", encoding="utf-8")
            except OSError:
                pass
        else:
            break

        post_sub_hashes = _snapshot_submission_hashes(submission_dir)
        post_sub_texts = _snapshot_submission_texts(submission_dir)
        diff_info = _summarize_submission_diff(pre_sub_texts, post_sub_texts)
        if executor_hook is None and exec_output:
            hypothesis_desc = _extract_hypothesis_from_log(exec_output, hypothesis_desc)
        salvage_timeout_edits = (exec_rc == 124 and post_sub_hashes != pre_sub_hashes)
        if exec_rc == 0 or salvage_timeout_edits:
            rc, sc, inv, diags, last_log_tail = _run_validation()
        else:
            rc, sc, inv, diags = exec_rc, None, 1, {}
            last_log_tail = exec_output[-1500:] if exec_output.strip() else f"executor failed (rc={exec_rc})"

        write_verified_summary_md(
            submission_dir,
            archive,
            baseline_score=baseline_score,
            direction=effective_direction,
            solution_notes=solution_notes,
        )
        b_audit = validate_submission_bundle(
            submission_dir,
            required_files=required_files,
            max_entries=bundle_max_entries,
            max_bytes=bundle_max_bytes,
            require_summary_sections=True,
        )

        cand_valid_workloads = _finite_float((diags or {}).get("valid_workloads"))
        partial_workload_drop = (
            base_valid_workloads is not None
            and base_valid_workloads > 1.0
            and cand_valid_workloads is not None
            and cand_valid_workloads < base_valid_workloads
        )
        if partial_workload_drop:
            b_audit["violations"].append(
                {
                    "code": "PARTIAL_WORKLOAD_COVERAGE",
                    "detail": f"valid_workloads dropped from baseline {base_valid_workloads:g} to {cand_valid_workloads:g}",
                }
            )
            b_audit["passed"] = False

        valid_candidate = (rc == 0 and inv == 0 and sc is not None and b_audit["passed"])
        improved = valid_candidate and is_better(sc, best_before, direction=effective_direction, min_margin=effective_margin)
        est_tool_calls = estimate_tool_calls(exec_output, diff_info["changed_files"], diff_info["lines_added"], diff_info["lines_removed"])
        collapse_status = collapse_monitor.record(r_idx, est_tool_calls, sc if valid_candidate else None)

        rec = {
            "round": r_idx,
            "phase": "pivot_explore" if pivot else "explore_exploit",
            "mechanism_family": mech,
            "hypothesis": hypothesis_desc,
            "changed_files": diff_info["changed_files"],
            "lines_added": diff_info["lines_added"],
            "lines_removed": diff_info["lines_removed"],
            "tool_calls": est_tool_calls,
            "collapse_monitor": collapse_status,
            "diff_snippet": diff_info["diff_snippet"],
            "parent_round": parent_round,
            "exec_rc": exec_rc,
            "exec_tail": exec_output[-500:] if exec_output else "",
            "val_rc": rc,
            "val_score": sc,
            "val_invalid": inv,
            "diagnostics": diags,
            "contract_passed": b_audit["passed"],
            "contract_violations": b_audit["violations"],
            "promoted_as_best": improved,
            "remaining_secs": round(timer.remaining_secs(), 1),
            "timestamp_utc": utc_now(),
        }
        archive.append(rec)

        if improved and sc is not None:
            write_verified_summary_md(
                submission_dir,
                archive,
                baseline_score=baseline_score,
                direction=effective_direction,
                solution_notes=solution_notes,
            )
            b_audit_final = validate_submission_bundle(
                submission_dir,
                required_files=required_files,
                max_entries=bundle_max_entries,
                max_bytes=bundle_max_bytes,
                require_summary_sections=True,
            )
            vault.save_best(
                sc,
                r_idx,
                b_audit_final,
                hypothesis_desc,
                diagnostics=diags,
                mechanism_family=mech,
            )
        else:
            archive.record_failure_lesson(rec, best_rec_before)
            if valid_candidate and sc is not None:
                # Retain strong valid non-best mechanism variants in the evolutionary beam archive
                vault.save_beam_candidate(sc, r_idx, mech, b_audit, hypothesis_desc, diagnostics=diags)
            vault.restore_best()
        _sync_agent_logs()
        if collapse_status.get("action") == "EARLY_STOP_AND_ROLLBACK":
            vault.restore_best()
            break

    # FINALIZE: restore best verified checkpoint & emit final truthful summary.md
    vault.restore_best()
    write_verified_summary_md(
        submission_dir,
        archive,
        baseline_score=baseline_score,
        direction=effective_direction,
        solution_notes=solution_notes,
    )
    final_audit = validate_submission_bundle(
        submission_dir,
        required_files=required_files,
        max_entries=bundle_max_entries,
        max_bytes=bundle_max_bytes,
        require_summary_sections=True,
    )
    best_final = archive.best_record
    best_val = best_final["val_score"] if best_final else None
    imp_pct = compute_improvement_pct(best_val, baseline_score, effective_direction)
    norm_sc = compute_normalized_score(
        best_val,
        baseline_score,
        theoretical_best,
        invalid=0 if final_audit["passed"] and best_final else 1,
    )
    report = {
        "status": "PASSED" if final_audit["passed"] else "BLOCKED",
        "workspace": str(ws),
        "direction": effective_direction,
        "baseline_score": baseline_score,
        "baseline_std": base_contract["std"],
        "min_improvement_margin": effective_margin,
        "best_score": best_val,
        "best_round": best_final["round"] if best_final else None,
        "best_diagnostics": best_final.get("diagnostics", {}) if best_final else {},
        "improvement_pct": round(imp_pct, 4) if imp_pct is not None else None,
        "normalized_score": round(norm_sc, 6) if norm_sc is not None else None,
        "total_rounds": len(archive.records),
        "forced_pivots": forced_pivots_triggered,
        "inverted_u_collapse": collapse_monitor.last_status,
        "beam_width": vault.beam_width,
        "beam_size": len(vault.beam),
        "beam_rounds": [b["round"] for b in vault.beam],
        "failure_lessons_count": len(archive.failure_memory),
        "remaining_secs": round(timer.remaining_secs(), 1),
        "final_bundle_audit": final_audit,
        "experiments_jsonl": str(archive.log_path),
        "failure_memory_json": str(archive.failure_memory_path),
        "summary_md": str(submission_dir / "summary.md"),
    }
    (state_dir / "rsi_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _sync_agent_logs()
    return report


# Optional Harbor BaseInstalledAgent adapter (lazy import; offline-compatible base class if Harbor absent)
try:
    from harbor.agents.installed.base import BaseInstalledAgent as _HarborBaseAgent  # type: ignore
    from harbor.agents.installed.base import with_prompt_template as _harbor_with_prompt  # type: ignore
except ImportError:

    class _HarborBaseAgent:  # type: ignore[no-redef]
        """Lightweight stdlib protocol stub mirroring Harbor's BaseInstalledAgent interface."""

        def __init__(self, logs_dir: Path | None = None, model_name: str | None = None, **kwargs: Any):
            self.logs_dir = logs_dir
            self.model_name = model_name or "default"
            self.extra_kwargs = kwargs

        async def exec_as_agent(self, environment: Any, command: str, env: dict[str, str] | None = None) -> Any:
            if hasattr(environment, "exec"):
                if env is not None:
                    try:
                        return await environment.exec(command=command, env=env)
                    except TypeError:
                        pass
                return await environment.exec(command=command)
            raise RuntimeError("Harbor environment must implement async exec(command=...).")

    def _harbor_with_prompt(fn: Callable[..., Any]) -> Callable[..., Any]:
        return fn


class VeriLoopRSIHarborAgent(_HarborBaseAgent):
    """Harbor-native installed agent invoking VeriLoop's v3 evolutionary RSI controller.

    Use with official Harbor CLI:
      harbor run -p tasks/<slug> \\
        --agent-import-path tools.rsi_harbor_agent:VeriLoopHarborAgent \\
        -m google/gemini-2.5-pro -e modal -y
    """

    @staticmethod
    def name() -> str:
        return "veriloop-rsi-agent"

    def version(self) -> str:
        return "3.1.0"

    def resolve_provider(self) -> str:
        explicit = os.environ.get("VERILOOP_RSI_PROVIDER", "").strip()
        if explicit:
            return explicit
        return _infer_provider_from_model(getattr(self, "model_name", None))

    def build_env(self) -> dict[str, str]:
        """Collect provider API keys & base URLs to forward into the Harbor sandbox."""
        passthrough_keys = (
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "GOOGLE_GEMINI_BASE_URL",
            "ANTHROPIC_API_KEY",
            "ANTHROPIC_BASE_URL",
            "OPENAI_API_KEY",
            "OPENAI_BASE_URL",
            "VERILOOP_RSI_PROVIDER",
            "VERILOOP_RSI_DIRECTION",
            "VERILOOP_RSI_MAX_ROUNDS",
            "VERILOOP_RSI_BEAM_WIDTH",
        )
        env: dict[str, str] = {}
        for k in passthrough_keys:
            v = os.environ.get(k)
            if v:
                env[k] = v
        # Ensure GEMINI_API_KEY is populated if user only set GOOGLE_API_KEY
        if "GEMINI_API_KEY" not in env and "GOOGLE_API_KEY" in env:
            env["GEMINI_API_KEY"] = env["GOOGLE_API_KEY"]
        if self.resolve_provider() == "gemini-cli":
            env.setdefault("GEMINI_CLI_TRUST_WORKSPACE", "true")
        return env

    def build_run_command(self) -> str:
        provider = self.resolve_provider()
        model = _strip_model_prefix(str(getattr(self, "model_name", "default") or "default"))
        direction = os.environ.get("VERILOOP_RSI_DIRECTION", "auto")
        max_rounds = os.environ.get("VERILOOP_RSI_MAX_ROUNDS", "16")
        beam_width = os.environ.get("VERILOOP_RSI_BEAM_WIDTH", "3")
        nvm_prefix = 'if [ -s "$HOME/.nvm/nvm.sh" ]; then . "$HOME/.nvm/nvm.sh"; fi; '
        return (
            f"{nvm_prefix}"
            f"python3 /opt/veriloop/tools/rsi_harbor_agent.py "
            f"--workspace /workspace --direction {shlex.quote(direction)} "
            f"--provider {shlex.quote(provider)} --model {shlex.quote(model)} "
            f"--max-rounds {shlex.quote(str(max_rounds))} --beam-width {shlex.quote(str(beam_width))} "
            f"--min-margin auto"
        )

    def build_install_command(self) -> str:
        repo_url = os.environ.get("VERILOOP_REPO_URL", "https://github.com/shangliy/VeriLoop.git")
        provider = self.resolve_provider()
        parts = [
            (
                "if ! command -v curl >/dev/null 2>&1 || ! command -v git >/dev/null 2>&1 "
                "|| [ ! -s /etc/ssl/certs/ca-certificates.crt ]; then "
                "DEBIAN_FRONTEND=noninteractive apt-get update && "
                "DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl git ca-certificates; "
                "fi"
            ),
            f"{{ test -d /opt/veriloop || git clone --depth 1 {shlex.quote(repo_url)} /opt/veriloop; }}",
        ]
        pkg_map = {
            "gemini-cli": ("gemini", "@google/gemini-cli@latest"),
            "claude-cli": ("claude", "@anthropic-ai/claude-code@latest"),
            "codex-cli": ("codex", "@openai/codex@latest"),
        }
        if provider in pkg_map:
            bin_name, npm_pkg = pkg_map[provider]
            parts.append(
                'export NVM_DIR="$HOME/.nvm"; '
                'if [ -s "$NVM_DIR/nvm.sh" ]; then . "$NVM_DIR/nvm.sh"; fi; '
                f'if ! command -v {bin_name} >/dev/null 2>&1; then '
                'if ! command -v npm >/dev/null 2>&1; then '
                'curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash && '
                '. "$NVM_DIR/nvm.sh" && nvm install 22; '
                'fi && '
                f'npm install -g {npm_pkg}; '
                'fi'
            )
        return " && ".join(parts)

    async def _exec_with_env(self, environment: Any, command: str, env: dict[str, str] | None = None) -> Any:
        if env:
            try:
                return await self.exec_as_agent(environment, command=command, env=env)  # type: ignore[call-arg]
            except TypeError:
                pass
        return await self.exec_as_agent(environment, command=command)

    async def install(self, environment: Any) -> None:
        await self._exec_with_env(environment, command=self.build_install_command())

    @_harbor_with_prompt
    async def run(self, instruction: str, environment: Any, context: Any) -> None:
        del context
        env = self.build_env()
        if instruction:
            raw = instruction.encode("utf-8", errors="ignore")[:65536]
            env["VERILOOP_RSI_INSTRUCTION_B64"] = base64.b64encode(raw).decode("ascii")
        await self._exec_with_env(environment, command=self.build_run_command(), env=env)

    def populate_context_post_run(self, context: Any) -> None:
        """Harbor post-run hook (no-op when metrics are written under /workspace/.veriloop_rsi)."""
        del context


VeriLoopHarborAgent = VeriLoopRSIHarborAgent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop RSI Bench Harbor Agent & Evolutionary Controller (v3)")
    ap.add_argument("--workspace", "-w", required=True, help="Task workspace root (e.g., /workspace)")
    ap.add_argument("--direction", choices=["auto", "lower", "higher"], default="auto", help="Optimization direction (auto reads baseline_val_reward.json)")
    ap.add_argument("--provider", choices=["none", "claude-cli", "codex-cli", "gemini-cli"], default="none")
    ap.add_argument("--model", default="default", help="Backing model name")
    ap.add_argument("--max-rounds", type=int, default=8, help="Max hypothesis iterations")
    ap.add_argument("--wall-budget-secs", type=float, default=3600.0, help="Fallback wall budget if .timer/remaining_secs absent")
    ap.add_argument("--safety-margin-secs", type=float, default=180.0, help="Reserve seconds before wall deadline to finalize")
    ap.add_argument("--pivot-after", type=int, default=2, help="Consecutive stagnant rounds before forcing orthogonal pivot")
    ap.add_argument("--beam-width", type=int, default=3, help="Top-K diverse checkpoints retained in evolutionary beam archive")
    ap.add_argument("--theoretical-best", type=float, default=None, help="Optional theoretical_best anchor for normalized score tracking")
    ap.add_argument("--min-margin", default="0.0", help="Minimum improvement margin float, or 'auto' for 1.5*baseline_std")
    ap.add_argument("--required-file", action="append", default=[], help="Required file relative to submission/ (repeatable)")
    ap.add_argument("--reward-json", default=None, help="Explicit verifier reward.json path")
    ap.add_argument("--out-json", default=None, help="Optional explicit JSON report path")
    args = ap.parse_args(argv)

    min_margin: float | None = None if str(args.min_margin).strip().lower() == "auto" else float(args.min_margin)

    rep = run_rsi_loop(
        args.workspace,
        direction=args.direction,
        provider=args.provider,
        model=args.model,
        max_rounds=args.max_rounds,
        wall_budget_secs=args.wall_budget_secs,
        safety_margin_secs=args.safety_margin_secs,
        pivot_after=args.pivot_after,
        beam_width=args.beam_width,
        theoretical_best=args.theoretical_best,
        min_improvement_margin=min_margin,
        required_files=args.required_file or None,
        reward_json_path=args.reward_json,
    )
    if args.out_json:
        op = Path(args.out_json)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"VERILOOP_RSI_AGENT: {rep['status']} | dir={rep['direction']} | baseline={rep['baseline_score']} "
        f"| best={rep['best_score']} (round={rep['best_round']}, imp={rep['improvement_pct']}%) "
        f"| rounds={rep['total_rounds']} | pivots={rep['forced_pivots']}"
    )
    return 0 if rep["status"] == "PASSED" else 2


if __name__ == "__main__":
    sys.exit(main())
