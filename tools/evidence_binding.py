"""Bind explicit manuscript numbers to named, reproducible experiment records."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
from pathlib import Path

from tools.evidence_ledger import _reject_json_constant, _unique_json_pairs
from tools.paper_bind import T_CRIT_95, parse_tfevents_bytes
from tools.tex_utils import read_manuscript_text

SPEC = "evidence.json"
LOCK = "evidence.lock.json"
KEY = ("experiment_id", "dataset", "split", "metric", "unit")
NAME = r"[A-Za-z][A-Za-z0-9_]*"
FIELD = re.compile(r"\{\{(" + NAME + r")\}\}")
# Conservative coverage denominator: explicit decimal, scientific or percent literals.
NUMBER = re.compile(
    r"[+−-]?(?:\d*\.\d+(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+|\d+(?=\s*\\?%))(?:\s*\\?%)?"
)
EXIT = {"PASS": 0, "REVIEW": 1, "BLOCK": 2}
STATS = {"mean", "median", "std", "se", "ci_low", "ci_high"}
COMPARISONS = {
    "difference",
    "relative_change",
    "percentage_points",
    "speedup",
    "cost_reduction",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def parse_json(raw):
    return json.loads(
        raw,
        object_pairs_hook=_unique_json_pairs,
        parse_float=Decimal,
        parse_constant=_reject_json_constant,
    )


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source_path(ws, name):
    require(isinstance(name, str) and name.strip(), "missing source path")
    path = Path(name)
    require(
        not path.is_absolute() and ".." not in path.parts,
        "source must be workspace-relative",
    )
    target = ws / path
    require(
        target.resolve() == target and target.is_file(),
        f"missing or indirect input: {name}",
    )
    return target


def identifier(value):
    require(
        type(value) in (str, int) and str(value).strip(),
        "expected a nonempty identifier",
    )
    return str(value)


def read_table(raw, suffix):
    if suffix == ".tfevents":
        rows = []
        for step, tag, value in parse_tfevents_bytes(raw):
            if tag.startswith("veriloop/"):
                parts = tag.split("/")[1:]
                require(len(parts) == len(KEY) + 1, "invalid TensorBoard tag")
                rows.append(
                    dict(zip((*KEY, "seed"), parts), step=step, value=str(value))
                )
        return index_records(rows)
    text = raw.decode("utf-8-sig")
    if suffix in (".csv", ".tsv"):
        reader = csv.DictReader(
            io.StringIO(text, newline=""),
            delimiter="," if suffix == ".csv" else "\t",
            strict=True,
        )
        headers = reader.fieldnames or []
        require(len(headers) == len(set(headers)), "duplicate CSV header")
        rows = list(reader)
    elif suffix == ".jsonl":
        rows = [parse_json(line) for line in text.splitlines() if line.strip()]
    elif suffix == ".json":
        rows = parse_json(text)
    else:
        raise ValueError("expected CSV, TSV, JSON array or JSONL")
    return index_records(rows)


def index_records(rows):
    require(isinstance(rows, list) and rows, "empty or invalid evidence table")
    index = {}
    for pos, row in enumerate(rows, 1):
        require(isinstance(row, dict) and None not in row, f"invalid record {pos}")
        key = tuple(identifier(row[k]) for k in (*KEY, "seed"))
        key += (identifier(row["step"]) if "step" in row else None,)
        require(key not in index, f"ambiguous source key {key} at record {pos}")
        value = row["value"]
        require(
            type(value) in (str, int, Decimal), f"invalid metric value at record {pos}"
        )
        number = Decimal(value)
        require(number.is_finite(), f"non-finite metric at record {pos}")
        if row["unit"] == "fraction":
            require(0 <= number <= 1, "fraction outside [0,1]")
        index[key] = (number, pos)
    return index


def statistic(op, values):
    n = len(values)
    mean = sum(values) / n
    if op == "value":
        require(n == 1, "value needs exactly one seed")
        return values[0]
    require(op in STATS, f"unsupported statistic: {op}")
    if op == "mean":
        return mean
    if op == "median":
        ordered = sorted(values)
        return (ordered[(n - 1) // 2] + ordered[n // 2]) / 2
    require(n >= 2, f"{op} requires at least two distinct seeds")
    std = (sum((x - mean) ** 2 for x in values) / (n - 1)).sqrt()
    if op == "std":
        return std
    se = std / Decimal(n).sqrt()
    if op == "se":
        return se
    require(n - 1 in T_CRIT_95, "95% Student t interval supports 2–31 seeds")
    half = Decimal(str(T_CRIT_95[n - 1])) * se
    return mean - half if op == "ci_low" else mean + half


def compare(op, new, base, unit):
    if op == "difference":
        return new - base, unit
    if op == "percentage_points":
        require(unit == "fraction", "percentage_points needs fractions")
        return (new - base) * 100, "pp"
    if op == "speedup":
        require(base > 0 and new > 0, "speedup needs positive durations")
        return base / new, "x"
    require(base > 0, f"{op} requires a positive baseline")
    change = (new - base) * 100 / base
    return (-change if op == "cost_reduction" else change), "percent"


def build(ws: Path):
    """Recompute the complete lock, including unrounded inputs and source record locations."""
    ws = ws.resolve()
    raw = source_path(ws, SPEC).read_bytes()
    spec = parse_json(raw)
    require(
        isinstance(spec, dict)
        and set(spec) == {"version", "metrics", "lines"}
        and type(spec["version"]) is int
        and spec["version"] == 1,
        "invalid evidence schema/version",
    )
    metrics = spec["metrics"]
    require(isinstance(metrics, dict) and metrics, "missing metrics")
    tables, hashes, records, values = {}, {}, {}, {}
    with localcontext() as ctx:
        ctx.prec = 50
        # Two passes avoid depending on JSON member order. Comparisons take two direct estimates.
        for derived in (False, True):
            for name, rule in metrics.items():
                require(
                    re.fullmatch(NAME, name) and isinstance(rule, dict),
                    f"invalid rule {name}",
                )
                op = rule["op"]
                if (op in COMPARISONS) != derived:
                    continue
                if not derived:
                    fields = {*KEY, "source", "seeds", "op", "decimals"}
                    require(
                        fields <= set(rule) <= fields | {"display", "step"},
                        f"invalid fields for {name}",
                    )
                    require(
                        all(isinstance(rule[k], str) and rule[k].strip() for k in KEY),
                        f"expected text identifiers for {name}",
                    )
                    path = source_path(ws, rule["source"])
                    require(
                        path.name not in (SPEC, LOCK),
                        "spec and lock cannot be metric sources",
                    )
                    if path not in tables:
                        data = path.read_bytes()
                        tables[path] = read_table(
                            data,
                            ".tfevents"
                            if "tfevents" in path.name.split(".")
                            else path.suffix.lower(),
                        )
                        hashes[str(path.relative_to(ws))] = digest(data)
                    require(isinstance(rule["seeds"], list), "expected a seed list")
                    seeds = [identifier(s) for s in rule["seeds"]]
                    require(
                        seeds and len(set(seeds)) == len(seeds),
                        f"empty or repeated seeds: {name}",
                    )
                    key = tuple(identifier(rule[k]) for k in KEY)
                    step = identifier(rule["step"]) if "step" in rule else None
                    points = [tables[path][(*key, seed, step)] for seed in seeds]
                    value = statistic(op, [v for v, _ in points])
                    unit = rule["unit"]
                    record = {
                        "rule": rule,
                        "inputs": [
                            {"seed": seed, "record": pos, "value": str(v)}
                            for seed, (v, pos) in zip(seeds, points)
                        ],
                    }
                else:
                    require(
                        set(rule) == {"op", "new", "baseline", "decimals"},
                        f"invalid fields for {name}",
                    )
                    a, b = rule["new"], rule["baseline"]
                    lhs, rhs = metrics[a], metrics[b]
                    require(
                        a != b
                        and lhs["experiment_id"] != rhs["experiment_id"]
                        and lhs.get("step") == rhs.get("step")
                        and lhs["op"] in ("value", "mean", "median")
                        and all(lhs[k] == rhs[k] for k in (*KEY[1:], "op"))
                        and {identifier(x) for x in lhs["seeds"]}
                        == {identifier(x) for x in rhs["seeds"]},
                        f"incompatible comparison: {name}",
                    )
                    value, unit = compare(op, values[a], values[b], lhs["unit"])
                    record = {"rule": rule}
                values[name] = value
                decimals = rule["decimals"]
                require(
                    type(decimals) is int and 0 <= decimals <= 12,
                    "decimals must be an integer 0–12",
                )
                display = rule.get("display", unit)
                require(
                    display == unit or (unit == "fraction" and display == "percent"),
                    "invalid unit conversion",
                )
                scaled = value * 100 if display != unit else value
                rounded = scaled.quantize(
                    Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP
                )
                suffix = {"percent": "%", "pp": " pp", "x": "x"}.get(display, "")
                records[name] = {
                    **record,
                    "value": str(value),
                    "unit": unit,
                    "display_unit": display,
                    "display_value": str(rounded),
                    "rendered": f"{rounded:f}{suffix}",
                }
    lines = spec["lines"]
    require(
        isinstance(lines, list)
        and lines
        and all(
            isinstance(s, str)
            and s.strip()
            and len(s.splitlines()) == 1
            and FIELD.search(s)
            for s in lines
        ),
        "expected single-line templates with fields",
    )
    for line in lines:
        for match in FIELD.finditer(line):
            require(match[1] in records, f"unknown field {match[1]}")
            left, right = line[: match.start()], line[match.end() :]
            require(
                not re.search(r"[+−0-9-]$|\d\.$", left)
                and not re.match(r"\d|\.\d|\s*(?:\\?%|pp\b)", right),
                "signs, digits and percent/pp units must be part of the bound value",
            )
        rest = FIELD.sub("", line)
        require("{{" not in rest and "}}" not in rest, "invalid template placeholder")
    return {
        "version": 1,
        "spec_sha256": digest(raw),
        "sources": hashes,
        "metrics": records,
        "lines": lines,
    }


def render(lock, tex=False):
    def replacement(match):
        literal = lock["metrics"][match[1]]["rendered"]
        return literal.replace("%", r"\%") if tex else literal

    return [FIELD.sub(replacement, line) for line in lock["lines"]]


def inspect_report(lock, text, tex=False):
    """Match complete lines. Mask only verified slots for the legacy log tracer."""
    lines = text.splitlines()
    masked = list(lines)
    issues, matches = [], []
    expected = render(lock, tex)
    occupied = set()
    for template, target in zip(lock["lines"], expected):
        positions = [
            i for i, line in enumerate(lines) if line.strip() == target.strip()
        ]
        if len(positions) != 1 or positions[0] in occupied:
            issues.append(
                {
                    "code": "BOUND_LINE_MISMATCH",
                    "expected": target,
                    "matches": len(positions),
                }
            )
            continue
        i = positions[0]
        occupied.add(i)
        masked[i] = FIELD.sub("BOUND", template)
        matches.extend({"id": name, "line": i + 1} for name in FIELD.findall(template))
    extra = [
        {"line": i, "literal": m.group()}
        for i, line in enumerate(masked, 1)
        for m in NUMBER.finditer(line)
    ]
    count = sum(len(FIELD.findall(t)) for t in lock["lines"])
    result = {
        "decision": "BLOCK" if issues else "REVIEW" if extra else "PASS",
        "issues": issues,
        "verified": matches,
        "unbound": extra,
        "coverage": {
            "verified": len(matches),
            "declared": count,
            "unbound": len(extra),
        },
    }
    return result, "\n".join(masked)


def verify(ws, report):
    ws = ws.resolve()
    try:
        raw = source_path(ws, LOCK).read_bytes()
        lock = build(ws)
        require(
            json.dumps(parse_json(raw), sort_keys=True)
            == json.dumps(lock, sort_keys=True),
            "evidence lock or its inputs changed",
        )
        require(
            report.resolve() not in {source_path(ws, path) for path in lock["sources"]},
            "report cannot serve as its own evidence",
        )
        result, masked = inspect_report(
            lock, read_manuscript_text(report), report.suffix.lower() == ".tex"
        )
        result["lock_sha256"] = digest(raw)
        result["metrics"] = {
            item["id"]: lock["metrics"][item["id"]] for item in result["verified"]
        }
        return result, masked
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        DecimalException,
        csv.Error,
    ) as exc:
        return {
            "decision": "BLOCK",
            "issues": [{"code": "EVIDENCE_INVALID", "detail": str(exc)}],
        }, None


def enabled(ws):
    return any(
        (ws / name).exists() or (ws / name).is_symlink() for name in (SPEC, LOCK)
    )


def run_cli(args):
    ws = args.workspace.resolve()
    if args.cmd in ("verify", "coverage"):
        result, _ = verify(ws, ws / args.report)
    else:
        try:
            lock = build(ws)
            lines = render(lock, args.tex)
            if args.cmd == "bind":
                with (ws / LOCK).open("x", encoding="utf-8") as f:
                    json.dump(
                        lock,
                        f,
                        ensure_ascii=False,
                        indent=2,
                        sort_keys=True,
                        allow_nan=False,
                    )
                    f.write("\n")
            result = {
                "decision": "PASS",
                "lines": lines,
                "metrics": lock["metrics"],
                "sources": lock["sources"],
            }
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            DecimalException,
            csv.Error,
        ) as exc:
            result = {
                "decision": "BLOCK",
                "issues": [{"code": "EVIDENCE_INVALID", "detail": str(exc)}],
            }
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["decision"])
        for line in result.get("lines", []):
            print(line)
        for key in ("coverage", "issues", "unbound"):
            if result.get(key):
                print(key, json.dumps(result[key], ensure_ascii=False))
    return EXIT[result["decision"]]
