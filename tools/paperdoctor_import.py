"""Read PaperDoctor check files as data. Never execute plans or follow report paths."""

import hashlib
import json
import re

TYPES = {
    "code": "code",
    "theoretical": "theory",
    "experiment": "exp",
    "related_work": "prior",
}
STATUSES = {"pass", "warning", "error", "unverifiable", "blocked"}


def _rows(doc, field="results"):
    rows = doc.get(field, [])
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"invalid {field}")
    return rows


def _id(row):
    if type(row.get("id")) is not int or row["id"] < 0:
        raise ValueError("expected nonnegative integer claim ID")
    return row["id"]


def _finding(row, where):
    if not isinstance(row.get("status"), str) or row["status"] not in STATUSES:
        raise ValueError(f"unknown status at {where}")
    reason = row.get("reason") or row.get("raw_text") or row.get("quote")
    if not reason and row["status"] != "pass":
        raise ValueError(f"missing reason at {where}")
    return dict(
        where=where,
        status=row["status"],
        reason=str(reason or "Imported pass"),
        suggest=str(row.get("suggest") or ""),
        **{k: row[k] for k in ("reference", "verify", "quote") if k in row},
    )


def load_reports(folder, text, start):
    hashes = {}

    def load(skill):
        p = folder / f"check_{skill}.json"
        if not p.exists() and skill != "claim":
            return {}
        data = p.read_bytes()
        hashes[p.name] = hashlib.sha256(data).hexdigest()
        doc = json.loads(data)
        if not isinstance(doc, dict) or (
            "results" not in doc and not (skill == "exp" and "plan" in doc)
        ):
            raise ValueError(f"invalid {p.name}")
        return doc

    master = {}
    expected = {}
    specialists = {}
    surface = {}
    plan = []
    for row in _rows(load("claim")):
        cid = _id(row)
        types = row.get("evidence_type")
        if (
            cid in master
            or not isinstance(types, list)
            or not types
            or not all(isinstance(t, str) and t in TYPES for t in types)
        ):
            raise ValueError(f"duplicate ID or invalid evidence types for claim {cid}")
        for field in ("source", "quote", "claim"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"missing {field} for claim {cid}")
        uid = start + len(master)
        master[cid] = dict(
            id=uid,
            source=f"PaperDoctor #{cid} · " + row["source"],
            quote=row["quote"],
            claim=row["claim"],
            evidence_type=types,
            where="",
        )
        expected[cid] = {TYPES[t] for t in types}
    if not master:
        raise ValueError("empty check_claim.json")

    for skill in TYPES.values():
        doc = load(skill)
        findings = {}
        for row in _rows(doc):
            cid = _id(row)
            if cid in findings or skill not in expected.get(cid, set()):
                raise ValueError(
                    f"duplicate or unexpected {skill} verdict for claim {cid}"
                )
            if "claim" in row and row["claim"] != master[cid]["claim"]:
                raise ValueError(f"changed claim text for {cid}")
            findings[cid] = _finding(row, f"check_{skill}.json #{cid}")
        if skill == "exp":
            for item in _rows(doc, "plan"):
                cid = _id(item)
                if skill not in expected.get(cid, set()):
                    raise ValueError(f"unexpected plan ID {cid}")
                plan.append({**item, "id": master[cid]["id"], "paperdoctor_id": cid})
        for cid, required in expected.items():
            if skill not in required:
                continue
            v = findings.get(cid) or dict(
                status="blocked",
                where=f"check_{skill}.json #{cid}",
                reason="No verdict. A reproduction plan is not evidence.",
                suggest=f"Complete the {skill} review for PaperDoctor claim {cid}.",
            )
            specialists.setdefault("paperdoctor/" + skill, {"results": []})[
                "results"
            ].append(dict(v, id=master[cid]["id"]))

    for skill in ("txt", "vis", "bib"):
        for i, row in enumerate(_rows(load(skill))):
            surface.setdefault("paperdoctor/" + skill, []).append(
                _finding(
                    row,
                    f"check_{skill}.json [{i}] · "
                    + str(row.get("page", row.get("id", ""))),
                )
            )

    # Match contiguous manuscript text, permitting only whitespace changes.

    for cid, c in master.items():
        pattern = r"\s+".join(map(re.escape, c["quote"].split()))
        match = re.search(pattern, text)
        if match:
            line = text.count("\n", 0, match.start()) + 1
            c["where"] = f"extracted text:{line}"
        else:
            specialists.setdefault("paperdoctor/anchor", {"results": []})[
                "results"
            ].append(
                dict(
                    id=c["id"],
                    status="blocked",
                    where=f"check_claim.json #{cid}",
                    reason="Quotation absent from this manuscript.",
                    suggest="Check the manuscript version and extraction.",
                )
            )
    return (
        list(master.values()),
        specialists,
        surface,
        plan,
        dict(
            files=hashes,
            manuscript_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
            id_map={str(k): v["id"] for k, v in master.items()},
        ),
    )
