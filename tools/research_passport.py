"""Versioned local handoffs, claim checks and hash-guarded single-block revisions."""

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import rw_handoff, source_audit  # noqa: E402
from tools.evidence_binding import EXIT, digest, parse_json, require, source_path  # noqa: E402

BOOK = "passport.json"
TRACKED = (
    "claims.json",
    "source-audit.json",
    "evidence.json",
    "evidence.lock.json",
    "recompute.json",
    "audits/veriloop_gate.json",
)


def encode(obj):
    return (
        json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode()


def atomic(path, old, new):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        staged = Path(f.name)
        f.write(new)
    try:
        if old is None:
            os.link(staged, path)
        else:
            require(
                not path.is_symlink() and path.read_bytes() == old, "concurrent change"
            )
            staged.chmod(path.stat().st_mode & 0o777)
            os.replace(staged, path)
        require(path.read_bytes() == new, "failed readback")
    finally:
        staged.unlink(missing_ok=True)


def materials(ws, names):
    auto = {s for s in TRACKED if (ws / s).exists() or (ws / s).is_symlink()}
    if source_audit.enabled(ws):
        spec = parse_json(source_path(ws, source_audit.SPEC).read_bytes())
        auto.add(spec["report"])
        auto.update(item["source"] for item in spec["claims"])
    for config, field in (
        ("evidence.lock.json", "sources"),
        ("recompute.json", "sha256"),
    ):
        if config in auto:
            auto.update(parse_json(source_path(ws, config).read_bytes())[field])
    inventory = {}
    for name in sorted(set(names) | auto):
        path = source_path(ws, name)
        require(path != ws / BOOK, "cannot track passport as input")
        inventory[str(path.relative_to(ws))] = digest(path.read_bytes())
    return inventory, sorted(auto)


def history(ws):
    path = source_path(ws, BOOK)
    raw = path.read_bytes()
    records = parse_json(raw)
    require(isinstance(records, list) and records, "invalid passport")
    previous = None
    for entry in records:
        body = entry["body"]
        require(
            body["previous"] == previous and entry["sha256"] == digest(encode(body)),
            "broken passport history",
        )
        previous = entry["sha256"]
    return raw, records


def status(ws):
    _, records = history(ws)
    last = records[-1]
    body = last["body"]
    try:
        current, auto = materials(ws, body["files"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return dict(
            decision="BLOCK",
            head=last["sha256"],
            stale=True,
            error=str(exc),
            handoff=body["handoff"],
        )
    changed = sorted(k for k in current if current[k] != body["files"].get(k))
    audit = source_audit.verify(ws) if source_audit.enabled(ws) else None
    stale = bool(changed or body["automatic"] != auto)
    return dict(
        decision="BLOCK" if stale else audit["decision"] if audit else "PASS",
        revisions=len(records),
        head=last["sha256"],
        changed=changed,
        handoff=body["handoff"],
        sources=audit,
        stale=stale,
    )


def record(ws, a):
    old, records = history(ws) if (ws / BOOK).exists() else (None, [])
    previous = records[-1]["sha256"] if records else None
    require(a.previous == previous, "use the current passport head for --previous")
    fields = {
        k: getattr(a, k) for k in ("question", "decision", "unknown", "next", "stop")
    }
    require(all(s.strip() for s in fields.values()), "empty handoff field")
    attachments = {
        k: getattr(a, k, None) for k in ("doctor", "screen") if getattr(a, k, None)
    }
    files, auto = materials(ws, [*a.material, *attachments.values()])
    if attachments:
        rw_handoff.checks(ws, files, **attachments)
    body = dict(
        previous=previous,
        created=datetime.now(timezone.utc).isoformat(),
        files=files,
        automatic=auto,
        handoff=fields,
    )
    if attachments:
        body["attachments"] = attachments
    records.append(dict(body=body, sha256=digest(encode(body))))
    atomic(ws / BOOK, old, encode(records))
    return status(ws)


def export_rw(ws, a):
    current = status(ws)
    require(
        not current["stale"] and current["decision"] != "BLOCK",
        "blocked or stale passport",
    )
    last = history(ws)[1][-1]
    require(last["sha256"] == current["head"], "passport changed")
    body = last["body"]
    issues = rw_handoff.checks(ws, body["files"], **body.get("attachments", {}))
    if current["decision"] == "REVIEW":
        issues.append("Source audit requires review.")
    data = rw_handoff.snapshot(last, a, issues)
    payload = encode(data)
    path = ws / a.out
    require(
        path.parent == ws
        and path.suffix == ".json"
        and path.name != BOOK
        and path.name not in TRACKED,
        "choose a separate JSON filename in workspace",
    )
    require(status(ws) == current, "workspace changed during export")
    if not a.check:
        require(
            not path.exists() and not path.is_symlink(),
            "output exists, choose a new file or use --check",
        )
        atomic(path, None, payload)
    require(source_path(ws, path.name).read_bytes() == payload, "RW snapshot mismatch")
    return dict(
        decision="PASS",
        check="snapshot integrity only",
        head=current["head"],
        file=path.name,
        sha256=digest(payload),
        materials=len(data["materials"]),
        unknowns=len(data["unknowns"]),
        handoff="prepared",
        release_approved=False,
    )


def patch(ws, a):
    path = source_path(ws, a.file)
    require(
        path.suffix.lower() in (".md", ".tex", ".txt"), "expected a manuscript file"
    )
    raw = path.read_bytes()
    require(digest(raw) == a.sha256, "stale manuscript hash")
    old, new = a.old.encode(), a.new.encode()
    require(
        a.reason.strip() and a.old.strip() and old != new and raw.count(old) == 1,
        "require a reason and one unique changed block",
    )
    offset = raw.index(old)
    require(raw.rfind(old) == offset, "overlapping block occurrences")
    revised = raw.replace(old, new, 1)
    require(revised.strip(), "empty manuscript")
    item = dict(
        file=str(path.relative_to(ws)),
        before=a.sha256,
        after=digest(revised),
        reason=a.reason,
        block_sha256=digest(old),
        byte_offset=offset,
        old=a.old,
        new=a.new,
        retained_original_fraction=(len(raw) - len(old)) / len(raw),
    )
    if a.apply:
        archive = ws / ".veriloop-revisions"
        require(not archive.is_symlink(), "indirect archive")
        archive.mkdir(exist_ok=True)
        target = archive / (digest(encode(item)) + ".json")
        if target.exists():
            require(
                not target.is_symlink() and target.read_bytes() == encode(item),
                "conflicting revision",
            )
        else:
            atomic(target, None, encode(item))
        atomic(path, raw, revised)
        item["receipt"] = str(target.relative_to(ws))
    return dict(decision="PASS", applied=a.apply, **item)


def locate_candidates(ws, item, unit=None):
    """Keep original one-based source coordinates for each candidate sentence."""
    from tools.evidence_sentences import split, locate, excerpt, navigation

    raw = source_path(ws, item["source"]).read_bytes()
    require(digest(raw) == item["source_sha256"], "source changed before localization")
    if unit is not None:
        return navigation(raw.decode(), item["text"], item["source_line"], unit)
    indexed = [
        (line_no, number, text)
        for line_no, line in enumerate(raw.decode().splitlines(), 1)
        for number, text in enumerate(split(line), 1)
    ]
    sentences = [t for _, _, t in indexed]
    ranked = locate(sentences, item["text"])
    matches = []
    for rank, i in enumerate(ranked, 1):
        line, number, text = indexed[i]
        matches.append(
            dict(
                rank=rank,
                line=line,
                sentence=number,
                text=text,
                registered_line=line == item["source_line"],
            )
        )
    return dict(
        status="CANDIDATES" if matches else "NO_MATCH", matches=matches
    ), excerpt(sentences, ranked)


def with_triage(ws, result, folder=None, locate=False, unit=None):
    """Attach diagnostic signals without replacing existing decisions."""
    from tools.source_triage import classify, wording, verify_files

    if result["decision"] == "BLOCK":
        return result
    raw = source_path(ws, source_audit.SPEC).read_bytes()
    require(digest(raw) == result["spec_sha256"], "claim specification changed")
    items = parse_json(raw)["claims"]
    pairs = [(item["quote"], item["text"]) for item in items]
    signals = [wording(*pair) for pair in pairs]
    extra = dict(advisory_only=True, entries={})
    targets = list(signals)
    if locate or unit:
        for item, signal in zip(items, signals, strict=True):
            candidates, text = locate_candidates(ws, item, unit)
            signal["retrieval"] = candidates
            if text and folder is not None:
                candidates["excerpt_sha256"] = digest(text.encode())
                targets.append(candidates)
                pairs.append((text, item["text"]))
    if folder is not None:
        distinct = list(dict.fromkeys(pairs))
        votes = dict(zip(distinct, classify(folder, distinct), strict=True))
        extra["model_manifest_sha256"] = verify_files(folder)
        for target, pair in zip(targets, pairs, strict=True):
            target["nli"] = votes[pair]
    for item, signal in zip(items, signals, strict=True):
        gate = result["entries"][item["id"]]["decision"]
        signal["gate_decision"] = gate
        if gate == "REVIEW" and not signal["flags"]:
            signal["notice"] = (
                "Original review remains required even without local wording flags."
            )
        extra["entries"][item["id"]] = signal
    require(source_audit.audit(ws) == result, "claim or source changed during triage")
    return dict(result, triage=extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    rec = subs.add_parser("record")
    for name in ("question", "decision", "unknown", "next", "stop"):
        rec.add_argument("--" + name, required=True)
    rec.add_argument("--material", action="append", required=True)
    rec.add_argument("--previous")
    rec.add_argument(
        "--doctor",
        help="Track merged review.json and check registered PaperDoctor inputs",
    )
    rec.add_argument(
        "--screen", help="Track screening JSON and reconcile its registered inputs"
    )
    rw = subs.add_parser(
        "export-rw", help="Create or check an RW Research Passport v1 snapshot"
    )
    rw.add_argument("--project-id", required=True)
    rw.add_argument("--title", required=True)
    rw.add_argument("--stage", required=True, choices=rw_handoff.STAGES)
    rw.add_argument("--to-stage", required=True, choices=rw_handoff.STAGES)
    rw.add_argument("--out", default="rw-passport.json")
    rw.add_argument(
        "--check", action="store_true", help="Compare existing snapshot without writing"
    )
    edit = subs.add_parser("revision-patch")
    for name in ("file", "sha256", "old", "new", "reason"):
        edit.add_argument("--" + name, required=True)
    edit.add_argument("--apply", action="store_true")
    audit = subs.add_parser("source-audit")
    audit.add_argument(
        "--triage", action="store_true", help="Show advisory local wording checks"
    )
    navigation_mode = audit.add_mutually_exclusive_group()
    navigation_mode.add_argument(
        "--context",
        choices=("sentence", "paragraph"),
        help="Rank six source units and list adjacent qualification cues separately",
    )
    navigation_mode.add_argument(
        "--locate",
        action="store_true",
        help="Find up to three candidate sentences in each verified source without changing the registered quote",
    )
    audit.add_argument(
        "--nli-dir",
        type=Path,
        help="Also screen registered claim excerpts with a pinned offline DeBERTa snapshot",
    )
    for cmd in (rec, rw, edit, subs.add_parser("status"), audit):
        cmd.add_argument("-w", "--workspace", default=".", type=Path)
    a = parser.parse_args()
    ws = a.workspace.resolve()
    try:
        if a.action == "record":
            result = record(ws, a)
        elif a.action == "export-rw":
            result = export_rw(ws, a)
        elif a.action == "revision-patch":
            result = patch(ws, a)
        elif a.action == "status":
            result = status(ws)
        else:
            result = source_audit.verify(ws)
            if a.triage or a.nli_dir or a.locate or a.context:
                try:
                    result = with_triage(ws, result, a.nli_dir, a.locate, a.context)
                except (ImportError, RuntimeError) as exc:
                    parser.error(f"offline triage unavailable: {exc}")
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
        result = dict(decision="BLOCK", error=str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return EXIT[result["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
