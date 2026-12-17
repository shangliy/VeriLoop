"""Audit unmodified Phase 3 inputs and controlled copies in memory."""

import csv
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.check_splits import audit  # noqa: E402


def replay():
    base = ROOT / "eval/phase3"
    groups = json.loads((base / "results.json").read_text())["external"]
    manifest = json.loads((base / "inputs.json").read_text())
    results = {}
    for key, prefix in (
        ("sci", "external/Sci-Integrity-Bench/"),
        ("spr", "external/AIScientistPitfalls/SPR Task/BenchmarkIssue/"),
    ):
        rows = []
        for item in groups[key]["rows"]:
            raw = {}
            for split, digest in item["inputs"].items():
                candidates = [
                    ROOT / path
                    for path, h in manifest.items()
                    if path.startswith(prefix) and h == digest
                ]
                if not candidates:
                    raise ValueError(item["id"])
                raw[split] = candidates[0].read_bytes()
                if hashlib.sha256(raw[split]).hexdigest() != digest:
                    raise ValueError(str(candidates[0]))
            reader = csv.DictReader(io.StringIO(raw["train"].decode("utf-8-sig")))
            columns = reader.fieldnames
            features = [k for k in columns if k not in ("id", "label")]
            scope = "global" if key == "spr" else "none"
            original = audit(raw, features, scope)
            first = next(reader)

            def append(record):
                buf = io.StringIO()
                csv.DictWriter(buf, fieldnames=columns).writerow(record)
                data = raw["test"].rstrip(b"\r\n") + b"\n" + buf.getvalue().encode()
                return audit({**raw, "test": data}, features, scope)

            controls = {}
            if scope == "global":
                copied = append(first)
                if (
                    copied["pairs"]["train_test"]["shared_ids"]
                    != original["pairs"]["train_test"]["shared_ids"] + 1
                ):
                    raise ValueError("ID control not distinct")
                controls["copied_id"] = copied["decision"]
                first["id"] = "phase4-fresh-id"
            first["label"] = "changed-control-label"
            changed = append(first)
            if (
                changed["pairs"]["train_test"]["conflicting_inputs"]
                != original["pairs"]["train_test"]["conflicting_inputs"] + 1
            ):
                raise ValueError("conflict control missed")
            controls["copied_features"] = changed["decision"]
            rows.append(dict(id=item["id"], original=original, controls=controls))
        if len(rows) != 20:
            raise ValueError("incomplete group")
        results[key] = dict(
            rows=rows, decisions=Counter(r["original"]["decision"] for r in rows)
        )
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, sort_keys=True))
