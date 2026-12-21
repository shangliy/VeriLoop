"""Stage 0 Domain Knowledge-Tree Builder & Verifier for VeriLoop.

Enforces researcher-grade domain mastery BEFORE generating any idea or running a tournament:
  1. Chronological Lineage (`generations` >= 3): maps how each era of top-tier papers diagnosed
     the previous era's limitation, what mechanism solved it, and what new limitation emerged.
  2. Dual-Track Limitation Taxonomy:
       - `cross_domain_transfer_limitations`: solvable by importing mature techniques from other fields.
       - `fundamental_problems`: deep contradictions requiring first-principles mathematical/paradigm abstraction.
  3. Cryptographic Binding (`tree_sha256`): seals `knowledge_tree.json` and emits `knowledge_tree.md`
     so Stage 2 (`workflow audit --knowledge-tree`) verifies every new idea traces back to a real
     open node in the field's lineage rather than shallow keyword gap-hunting.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _nonempty_str(obj: dict[str, Any], key: str, *, min_words: int = 3) -> str:
    val = str(obj.get(key) or "").strip()
    if len(val.split()) < min_words:
        raise ValueError(f"Field `{key}` must contain at least {min_words} words (got: {val!r}).")
    return val


def build_knowledge_tree(
    spec_path: Path,
    *,
    output_path: Path,
    brief_path: Path | None = None,
    frontier_packet_path: Path | None = None,
    min_generations: int = 3,
) -> dict[str, Any]:
    """Validate, optionally bind to frontier_papers.json, and SHA-256-seal a Stage 0 Knowledge Tree."""
    raw = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Knowledge tree spec must be a JSON object.")

    domain = str(raw.get("domain") or "").strip()
    if not domain:
        raise ValueError("Knowledge tree requires non-empty `domain`.")
    survey_scope = _nonempty_str(raw, "survey_scope", min_words=4)

    gens_raw = raw.get("generations")
    if not isinstance(gens_raw, list) or len(gens_raw) < min_generations:
        raise ValueError(f"Knowledge tree requires at least {min_generations} chronological `generations`.")

    generations = []
    for idx, g in enumerate(gens_raw, 1):
        if not isinstance(g, dict):
            raise ValueError(f"generations[{idx}] must be an object.")
        papers = [str(p).strip() for p in (g.get("representative_papers") or []) if str(p).strip()]
        if len(papers) < 2:
            raise ValueError(f"generations[{idx}] requires at least 2 `representative_papers`.")
        generations.append(
            {
                "era": str(g.get("era") or "").strip() or f"Gen {idx}",
                "representative_papers": papers,
                "prior_limitation_understood": _nonempty_str(g, "prior_limitation_understood", min_words=4),
                "core_mechanism": _nonempty_str(g, "core_mechanism", min_words=4),
                "new_limitation_introduced": _nonempty_str(g, "new_limitation_introduced", min_words=4),
            }
        )

    transfers_raw = raw.get("cross_domain_transfer_limitations")
    if not isinstance(transfers_raw, list) or not transfers_raw:
        raise ValueError("Knowledge tree requires at least 1 `cross_domain_transfer_limitations` entry.")
    transfers = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(transfers_raw, 1):
        if not isinstance(item, dict):
            raise ValueError(f"cross_domain_transfer_limitations[{idx}] must be an object.")
        tid = str(item.get("id") or f"T{idx}").strip()
        if tid in seen_ids:
            raise ValueError(f"Duplicate limitation id in knowledge tree: {tid}")
        seen_ids.add(tid)
        transfers.append(
            {
                "id": tid,
                "limitation": _nonempty_str(item, "limitation", min_words=4),
                "source_field_technique": _nonempty_str(item, "source_field_technique", min_words=3),
                "why_transfer_fits": _nonempty_str(item, "why_transfer_fits", min_words=4),
            }
        )

    funds_raw = raw.get("fundamental_problems")
    if not isinstance(funds_raw, list) or not funds_raw:
        raise ValueError("Knowledge tree requires at least 1 `fundamental_problems` entry.")
    fundamentals = []
    for idx, item in enumerate(funds_raw, 1):
        if not isinstance(item, dict):
            raise ValueError(f"fundamental_problems[{idx}] must be an object.")
        fid = str(item.get("id") or f"F{idx}").strip()
        if fid in seen_ids:
            raise ValueError(f"Duplicate limitation id in knowledge tree: {fid}")
        seen_ids.add(fid)
        fundamentals.append(
            {
                "id": fid,
                "paradox_title": str(item.get("paradox_title") or "").strip() or fid,
                "abstract_contradiction": _nonempty_str(item, "abstract_contradiction", min_words=5),
                "why_not_incremental_patch": _nonempty_str(item, "why_not_incremental_patch", min_words=5),
            }
        )

    frontier_sha = None
    if frontier_packet_path is not None:
        try:
            import idea_frontier
        except ImportError:
            from tools import idea_frontier
        fp = idea_frontier.verify_frontier_packet(frontier_packet_path)
        frontier_sha = fp["frontier_sha256"]

    core = {
        "schema_version": 1,
        "domain": domain,
        "survey_scope": survey_scope,
        "frontier_sha256": frontier_sha,
        "generations": generations,
        "cross_domain_transfer_limitations": transfers,
        "fundamental_problems": fundamentals,
    }
    tree = {
        **core,
        "tree_sha256": _canon_sha256(core),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(tree, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if brief_path is not None:
        brief_path.parent.mkdir(parents=True, exist_ok=True)
        brief_path.write_text(render_knowledge_tree_md(tree), encoding="utf-8")
    return tree


def verify_knowledge_tree(path: Path) -> dict[str, Any]:
    """Cryptographically verify a Stage 0 `knowledge_tree.json` on disk."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid knowledge tree JSON: {path}")
    core = {k: v for k, v in data.items() if k not in ("tree_sha256", "created_at")}
    recomputed = _canon_sha256(core)
    declared = str(data.get("tree_sha256") or "")
    if not declared or recomputed != declared:
        raise ValueError(
            f"Tampered knowledge_tree SHA-256 in {path}: expected {recomputed[:12]}, got {declared[:12]}"
        )
    return data


