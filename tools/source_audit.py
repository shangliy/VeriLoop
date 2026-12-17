"""Validate local claim locations, source excerpts and explicit support judgments."""

import re
from tools.evidence_binding import digest, parse_json, require, source_path

SPEC = "source-audit.json"
NUM = re.compile(r"(?<!\w)[−+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\\?%)?")
CAUSAL = re.compile(
    r"\b(?:causes?|caused|proves?|guarantees?|always|all datasets)\b|导致|证明|必然|所有数据集",
    re.I,
)


NEGATION = re.compile(
    r"\b(?:not|no|never|without|cannot|failed to)\b|并未|不能|没有|未能", re.I
)
DIRECTIONS = (
    re.compile(r"\b(?:increas\w*|higher|improv\w*|rose)\b|升高|增加|提高", re.I),
    re.compile(r"\b(?:decreas\w*|lower|declin\w*|fell)\b|降低|减少|下降", re.I),
)


def enabled(ws):
    return (ws / SPEC).exists() or (ws / SPEC).is_symlink()


def anchor(lines, line, text):
    return (
        type(line) is int
        and 1 <= line <= len(lines)
        and isinstance(text, str)
        and bool(text.strip())
        and lines[line - 1].strip() == text
    )


def judge(item, lines, source):
    claim = item["text"]
    quote = item["quote"]
    if not anchor(lines, item["line"], claim):
        return "BLOCK", "claim location changed"
    if digest(source) != item["source_sha256"] or not anchor(
        source.decode().splitlines(), item["source_line"], quote
    ):
        return "BLOCK", "source or excerpt changed"
    relation = item["relation"]
    if relation == "contradicts":
        return "BLOCK", "contradiction recorded"
    if relation == "verbatim":
        return (
            ("PASS", "exact quotation")
            if claim == quote
            else ("BLOCK", "quotation differs")
        )
    if relation == "uncertain":
        return "REVIEW", "unresolved support"
    require(relation == "supports", "unknown relation")
    if not all(
        isinstance(item.get(k), str) and item[k].strip()
        for k in ("reviewer", "rationale")
    ):
        return "REVIEW", "support requires reviewer and rationale"
    if set(NUM.findall(claim)) - set(NUM.findall(quote)):
        return "REVIEW", "numerical wording needs inspection"
    if CAUSAL.search(claim) and not CAUSAL.search(quote):
        return "REVIEW", "causal or universal wording needs inspection"
    if bool(NEGATION.search(claim)) != bool(NEGATION.search(quote)):
        return "REVIEW", "negation differs"
    if any(
        a.search(claim) and b.search(quote) for a, b in (DIRECTIONS, DIRECTIONS[::-1])
    ):
        return "REVIEW", "direction differs"
    return "PASS", "recorded reviewer judgment"


def audit(ws, report=None):
    raw = source_path(ws, SPEC).read_bytes()
    spec = parse_json(raw)
    require(
        isinstance(spec, dict)
        and type(spec.get("version")) is int
        and spec["version"] == 1,
        "expected version 1",
    )
    doc = source_path(ws, spec["report"])
    require(report is None or doc == report.resolve(), "wrong report")
    data = doc.read_bytes()
    require(digest(data) == spec["report_sha256"], "report changed since source review")
    lines = data.decode().splitlines()
    items = spec["claims"]
    require(isinstance(items, list) and items, "empty claim audit")
    entries = {}
    ledger = {}
    ledger_hash = None
    if (ws / "claims.json").exists() or (ws / "claims.json").is_symlink():
        ledger_data = source_path(ws, "claims.json").read_bytes()
        ledger_hash = digest(ledger_data)
        ledger = parse_json(ledger_data)["claims"]
        require(
            isinstance(ledger, dict)
            and all(isinstance(v, dict) for v in ledger.values()),
            "invalid ledger",
        )
    for item in items:
        cid = item["id"]
        require(
            isinstance(cid, str) and cid.strip() and cid not in entries,
            "invalid or duplicate claim ID",
        )
        if ledger_hash:
            require(
                cid in ledger and ledger[cid].get("text") == item["text"],
                f"{cid}: ledger text mismatch",
            )
        source = source_path(ws, item["source"])
        require(
            not source.samefile(doc)
            and source.name not in (SPEC, "claims.json", "passport.json"),
            "invalid source",
        )
        content = source.read_bytes()
        require(content != data, "report cannot serve as its own source")
        decision, reason = judge(item, lines, content)
        entries[cid] = dict(
            decision=decision,
            reason=reason,
            line=item["line"],
            source=item["source"],
            source_line=item["source_line"],
            source_sha256=digest(content),
        )
    missing = {
        cid for cid, item in ledger.items() if item.get("status") == "supported"
    } - entries.keys()
    require(not missing, f"missing supported claims: {sorted(missing)}")
    decisions = {e["decision"] for e in entries.values()}
    return dict(
        decision="BLOCK"
        if "BLOCK" in decisions
        else "REVIEW"
        if "REVIEW" in decisions
        else "PASS",
        spec_sha256=digest(raw),
        report_sha256=digest(data),
        ledger_sha256=ledger_hash,
        entries=entries,
    )


def verify(ws, report=None):
    try:
        return audit(ws.resolve(), report)
    except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
        return dict(decision="BLOCK", error=str(exc))
