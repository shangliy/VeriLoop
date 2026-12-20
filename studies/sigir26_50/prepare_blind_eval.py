"""Build anonymized, deterministically shuffled forward & reversed blind evaluation displays for SIGIR 2026 50-paper benchmark."""

import csv
import hashlib
import json
from pathlib import Path

STUDY = Path(__file__).resolve().parent
ARMS = ("plain", "derive_v2", "workflow_v4", "claude_wf_v4", "ref")


def load_tsv(path: Path, val_col: str) -> dict[str, str]:
    with path.open(encoding="utf-8") as f:
        return {r["case_id"]: r[val_col].strip() for r in csv.DictReader(f, delimiter="\t")}


def main():
    tasks = list(csv.DictReader((STUDY / "tasks.tsv").open(encoding="utf-8"), delimiter="\t"))
    sources = {r["case_id"]: r for r in json.loads((STUDY / "sources.json").read_text(encoding="utf-8"))}

    arm_texts = {
        "plain": load_tsv(STUDY / "plain.tsv", "mechanism"),
        "derive_v2": load_tsv(STUDY / "derive_v2.tsv", "mechanism"),
        "workflow_v4": load_tsv(STUDY / "workflow_v4.tsv", "mechanism"),
        "claude_wf_v4": load_tsv(STUDY / "claude_wf_v4.tsv", "mechanism"),
        "ref": load_tsv(STUDY / "ref.tsv", "ref_mechanism"),
    }
    for arm, d in arm_texts.items():
        if arm == "claude_wf_v4":
            assert len(d) >= 48, f"Arm {arm} has only {len(d)} rows"
        else:
            assert len(d) == 50, f"Arm {arm} has {len(d)} rows (expected 50)"

    forward_display = []
    reverse_display = []
    mech_audit_display = []
    key_map = {}

    for t in tasks:
        cid = t["case_id"]
        present_arms = [a for a in ARMS if cid in arm_texts[a]]
        missing_arms = [a for a in ARMS if cid not in arm_texts[a]]
        # Deterministic per-case permutation of present arms
        order = sorted(
            present_arms,
            key=lambda a: hashlib.sha256(f"sigir26:{cid}:{a}".encode("utf-8")).hexdigest(),
        )
        fwd_slots = {f"M{i+1}": arm_texts[a][cid] for i, a in enumerate(order)}
        rev_order = list(reversed(order))
        rev_slots = {f"M{i+1}": arm_texts[a][cid] for i, a in enumerate(rev_order)}

        key_map[cid] = {
            "forward": {f"M{i+1}": a for i, a in enumerate(order)},
            "reverse": {f"M{i+1}": a for i, a in enumerate(rev_order)},
            "missing_arms": missing_arms,
        }
        forward_display.append(
            {
                "case_id": cid,
                "domain": t["domain"],
                "deployment_regime": t["deployment_regime"],
                "task_brief": t["task_brief"],
                "candidates": fwd_slots,
            }
        )
        reverse_display.append(
            {
                "case_id": cid,
                "domain": t["domain"],
                "deployment_regime": t["deployment_regime"],
                "task_brief": t["task_brief"],
                "candidates": rev_slots,
            }
        )
        # Mechanism audit display: present generated arms anonymized as G1..Gk + real SIGIR 2026 abstract & ref summary
        gen_order = [a for a in order if a != "ref"]
        key_map[cid]["gen_audit"] = {f"G{i+1}": a for i, a in enumerate(gen_order)}
        mech_audit_display.append(
            {
                "case_id": cid,
                "domain": t["domain"],
                "deployment_regime": t["deployment_regime"],
                "task_brief": t["task_brief"],
                "target_title": sources[cid]["title"],
                "target_abstract": sources[cid]["abstract"],
                "ref_summary": arm_texts["ref"][cid],
                "proposals": {f"G{i+1}": arm_texts[a][cid] for i, a in enumerate(gen_order)},
            }
        )

    (STUDY / "blind_key.json").write_text(json.dumps(key_map, indent=2) + "\n", encoding="utf-8")
    (STUDY / "display_forward.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in forward_display) + "\n", encoding="utf-8"
    )
    (STUDY / "display_reverse.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in reverse_display) + "\n", encoding="utf-8"
    )
    (STUDY / "display_mech_audit.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in mech_audit_display) + "\n", encoding="utf-8"
    )
    print("Prepared anonymized forward, reverse, and mechanism-audit displays for all 50 SIGIR 2026 cases.")


if __name__ == "__main__":
    main()
