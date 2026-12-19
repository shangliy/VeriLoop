"""Build a read-only RW v1 snapshot. Never grant review clearance or sign credentials."""

from pathlib import Path
from tools.evidence_binding import parse_json, require, source_path, digest
from tools.asreview_bridge import reconcile

STAGES = "question discovery extraction synthesis design analysis writing review submission closed".split()


def checks(ws, files, doctor=None, screen=None):
    """Require inputs of each explicitly registered review to be pinned too."""

    def load(name):
        require(name in files, f"missing material {name}")
        doc = parse_json(source_path(ws, name).read_bytes())
        require(isinstance(doc, dict), "expected report object")
        return doc

    def input_bytes(sha, filename=None):
        for name, h in files.items():
            if h == sha and (not filename or Path(name).name == filename):
                return source_path(ws, name).read_bytes()
        raise ValueError(f"untracked or stale input {filename or sha}")

    issues = []
    if doctor:
        report = load(doctor)
        meta = report["paperdoctor"]
        require(
            isinstance(meta, dict)
            and isinstance(meta["files"], dict)
            and "check_claim.json" in meta["files"],
            "expected merged PaperDoctor review",
        )
        input_bytes(meta["manuscript_text_sha256"])
        for name, sha in meta["files"].items():
            input_bytes(sha, name)
        claims = report["claims"]
        require(
            isinstance(claims, list)
            and claims
            and len(claims) == report["summary"]["total_claims"],
            "invalid review coverage",
        )
        for c in claims:
            require(
                isinstance(c, dict)
                and c["overall"]
                in ("pass", "warning", "unverifiable", "error", "blocked"),
                "invalid finding",
            )
            if c["overall"] != "pass":
                issues.append(f"PaperDoctor #{c['id']} ({c['overall']}) · {c['claim']}")
        if report["passed"] is not True:
            issues.append(
                f"PaperDoctor gate not passed. Review {doctor} before release."
            )
    if screen:
        doc = load(screen)
        require(doc["schema"] == "veriloop-screen/v1", "unknown screening format")
        h = doc["input_sha256"]
        rebuilt = reconcile(
            *(input_bytes(h[k]) for k in ("search", "labels", "protocol")),
            doc["origin"],
        )
        for k in ("counts", "decisions", "source_errors"):
            require(doc[k] == rebuilt[k], f"screening {k} mismatch")
        require(
            isinstance(doc["queue"], list)
            and all(isinstance(r, dict) for r in doc["queue"]),
            "invalid screening queue",
        )
        require(
            sorted(doc["queue"], key=lambda x: x["vl_id"])
            == sorted(rebuilt["queue"], key=lambda x: x["vl_id"]),
            "changed pending records",
        )
        if doc["source_errors"]:
            issues.append(f"Resolve search source errors in {screen}.")
        if doc["queue"] or doc["origin"] != "human":
            issues.append(
                f"Screening · {len(doc['queue'])} pending, labels from {doc['origin']}. Check eligibility and independent review in {screen}."
            )
    return issues


def snapshot(last, args, issues):
    body = last["body"]
    h = body["handoff"]
    head = last["sha256"]
    stamp = body["created"]
    require(args.project_id.strip() and args.title.strip(), "empty project ID or title")
    materials = []
    for name, sha in sorted(body["files"].items()):
        mid = digest((name + "\0" + sha).encode())
        materials.append(
            dict(
                id="MAT-" + mid[:24],
                type=Path(name).suffix[1:] or "file",
                title=name,
                source_pointer=name,
                status="raw",
                content_sha256=sha,
                added_at=stamp,
            )
        )
    ids = [m["id"] for m in materials]
    suffix = head[:24]
    return dict(
        schema_version="rw-research-passport/v1",
        project_id=args.project_id,
        title=args.title,
        stage=args.stage,
        updated_at=stamp,
        materials=materials,
        credentials=[],
        decisions=[
            dict(
                id="DEC-" + suffix,
                statement=h["decision"],
                status="proposed",
                evidence_ids=ids,
                recorded_at=stamp,
            )
        ],
        unknowns=[
            dict(id="UNK-" + digest(q.encode())[:24], question=q, status="open")
            for q in dict.fromkeys([h["unknown"], *issues])
        ],
        handoffs=[
            dict(
                id="HO-" + suffix,
                from_stage=args.stage,
                to_stage=args.to_stage,
                material_ids=ids,
                status="prepared",
                recorded_at=stamp,
                question=h["question"],
                next_action=h["next"],
                stop_condition=h["stop"],
            )
        ],
        audit_log=[
            dict(
                at=stamp,
                action="snapshot",
                target_id=args.project_id,
                reason="VeriLoop passport.json head " + head,
            )
        ],
        veriloop=dict(
            head=head,
            attachments=body.get("attachments", {}),
            scope="Local snapshot only; not a release decision.",
        ),
    )
