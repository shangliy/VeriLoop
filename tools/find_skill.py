#!/usr/bin/env python3
"""Unified Tiered Bilingual Skill Router for VeriLoop (+ External AERS / K-Dense Mounts).

Inspired by AERS's `scripts/find-skill.py` + `catalog/skills.json` progressive-disclosure
router: instead of flat-installing 100-1,300+ skills into an agent's context window,
index and rank skills on demand (EN + ZH queries), prioritizing VeriLoop core skills
while seamlessly searching optional mounted external collections (e.g., AERS or K-Dense).

Usage:
  ./veriloop find-skill "降低中文论文 AIGC 率 顶刊润色" -k 5
  ./veriloop find-skill "staggered DiD event study" --extra-skills-dir /path/to/AERS/skills
  ./veriloop find-skill --build-catalog
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "skills"
GROUPS_TSV = REPO_ROOT / "tools/skill-groups.tsv"
DEFAULT_CATALOG = REPO_ROOT / "catalog/skills.json"

CORE_SKILLS = frozenset({
    "research-loop",
    "verifiable-gate",
    "venue-polish",
    "bestpaper-writing",
    "milestone-dual-audit",
})

BILINGUAL_SYNONYMS: list[tuple[re.Pattern[str], list[str]]] = [
    (re.compile(r"(?:降\s*aigc|去\s*ai|ai\s*腔|aigc|humanize|de-?ai)", re.I), ["venue-polish", "polish", "de-ai", "style", "bestpaper"]),
    (re.compile(r"(?:顶刊|顶会|润色|论文润色|ssci|cssci)", re.I), ["venue-polish", "bestpaper-writing", "paper-writing", "polish"]),
    (re.compile(r"(?:主图|架构图|流程图|画图|配图|插图|figure\s*1|teaser|diagram)", re.I), ["figure-spec", "paper-figure", "paper-illustration", "mermaid-diagram", "visualization"]),
    (re.compile(r"(?:引用|引文|文献核验|假引用|bibtex|citation)", re.I), ["citation-audit", "citation-crosscheck", "arxiv", "openalex", "semantic-scholar"]),
    (re.compile(r"(?:审稿|评审|反驳|rebuttal|peer\s*review)", re.I), ["rebuttal", "research-review", "auto-review-loop", "milestone-dual-audit", "kill-argument"]),
    (re.compile(r"(?:因果|计量|双重差分|工具变量|断点回归|did|rdd|scm|dml|statspai)", re.I), ["causal", "econometrics", "did", "iv", "rdd", "robustness"]),
    (re.compile(r"(?:证明|定理|lean|proof)", re.I), ["proof-writer", "proof-checker", "proof-orchestrator", "lean-formalize"]),
    (re.compile(r"(?:实验|跑实验|gpu|消融|ablation)", re.I), ["run-experiment", "experiment-plan", "ablation-planner", "research-loop", "verifiable-gate"]),
    (re.compile(r"(?:查新|选题|idea|创新点)", re.I), ["idea-discovery", "idea-creator", "novelty-check", "research-lit"]),
    (re.compile(r"(?:专利|patent)", re.I), ["patent-pipeline", "prior-art-search", "claims-drafting"]),
]


def _parse_frontmatter(skill_md: Path) -> dict[str, str]:
    text = skill_md.read_text(encoding="utf-8", errors="ignore")
    out = {"name": skill_md.parent.name, "description": "", "line_count": str(len(text.splitlines()))}
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return out
    fm = m.group(1)
    nm = re.search(r"^name:\s*(.+)$", fm, re.M)
    if nm:
        out["name"] = nm.group(1).strip().strip("\"'")
    dm = re.search(r"^description:\s*(.+)$", fm, re.M)
    if dm:
        desc = dm.group(1).strip().strip("\"'")
        if desc in (">-", "|", ">", "|-"):
            # Multiline YAML scalar
            lines = []
            after = fm[dm.end() :].splitlines()
            for ln in after:
                if ln.startswith("  ") or ln.startswith("\t"):
                    lines.append(ln.strip())
                elif ln.strip():
                    break
            desc = " ".join(lines)
        out["description"] = desc
    return out


def _load_skill_groups() -> dict[str, dict[str, str]]:
    meta: dict[str, dict[str, str]] = {}
    if not GROUPS_TSV.is_file():
        return meta
    for line in GROUPS_TSV.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if fields[0] == "skill" and len(fields) >= 5:
            meta[fields[1]] = {
                "group": fields[2],
                "requires": fields[3],
                "short_zh": fields[4].strip(),
            }
    return meta


def discover_skills(
    *,
    skills_root: Path = SKILLS_DIR,
    extra_dirs: list[str | Path] | None = None,
) -> list[dict[str, Any]]:
    """Discover all VeriLoop skills + optional external AERS/K-Dense skill directories."""
    groups_meta = _load_skill_groups()
    records: list[dict[str, Any]] = []

    # 1. Native VeriLoop skills
    if skills_root.is_dir():
        for entry in sorted(skills_root.iterdir()):
            if not entry.is_dir() or entry.name.startswith("skills-codex") or entry.name == "shared-references":
                continue
            sm = entry / "SKILL.md"
            if not sm.is_file():
                continue
            fm = _parse_frontmatter(sm)
            name = fm["name"] or entry.name
            gm = groups_meta.get(entry.name, {})
            tier = "core" if entry.name in CORE_SKILLS else "lifecycle"
            records.append(
                {
                    "name": name,
                    "dir_name": entry.name,
                    "qualified_name": f"veriloop::{entry.name}",
                    "source": "veriloop",
                    "tier": tier,
                    "group": gm.get("group", "ungrouped"),
                    "description": fm["description"],
                    "short_zh": gm.get("short_zh", ""),
                    "line_count": int(fm["line_count"]),
                    "path": str(sm.relative_to(REPO_ROOT)),
                }
            )

    # 2. Optional external mounted collections (e.g., AERS or K-Dense local checkout)
    for raw_dir in extra_dirs or []:
        ed = Path(raw_dir).resolve()
        if not ed.is_dir():
            continue
        src_tag = re.sub(r"[^a-zA-Z0-9_-]+", "_", ed.parent.name if ed.name == "skills" else ed.name).strip("_").lower() or "external"
        for sm in sorted(ed.rglob("SKILL.md")):
            rel_parts = sm.relative_to(ed).parts
            if any(p.startswith("skills-codex") or p.startswith(".") for p in rel_parts):
                continue
            fm = _parse_frontmatter(sm)
            name = fm["name"] or sm.parent.name
            records.append(
                {
                    "name": name,
                    "dir_name": sm.parent.name,
                    "qualified_name": f"{src_tag}::{name}",
                    "source": src_tag,
                    "tier": "external",
                    "group": src_tag,
                    "description": fm["description"],
                    "short_zh": "",
                    "line_count": int(fm["line_count"]),
                    "path": str(sm),
                }
            )

    return records


def build_catalog(out_path: str | Path = DEFAULT_CATALOG, *, extra_dirs: list[str | Path] | None = None) -> dict[str, Any]:
    skills = discover_skills(extra_dirs=extra_dirs)
    payload = {
        "schema_version": 1,
        "count": len(skills),
        "skills": skills,
    }
    op = Path(out_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def _tokenize(text: str) -> list[str]:
    en = re.findall(r"[a-z0-9][a-z0-9_-]{1,}", text.lower())
    # CJK bigrams + single chars for Chinese task matching
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", text)
    zh_tokens: list[str] = []
    for run in cjk_runs:
        if len(run) <= 2:
            zh_tokens.append(run)
        else:
            for i in range(len(run) - 1):
                zh_tokens.append(run[i : i + 2])
    return en + zh_tokens


def rank_skills(
    query: str,
    skills: list[dict[str, Any]],
    *,
    top_k: int = 5,
    tier_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Rank skills by bilingual lexical + synonym relevance with tiered curation priority."""
    q_tokens = set(_tokenize(query))
    expanded: set[str] = set()
    for rx, syns in BILINGUAL_SYNONYMS:
        if rx.search(query):
            expanded.update(syns)

    tier_bonus = {"core": 1.4, "lifecycle": 0.4, "external": 0.0}
    scored: list[tuple[float, dict[str, Any]]] = []
    seen_bare_names: set[str] = set()

    for sk in skills:
        if tier_filter and sk.get("tier") != tier_filter:
            continue
        name_l = str(sk.get("name", "")).lower()
        dir_l = str(sk.get("dir_name", "")).lower()
        blob = " ".join(
            [name_l, dir_l, str(sk.get("group", "")), str(sk.get("description", "")), str(sk.get("short_zh", ""))]
        )
        doc_tokens = set(_tokenize(blob))
        if not doc_tokens:
            continue

        score = 0.0
        # Exact/substring match on skill name
        for tok in q_tokens:
            if tok == name_l or tok == dir_l:
                score += 6.0
            elif tok in name_l or tok in dir_l:
                score += 3.0
            elif tok in doc_tokens:
                score += 1.6
            elif len(tok) >= 2 and tok in blob.lower():
                score += 0.9

        # Bilingual synonym expansion hits
        for syn in expanded:
            if syn == name_l or syn == dir_l:
                score += 4.5
            elif syn in doc_tokens or syn in blob.lower():
                score += 1.8

        if score <= 0.0:
            continue
        final_score = score + tier_bonus.get(str(sk.get("tier", "")), 0.0)
        scored.append((round(final_score, 3), sk))

    scored.sort(key=lambda x: (-x[0], x[1]["qualified_name"]))

    # Deduplicate flat collisions while preserving highest-ranked copy
    results: list[dict[str, Any]] = []
    for sc, sk in scored:
        bare = str(sk.get("name", "")).lower()
        if bare in seen_bare_names:
            continue
        seen_bare_names.add(bare)
        results.append({**sk, "score": sc})
        if len(results) >= top_k:
            break
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Unified Tiered Bilingual Skill Router for VeriLoop (+ AERS/K-Dense)")
    ap.add_argument("query", nargs="?", default="", help="English or Chinese research task query")
    ap.add_argument("-k", "--top-k", type=int, default=5, help="Max results to return (default: 5)")
    ap.add_argument("--tier", choices=["core", "lifecycle", "external"], default=None, help="Optional tier filter")
    ap.add_argument("--extra-skills-dir", action="append", default=[], help="Mount external AERS/K-Dense skills directory")
    ap.add_argument("--build-catalog", action="store_true", help="Rebuild machine-readable catalog/skills.json")
    ap.add_argument("--catalog-out", default=str(DEFAULT_CATALOG), help="Output path for --build-catalog")
    ap.add_argument("--json", action="store_true", help="Output JSON")
    args = ap.parse_args(argv)

    if args.build_catalog:
        cat = build_catalog(args.catalog_out, extra_dirs=args.extra_skills_dir)
        if args.json:
            print(json.dumps(cat, indent=2, ensure_ascii=False))
        else:
            print(f"SKILL_CATALOG: wrote {cat['count']} skills -> {args.catalog_out}")
        if not args.query.strip():
            return 0

    if not args.query.strip():
        ap.print_help()
        return 2

    if not args.extra_skills_dir and Path(args.catalog_out).is_file():
        skills = json.loads(Path(args.catalog_out).read_text(encoding="utf-8")).get("skills", [])
    else:
        skills = discover_skills(extra_dirs=args.extra_skills_dir)

    hits = rank_skills(args.query, skills, top_k=args.top_k, tier_filter=args.tier)
    if args.json:
        print(json.dumps({"query": args.query, "count": len(hits), "results": hits}, indent=2, ensure_ascii=False))
        return 0

    print(f"FIND_SKILL ({len(hits)} hits for {args.query!r}):")
    for idx, h in enumerate(hits, 1):
        desc = h.get("short_zh") or h.get("description") or ""
        print(f"  {idx}. [{h['tier']}] {h['qualified_name']} (score={h['score']}) -> {h['path']}")
        if desc:
            print(f"     {desc[:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
