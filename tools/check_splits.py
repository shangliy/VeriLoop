"""Check train, validation and test CSVs for shared IDs and exact feature tuples."""

import argparse
import csv
import hashlib
import io
import itertools
import json
from collections import Counter
from pathlib import Path

SPLITS = ("train", "val", "test")
EXIT = {"PASS": 0, "REVIEW": 1, "BLOCK": 2}


def index(raw, features, scope):
    reader = csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
    )
    header = reader.fieldnames or []
    required = set(features) | {"label"}
    if scope != "none":
        required.add("id")
    if (
        len(header) != len(set(header))
        or not required.issubset(header)
        or any(not k or k.strip() != k for k in header)
    ):
        raise ValueError("expected unique headers with all requested columns")
    ids = {}
    groups = {}
    counts = Counter()
    count = 0
    for count, row in enumerate(reader, 1):
        if (
            None in row
            or None in row.values()
            or any(not row[k].strip() for k in required)
        ):
            raise ValueError(f"invalid record {count}")
        if scope != "none":
            key = row["id"]
            if key != key.strip() or key in ids:
                raise ValueError(f"ambiguous or duplicate id at record {count}")
            ids[key] = count
        x = tuple(row[k] for k in features)
        counts[x] += 1
        labels = groups.setdefault(x, {})
        labels.setdefault(row["label"], count)
    if not count:
        raise ValueError("empty split")
    return (
        ids,
        groups,
        dict(
            rows=count,
            unique_inputs=len(groups),
            sha256=hashlib.sha256(raw).hexdigest(),
        ),
        counts,
    )


def compare(a, b, scope):
    ids = a[0].keys() & b[0].keys() if scope == "global" else set()
    left, right = a[1], b[1]
    shared = left.keys() & right.keys()
    conflicts = [x for x in shared if len(left[x].keys() | right[x].keys()) > 1]

    # Report record numbers only. Use disagreeing witnesses for conflicting labels.
    def witness(x):
        for label, i in left[x].items():
            for other, j in right[x].items():
                if label != other:
                    return i, j
        return next(iter(left[x].values())), next(iter(right[x].values()))

    return dict(
        shared_ids=len(ids) if scope == "global" else None,
        shared_inputs=len(shared),
        left_rows_matched=sum(a[3][x] for x in shared),
        right_rows_matched=sum(b[3][x] for x in shared),
        conflicting_inputs=len(conflicts),
        id_examples=sorted((a[0][k], b[0][k]) for k in ids)[:3],
        input_examples=sorted(witness(x) for x in shared)[:3],
        conflict_examples=sorted(witness(x) for x in conflicts)[:3],
    )


def audit(raw, features, scope):
    if scope not in ("global", "local", "none") or set(raw) != set(SPLITS):
        raise ValueError("invalid split set or id scope")
    if (
        not features
        or len(features) != len(set(features))
        or set(features) & {"id", "label"}
    ):
        raise ValueError("select unique input columns excluding id and label")
    tables = {}
    for name in SPLITS:
        try:
            tables[name] = index(raw[name], features, scope)
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"{name}: {exc}") from exc
    pairs = {
        f"{a}_{b}": compare(tables[a], tables[b], scope)
        for a, b in itertools.combinations(SPLITS, 2)
    }
    decision = "PASS"
    if any(p["shared_inputs"] for p in pairs.values()):
        decision = "REVIEW"
    if any(p["shared_ids"] for p in pairs.values()):
        decision = "BLOCK"
    return dict(
        decision=decision,
        id_scope=scope,
        features=features,
        splits={k: v[2] for k, v in tables.items()},
        pairs=pairs,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in SPLITS:
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--features",
        nargs="+",
        required=True,
        help="input columns compared as exact strings",
    )
    parser.add_argument(
        "--id-scope",
        choices=["global", "local", "none"],
        required=True,
        help="global IDs must be disjoint, local IDs must be unique within each split, none skips IDs",
    )
    args = parser.parse_args()
    try:
        result = audit(
            {s: getattr(args, s).read_bytes() for s in SPLITS},
            args.features,
            args.id_scope,
        )
    except (OSError, ValueError) as exc:
        result = dict(decision="BLOCK", error=str(exc))
    print(json.dumps(result, indent=2))
    return EXIT[result["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
