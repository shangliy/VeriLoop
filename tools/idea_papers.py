"""Local PDF evidence inventory and reviewable comparisons for ideate."""

import hashlib
import re
import subprocess
from decimal import Decimal

if __package__:
    from . import idea_generation as generation
else:
    import idea_generation as generation

CUES = re.compile(
    r"\b(?:assum\w*|limitations?|restricted to|only when|depends? on|"
    r"provided that|under the|cannot|does not|we did not|failed the|"
    r"can omit|may fail|remains unclear)\b|假设|局限|仅当|依赖于|未验证",
    re.I,
)
NUMBER = re.compile(r"[+−-]?[0-9]+(?:\.[0-9]+)?%?")
CAPTION = re.compile(r"^(?:Table|表)\s*[A-Z]?[0-9]+\b", re.I)


def extract(path):
    raw = path.read_bytes()
    try:
        proc = subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
            input=raw,
            capture_output=True,
            timeout=60,
            check=True,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"PDF extraction timed out: {path}") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"PDF extraction failed: {path}") from exc
    text = proc.stdout.decode("utf-8").removesuffix("\f")
    if not text.strip():
        raise ValueError(f"No text layer in {path}. Supply a searchable PDF.")
    pages = [p.splitlines() for p in text.split("\f")]
    marks = []
    for page, lines in enumerate(pages, 1):
        for i, line in enumerate(lines):
            clean = " ".join(line.split())
            if not clean:
                continue
            if CAPTION.match(clean):
                kind = "caption"
            elif CUES.search(clean):
                kind = "scope_cue"
            elif sum(bool(NUMBER.fullmatch(x)) for x in clean.split()) >= 2:
                kind = "numeric_line"
            else:
                continue
            marks.append(
                dict(
                    page=page,
                    line=i + 1,
                    kind=kind,
                    text=line.strip(),
                    before=lines[i - 1].strip() if i else "",
                    after=lines[i + 1].strip() if i + 1 < len(lines) else "",
                )
            )
    return dict(
        path=str(path),
        sha256=hashlib.sha256(raw).hexdigest(),
        pages=len(pages),
        marks=marks,
    ), pages


def cell_pair(pages, spec):
    """Read the first two numeric cells after an exact, unique row label."""
    page = spec.get("page")
    if type(page) is not int or not 1 <= page <= len(pages):
        raise ValueError("invalid PDF page")
    lines = [" ".join(line.split()) for line in pages[page - 1]]
    header, label = (" ".join(spec[k].split()) for k in ("header", "label"))
    headers = [i for i, s in enumerate(lines) if s == header]
    matches = [i for i, s in enumerate(lines) if s.startswith(label + " ")]
    if len(headers) != 1 or len(matches) != 1 or headers[0] >= matches[0]:
        raise ValueError(f"missing, misplaced or ambiguous header/row: {label}")
    index = matches[0]
    if any(CAPTION.match(line) for line in lines[headers[0] + 1 : index]):
        raise ValueError("row crosses a table boundary")
    tokens = lines[index][len(label) :].split()
    if len(tokens) < 2 or not all(NUMBER.fullmatch(t) for t in tokens[:2]):
        raise ValueError(f"expected two plain numeric cells after {label}")
    a, b = tokens[:2]
    if a.endswith("%") != b.endswith("%"):
        raise ValueError("mixed percent and scalar cells")
    x, y = (Decimal(v.rstrip("%").replace("−", "-")) for v in (a, b))
    return dict(
        page=page,
        header_line=headers[0] + 1,
        line=index + 1,
        quote=pages[page - 1][index].strip(),
        base=a,
        alternative=b,
        direction="up" if y > x else "down" if y < x else "uncertain",
    )


def screen(paths, mapping=None):
    papers = {}
    inventory = []
    for path in paths:
        info, pages = extract(path)
        if info["sha256"] in papers:
            raise ValueError("duplicate PDF bytes")
        papers[info["sha256"]] = (info, pages)
        inventory.append(info)
    report = dict(status="inspect", papers=inventory)
    if mapping is None:
        return report
    if not isinstance(mapping, list) or len(mapping) < 2:
        raise ValueError("supply two or more mapped PDF rows")
    rows = []
    seen = set()
    for item in mapping:
        spec = generation.fields(
            item,
            (
                "sha256",
                "header",
                "label",
                "contrast",
                "population",
                "conditions",
                "budget",
                "metric",
                "unit",
            ),
        )
        digest = spec["sha256"]
        if digest not in papers:
            raise ValueError("PDF digest mismatch")
        info, pages = papers[digest]
        cell = cell_pair(pages, dict(spec, page=item.get("page")))
        key = (digest, cell["page"], cell["line"])
        if key in seen:
            raise ValueError("duplicate PDF row")
        seen.add(key)
        rows.append(
            dict(
                spec,
                **cell,
                source=info["path"],
                locator=f"p{key[1]} line {key[2]} (header {cell['header_line']})",
                finding=f"{spec['population']}，{spec['metric']}从 {cell['base']} 变为 {cell['alternative']}。",
            )
        )
    if {x["sha256"] for x in rows} != set(papers):
        raise ValueError("unmapped PDF supplied")
    findings, pairs = generation.compare_findings(rows)
    leads = []
    for pair in pairs:
        if not pair["opposite"]:
            continue
        diff = pair["differences"]
        if len(diff) > 1 or "contrast" in diff or "unit" in diff:
            continue
        i, j = pair["indices"]
        x, y = findings[i], findings[j]
        if diff:
            axis = diff[0]
            fixed = "、".join(
                x[k]
                for k in ("population", "conditions", "budget", "metric")
                if k != axis
            )
            label = {
                "population": "样本",
                "conditions": "实验条件",
                "budget": "预算",
                "metric": "指标",
            }[axis]
            question = f"在「{fixed}」下比较「{x['contrast']}」时，从「{x[axis]}」到「{y[axis]}」，观察到的方向反转能否在控制其他条件后复现？"
            assumption = f"固定其余条件时，改变{label}不会影响差值方向。"
        else:
            question = f"对「{x['population']}」的「{x['metric']}」，统一复现「{x['contrast']}」后差值方向仍相反吗？"
            assumption = "两项结果的口径一致，且方向差异不能由抽样波动解释。"
        leads.append(
            dict(
                indices=[i, j],
                question=question,
                assumption=assumption,
                relation=pair["relation"],
            )
        )
    report.update(rows=rows, comparisons=pairs, leads=leads, pairs_checked=len(pairs))
    return report