def render_knowledge_tree_md(tree: dict[str, Any]) -> str:
    lines = [
        f"# Stage 0 Domain Knowledge Tree: {tree['domain']}",
        f"- Scope: {tree['survey_scope']}",
        f"- Tree SHA-256: `{tree['tree_sha256']}`"
        + (f" | Frontier SHA-256: `{tree['frontier_sha256']}`" if tree.get("frontier_sha256") else ""),
        "",
        "## I. Evolution Lineage (Limitation -> Solution -> New Limitation)",
    ]
    for idx, g in enumerate(tree["generations"], 1):
        lines.append(f"### {idx}. {g['era']}")
        lines.append(f"- **Representative Papers**: {', '.join(g['representative_papers'])}")
        lines.append(f"- **Prior Limitation Understood**: {g['prior_limitation_understood']}")
        lines.append(f"- **Core Mechanism**: {g['core_mechanism']}")
        lines.append(f"- **New Limitation Introduced**: {g['new_limitation_introduced']}")
        lines.append("")

    lines.append("## II. Remaining Limitations: (A) Cross-Domain Transferable")
    for t in tree["cross_domain_transfer_limitations"]:
        lines.append(f"- **`[{t['id']}]`** {t['limitation']}")
        lines.append(f"  - *External Technique*: {t['source_field_technique']} — {t['why_transfer_fits']}")

    lines.extend(["", "## III. Remaining Limitations: (B) Fundamental Abstractions"])
    for f in tree["fundamental_problems"]:
        lines.append(f"- **`[{f['id']}]` {f['paradox_title']}**: {f['abstract_contradiction']}")
        lines.append(f"  - *Why Incremental Patches Fail*: {f['why_not_incremental_patch']}")

    return "\n".join(lines) + "\n"
