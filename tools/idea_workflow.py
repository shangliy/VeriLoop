"""End-to-end VeriLoop Idea Generation Workflow Engine (InsightPro -> derive_v2 -> 97cef50 Hard Gate & Repair -> Anchored Blind Eval).

Synthesizes 2026 frontier ideation architecture lessons (InsightPro, AgentIdeaBench, AlphaIdeaBench,
IdeaScientist, IdeaTrail, Cogentic, RCI, and position-bias-free anchored blind ranking) with
VeriLoop's hardened deterministic anti-wrapper, deployment-regime, and provenance gates:

  1. `prepare`: Harvests real target-domain problems + strictly out-of-domain InsightPro insights
                (optional year/domain isolation for leak-free blind evaluation) and pre-cutoff
                arXiv neighbors, emitting a SHA-256-locked `workflow_bundle.json` and lean `derive_v2`
                prompt brief (keeping generation prompts lean while offloading guards to deterministic checks).
  2. `audit`  : Runs hardened `idea_mechanism.derive()` (full inflected stems, anti-passive-wrapper,
                hybrid/unspecified blocks, clause-level negation awareness, mandatory regime &
                second-order bottleneck checks, cryptographic InsightPro packet verification) and,
                when `status == "inspect"`, emits a surgical Generator-Advisor repair prompt (`IdeaTrail`).
  3. `score`  : Aggregates dual-order (forward + reversed) cross-family blind pairwise judgments to
                eliminate position bias and compute exact unanimous win/loss/tie & McNemar stats.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any

try:
    import idea_evolve
    import idea_frontier
    import idea_insightpro
    import idea_knowledge
    import idea_mechanism
    import idea_neighbors
except ImportError:
    from tools import idea_evolve, idea_frontier, idea_insightpro, idea_knowledge, idea_mechanism, idea_neighbors


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_repair_prompt(spec: dict[str, Any], gate_result: dict[str, Any]) -> str:
    """Emit a surgical Generator-Advisor repair brief targeting ONLY deterministic gate findings."""
    findings = gate_result.get("findings") or []
    if not findings:
        return ""
    lines = [
        "# VeriLoop Deterministic Advisor Repair Brief",
        f"- Current Gate Status: {gate_result.get('status')} ({len(findings)} finding(s))",
        f"- Declared Regime: {gate_result.get('deployment_regime')}",
        f"- Classified Operator: {gate_result.get('selected_operator_class')}",
        "",
        "## Exact Findings to Resolve (Do NOT change the core research task)",
    ]
    for idx, f in enumerate(findings, 1):
        lines.append(f"{idx}. [{f['code']}] {f['detail']}")
    lines.extend(
        [
            "",
            "## Surgical Repair Instructions",
            "- Rewrite ONLY the fields required to eliminate every finding above.",
            "- If `REGIME_TRAINING_VIOLATION` or `REGIME_WHITEBOX_VIOLATION` fired, redesign the operator strictly within the declared `deployment_regime` without hidden weight updates or forbidden internal access.",
            "- If `EXTERNAL_WRAPPER_ONLY`, `HYBRID_WRAPPER_REQUIRES_JUSTIFICATION`, or `UNSPECIFIED_INTERNAL_OPERATOR` fired, replace the post-hoc filter/threshold/rule with a concrete internal rewrite (representation, compute placement, supervision/loss, or decoding/index operator).",
            "- If `MEMORY_REPEATED_FAILURE_AXIS` or `MEMORY_REPEATED_FAILURE_INSIGHT` fired, pivot to an untried orthogonal operator axis / cross-domain insight OR add a substantive `prior_failure_override` (>=5 words) explaining the exact structural fix over past failed pilots.",
            "- Re-run `./veriloop ideate workflow audit` until `status == 'draft'` and `findings == []`.",
        ]
    )
    return "\n".join(lines) + "\n"


def prepare_workflow(
    query: str,
    *,
    workspace: Path,
    cross_query: str | None = None,
    domain: str | None = None,
    lang: str = "en",
    corpus: list[Path] | None = None,
    cutoff: str | None = None,
    neighbor_limit: int = 2,
    exclude_ids: list[str] | None = None,
    base_url: str | None = None,
    memory_priors_path: Path | None = None,
    frontier_query: str | None = None,
    frontier_extra_queries: list[str] | None = None,
    frontier_since_year: int = 2025,
    frontier_limit: int = 25,
    frontier_fetcher=None,
    fetcher=None,
) -> dict[str, Any]:
    """Stage 1: Harvest InsightPro packet + live 2025-2026 arXiv/OpenAlex frontier radar + optional neighbors & evolution priors."""
    workspace.mkdir(parents=True, exist_ok=True)
    pkt = idea_insightpro.harvest(
        query,
        cross_query=cross_query,
        domain=domain,
        lang=lang,
        base_url=base_url,
        fetcher=fetcher,
    )
    pkt_path = workspace / "insightpro_packet.json"
    brief_path = workspace / "insightpro_brief.md"
    idea_insightpro.write_packet(pkt, pkt_path, brief_path)

    frontier_pkt = None
    frontier_path = None
    frontier_brief_name = None
    if frontier_query:
        frontier_pkt = idea_frontier.harvest_frontier(
            frontier_query,
            since_year=frontier_since_year,
            limit=frontier_limit,
            extra_queries=frontier_extra_queries,
            fetcher=frontier_fetcher,
        )
        frontier_path = workspace / "frontier_papers.json"
        fb_path = workspace / "frontier_brief.md"
        idea_frontier.write_frontier_packet(frontier_pkt, frontier_path, fb_path)
        frontier_brief_name = fb_path.name

    topic_neighbors = None
    topic_path = None
    if corpus and cutoff:
        topic_neighbors = idea_neighbors.search(
            corpus, query, cutoff, neighbor_limit, exclude_ids or []
        )
        topic_path = workspace / "topic_neighbors.json"
        topic_path.write_text(json.dumps(topic_neighbors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    priors_sha = None
    evolution_brief_name = None
    stagnation_detected = False
    if memory_priors_path is not None:
        priors = idea_evolve.load_verified_priors(memory_priors_path)
        priors_sha = priors["priors_sha256"]
        stagnation_detected = bool((priors.get("stagnation_guard") or {}).get("stagnation_detected"))
        ev_brief = workspace / "evolution_brief.md"
        ev_brief.write_text(idea_evolve.render_evolution_brief(priors), encoding="utf-8")
        evolution_brief_name = ev_brief.name

    bundle_core = {
        "schema_version": 1,
        "query": query,
        "cross_query": cross_query or query,
        "insightpro_packet_path": pkt_path.name,
        "insightpro_packet_sha256": pkt["packet_sha256"],
        "primary_domain": pkt["primary_domains"][0]["id"],
        "problem_ids": [p["id"] for p in pkt["problems"]],
        "cross_domain_insight_ids": [i["id"] for i in pkt["cross_domain_insights"]],
        "frontier_papers_path": frontier_path.name if frontier_path else None,
        "frontier_papers_sha256": frontier_pkt["frontier_sha256"] if frontier_pkt else None,
        "frontier_brief_path": frontier_brief_name,
        "frontier_year_counts": frontier_pkt["year_counts"] if frontier_pkt else None,
        "topic_neighbors_path": topic_path.name if topic_path else None,
        "cutoff": cutoff,
        "evolution_priors_sha256": priors_sha,
        "evolution_brief_path": evolution_brief_name,
        "stagnation_detected": stagnation_detected,
    }
    bundle = {
        **bundle_core,
        "bundle_sha256": _canon_sha256(bundle_core),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (workspace / "workflow_bundle.json").write_text(
        json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return bundle


def audit_workflow(
    spec_path: Path,
    *,
    output_path: Path,
    insightpro_packet_path: Path | None = None,
    frontier_packet_path: Path | None = None,
    knowledge_tree_path: Path | None = None,
    pitch_path: Path | None = None,
    repair_brief_path: Path | None = None,
    memory_priors_path: Path | None = None,
    strict_novelty: bool = False,
) -> dict[str, Any]:
    """Stage 2: Run hardened mechanism gate (+ strict-novelty, Stage 0 knowledge tree, 2025-2026 frontier & memory guards)."""
    raw = spec_path.read_bytes()
    spec = json.loads(raw.decode("utf-8"))
    gate = idea_mechanism.derive(
        spec,
        base_dir=spec_path.parent,
        insightpro_packet_path=insightpro_packet_path,
        strict_novelty=strict_novelty,
        frontier_packet_path=frontier_packet_path,
        pitch_path=pitch_path,
    )
    if knowledge_tree_path is not None:
        tree = idea_knowledge.verify_knowledge_tree(knowledge_tree_path)
        valid_ids = {
            str(x.get("id"))
            for pool in (tree.get("cross_domain_transfer_limitations") or [], tree.get("fundamental_problems") or [])
            for x in pool
            if isinstance(x, dict) and x.get("id")
        }
        kt_prov = spec.get("knowledge_tree_provenance")
        kt_findings: list[dict[str, str]] = []
        if not isinstance(kt_prov, dict):
            kt_findings.append(
                {
                    "code": "MISSING_KNOWLEDGE_TREE_PROVENANCE",
                    "detail": "Auditing with `--knowledge-tree` requires `knowledge_tree_provenance` (`tree_sha256`, `target_problem_id`) in spec.json.",
                }
            )
        else:
            claimed_sha = str(kt_prov.get("tree_sha256") or "").strip()
            target_id = str(kt_prov.get("target_problem_id") or "").strip()
            if claimed_sha and claimed_sha.lower() != tree["tree_sha256"].lower():
                kt_findings.append(
                    {
                        "code": "KNOWLEDGE_TREE_SHA256_MISMATCH",
                        "detail": f"Claimed tree_sha256 ({claimed_sha[:12]}...) != verified {tree['tree_sha256'][:12]}...",
                    }
                )
            if target_id not in valid_ids:
                kt_findings.append(
                    {
                        "code": "KNOWLEDGE_TREE_TARGET_NOT_FOUND",
                        "detail": f"target_problem_id={target_id!r} not in verified Stage 0 knowledge tree ({sorted(valid_ids)}).",
                    }
                )
        gate["knowledge_tree_provenance"] = {
            "tree_sha256": tree["tree_sha256"],
            "valid_problem_ids": sorted(valid_ids),
            "verified": not kt_findings,
        }
        if kt_findings:
            gate["findings"] = list(gate.get("findings") or []) + kt_findings
            gate["status"] = "inspect"
    if memory_priors_path is not None:
        priors = idea_evolve.load_verified_priors(memory_priors_path)
        mem_findings = idea_evolve.check_memory_guards(spec, priors)
        gate["evolution_priors_sha256"] = priors["priors_sha256"]
        if mem_findings:
            gate["findings"] = list(gate.get("findings") or []) + mem_findings
            gate["status"] = "inspect"
    gate["spec_sha256"] = hashlib.sha256(raw).hexdigest()
    repair = build_repair_prompt(spec, gate)
    gate["needs_repair"] = bool(gate["findings"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(gate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if repair_brief_path is not None and repair:
        repair_brief_path.parent.mkdir(parents=True, exist_ok=True)
        repair_brief_path.write_text(repair, encoding="utf-8")
    return gate


def exact_mcnemar_two_sided(b: int, c: int) -> float:
    """Exact two-sided binomial McNemar p-value for discordant pairs (b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def aggregate_dual_order_judgments(
    forward_votes: dict[str, str],
    reverse_votes: dict[str, str],
) -> dict[str, Any]:
    """Combine forward-order and reversed-order cross-family pairwise votes ('A'|'B'|'T').

    Eliminates position bias: a unanimous win requires BOTH judges (in opposite presentation orders)
    to prefer the same arm. Disagreements are recorded transparently as `split`.
    """
    keys = sorted(set(forward_votes) & set(reverse_votes))
    unanimous_a = unanimous_b = both_tie = split = 0
    fwd_a = fwd_b = fwd_t = 0
    rev_a = rev_b = rev_t = 0
    for k in keys:
        f = forward_votes[k].strip().upper()
        r = reverse_votes[k].strip().upper()
        if f == "A":
            fwd_a += 1
        elif f == "B":
            fwd_b += 1
        else:
            fwd_t += 1
        if r == "A":
            rev_a += 1
        elif r == "B":
            rev_b += 1
        else:
            rev_t += 1

        if f == "A" and r == "A":
            unanimous_a += 1
        elif f == "B" and r == "B":
            unanimous_b += 1
        elif f == "T" and r == "T":
            both_tie += 1
        else:
            split += 1

    return {
        "n": len(keys),
        "unanimous_A": unanimous_a,
        "unanimous_B": unanimous_b,
        "both_tie": both_tie,
        "split": split,
        "forward": {"A": fwd_a, "B": fwd_b, "T": fwd_t},
        "reverse": {"A": rev_a, "B": rev_b, "T": rev_t},
        "mcnemar_p_unanimous": round(exact_mcnemar_two_sided(unanimous_a, unanimous_b), 6),
    }