def synthesize(paths, review):
    """Validate page anchors and aggregate reviewer annotations, never infer absence."""
    if not isinstance(review, dict):
        raise ValueError("expected review object")
    core = generation.fields(
        review,
        (
            "question",
            "assumption",
            "mechanism",
            "rival",
            "intervention",
            "outcome",
            "prediction",
            "rival_prediction",
            "control",
            "if_neither",
        ),
    )
    for x, y in (("mechanism", "rival"), ("prediction", "rival_prediction")):
        if generation.norm(core[x]) == generation.norm(core[y]):
            raise ValueError("need distinct explanations and predictions")
    studies = review.get("studies")
    if not isinstance(studies, list) or len(studies) < 2:
        raise ValueError("need at least two studies")
    targets = review.get("targets")
    if not isinstance(targets, dict) or not targets:
        raise ValueError("specify reproduction targets")
    targets = generation.fields(targets, targets)
    docs = {}
    for path in paths:
        info, pages = extract(path)
        if info["sha256"] in docs:
            raise ValueError("duplicate PDF bytes")
        docs[info["sha256"]] = pages
    results = []
    seen = set()
    sources = set()
    for study in studies:
        row = generation.fields(
            study,
            (
                "work",
                "source",
                "sha256",
                "observation",
                "boundary",
                "position",
                "measure",
            ),
        )
        key = generation.norm(row["work"])
        if key in seen or row["source"] in sources:
            raise ValueError("duplicate work, merge versions")
        sources.add(row["source"])
        seen.add(key)
        if row["position"] not in {
            "explicit_assumption",
            "related_observation",
            "inferred",
            "counterexample",
        }:
            raise ValueError("invalid assumption position")
        pages = docs.pop(row["sha256"], None)
        if pages is None:
            raise ValueError("missing, changed or reused PDF")
        anchors = study.get("anchors")
        if not isinstance(anchors, list) or not anchors:
            raise ValueError("missing anchors")
        row["anchors"] = []
        for anchor in anchors:
            excerpt = generation.fields(anchor, ("excerpt",))["excerpt"]
            page = anchor.get("page")
            if type(page) is not int or not 1 <= page <= len(pages):
                raise ValueError("invalid page")
            query = " ".join(excerpt.split())
            lines = [" ".join(s.split()) for s in pages[page - 1]]
            if sum(line.count(query) for line in lines) != 1:
                raise ValueError(
                    f"missing or ambiguous excerpt in {row['work']} page {page}"
                )
            row["anchors"].append(
                dict(
                    page=page,
                    line=next(i for i, s in enumerate(lines, 1) if query in s),
                    excerpt=excerpt,
                )
            )
        coverage = study.get("coverage")
        if not isinstance(coverage, dict) or set(coverage) != set(targets):
            raise ValueError("review every target, use unknown for missing evidence")
        row["coverage"] = dict(coverage)
        if any(
            not isinstance(v, str) or v not in {"direct", "partial", "unknown"}
            for v in row["coverage"].values()
        ):
            raise ValueError("invalid coverage")
        results.append(row)
    if docs:
        raise ValueError("unmapped PDF supplied")
    matrix = {}
    for target, description in targets.items():
        groups = {
            k: [s["work"] for s in results if s["coverage"][target] == k]
            for k in ("direct", "partial", "unknown")
        }
        matrix[target] = dict(
            description=description,
            **groups,
            next_step="compare_protocols"
            if len(groups["direct"]) >= 2
            else "check_independent_replication"
            if groups["direct"]
            else "check_full_methods",
        )
    positions = {
        k: [s["work"] for s in results if s["position"] == k]
        for k in (
            "explicit_assumption",
            "related_observation",
            "inferred",
            "counterexample",
        )
    }
    return dict(
        status="inspect",
        proposal=core,
        studies=results,
        positions=positions,
        shared_as_recorded=len(positions["explicit_assumption"]) >= 2,
        jointly_direct=[
            s["work"]
            for s in results
            if all(v == "direct" for v in s["coverage"].values())
        ],
        targets=matrix,
        scope="Reviewer annotations in supplied texts only. Replication and novelty unverified.",
    )
