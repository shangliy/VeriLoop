"""VeriLoop Self-Evolving Ideation Engine (Stage 3 Micro-Pilot Kill-Switch + Stage 4 Failure-Memory Evolution).

Closes the gap between text-only mechanism ideation and empirical research reality:
  - Stage 3 (`run_pilot`): Executes paired, multi-seed, fixed-budget executable micro-pilots comparing
    Stage-2-verified internal-operator candidates against BOTH an unchanged `baseline` AND a mandatory
    `cheapest_rival`. Applies deterministic kill-switch rules (finite outputs, paired-seed consistency,
    cost-ratio budget, and theoretical mechanism probe verification) to emit `PROMOTE`, `REVISE_THEORY`,
    or `KILL` verdicts in a SHA-256-sealed `pilot_receipt.json`.
  - Stage 4 (`record_episode`, `consolidate_memory`, `check_memory_guards`): Cryptographically verifies
    spec, gate, and pilot receipts before appending episodes to `evolution_ledger.jsonl`, deterministically
    consolidates cross-run survival tables and verified anti-patterns into a bounded `evolution_priors.json`
    + lean `evolution_brief.md` (Robota-RSI consolidation + MinRSI stagnation pivot guard), and feeds
    memory-backed deterministic guards directly back into Stage 1 (`prepare`) and Stage 2 (`audit`).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import time
from typing import Any

try:
    import idea_mechanism
    import idea_panel
    import theory_exp_loop
except ImportError:
    from tools import idea_mechanism, idea_panel, theory_exp_loop


ALL_OPERATOR_AXES = tuple(sorted(idea_mechanism.AXES))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _signed_gain(cand: float, ref: float, direction: str) -> float:
    return (cand - ref) if direction == "higher" else (ref - cand)


def _mean(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _verify_stage2_gate(spec_path: Path, gate_path: Path) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Ensure every pilot candidate has a real, unmodified Stage 2 `draft` receipt."""
    if not spec_path.is_file():
        raise ValueError(f"Missing candidate spec file: {spec_path}")
    if not gate_path.is_file():
        raise ValueError(f"Missing Stage 2 gate receipt: {gate_path}")
    spec_sha = _file_sha256(spec_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    gate = json.loads(gate_path.read_text(encoding="utf-8"))
    if gate.get("status") != "draft":
        raise ValueError(
            f"Candidate {spec_path.name} failed Stage 2 gate (status={gate.get('status')!r}); "
            "repair gate findings before running micro-pilot."
        )
    if gate.get("findings"):
        raise ValueError(f"Candidate {spec_path.name} still has {len(gate['findings'])} unresolved gate findings.")
    recorded_sha = gate.get("spec_sha256")
    if recorded_sha and recorded_sha != spec_sha:
        raise ValueError(
            f"Stage 2 gate spec_sha256 mismatch for {spec_path.name}: expected {recorded_sha}, got {spec_sha}. "
            "Re-run `./veriloop ideate workflow audit` after editing spec."
        )
    return spec, gate, spec_sha


def _exec_arm_seed(
    cmd_template: str,
    *,
    seed: int,
    metric_name: str,
    probe_metric: str | None,
    cwd: Path,
    timeout_sec: int,
) -> dict[str, Any]:
    cmd = cmd_template.replace("{seed}", str(seed))
    env = dict(os.environ)
    env["VERILOOP_SEED"] = str(seed)
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        elapsed = round(time.monotonic() - t0, 4)
    except subprocess.TimeoutExpired:
        return {
            "seed": seed,
            "ok": False,
            "returncode": -1,
            "error": f"timeout_after_{timeout_sec}s",
            "metric": None,
            "probe": None,
            "cost_sec": float(timeout_sec),
        }

    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    metric_val, diags = theory_exp_loop.parse_metric_output(combined, metric_name=metric_name)
    probe_val = None
    if probe_metric:
        raw_p = diags.get(probe_metric)
        if isinstance(raw_p, (int, float)) and not isinstance(raw_p, bool) and math.isfinite(float(raw_p)):
            probe_val = float(raw_p)
        else:
            pv, _ = theory_exp_loop.parse_metric_output(combined, metric_name=probe_metric)
            probe_val = pv

    ok = proc.returncode == 0 and metric_val is not None and math.isfinite(metric_val)
    err = None
    if proc.returncode != 0:
        err = f"nonzero_exit_{proc.returncode}"
    elif metric_val is None or not math.isfinite(metric_val):
        err = f"missing_or_nonfinite_{metric_name}"

    return {
        "seed": seed,
        "ok": ok,
        "returncode": proc.returncode,
        "error": err,
        "metric": round(float(metric_val), 6) if metric_val is not None and math.isfinite(metric_val) else None,
        "probe": round(float(probe_val), 6) if probe_val is not None and math.isfinite(probe_val) else None,
        "cost_sec": elapsed,
        "diagnostics": {k: v for k, v in diags.items() if k != metric_name},
    }


def _run_arm(
    arm_name: str,
    cmd_template: str,
    *,
    seeds: list[int],
    metric_name: str,
    probe_metric: str | None,
    cwd: Path,
    timeout_sec: int,
) -> dict[str, Any]:
    runs = [
        _exec_arm_seed(
            cmd_template,
            seed=s,
            metric_name=metric_name,
            probe_metric=probe_metric,
            cwd=cwd,
            timeout_sec=timeout_sec,
        )
        for s in seeds
    ]
    all_ok = all(r["ok"] for r in runs)
    metrics = [r["metric"] for r in runs if r["metric"] is not None]
    probes = [r["probe"] for r in runs if r["probe"] is not None]
    costs = [r["cost_sec"] for r in runs]
    return {
        "arm": arm_name,
        "cmd": cmd_template,
        "all_ok": all_ok,
        "n_ok": sum(1 for r in runs if r["ok"]),
        "n_seeds": len(seeds),
        "mean_metric": round(_mean(metrics), 6) if all_ok else None,
        "mean_probe": round(_mean(probes), 6) if probes and len(probes) == len(seeds) else None,
        "mean_cost_sec": round(_mean(costs), 4),
        "runs": runs,
    }


def run_pilot(
    config_path: Path,
    *,
    output_path: Path,
    summary_path: Path | None = None,
    min_seeds: int = 3,
) -> dict[str, Any]:
    """Stage 3: Run paired multi-seed executable micro-pilots with deterministic kill-switch."""
    cfg_raw = config_path.read_bytes()
    cfg = json.loads(cfg_raw.decode("utf-8"))
    base_dir = config_path.parent.resolve()

    metric_name = str(cfg.get("metric_name") or "").strip()
    if not metric_name:
        raise ValueError("pilot config requires non-empty `metric_name`")
    direction = str(cfg.get("direction") or "higher").strip().lower()
    if direction not in ("higher", "lower"):
        raise ValueError("pilot config `direction` must be 'higher' or 'lower'")

    seeds = cfg.get("seeds")
    if not isinstance(seeds, list) or len(seeds) < min_seeds or not all(isinstance(s, int) and not isinstance(s, bool) for s in seeds):
        raise ValueError(f"pilot config requires integer `seeds` list with at least {min_seeds} seeds")
    if len(set(seeds)) != len(seeds):
        raise ValueError("pilot config `seeds` must be distinct integers")

    timeout_sec = int(cfg.get("timeout_sec") or 120)
    min_gain = float(cfg.get("min_gain") if cfg.get("min_gain") is not None else 0.0)
    min_rival_gain = float(cfg.get("min_rival_gain") if cfg.get("min_rival_gain") is not None else 0.0)
    min_control_gain = float(cfg.get("min_control_gain") if cfg.get("min_control_gain") is not None else 0.0)
    min_loo_margin = float(cfg.get("min_loo_margin") if cfg.get("min_loo_margin") is not None else 0.0)
    max_cost_ratio = float(cfg["max_cost_ratio"]) if cfg.get("max_cost_ratio") is not None else None
    cost_floor_sec = float(cfg.get("cost_floor_sec") if cfg.get("cost_floor_sec") is not None else 0.05)
    probe_metric = str(cfg.get("probe_metric") or "").strip() or None
    probe_direction = str(cfg.get("probe_direction") or direction).strip().lower()
    if probe_direction not in ("higher", "lower"):
        raise ValueError("pilot config `probe_direction` must be 'higher' or 'lower'")
    probe_ref = str(cfg.get("probe_ref") or "baseline").strip().lower()
    if probe_ref not in ("baseline", "cheapest_rival"):
        raise ValueError("pilot config `probe_ref` must be 'baseline' or 'cheapest_rival'")
    min_probe_delta = float(cfg.get("min_probe_delta") if cfg.get("min_probe_delta") is not None else 0.0)
    min_win_seeds = int(cfg.get("min_win_seeds") or math.ceil(2 * len(seeds) / 3))

    baseline_cmd = str((cfg.get("baseline") or {}).get("cmd") or "").strip()
    rival_cmd = str((cfg.get("cheapest_rival") or {}).get("cmd") or "").strip()
    if not baseline_cmd:
        raise ValueError("pilot config requires `baseline.cmd`")
    if not rival_cmd:
        raise ValueError("pilot config requires mandatory `cheapest_rival.cmd` (no straw-man baselines)")

    cand_entries = cfg.get("candidates")
    if not isinstance(cand_entries, list) or not cand_entries:
        raise ValueError("pilot config requires non-empty `candidates` list")

    # Pre-verify ALL Stage 2 gate receipts before executing any code
    verified_cands: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]] = []
    seen_ids: set[str] = set()
    for entry in cand_entries:
        cid = str(entry.get("id") or "").strip()
        cmd = str(entry.get("cmd") or "").strip()
        if not cid or cid in seen_ids:
            raise ValueError(f"Invalid or duplicate candidate id: {cid!r}")
        if not cmd:
            raise ValueError(f"Candidate {cid} missing `cmd`")
        seen_ids.add(cid)
        spec_p = (base_dir / str(entry["spec_path"])).resolve()
        gate_p = (base_dir / str(entry["gate_path"])).resolve()
        spec, gate, spec_sha = _verify_stage2_gate(spec_p, gate_p)
        verified_cands.append((entry, spec, gate, spec_sha))

    cwd = (base_dir / str(cfg.get("cwd") or ".")).resolve()

    # 0. Optional Benchmark Sanity Null Check (catches leaking simulators / free hill-climbing!)
    sanity_cfg = cfg.get("sanity_null")
    sanity_res = None
    if isinstance(sanity_cfg, dict) and str(sanity_cfg.get("cmd") or "").strip():
        sanity_res = _run_arm(
            "sanity_null",
            str(sanity_cfg["cmd"]).strip(),
            seeds=seeds,
            metric_name=metric_name,
            probe_metric=probe_metric,
            cwd=cwd,
            timeout_sec=timeout_sec,
        )
        max_allowed = sanity_cfg.get("max_allowed_metric")
        if sanity_res["all_ok"] and max_allowed is not None:
            leaked = (
                sanity_res["mean_metric"] >= float(max_allowed)
                if direction == "higher"
                else sanity_res["mean_metric"] <= float(max_allowed)
            )
            if leaked:
                core = {
                    "schema_version": 1,
                    "task_name": str(cfg.get("task_name") or config_path.stem),
                    "domain": str(cfg.get("domain") or "general"),
                    "config_sha256": hashlib.sha256(cfg_raw).hexdigest(),
                    "metric_name": metric_name,
                    "direction": direction,
                    "seeds": seeds,
                    "sanity_null": sanity_res,
                    "sanity_max_allowed": float(max_allowed),
                    "candidates": [],
                    "winner_id": None,
                    "status": "invalid_benchmark",
                    "error": (
                        f"SANITY_NULL_LEAKED: zero-mechanism sanity null scored {sanity_res['mean_metric']} "
                        f"(limit={max_allowed}); fix simulator/benchmark shortcut before piloting."
                    ),
                }
                receipt = {**core, "receipt_sha256": _canon_sha256(core), "created_at": _utc_now()}
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                return receipt

    # 1. Run baseline, cheapest_rival, and optional matched_control across all paired seeds
    baseline_res = _run_arm(
        "baseline",
        baseline_cmd,
        seeds=seeds,
        metric_name=metric_name,
        probe_metric=probe_metric,
        cwd=cwd,
        timeout_sec=timeout_sec,
    )
    if not baseline_res["all_ok"]:
        raise ValueError(f"Baseline arm failed on one or more seeds: {baseline_res['runs']}")

    rival_res = _run_arm(
        "cheapest_rival",
        rival_cmd,
        seeds=seeds,
        metric_name=metric_name,
        probe_metric=probe_metric,
        cwd=cwd,
        timeout_sec=timeout_sec,
    )
    if not rival_res["all_ok"]:
        raise ValueError(f"Cheapest-rival arm failed on one or more seeds: {rival_res['runs']}")

    ctrl_cfg = cfg.get("matched_control")
    control_res = None
    if isinstance(ctrl_cfg, dict) and str(ctrl_cfg.get("cmd") or "").strip():
        control_res = _run_arm(
            str(ctrl_cfg.get("name") or "matched_control"),
            str(ctrl_cfg["cmd"]).strip(),
            seeds=seeds,
            metric_name=metric_name,
            probe_metric=probe_metric,
            cwd=cwd,
            timeout_sec=timeout_sec,
        )
        if not control_res["all_ok"]:
            raise ValueError(f"Matched-control arm failed on one or more seeds: {control_res['runs']}")

    base_by_seed = {r["seed"]: r for r in baseline_res["runs"]}
    rival_by_seed = {r["seed"]: r for r in rival_res["runs"]}
    ctrl_by_seed = {r["seed"]: r for r in control_res["runs"]} if control_res else None

    # 2. Run every Stage-2-verified candidate and apply deterministic kill-switch
    cand_results: list[dict[str, Any]] = []
    for entry, spec, gate, spec_sha in verified_cands:
        cid = str(entry["id"]).strip()
        run_res = _run_arm(
            cid,
            str(entry["cmd"]).strip(),
            seeds=seeds,
            metric_name=metric_name,
            probe_metric=probe_metric,
            cwd=cwd,
            timeout_sec=timeout_sec,
        )

        # Compute paired deltas & kill-switch checks
        verdict = "PROMOTE"
        failure_mode = "promoted"
        reasons: list[str] = []
        gain_vs_base = None
        gain_vs_rival = None
        gain_vs_control = None
        wins_vs_base = 0
        wins_vs_rival = 0
        wins_vs_control = 0
        cost_ratio = round(
            run_res["mean_cost_sec"] / max(baseline_res["mean_cost_sec"], cost_floor_sec), 4
        )
        probe_delta = None
        probe_verified: bool | None = None
        loo_results: list[dict[str, Any]] = []
        redundant_components: list[str] = []

        if not run_res["all_ok"]:
            verdict = "KILL"
            failure_mode = "crash_or_nan"
            reasons.append(f"Failed/non-finite on {len(seeds) - run_res['n_ok']}/{len(seeds)} seed(s)")
        else:
            gain_vs_base = round(
                _signed_gain(run_res["mean_metric"], baseline_res["mean_metric"], direction), 6
            )
            gain_vs_rival = round(
                _signed_gain(run_res["mean_metric"], rival_res["mean_metric"], direction), 6
            )
            if control_res is not None:
                gain_vs_control = round(
                    _signed_gain(run_res["mean_metric"], control_res["mean_metric"], direction), 6
                )
            for r in run_res["runs"]:
                s = r["seed"]
                if _signed_gain(r["metric"], base_by_seed[s]["metric"], direction) > 0:
                    wins_vs_base += 1
                if _signed_gain(r["metric"], rival_by_seed[s]["metric"], direction) > 0:
                    wins_vs_rival += 1
                if ctrl_by_seed is not None and _signed_gain(r["metric"], ctrl_by_seed[s]["metric"], direction) > 0:
                    wins_vs_control += 1

            # Theoretical mechanism probe check (if configured)
            if probe_metric:
                ref_probe_val = (
                    rival_res["mean_probe"] if probe_ref == "cheapest_rival" else baseline_res["mean_probe"]
                )
                if run_res["mean_probe"] is None or ref_probe_val is None:
                    probe_verified = False
                else:
                    probe_delta = round(
                        _signed_gain(run_res["mean_probe"], ref_probe_val, probe_direction), 6
                    )
                    probe_verified = (
                        probe_delta > min_probe_delta
                        if min_probe_delta == 0.0
                        else probe_delta >= min_probe_delta
                    )

            beats_base = gain_vs_base >= min_gain and (gain_vs_base > 0 if min_gain == 0.0 else True)
            beats_rival = gain_vs_rival >= min_rival_gain and (gain_vs_rival > 0 if min_rival_gain == 0.0 else True)
            beats_control = True
            if control_res is not None:
                beats_control = gain_vs_control >= min_control_gain and (
                    gain_vs_control > 0 if min_control_gain == 0.0 else True
                )
            seed_stable = (
                wins_vs_base >= min_win_seeds
                and wins_vs_rival >= min_win_seeds
                and (control_res is None or wins_vs_control >= min_win_seeds)
            )
            within_cost = (max_cost_ratio is None) or (cost_ratio <= max_cost_ratio)

            if not beats_base:
                verdict = "REVISE_THEORY" if probe_verified is True else "KILL"
                failure_mode = "probe_decoupled" if probe_verified is True else "lost_to_baseline"
                reasons.append(
                    f"Mean gain vs baseline ({gain_vs_base:+.6f}) did not clear min_gain ({min_gain:+.6f})"
                )
            elif not beats_rival:
                verdict = "REVISE_THEORY" if probe_verified is True else "KILL"
                failure_mode = "probe_decoupled" if probe_verified is True else "lost_to_cheapest_rival"
                reasons.append(
                    f"Mean gain vs cheapest_rival ({gain_vs_rival:+.6f}) did not clear min_rival_gain ({min_rival_gain:+.6f})"
                )
            elif not beats_control:
                verdict = "KILL"
                failure_mode = "lost_to_matched_control"
                reasons.append(
                    f"Mean gain vs matched_control `{control_res['arm']}` ({gain_vs_control:+.6f}) "
                    f"did not clear min_control_gain ({min_control_gain:+.6f})"
                )
            elif not seed_stable:
                verdict = "KILL"
                failure_mode = "seed_instability"
                reasons.append(
                    f"Paired seed wins insufficient (vs baseline {wins_vs_base}/{len(seeds)}, "
                    f"vs rival {wins_vs_rival}/{len(seeds)}"
                    + (f", vs control {wins_vs_control}/{len(seeds)}" if control_res else "")
                    + f"; required >= {min_win_seeds}/{len(seeds)})"
                )
            elif not within_cost:
                verdict = "KILL"
                failure_mode = "cost_budget_exceeded"
                reasons.append(f"Cost ratio {cost_ratio:.2f}x exceeded max_cost_ratio {max_cost_ratio:.2f}x")
            elif probe_verified is False:
                verdict = "REVISE_THEORY"
                failure_mode = "probe_falsified"
                reasons.append(
                    f"Primary metric improved but claimed mechanism probe `{probe_metric}` did not move as predicted "
                    f"(delta={probe_delta})"
                )
            else:
                # Mandatory Leave-One-Out Component Necessity Gate (if configured on candidate)
                for loo in entry.get("loo_ablations") or []:
                    comp = str(loo.get("component") or "").strip()
                    lcmd = str(loo.get("cmd") or "").strip()
                    if not comp or not lcmd:
                        continue
                    lres = _run_arm(
                        f"{cid}_minus_{comp}",
                        lcmd,
                        seeds=seeds,
                        metric_name=metric_name,
                        probe_metric=probe_metric,
                        cwd=cwd,
                        timeout_sec=timeout_sec,
                    )
                    if not lres["all_ok"]:
                        loo_results.append({"component": comp, "all_ok": False, "delta_full_minus_loo": None})
                        continue
                    delta_loo = round(
                        _signed_gain(run_res["mean_metric"], lres["mean_metric"], direction), 6
                    )
                    necessary = delta_loo > min_loo_margin if min_loo_margin == 0.0 else delta_loo >= min_loo_margin
                    loo_results.append(
                        {
                            "component": comp,
                            "all_ok": True,
                            "loo_mean_metric": lres["mean_metric"],
                            "delta_full_minus_loo": delta_loo,
                            "necessary": necessary,
                        }
                    )
                    if not necessary:
                        redundant_components.append(comp)
                if redundant_components:
                    verdict = "REVISE_THEORY"
                    failure_mode = "redundant_component"
                    reasons.append(
                        f"LOO component necessity failed: removing {redundant_components} matched or beat FULL "
                        f"(min_loo_margin={min_loo_margin}); prune redundant components before promoting."
                    )

        cand_results.append(
            {
                "id": cid,
                "spec_path": str(entry["spec_path"]),
                "gate_path": str(entry["gate_path"]),
                "spec_sha256": spec_sha,
                "deployment_regime": spec.get("deployment_regime"),
                "bottleneck_object": spec.get("bottleneck_object"),
                "selected_axis": spec.get("selected_axis"),
                "insight_ids": list((spec.get("insightpro_provenance") or {}).get("insight_ids") or []),
                "verdict": verdict,
                "failure_mode": failure_mode,
                "reasons": reasons,
                "mean_metric": run_res["mean_metric"],
                "mean_gain_vs_baseline": gain_vs_base,
                "mean_gain_vs_rival": gain_vs_rival,
                "mean_gain_vs_control": gain_vs_control,
                "paired_wins_vs_baseline": wins_vs_base,
                "paired_wins_vs_rival": wins_vs_rival,
                "paired_wins_vs_control": wins_vs_control if control_res else None,
                "cost_ratio_vs_baseline": cost_ratio,
                "mean_probe": run_res["mean_probe"],
                "probe_delta_vs_baseline": probe_delta,
                "probe_verified": probe_verified,
                "loo_ablations": loo_results,
                "redundant_components": redundant_components,
                "runs": run_res["runs"],
            }
        )

    promoted = [c for c in cand_results if c["verdict"] == "PROMOTE"]
    promoted.sort(key=lambda c: (c["mean_gain_vs_rival"], c["mean_gain_vs_baseline"]), reverse=True)
    winner_id = promoted[0]["id"] if promoted else None

    core = {
        "schema_version": 1,
        "task_name": str(cfg.get("task_name") or config_path.stem),
        "domain": str(cfg.get("domain") or "general"),
        "config_sha256": hashlib.sha256(cfg_raw).hexdigest(),
        "metric_name": metric_name,
        "direction": direction,
        "seeds": seeds,
        "min_gain": min_gain,
        "min_rival_gain": min_rival_gain,
        "min_win_seeds": min_win_seeds,
        "max_cost_ratio": max_cost_ratio,
        "probe_metric": probe_metric,
        "probe_direction": probe_direction if probe_metric else None,
        "baseline": baseline_res,
        "cheapest_rival": rival_res,
        "matched_control": control_res,
        "sanity_null": sanity_res,
        "candidates": cand_results,
        "winner_id": winner_id,
        "status": "draft" if winner_id else "killed",
    }
    receipt = {
        **core,
        "receipt_sha256": _canon_sha256(core),
        "created_at": _utc_now(),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if summary_path is not None:
        lines = [
            f"# VeriLoop Stage-3 Micro-Pilot Kill-Switch Report: {receipt['task_name']}",
            f"- **Overall Status**: `{receipt['status']}` (Winner: `{winner_id or 'NONE'}`)",
            f"- **Metric**: `{metric_name}` ({direction} is better) | **Seeds**: `{seeds}` (min wins `{min_win_seeds}/{len(seeds)}`)",
            f"- **Baseline**: `{baseline_res['mean_metric']}` ({baseline_res['mean_cost_sec']:.3f}s) | **Cheapest Rival**: `{rival_res['mean_metric']}` ({rival_res['mean_cost_sec']:.3f}s)",
            "",
            "| Candidate | Axis | Mean Metric | Gain vs Base | Gain vs Rival | Paired Wins (B/R) | Cost Ratio | Probe | Verdict | Failure Mode |",
            "|---|---|---:|---:|---:|---:|---:|---|---|---|",
        ]
        for c in cand_results:
            pb = "n/a" if c["probe_verified"] is None else ("PASS" if c["probe_verified"] else "FAIL")
            gb = f"{c['mean_gain_vs_baseline']:+.4f}" if c["mean_gain_vs_baseline"] is not None else "CRASH"
            gr = f"{c['mean_gain_vs_rival']:+.4f}" if c["mean_gain_vs_rival"] is not None else "CRASH"
            mm = f"{c['mean_metric']:.4f}" if c["mean_metric"] is not None else "CRASH"
            lines.append(
                f"| `{c['id']}` | `{c['selected_axis']}` | {mm} | {gb} | {gr} | "
                f"{c['paired_wins_vs_baseline']}/{len(seeds)} / {c['paired_wins_vs_rival']}/{len(seeds)} | "
                f"{c['cost_ratio_vs_baseline']:.2f}x | {pb} | **{c['verdict']}** | `{c['failure_mode']}` |"
            )
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return receipt


def _verify_pilot_receipt(pilot_path: Path) -> dict[str, Any]:
    raw = json.loads(pilot_path.read_text(encoding="utf-8"))
    recorded = raw.get("receipt_sha256")
    if not recorded:
        raise ValueError(f"Pilot receipt missing `receipt_sha256`: {pilot_path}")
    core = {k: v for k, v in raw.items() if k not in ("receipt_sha256", "created_at")}
    actual = _canon_sha256(core)
    if actual != recorded:
        raise ValueError(
            f"Tampered pilot receipt SHA-256 for {pilot_path.name}: expected {recorded}, got {actual}"
        )
    return raw


def record_episode(
    *,
    ledger_path: Path,
    spec_path: Path,
    gate_path: Path,
    pilot_path: Path | None = None,
    panel_path: Path | None = None,
    candidate_id: str | None = None,
    domain: str | None = None,
    lesson: str = "",
) -> dict[str, Any]:
    """Stage 4a: Cryptographically verify spec + gate + (pilot or panel) receipts and append to `evolution_ledger.jsonl`."""
    spec_sha = _file_sha256(spec_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    gate = json.loads(gate_path.read_text(encoding="utf-8"))

    if gate.get("spec_sha256") and gate["spec_sha256"] != spec_sha:
        raise ValueError(
            f"Gate `spec_sha256` mismatch ({gate['spec_sha256']} != {spec_sha}); refusing unverified episode."
        )

    prov = spec.get("insightpro_provenance") or {}
    insight_ids = list(prov.get("insight_ids") or [])
    problem_ids = list(prov.get("problem_ids") or [])

    if panel_path is not None and pilot_path is None:
        panel = idea_panel.verify_panel_receipt(panel_path)
        scores = panel["mean_scores"]
        panel_tags = list(panel.get("consensus_failure_tags") or [])
        if not panel_tags:
            panel_tags = list((panel.get("failure_tag_counts") or {}).keys())
        verdict = "PROMOTE" if panel["panel_decision"] == "PASS_TO_PILOT" else (
            "REVISE_THEORY" if panel["panel_decision"] == "PIVOT_REQUIRED" else "KILL"
        )
        fmode = "promoted" if verdict == "PROMOTE" else (panel_tags[0].lower() if panel_tags else "panel_rejected")
        episode_core = {
            "schema_version": 1,
            "stage": "stage2_5_panel",
            "domain": domain or panel.get("domain") or "general",
            "idea_title": panel.get("idea_title"),
            "candidate_id": candidate_id or spec_path.stem,
            "spec_sha256": spec_sha,
            "pilot_receipt_sha256": panel["panel_sha256"],
            "deployment_regime": spec.get("deployment_regime"),
            "bottleneck_object": spec.get("bottleneck_object"),
            "selected_axis": spec.get("selected_axis"),
            "insight_ids": insight_ids,
            "problem_ids": problem_ids,
            "gate_findings": [],
            "panel_scores": scores,
            "panel_failure_tags": panel_tags,
            "verdict": verdict,
            "failure_mode": fmode,
            "mean_gain_vs_baseline": None,
            "mean_gain_vs_rival": None,
            "cost_ratio_vs_baseline": None,
            "probe_verified": None,
            "lesson": lesson.strip()
            or f"Panel overall={scores['overall']}/10 (nov={scores['novelty']}, snd={scores['soundness']}), tags={panel_tags}",
        }
    elif pilot_path is None:
        # Allow recording verified Stage 2 gate rejections directly into failure memory
        if gate.get("status") == "draft":
            raise ValueError(
                "A Stage-2-passing `draft` spec requires `--pilot` or `--panel` receipt before recording into evolution memory."
            )
        finding_codes = [f["code"] for f in (gate.get("findings") or [])]
        episode_core = {
            "schema_version": 1,
            "stage": "stage2_gate",
            "domain": domain or "general",
            "candidate_id": candidate_id or spec_path.stem,
            "spec_sha256": spec_sha,
            "pilot_receipt_sha256": None,
            "deployment_regime": spec.get("deployment_regime"),
            "bottleneck_object": spec.get("bottleneck_object"),
            "selected_axis": spec.get("selected_axis"),
            "insight_ids": insight_ids,
            "problem_ids": problem_ids,
            "gate_findings": finding_codes,
            "verdict": "KILL",
            "failure_mode": "wrapper_rejected",
            "mean_gain_vs_baseline": None,
            "mean_gain_vs_rival": None,
            "cost_ratio_vs_baseline": None,
            "probe_verified": None,
            "lesson": lesson.strip() or f"Blocked by Stage 2 gate: {', '.join(finding_codes)}",
        }
    else:
        pilot = _verify_pilot_receipt(pilot_path)
        cands = pilot.get("candidates") or []
        if candidate_id:
            matches = [c for c in cands if c["id"] == candidate_id]
        else:
            matches = [c for c in cands if c.get("spec_sha256") == spec_sha]
        if len(matches) != 1:
            raise ValueError(
                f"Could not uniquely match candidate_id={candidate_id!r} / spec_sha256={spec_sha[:12]} in {pilot_path.name}"
            )
        cand = matches[0]
        if cand.get("spec_sha256") != spec_sha:
            raise ValueError(
                f"Pilot candidate `{cand['id']}` spec_sha256 ({cand.get('spec_sha256')}) != {spec_sha}"
            )
        episode_core = {
            "schema_version": 1,
            "stage": "stage3_pilot",
            "domain": domain or pilot.get("domain") or "general",
            "task_name": pilot.get("task_name"),
            "candidate_id": cand["id"],
            "spec_sha256": spec_sha,
            "pilot_receipt_sha256": pilot["receipt_sha256"],
            "deployment_regime": spec.get("deployment_regime"),
            "bottleneck_object": spec.get("bottleneck_object"),
            "selected_axis": spec.get("selected_axis"),
            "insight_ids": insight_ids,
            "problem_ids": problem_ids,
            "gate_findings": [],
            "verdict": cand["verdict"],
            "failure_mode": cand["failure_mode"],
            "mean_gain_vs_baseline": cand["mean_gain_vs_baseline"],
            "mean_gain_vs_rival": cand["mean_gain_vs_rival"],
            "cost_ratio_vs_baseline": cand["cost_ratio_vs_baseline"],
            "probe_verified": cand["probe_verified"],
            "lesson": lesson.strip() or "; ".join(cand.get("reasons") or []) or f"Verdict={cand['verdict']}",
        }

    episode = {
        **episode_core,
        "episode_sha256": _canon_sha256(episode_core),
        "recorded_at": _utc_now(),
    }
    # Prevent duplicate episode ingestion (anti-inflation guard)
    existing = _load_verified_episodes(ledger_path)
    for prev in existing:
        if (
            prev.get("spec_sha256") == episode["spec_sha256"]
            and prev.get("pilot_receipt_sha256") == episode["pilot_receipt_sha256"]
            and prev.get("candidate_id") == episode["candidate_id"]
            and prev.get("stage") == episode["stage"]
        ):
            raise ValueError(
                f"Duplicate episode already recorded in {ledger_path.name} for candidate `{episode['candidate_id']}` "
                f"(spec_sha256={episode['spec_sha256'][:12]})."
            )
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(episode, ensure_ascii=False) + "\n")
    return episode


def load_verified_priors(priors_path: Path) -> dict[str, Any]:
    """Load `evolution_priors.json` and cryptographically verify its `priors_sha256`."""
    raw = json.loads(priors_path.read_text(encoding="utf-8"))
    recorded = raw.get("priors_sha256")
    if not recorded:
        raise ValueError(f"Evolution priors missing `priors_sha256`: {priors_path}")
    core = {k: v for k, v in raw.items() if k not in ("priors_sha256", "consolidated_at")}
    actual = _canon_sha256(core)
    if actual != recorded:
        raise ValueError(
            f"Tampered evolution priors SHA-256 for {priors_path.name}: expected {recorded}, got {actual}"
        )
    return raw


def _load_verified_episodes(ledger_path: Path) -> list[dict[str, Any]]:
    if not ledger_path.is_file():
        return []
    episodes: list[dict[str, Any]] = []
    for idx, line in enumerate(ledger_path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        ep = json.loads(line)
        recorded = ep.get("episode_sha256")
        core = {k: v for k, v in ep.items() if k not in ("episode_sha256", "recorded_at")}
        if recorded != _canon_sha256(core):
            raise ValueError(f"Corrupted or tampered episode at line {idx} of {ledger_path}")
        episodes.append(ep)
    return episodes


def consolidate_memory(
    ledger_path: Path,
    *,
    output_path: Path,
    brief_path: Path | None = None,
    min_failures: int = 2,
    max_rules: int = 12,
    stagnation_window: int = 4,
    max_brief_words: int = 450,
) -> dict[str, Any]:
    """Stage 4b: Bounded deterministic consolidation of `evolution_ledger.jsonl` into priors + lean brief."""
    episodes = _load_verified_episodes(ledger_path)

    axis_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    insight_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    failure_counts: Counter[str] = Counter()
    panel_tag_counts: Counter[str] = Counter()

    for ep in episodes:
        key = (
            str(ep.get("deployment_regime") or "unknown"),
            str(ep.get("bottleneck_object") or "unknown"),
            str(ep.get("selected_axis") or "unknown"),
        )
        axis_groups[key].append(ep)
        for iid in ep.get("insight_ids") or []:
            insight_groups[str(iid)].append(ep)
        if ep.get("verdict") != "PROMOTE":
            failure_counts[str(ep.get("failure_mode") or "unknown")] += 1
        for pt in ep.get("panel_failure_tags") or []:
            panel_tag_counts[str(pt)] += 1

    axis_stats: list[dict[str, Any]] = []
    blocked_axes: list[dict[str, Any]] = []
    promoted_axes: list[dict[str, Any]] = []

    for (regime, bottleneck, axis), eps in sorted(axis_groups.items()):
        n = len(eps)
        n_prom = sum(1 for e in eps if e.get("verdict") == "PROMOTE")
        n_fail = n - n_prom
        gains = [e["mean_gain_vs_rival"] for e in eps if isinstance(e.get("mean_gain_vs_rival"), (int, float))]
        fmodes = dict(Counter(e.get("failure_mode") for e in eps if e.get("verdict") != "PROMOTE"))
        entry = {
            "deployment_regime": regime,
            "bottleneck_object": bottleneck,
            "selected_axis": axis,
            "trials": n,
            "promoted": n_prom,
            "failed": n_fail,
            "promote_rate": round(n_prom / n, 4),
            "laplace_score": round((n_prom + 1.0) / (n + 2.0), 4),
            "mean_gain_vs_rival": round(_mean(gains), 6) if gains else None,
            "failure_modes": fmodes,
            "sample_lesson": eps[-1].get("lesson", "")[:160],
        }
        axis_stats.append(entry)
        if (n_fail >= min_failures and n_prom == 0) or (n >= max(3, min_failures + 1) and (n_prom / n) < 0.2):
            blocked_axes.append(entry)
        elif n_prom > 0:
            promoted_axes.append(entry)

    # Sort deterministically and cap to prevent harness bloat (Robota-RSI consolidation)
    half_cap = max(1, max_rules // 2)
    blocked_axes.sort(key=lambda x: (x["failed"], -x["promote_rate"], x["selected_axis"]), reverse=True)
    promoted_axes.sort(
        key=lambda x: (x["promote_rate"], x["promoted"], x["mean_gain_vs_rival"] or -1e9),
        reverse=True,
    )
    blocked_axes_capped = blocked_axes[:half_cap]
    promoted_axes_capped = promoted_axes[:half_cap]

    blocked_insights: list[dict[str, Any]] = []
    for iid, eps in sorted(insight_groups.items()):
        n = len(eps)
        n_prom = sum(1 for e in eps if e.get("verdict") == "PROMOTE")
        n_fail = n - n_prom
        if (n_fail >= min_failures and n_prom == 0) or (n >= max(3, min_failures + 1) and (n_prom / n) < 0.2):
            blocked_insights.append(
                {
                    "insight_id": iid,
                    "trials": n,
                    "promoted": n_prom,
                    "failed": n_fail,
                    "failure_modes": dict(Counter(e.get("failure_mode") for e in eps if e.get("verdict") != "PROMOTE")),
                }
            )
    blocked_insights.sort(key=lambda x: (x["failed"], x["insight_id"]), reverse=True)
    blocked_insights_capped = blocked_insights[:half_cap]

    # MinRSI-inspired stagnation / inverted-U pivot detector on Stage-3 pilots
    pilot_eps = [e for e in episodes if e.get("stage") == "stage3_pilot"]
    recent_pilots = pilot_eps[-stagnation_window:]
    stagnation_detected = (
        len(recent_pilots) >= stagnation_window
        and all(e.get("verdict") != "PROMOTE" for e in recent_pilots)
    )
    tried_recent_axes = {str(e.get("selected_axis")) for e in recent_pilots}
    blocked_axis_names = {b["selected_axis"] for b in blocked_axes_capped}
    pivot_axes = [a for a in ALL_OPERATOR_AXES if a not in tried_recent_axes and a not in blocked_axis_names][:3]
    if not pivot_axes:
        pivot_axes = [a for a in ALL_OPERATOR_AXES if a not in tried_recent_axes][:3]

    core = {
        "schema_version": 1,
        "ledger_episodes": len(episodes),
        "pilot_episodes": len(pilot_eps),
        "promoted_total": sum(1 for e in episodes if e.get("verdict") == "PROMOTE"),
        "killed_or_revised_total": sum(1 for e in episodes if e.get("verdict") != "PROMOTE"),
        "min_failures_threshold": min_failures,
        "max_rules": max_rules,
        "failure_mode_counts": dict(failure_counts),
        "recurring_panel_failure_tags": dict(panel_tag_counts.most_common(6)),
        "axis_survival_table": axis_stats,
        "blocked_axes": blocked_axes_capped,
        "promoted_axes": promoted_axes_capped,
        "blocked_insights": blocked_insights_capped,
        "stagnation_guard": {
            "window": stagnation_window,
            "recent_pilot_count": len(recent_pilots),
            "recent_promotions": sum(1 for e in recent_pilots if e.get("verdict") == "PROMOTE"),
            "stagnation_detected": stagnation_detected,
            "recommended_pivot_axes": pivot_axes,
        },
    }
    priors = {
        **core,
        "priors_sha256": _canon_sha256(core),
        "consolidated_at": _utc_now(),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(priors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if brief_path is not None:
        md = render_evolution_brief(priors, max_words=max_brief_words)
        brief_path.parent.mkdir(parents=True, exist_ok=True)
        brief_path.write_text(md, encoding="utf-8")

    return priors


def render_evolution_brief(priors: dict[str, Any], *, max_words: int = 450) -> str:
    """Emit a strictly bounded, high-signal markdown brief for Stage 1 injection (anti-bloat)."""
    lines = [
        "# VeriLoop Consolidated Evolution Memory Brief",
        f"- Verified Episodes: {priors['ledger_episodes']} total ({priors['pilot_episodes']} micro-pilots; "
        f"{priors['promoted_total']} PROMOTE, {priors['killed_or_revised_total']} KILL/REVISE)",
        f"- Priors SHA-256: `{priors['priors_sha256'][:16]}`",
        "",
    ]

    if priors["promoted_axes"]:
        lines.append("## Proven High-Signal Moves (Passed Micro-Pilot vs Baseline & Cheapest Rival)")
        for p in priors["promoted_axes"]:
            gain = f"{p['mean_gain_vs_rival']:+.4f}" if p["mean_gain_vs_rival"] is not None else "n/a"
            lines.append(
                f"- `{p['deployment_regime']}` / `{p['bottleneck_object']}` -> `{p['selected_axis']}` "
                f"({p['promoted']}/{p['trials']} promoted, mean gain vs rival `{gain}`)"
            )
        lines.append("")

    if priors["blocked_axes"]:
        lines.append("## Verified Dead-End Patterns (Require Explicit `prior_failure_override` to Retry)")
        for b in priors["blocked_axes"]:
            modes = ", ".join(f"{k}:{v}" for k, v in sorted(b["failure_modes"].items()))
            lines.append(
                f"- AVOID `{b['deployment_regime']}` / `{b['bottleneck_object']}` -> `{b['selected_axis']}` "
                f"({b['failed']}/{b['trials']} failed; modes: {modes})"
            )
        lines.append("")

    if priors["blocked_insights"]:
        lines.append("## Repeatedly Failing Cross-Domain Transfers")
        for bi in priors["blocked_insights"]:
            lines.append(f"- AVOID InsightPro `{bi['insight_id']}` ({bi['failed']}/{bi['trials']} failed)")
        lines.append("")

    if priors.get("recurring_panel_failure_tags"):
        lines.append("## Recurring Multi-Model Panel Failure Tags (Must Pre-empt in New Ideas)")
        for tag, cnt in priors["recurring_panel_failure_tags"].items():
            lines.append(f"- GUARD AGAINST `{tag}` (flagged in {cnt} cold-start review episode(s))")
        lines.append("")

    sg = priors["stagnation_guard"]
    if sg["stagnation_detected"]:
        lines.append("## Stagnation Pivot Triggered (MinRSI Guard)")
        lines.append(
            f"- Last {sg['window']} micro-pilots produced 0 promotions. Force exploration pivot to untried orthogonal axes: "
            + ", ".join(f"`{a}`" for a in sg["recommended_pivot_axes"])
        )
        lines.append("")

    text = "\n".join(lines).strip() + "\n"
    words = text.split()
    if len(words) > max_words:
        text = " ".join(words[: max_words - 4]) + " [truncated for anti-bloat]\n"
    return text


def check_memory_guards(spec: dict[str, Any], priors: dict[str, Any]) -> list[dict[str, str]]:
    """Stage 2 deterministic memory-backed guard: block blind repetition of empirically dead-end moves."""
    findings: list[dict[str, str]] = []
    override = str(spec.get("prior_failure_override") or "").strip()
    has_substantive_override = len(override) >= 24 and len(override.split()) >= 5

    regime = str(spec.get("deployment_regime") or "")
    bottleneck = str(spec.get("bottleneck_object") or "")
    axis = str(spec.get("selected_axis") or "")

    for b in priors.get("blocked_axes") or []:
        if (
            b.get("deployment_regime") == regime
            and b.get("bottleneck_object") == bottleneck
            and b.get("selected_axis") == axis
        ):
            if not has_substantive_override:
                findings.append(
                    {
                        "code": "MEMORY_REPEATED_FAILURE_AXIS",
                        "detail": (
                            f"Evolution memory shows ({regime}, {bottleneck}, {axis}) failed {b['failed']}/{b['trials']} "
                            f"verified episodes (modes={b.get('failure_modes')}). Pivot to an orthogonal operator axis "
                            "or supply a substantive `prior_failure_override` (>=5 words) explaining the structural change."
                        ),
                    }
                )
            break

    prov_ids = set((spec.get("insightpro_provenance") or {}).get("insight_ids") or [])
    for bi in priors.get("blocked_insights") or []:
        if bi.get("insight_id") in prov_ids:
            if not has_substantive_override:
                findings.append(
                    {
                        "code": "MEMORY_REPEATED_FAILURE_INSIGHT",
                        "detail": (
                            f"InsightPro transfer `{bi['insight_id']}` failed {bi['failed']}/{bi['trials']} verified episodes "
                            f"(modes={bi.get('failure_modes')}). Select a different cross-domain insight or provide a "
                            "substantive `prior_failure_override`."
                        ),
                    }
                )
    return findings
