"""Stage 1.5 Diverge-Kill-Redesign Ideation Tournament Engine for VeriLoop.

Fixes the 'single-shot Frankenstein reassembly' ceiling (3.67/10 across 7 single-pass pitches) by
enforcing a deterministic pre-commit adversarial tournament BEFORE any candidate reaches the final
clean cold-start 3-model Area Chair panel:

  1. Diverge: require >= 4 genuinely distinct candidate seeds (different structural bottlenecks/axes).
  2. 4-Axis Adversarial Kill-Switch:
       - ANTI_FRANKENSTEIN_COMBO : rejects `Existing Method A + Method B + Calibrator C` reassembly.
       - CROSS_FIELD_SCOOP_KILL  : rejects candidates with scoop_risk_pct >= max_scoop_risk (default 50).
       - TRIVIAL_BASELINE_KILL   : rejects candidates that lack a provable/sharp separation from a
                                   1-line trivial baseline (scalar bias, calibrated stacking, dense rerank).
       - ALGEBRAIC_DEGENERACY    : rejects candidates with an unresolved cancellation/sign/norm bug.
  3. Survive & Deep-Redesign: keeps ONLY the top surviving seed (killing >= 75% of drafts) and logs
     iterative same-idea redesign rounds (`v1 -> v2 -> ...`) in a SHA-256-sealed `tournament_receipt.json`
     before handoff to a completely fresh, zero-history cold-start 3-model panel.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any


_FRANKENSTEIN_RE = re.compile(
    r"\b(?:combine|combining|bolting|plug-and-play|hybrid\s+of|on\s+top\s+of|plus\s+a\s+lightweight|"
    r"two-stage\s+fusion|moment-matched|calibrated\s+stacking|auxiliary\s+module)\b",
    re.I,
)


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def evaluate_candidate(
    cand: dict[str, Any],
    *,
    max_scoop_risk: int = 50,
    min_novelty_est: float = 5.5,
) -> dict[str, Any]:
    """Deterministically audit one tournament seed on the 4 adversarial kill axes."""
    cid = str(cand.get("id") or "").strip()
    title = str(cand.get("title") or "").strip()
    if not cid or not title:
        raise ValueError("Each tournament candidate requires non-empty `id` and `title`.")

    core_eq = str(cand.get("single_core_principle") or "").strip()
    trivial_base = str(cand.get("strongest_trivial_baseline") or "").strip()
    why_trivial_fails = str(cand.get("why_trivial_baseline_provably_fails") or "").strip()
    alg_audit = str(cand.get("algebraic_stress_test") or "").strip()
    nearest_prior = str(cand.get("nearest_classic_and_2025_2026_prior") or "").strip()
    component_count = int(cand.get("new_component_count") or 1)
    scoop_risk = int(cand.get("scoop_risk_pct") if cand.get("scoop_risk_pct") is not None else 100)
    beatable = bool(cand.get("beatable_by_trivial_baseline", False))
    alg_flaw = bool(cand.get("unresolved_algebraic_flaw", False))
    is_reassembly = bool(cand.get("is_reassembly_combo", False))
    novelty_est = float(cand.get("redteam_novelty_est") or 0.0)
    soundness_est = float(cand.get("redteam_soundness_est") or 0.0)
    significance_est = float(cand.get("redteam_significance_est") or 0.0)

    kill_reasons: list[dict[str, str]] = []

    # Axis 1: Anti-Frankenstein / Single-Core Irreducibility
    if is_reassembly or component_count > 1 or _FRANKENSTEIN_RE.search(core_eq):
        kill_reasons.append(
            {
                "code": "ANTI_FRANKENSTEIN_COMBO",
                "detail": (
                    f"Candidate uses {component_count} coupled components or reassembly phrasing; "
                    "top-venue seeds must reduce to ONE irreducible mechanism/principle."
                ),
            }
        )
    if len(core_eq.split()) < 6:
        kill_reasons.append(
            {
                "code": "VAGUE_CORE_PRINCIPLE",
                "detail": "Missing concrete `single_core_principle` (>= 6 words).",
            }
        )

    # Axis 2: Cross-Field + 2025-2026 Scoop Risk
    if scoop_risk >= max_scoop_risk:
        kill_reasons.append(
            {
                "code": "CROSS_FIELD_SCOOP_KILL",
                "detail": f"Estimated scoop_risk_pct={scoop_risk}% >= threshold {max_scoop_risk}% (nearest: {nearest_prior[:120]}).",
            }
        )

    # Axis 3: 1-Line Trivial Baseline Separation
    if beatable or len(trivial_base.split()) < 3 or len(why_trivial_fails.split()) < 8:
        kill_reasons.append(
            {
                "code": "TRIVIAL_BASELINE_KILL",
                "detail": (
                    "Candidate is matchable by a 1-line trivial baseline or lacks an explicit structural proof "
                    "(`why_trivial_baseline_provably_fails` >= 8 words) of why that baseline fails."
                ),
            }
        )

    # Axis 4: Algebraic / Sign / Invariance Degeneracy
    if alg_flaw or len(alg_audit.split()) < 6:
        kill_reasons.append(
            {
                "code": "ALGEBRAIC_DEGENERACY",
                "detail": "Candidate has an unresolved algebraic/sign/invariance flaw or missing `algebraic_stress_test`.",
            }
        )

    # Quality floor for promotion to deep redesign
    if not kill_reasons and novelty_est < min_novelty_est:
        kill_reasons.append(
            {
                "code": "BELOW_NOVELTY_FLOOR",
                "detail": f"redteam_novelty_est={novelty_est:.1f} < {min_novelty_est:.1f}.",
            }
        )

    survived = len(kill_reasons) == 0
    composite = round(
        0.40 * novelty_est + 0.35 * soundness_est + 0.25 * significance_est - 0.03 * scoop_risk,
        3,
    )
    return {
        "id": cid,
        "title": title,
        "axis": str(cand.get("axis") or "unspecified"),
        "new_component_count": component_count,
        "scoop_risk_pct": scoop_risk,
        "redteam_scores": {
            "novelty": novelty_est,
            "soundness": soundness_est,
            "significance": significance_est,
            "composite": composite,
        },
        "survived": survived,
        "verdict": "ADVANCE_TO_REDESIGN" if survived else "KILL",
        "kill_reasons": kill_reasons,
        "strongest_trivial_baseline": trivial_base,
        "nearest_classic_and_2025_2026_prior": nearest_prior,
    }


def run_tournament(
    config_path: Path,
    *,
    output_path: Path,
    summary_path: Path | None = None,
    min_candidates: int = 4,
    max_scoop_risk: int = 50,
    min_novelty_est: float = 5.5,
) -> dict[str, Any]:
    """Run the Stage 1.5 Diverge-Kill Tournament and seal `tournament_receipt.json` by SHA-256."""
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Tournament config must be a JSON object.")
    cands = raw.get("candidates")
    if not isinstance(cands, list) or len(cands) < min_candidates:
        raise ValueError(f"Tournament requires at least {min_candidates} distinct candidates (got {len(cands) if isinstance(cands, list) else 0}).")

    seen_ids: set[str] = set()
    evaluated = []
    for c in cands:
        res = evaluate_candidate(c, max_scoop_risk=max_scoop_risk, min_novelty_est=min_novelty_est)
        if res["id"] in seen_ids:
            raise ValueError(f"Duplicate candidate id in tournament: {res['id']}")
        seen_ids.add(res["id"])
        evaluated.append(res)

    survivors = [e for e in evaluated if e["survived"]]
    survivors.sort(key=lambda x: x["redteam_scores"]["composite"], reverse=True)
    winner = survivors[0] if survivors else None

    redesign_log = raw.get("redesign_rounds") or []
    core = {
        "schema_version": 1,
        "domain": str(raw.get("domain") or "general"),
        "frontier_cards_sha256": raw.get("frontier_cards_sha256"),
        "total_candidates": len(evaluated),
        "killed_count": len(evaluated) - len(survivors),
        "survivor_count": len(survivors),
        "kill_rate": round((len(evaluated) - len(survivors)) / len(evaluated), 4),
        "winner_id": winner["id"] if winner else None,
        "winner_title": winner["title"] if winner else None,
        "candidates": evaluated,
        "redesign_rounds": redesign_log,
        "status": "draft" if winner else "killed",
    }
    receipt = {
        **core,
        "tournament_sha256": _canon_sha256(core),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if summary_path is not None:
        lines = [
            f"# VeriLoop Diverge-Kill Tournament Summary ({core['domain']})",
            f"- Candidates: {core['total_candidates']} | Killed: {core['killed_count']} ({core['kill_rate']*100:.0f}%) | Winner: `{core['winner_id']}`",
            f"- Tournament SHA-256: `{receipt['tournament_sha256']}`",
            "",
            "| ID | Title | Comps | Scoop% | N/S/Sig | Verdict | Kill Codes |",
            "|---|---|---:|---:|---|---|---|",
        ]
        for e in evaluated:
            sc = e["redteam_scores"]
            codes = ", ".join(k["code"] for k in e["kill_reasons"]) or "—"
            lines.append(
                f"| `{e['id']}` | {e['title']} | {e['new_component_count']} | {e['scoop_risk_pct']}% | "
                f"{sc['novelty']:.1f}/{sc['soundness']:.1f}/{sc['significance']:.1f} | **{e['verdict']}** | {codes} |"
            )
        if redesign_log:
            lines.extend(["", "## Same-Idea Deep Redesign Trajectory"])
            for rr in redesign_log:
                lines.append(f"- **v{rr.get('version')}**: {rr.get('flaw_targeted')} -> {rr.get('structural_fix')}")
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return receipt


def verify_tournament_receipt(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid tournament receipt: {path}")
    core = {k: v for k, v in data.items() if k not in ("tournament_sha256", "created_at")}
    recomputed = _canon_sha256(core)
    declared = str(data.get("tournament_sha256") or "")
    if not declared or recomputed != declared:
        raise ValueError(f"Tampered tournament receipt SHA-256 in {path}")
    return data
