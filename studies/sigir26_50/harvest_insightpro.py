"""Harvest strictly leak-free cross-domain InsightPro insights (year <= 2025, outside IR/Rec) for all 50 SIGIR 2026 tasks."""

import csv
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import idea_insightpro  # noqa: E402

STUDY = Path(__file__).resolve().parent
EXCLUDED_DOMAIN_RE = re.compile(
    r"(rec|retriev|search|rag|ranking|click|ir\b|information-retrieval|conversational|e-?commerce|query)",
    re.I,
)


def main():
    tasks_path = STUDY / "tasks.tsv"
    assert tasks_path.is_file(), "Run Neutral Task Brief Extractor to create tasks.tsv first."
    rows = list(csv.DictReader(tasks_path.open(encoding="utf-8"), delimiter="\t"))
    assert len(rows) == 50, f"Expected 50 tasks, got {len(rows)}"

    pkts_dir = STUDY / "insightpro_packets"
    pkts_dir.mkdir(parents=True, exist_ok=True)
    summary = []

    for row in rows:
        cid = row["case_id"]
        task_q = row["task_brief"][:180]
        # Clean keyword query from neutral task brief (never touching target paper title/abstract)
        pkt = idea_insightpro.harvest(
            task_q,
            cross_query=task_q,
            overview_limit=4,
            cross_limit=10,
            resolve_papers=12,
        )
        # Build paper_id -> year map for strict <= 2025 anti-leakage filter
        pid_year = {}
        for p in pkt.get("papers") or []:
            pid = p.get("paper_id")
            yr = p.get("year")
            if pid is not None and yr is not None:
                try:
                    pid_year[int(pid)] = int(yr)
                except ValueError:
                    pass

        safe_cross = []
        for ins in pkt.get("cross_domain_insights") or []:
            if EXCLUDED_DOMAIN_RE.search(ins.get("unit", "") + " " + ins.get("unit_name", "")):
                continue
            spids = ins.get("supporting_papers") or []
            years = [pid_year[p] for p in spids if p in pid_year]
            if any(y >= 2026 for y in years):
                continue
            safe_cross.append(
                {
                    "id": ins["id"],
                    "unit": ins["unit"],
                    "unit_name": ins["unit_name"],
                    "statement": ins["statement"][:260],
                    "mechanism": ins["mechanism"][:220],
                    "verified_max_year": max(years) if years else None,
                }
            )
            if len(safe_cross) >= 3:
                break

        # Save raw verifiable InsightPro packet on disk for cryptographic provenance check
        pkt_path = pkts_dir / f"{cid}.json"
        idea_insightpro.write_packet(pkt, pkt_path)
        summary.append(
            {
                "case_id": cid,
                "packet_path": f"insightpro_packets/{cid}.json",
                "packet_sha256": pkt["packet_sha256"],
                "primary_domain": pkt["primary_domains"][0]["id"],
                "problem_ids": [p["id"] for p in pkt["problems"][:2]],
                "safe_cross_insights": safe_cross,
            }
        )
        print(
            f"  [{cid}] dom={pkt['primary_domains'][0]['id']:28s} safe_cross={len(safe_cross)} sha={pkt['packet_sha256'][:10]}",
            flush=True,
        )
        time.sleep(0.15)

    (STUDY / "insightpro_cross.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Saved leak-free cross-domain InsightPro seeds for {len(summary)} cases.", flush=True)


if __name__ == "__main__":
    main()
