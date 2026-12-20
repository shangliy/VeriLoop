"""Unblind and compute exact statistics for the SIGIR 2026 50-paper multi-family blind ideation benchmark.

Verifies `design.sha256`, unblinds `judge_gemini_fwd.jsonl`, `judge_claude_rev.jsonl`, and
`mech_audit_claude.jsonl` via `blind_key.json`, computes Wilson 95% CIs, exact two-sided McNemar
p-values, dual-order cross-family unanimous win/loss/tie/split rates, and saves `results.json`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sys

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parent.parent
sys.path.insert(0, str(ROOT))

from tools.idea_workflow import aggregate_dual_order_judgments, exact_mcnemar_two_sided

GEN_ARMS = ("plain", "derive_v2", "workflow_v4", "claude_wf_v4")
ALL_ARMS = ("plain", "derive_v2", "workflow_v4", "claude_wf_v4", "ref")
KEY_PAIRS = [
    ("workflow_v4", "plain"),
    ("workflow_v4", "derive_v2"),
    ("workflow_v4", "ref"),
    ("claude_wf_v4", "plain"),
    ("claude_wf_v4", "derive_v2"),
    ("claude_wf_v4", "workflow_v4"),
    ("claude_wf_v4", "ref"),
    ("derive_v2", "plain"),
    ("derive_v2", "ref"),
    ("plain", "ref"),
]


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def verify_design_freeze() -> dict[str, bool]:
    checks = {}
    for line in (STUDY / "design.sha256").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected, fname = line.split()
        actual = hashlib.sha256((STUDY / fname).read_bytes()).hexdigest()
        checks[fname] = (actual == expected)
        if actual != expected:
            raise AssertionError(f"Frozen protocol mismatch for {fname}: expected {expected}, got {actual}")
    return checks


def load_jsonl_by_id(path: Path) -> dict[str, dict]:
    return {
        row["case_id"]: row
        for row in (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    }


def extract_pair_vote(judge_row: dict, slot_map: dict[str, str], arm_a: str, arm_b: str) -> str:
    """Return 'A' if arm_a beats arm_b, 'B' if arm_b beats arm_a, 'T' for tie."""
    inv = {arm: slot for slot, arm in slot_map.items()}
    sa, sb = inv[arm_a], inv[arm_b]
    na, nb = int(sa[1:]), int(sb[1:])
    if na < nb:
        verdict = judge_row["pairs"][f"{sa}_{sb}"].strip().upper()
        return verdict
    verdict = judge_row["pairs"][f"{sb}_{sa}"].strip().upper()
    if verdict == "A":
        return "B"
    if verdict == "B":
        return "A"
    return "T"


def word_stats() -> dict[str, dict]:
    out = {}
    math_re = re.compile(r"[=<>+\-*/_\\^α-ωΑ-Ω∈∑∏∇λμσ⟨⟩]|\b[A-Z]_[a-z0-9]|\b[a-z]_\{")
    for arm in ALL_ARMS:
        fname = f"{arm}.tsv"
        col = "ref_mechanism" if arm == "ref" else "mechanism"
        with (STUDY / fname).open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        lens = [len(r[col].split()) for r in rows]
        math_sym = [len(math_re.findall(r[col])) for r in rows]
        parens = [r[col].count("(") for r in rows]
        out[arm] = {
            "n": len(lens),
            "mean": round(sum(lens) / len(lens), 2),
            "min": min(lens),
            "max": max(lens),
            "math_sym_per_item": round(sum(math_sym) / len(lens), 2),
            "parens_per_item": round(sum(parens) / len(lens), 2),
        }
    return out


def compute_subset_metrics(
    case_ids: list[str],
    key_map: dict[str, dict],
    fwd: dict[str, dict],
    rev: dict[str, dict],
    audit: dict[str, dict],
) -> dict:
    # 1. Mechanism op_type & alignment per arm
    op_counts = {a: {"OP": 0, "WR": 0, "MS": 0} for a in GEN_ARMS}
    align_counts = {a: {"A": 0, "B": 0, "C": 0} for a in GEN_ARMS}
    op_by_case = {a: {} for a in GEN_ARMS}
    c_by_case = {a: {} for a in GEN_ARMS}

    for cid in case_ids:
        arow = audit.get(cid)
        if not arow or arow.get("status") == "api_safeguard_blocked":
            continue
        gmap = key_map[cid]["gen_audit"]
        for slot, arm in gmap.items():
            if slot not in arow:
                continue
            op = arow[slot]["op_type"]
            al = arow[slot]["align"]
            op_counts[arm][op] += 1
            align_counts[arm][al] += 1
            op_by_case[arm][cid] = (op == "OP")
            c_by_case[arm][cid] = (al == "C")

    arm_summary = {}
    for arm in GEN_ARMS:
        arm_n = sum(op_counts[arm].values())
        op_k = op_counts[arm]["OP"]
        wr_k = op_counts[arm]["WR"]
        c_k = align_counts[arm]["C"]
        arm_summary[arm] = {
            "n": arm_n,
            "op_type": op_counts[arm],
            "op_rate": round(op_k / arm_n, 4) if arm_n else 0.0,
            "op_wilson_95": list(wilson_ci(op_k, arm_n)),
            "wr_rate": round(wr_k / arm_n, 4) if arm_n else 0.0,
            "align": align_counts[arm],
            "drift_C_rate": round(c_k / arm_n, 4) if arm_n else 0.0,
            "drift_C_wilson_95": list(wilson_ci(c_k, arm_n)),
        }

    # Exact McNemar for OP and C-drift between generated arms on shared valid cases
    op_mcnemar = {}
    drift_mcnemar = {}
    for a, b in [
        ("workflow_v4", "plain"),
        ("workflow_v4", "derive_v2"),
        ("claude_wf_v4", "plain"),
        ("claude_wf_v4", "derive_v2"),
        ("claude_wf_v4", "workflow_v4"),
        ("derive_v2", "plain"),
    ]:
        shared = [cid for cid in case_ids if cid in op_by_case[a] and cid in op_by_case[b]]
        b_cnt = sum(1 for cid in shared if op_by_case[a][cid] and not op_by_case[b][cid])
        c_cnt = sum(1 for cid in shared if not op_by_case[a][cid] and op_by_case[b][cid])
        op_mcnemar[f"{a}_vs_{b}"] = {
            "n": len(shared),
            "a_only": b_cnt,
            "b_only": c_cnt,
            "mcnemar_p": round(exact_mcnemar_two_sided(b_cnt, c_cnt), 6),
        }
        db = sum(1 for cid in shared if c_by_case[a][cid] and not c_by_case[b][cid])
        dc = sum(1 for cid in shared if not c_by_case[a][cid] and c_by_case[b][cid])
        drift_mcnemar[f"{a}_vs_{b}"] = {
            "n": len(shared),
            "a_only_C": db,
            "b_only_C": dc,
            "mcnemar_p": round(exact_mcnemar_two_sided(db, dc), 6),
        }

    # 2. Dual-order cross-family blind pairwise comparisons on shared valid cases
    pairwise = {}
    for arm_a, arm_b in KEY_PAIRS:
        fwd_votes = {}
        rev_votes = {}
        for cid in case_ids:
            fmap = key_map[cid]["forward"]
            rmap = key_map[cid]["reverse"]
            if arm_a in fmap.values() and arm_b in fmap.values():
                if cid in fwd and fwd[cid].get("status") != "api_safeguard_blocked":
                    fwd_votes[cid] = extract_pair_vote(fwd[cid], fmap, arm_a, arm_b)
            if arm_a in rmap.values() and arm_b in rmap.values():
                if cid in rev and rev[cid].get("status") != "api_safeguard_blocked":
                    rev_votes[cid] = extract_pair_vote(rev[cid], rmap, arm_a, arm_b)
        agg = aggregate_dual_order_judgments(fwd_votes, rev_votes)
        # Also record full forward-only count (e.g., n=50 when 1 case is Claude-blocked)
        agg["forward_total_n"] = len(fwd_votes)
        agg["reverse_total_n"] = len(rev_votes)
        agg["forward"]["mcnemar_p"] = round(
            exact_mcnemar_two_sided(agg["forward"]["A"], agg["forward"]["B"]), 6
        )
        agg["reverse"]["mcnemar_p"] = round(
            exact_mcnemar_two_sided(agg["reverse"]["A"], agg["reverse"]["B"]), 6
        )
        pairwise[f"{arm_a}_vs_{arm_b}"] = agg

    return {
        "n_cases_requested": len(case_ids),
        "arms": arm_summary,
        "op_mcnemar": op_mcnemar,
        "drift_C_mcnemar": drift_mcnemar,
        "pairwise": pairwise,
    }


def main():
    freeze_ok = verify_design_freeze()
    key_map = json.loads((STUDY / "blind_key.json").read_text(encoding="utf-8"))
    fwd = load_jsonl_by_id(STUDY / "judge_gemini_fwd.jsonl")
    rev = load_jsonl_by_id(STUDY / "judge_claude_rev.jsonl")
    audit = load_jsonl_by_id(STUDY / "mech_audit_claude.jsonl")

    all_ids = sorted(key_map.keys())
    assert len(all_ids) == 50
    assert set(fwd) == set(all_ids), f"Gemini fwd mismatch: {len(fwd)}"
    assert set(rev) == set(all_ids), f"Claude rev mismatch: {len(rev)}"
    assert set(audit) == set(all_ids), f"Claude audit mismatch: {len(audit)}"

    hint_dist = {"no": 0, "unclear": 0, "yes": 0, "api_safeguard_blocked": 0}
    faithful_dist = {"yes": 0, "no": 0, "api_safeguard_blocked": 0}
    blocked_audit_ids = []
    strict_ids = []
    non_yes_ids = []
    for cid in all_ids:
        if audit[cid].get("status") == "api_safeguard_blocked":
            hint_dist["api_safeguard_blocked"] += 1
            faithful_dist["api_safeguard_blocked"] += 1
            blocked_audit_ids.append(cid)
            continue
        h = audit[cid]["hint"]
        fa = audit[cid]["faithful"]
        hint_dist[h] += 1
        faithful_dist[fa] += 1
        if h == "no" and fa == "yes":
            strict_ids.append(cid)
        if h != "yes" and fa == "yes":
            non_yes_ids.append(cid)

    # Regime breakdown
    tasks = {r["case_id"]: r for r in csv.DictReader((STUDY / "tasks.tsv").open(encoding="utf-8"), delimiter="\t")}
    regime_counts = {}
    for t in tasks.values():
        r = t["deployment_regime"]
        regime_counts[r] = regime_counts.get(r, 0) + 1

    # Gate stats
    wf_gate = json.loads((STUDY / "workflow_v4_gate_stats.json").read_text(encoding="utf-8"))
    cl_gate = json.loads((STUDY / "claude_wf_v4_gate_stats.json").read_text(encoding="utf-8"))

    # Position bias check: across all raw pairwise slots, how often does judge pick A vs B vs T?
    pos_bias = {}
    for label, jdict in [("gemini_forward", fwd), ("claude_reverse", rev)]:
        ca = cb = ct = blocked = 0
        for row in jdict.values():
            if row.get("status") == "api_safeguard_blocked":
                blocked += 1
                continue
            for v in row["pairs"].values():
                if v == "A":
                    ca += 1
                elif v == "B":
                    cb += 1
                else:
                    ct += 1
        pos_bias[label] = {
            "first_slot_A": ca,
            "second_slot_B": cb,
            "tie_T": ct,
            "total_pairs": ca + cb + ct,
            "api_safeguard_blocked_cases": blocked,
        }

    results = {
        "design_freeze_verified": freeze_ok,
        "corpus_size": len(all_ids),
        "regime_counts": regime_counts,
        "word_counts": word_stats(),
        "blinding_audit": {
            "hint": hint_dist,
            "faithful": faithful_dist,
            "strict_clean_n": len(strict_ids),
            "non_hint_yes_n": len(non_yes_ids),
            "api_safeguard_blocked_ids": blocked_audit_ids,
        },
        "position_bias_diagnostics": pos_bias,
        "hard_gate_stats": {
            "workflow_v4_gemini": wf_gate,
            "claude_wf_v4_claude": cl_gate,
        },
        "full_50": compute_subset_metrics(all_ids, key_map, fwd, rev, audit),
        "non_hint_yes": compute_subset_metrics(non_yes_ids, key_map, fwd, rev, audit),
        "strict_clean": compute_subset_metrics(strict_ids, key_map, fwd, rev, audit),
    }

    out_path = STUDY / "results.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Verified design freeze and wrote {out_path}")
    print(f"Blinding audit: hint={hint_dist}, faithful={faithful_dist}, strict_clean={len(strict_ids)}/{len(all_ids)-len(blocked_audit_ids)}")
    print("\n=== MECHANISM & DRIFT ===")
    for arm, st in results["full_50"]["arms"].items():
        print(
            f"  {arm:14s}: OP={st['op_type']['OP']}/{st['n']} ({st['op_rate']*100:.1f}%) "
            f"WR={st['op_type']['WR']} MS={st['op_type']['MS']} | "
            f"Align A={st['align']['A']} B={st['align']['B']} C(drift)={st['align']['C']}"
        )
    print("\n=== DUAL-ORDER CROSS-FAMILY PAIRWISE (Unanimous A / B / T / Split | p) ===")
    for pair, pstat in results["full_50"]["pairwise"].items():
        print(
            f"  {pair:28s} (n={pstat['n']}): Unan {pstat['unanimous_A']:2d}-{pstat['unanimous_B']:2d} "
            f"(T={pstat['both_tie']}, Split={pstat['split']}, p={pstat['mcnemar_p_unanimous']}) | "
            f"GemFwd {pstat['forward']['A']}-{pstat['forward']['B']} "
            f"ClaRev {pstat['reverse']['A']}-{pstat['reverse']['B']}"
        )


if __name__ == "__main__":
    main()
