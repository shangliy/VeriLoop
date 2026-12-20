"""Stage 2.5 Clean Cold-Start Multi-Model Adversarial Area Chair Panel (`./veriloop ideate workflow panel`).

Runs stateless, independent, cold-start Area Chair reviews across distinct model families
(OpenAI Codex + Claude Opus 5.5 + optional external fresh Gemini review JSON) with ZERO
history leakage, ZERO round numbers, and mandatory dual-channel prior-art checking.

Produces a SHA-256-sealed `panel_receipt.json` with aggregated scores, consensus verdict,
recurring failure tags, and actionable critique for Stage-4 evolution memory ingestion.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any


VALID_FAILURE_TAGS = (
    "SCOOPED_CLASSIC",
    "SCOOPED_2025_2026",
    "MISSING_MATCHED_CONTROL",
    "TOY_TO_LLM_GAP",
    "PHYSICS_WASHING",
    "REDUNDANT_COMPONENTS",
    "UNFALSIFIABLE_CLAIM",
    "COST_OR_SCALING_FLAW",
    "WEAK_BENCHMARK_PLAN",
    "NONE",
)


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_cold_start_prompt(pitch_markdown: str) -> str:
    """Build a strictly stateless, round-free Area Chair evaluation prompt."""
    return (
        "You are a brutally honest Senior Area Chair for NeurIPS / ICML / ICLR / SIGIR conducting a "
        "CLEAN COLD-START evaluation of a single research idea pitch.\n"
        "You have ZERO prior context and must judge ONLY the pitch below. Do NOT be polite or sycophantic.\n"
        "Explicitly check whether the core idea is scooped by BOTH classic pre-2020 foundations AND 2024-2026 "
        "frontier papers, whether the proposed mechanism genuinely exploits target-domain physics (rather than "
        "relabeling a toy model), whether matched controls eliminate selection/compute confounds, and whether "
        "every component is necessary.\n\n"
        "Return ONLY a single valid JSON object (no markdown fences, no prose outside JSON) matching this exact schema:\n"
        "{\n"
        '  "novelty": <number 1-10>,\n'
        '  "soundness": <number 1-10>,\n'
        '  "significance": <number 1-10>,\n'
        '  "overall": <number 1-10 ICLR scale>,\n'
        '  "verdict": "Clear Reject | Borderline Reject | Borderline Accept | Clear Accept",\n'
        '  "scoop_risk_pct": <integer 0-100>,\n'
        '  "failure_tags": [<0-4 tags from: SCOOPED_CLASSIC, SCOOPED_2025_2026, MISSING_MATCHED_CONTROL, '
        'TOY_TO_LLM_GAP, PHYSICS_WASHING, REDUNDANT_COMPONENTS, UNFALSIFIABLE_CLAIM, COST_OR_SCALING_FLAW, '
        'WEAK_BENCHMARK_PLAN>],\n'
        '  "prior_art_overlap": "<1-2 concise sentences citing exact classic or 2024-2026 papers if overlapped, or why distinct>",\n'
        '  "fatal_flaws": ["<concise flaw 1>", "<concise flaw 2>", "<concise flaw 3>"],\n'
        '  "salvageable_core": "<1-2 sentences on what is genuinely strong>",\n'
        '  "killer_control_required": "<the single most decisive control or ablation needed to prove/kill this idea>",\n'
        '  "actionable_upgrade": "<1-2 sentences on the highest-leverage change to reach >=8/10>"\n'
        "}\n\n"
        "=== CANDIDATE IDEA PITCH ===\n"
        + pitch_markdown.strip()
        + "\n"
    )


def _extract_json_obj(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*", "", text.strip())
    cleaned = re.sub(r"\s*```$", "", cleaned.strip())
    s, e = cleaned.find("{"), cleaned.rfind("}")
    if s < 0 or e <= s:
        raise ValueError(f"No JSON object found in reviewer output: {cleaned[:300]}")
    return json.loads(cleaned[s : e + 1])


def normalize_review(raw: dict[str, Any], reviewer_name: str) -> dict[str, Any]:
    def _num(key: str) -> float:
        val = float(raw[key])
        if not (1.0 <= val <= 10.0):
            raise ValueError(f"{reviewer_name}: {key}={val} out of [1, 10]")
        return round(val, 2)

    verdict = str(raw.get("verdict") or "").strip()
    valid_verdicts = ("Clear Reject", "Borderline Reject", "Borderline Accept", "Clear Accept")
    if verdict not in valid_verdicts:
        # Map slight variants deterministically
        vl = verdict.lower()
        if "clear accept" in vl or "strong accept" in vl:
            verdict = "Clear Accept"
        elif "borderline accept" in vl or "weak accept" in vl:
            verdict = "Borderline Accept"
        elif "borderline reject" in vl or "weak reject" in vl:
            verdict = "Borderline Reject"
        else:
            verdict = "Clear Reject"

    tags = []
    for t in raw.get("failure_tags") or []:
        ts = str(t).strip().upper()
        if ts in VALID_FAILURE_TAGS and ts != "NONE" and ts not in tags:
            tags.append(ts)

    return {
        "reviewer": reviewer_name,
        "novelty": _num("novelty"),
        "soundness": _num("soundness"),
        "significance": _num("significance"),
        "overall": _num("overall"),
        "verdict": verdict,
        "scoop_risk_pct": max(0, min(100, int(round(float(raw.get("scoop_risk_pct") or 0))))),
        "failure_tags": tags,
        "prior_art_overlap": str(raw.get("prior_art_overlap") or "").strip(),
        "fatal_flaws": [str(x).strip() for x in (raw.get("fatal_flaws") or []) if str(x).strip()][:5],
        "salvageable_core": str(raw.get("salvageable_core") or "").strip(),
        "killer_control_required": str(raw.get("killer_control_required") or "").strip(),
        "actionable_upgrade": str(raw.get("actionable_upgrade") or "").strip(),
    }


def _run_claude_reviewer(prompt: str, timeout: int = 180) -> dict[str, Any]:
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    proc = subprocess.run(
        ["claude", "-p", "--tools", "", "--output-format", "text"],
        input=prompt,
        text=True,
        capture_output=True,
        timeout=timeout,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"claude reviewer failed ({proc.returncode}): {(proc.stdout + proc.stderr)[:400]}")
    return normalize_review(_extract_json_obj(proc.stdout), "claude-opus-5.5")


def _run_codex_reviewer(prompt: str, timeout: int = 180) -> dict[str, Any]:
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tf:
        out_path = Path(tf.name)
    try:
        proc = subprocess.run(
            ["codex", "exec", "--skip-git-repo-check", "-o", str(out_path), "-"],
            input=prompt,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"codex reviewer failed ({proc.returncode}): {(proc.stdout + proc.stderr)[:400]}")
        text = out_path.read_text(encoding="utf-8") if out_path.exists() else proc.stdout
        return normalize_review(_extract_json_obj(text), "openai-codex-gpt-6-luna")
    finally:
        out_path.unlink(missing_ok=True)


def aggregate_panel(
    reviews: list[dict[str, Any]],
    *,
    pitch_sha256: str,
    domain: str = "general",
    idea_title: str = "",
    accept_threshold: float = 6.5,
) -> dict[str, Any]:
    """Deterministically aggregate independent cold-start model reviews into a sealed receipt."""
    if not reviews:
        raise ValueError("Panel requires at least one reviewer response.")
    n = len(reviews)

    def _avg(key: str) -> float:
        return round(sum(r[key] for r in reviews) / n, 2)

    tag_counts = Counter()
    for r in reviews:
        for t in r["failure_tags"]:
            tag_counts[t] += 1

    verdicts = [r["verdict"] for r in reviews]
    accept_count = sum(1 for v in verdicts if "Accept" in v)
    mean_overall = _avg("overall")
    mean_novelty = _avg("novelty")
    mean_soundness = _avg("soundness")
    mean_significance = _avg("significance")
    mean_scoop = round(sum(r["scoop_risk_pct"] for r in reviews) / n, 1)

    if mean_overall >= accept_threshold and accept_count > n / 2 and mean_novelty >= 6.0 and mean_soundness >= 6.0:
        panel_decision = "PASS_TO_PILOT"
        status = "draft"
    elif mean_overall >= 5.0:
        panel_decision = "PIVOT_REQUIRED"
        status = "inspect"
    else:
        panel_decision = "REJECT_BEFORE_CODING"
        status = "inspect"

    core = {
        "schema_version": 1,
        "domain": domain,
        "idea_title": idea_title,
        "pitch_sha256": pitch_sha256,
        "n_reviewers": n,
        "reviewers": [r["reviewer"] for r in reviews],
        "mean_scores": {
            "novelty": mean_novelty,
            "soundness": mean_soundness,
            "significance": mean_significance,
            "overall": mean_overall,
            "scoop_risk_pct": mean_scoop,
        },
        "min_overall": min(r["overall"] for r in reviews),
        "max_overall": max(r["overall"] for r in reviews),
        "verdict_counts": dict(Counter(verdicts)),
        "failure_tag_counts": dict(tag_counts),
        "consensus_failure_tags": [t for t, c in tag_counts.items() if c >= max(2, (n + 1) // 2)],
        "panel_decision": panel_decision,
        "status": status,
        "reviews": reviews,
    }
    return {
        **core,
        "panel_sha256": _canon_sha256(core),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def verify_panel_receipt(panel_path: Path) -> dict[str, Any]:
    raw = json.loads(panel_path.read_text(encoding="utf-8"))
    recorded = raw.get("panel_sha256")
    if not recorded:
        raise ValueError(f"Panel receipt missing `panel_sha256`: {panel_path}")
    core = {k: v for k, v in raw.items() if k not in ("panel_sha256", "created_at")}
    actual = _canon_sha256(core)
    if actual != recorded:
        raise ValueError(f"Tampered panel receipt SHA-256 for {panel_path.name}: expected {recorded}, got {actual}")
    return raw


def run_panel(
    pitch_path: Path,
    *,
    output_path: Path,
    reviewers: list[str] | None = None,
    extra_review_paths: list[Path] | None = None,
    domain: str = "general",
    idea_title: str = "",
    accept_threshold: float = 6.5,
) -> dict[str, Any]:
    """Execute live cold-start multi-model reviewers in parallel + optional external review JSONs."""
    pitch_bytes = pitch_path.read_bytes()
    pitch_sha = hashlib.sha256(pitch_bytes).hexdigest()
    prompt = build_cold_start_prompt(pitch_bytes.decode("utf-8"))

    runners = {
        "claude": _run_claude_reviewer,
        "codex": _run_codex_reviewer,
    }
    chosen = reviewers if reviewers is not None else ["claude", "codex"]
    results: list[dict[str, Any]] = []

    if chosen:
        with ThreadPoolExecutor(max_workers=len(chosen)) as ex:
            futs = {}
            for name in chosen:
                if name not in runners:
                    raise ValueError(f"Unknown built-in panel reviewer: {name!r} (valid: {sorted(runners)})")
                futs[ex.submit(runners[name], prompt)] = name
            for fut in as_completed(futs):
                results.append(fut.result())

    for ep in extra_review_paths or []:
        raw = json.loads(ep.read_text(encoding="utf-8"))
        rname = str(raw.get("reviewer") or ep.stem)
        results.append(normalize_review(raw, rname))

    results.sort(key=lambda r: r["reviewer"])
    receipt = aggregate_panel(
        results,
        pitch_sha256=pitch_sha,
        domain=domain,
        idea_title=idea_title or pitch_path.stem,
        accept_threshold=accept_threshold,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt
