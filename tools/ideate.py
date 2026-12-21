"""Evidence-aware question screening, separate from formal research approval."""

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

try:
    import research_question as rq
    import idea_generation as generation
    import idea_papers
    import idea_neighbors
    import idea_spark
    import idea_structure
    import idea_replay
    import idea_construct
    import idea_transfer
    import idea_mechanism
    import idea_insightpro
    import idea_workflow
    import idea_evolve
    import idea_frontier
    import idea_knowledge
    import idea_panel
    import idea_tournament
except ImportError:
    from tools import research_question as rq
    from tools import (
        idea_generation as generation,
        idea_papers,
        idea_neighbors,
        idea_spark,
        idea_structure,
        idea_replay,
        idea_construct,
        idea_transfer,
        idea_mechanism,
        idea_insightpro,
        idea_workflow,
        idea_evolve,
        idea_frontier,
        idea_knowledge,
        idea_panel,
        idea_tournament,
    )


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=rq._object)


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
        return h.hexdigest()


def put(path, obj):
    body = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)
    with path.open("x", encoding="utf8") as stream:
        stream.write(body + "\n")


def now():
    return datetime.now(timezone.utc).isoformat()


def local(root, name):
    path = (root / name).resolve()
    require(
        not Path(name).is_absolute() and path.is_relative_to(root.resolve()),
        "evidence must stay inside workspace",
    )
    require(path.is_file() and path.stat().st_size, "missing evidence")
    return path


def template(question):
    q = rq.template(question)
    paper = dict(q["closest_work"][0], locator="", condition="", finding="")
    return dict(
        version=1,
        question=question,
        alternatives=q["alternatives"],
        assessment=q["assessment"],
        papers=[paper, paper.copy()],
        comparison="",
        abstract_problem="",
        borrowed_mechanism="",
        transfer_limit="",
        strongest_objection="",
        kill_criterion="",
        rival_predictions=["", ""],
        baseline="",
        probe="",
        budget="",
        prior_lesson="",
        scope="",
        data_origin="",
        support="support.csv",
        design="paired",
        minimum_units=None,
        minimum_gain=None,
        pass_probability=None,
    )


def support(path, design, minimum, gain):
    """One row per eligible unit/condition. Switching uses one row per unit."""
    require(design in ("paired", "switch", "single"), "unknown design")
    require(type(minimum) is int and minimum > 0, "set minimum_units > 0")
    if design == "switch":
        require(
            type(gain) in (int, float) and 0 < gain <= 1, "set minimum_gain in (0,1]"
        )
    else:
        require(gain is None, "minimum_gain only applies to switch")
    counts, seen = Counter(), set()
    wins = losses = 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        fields = ["unit", "condition"] + (
            ["base", "alternative"] if design == "switch" else []
        )
        require(rows.fieldnames == fields, "expected CSV header " + ",".join(fields))
        for row in rows:
            require(
                None not in row and all(v and v.strip() for v in row.values()),
                "invalid row",
            )
            u, c = row["unit"].strip(), row["condition"].strip()
            require((u, c) not in seen, "duplicate unit and condition")
            seen.add((u, c))
            counts[u] += 1
            if design == "switch":
                require(counts[u] == 1, "switch needs one row per unit")
                a, b = row["base"], row["alternative"]
                require({a, b} <= {"0", "1"}, "binary hits required")
                wins += b > a
                losses += a > b
    eligible = (
        sum(n >= 2 for n in counts.values()) if design == "paired" else len(counts)
    )
    result = dict(
        rows=len(seen),
        units=len(counts),
        eligible=eligible,
        status="inspect" if eligible >= minimum else "insufficient_units",
    )
    if design == "switch" and eligible:
        result.update(
            rescues=wins,
            losses=losses,
            oracle_gain=wins / eligible,
            always_gain=(wins - losses) / eligible,
        )
        if eligible >= minimum and wins / eligible < gain:
            result["status"] = "insufficient_headroom"
    return result


ROUTES = {
    "method": "replace_method",
    "hypothesis": "revise_explanation",
    "measurement": "calibrate_measurement",
    "data": "collect_missing_observation",
    "question": "archive_with_rationale",
}


def diagnose(path):
    """Route an author-classified retrospective without scoring a forecast."""
    case = read(path)
    fields = (
        "question",
        "observable",
        "finding",
        "limit",
        "stop_level",
        "stop",
        "reopen",
        "evidence",
        "sha256",
    )
    row = {key: rq._text(case, key) for key in fields}
    level = row["stop_level"]
    require(level in ROUTES, "unknown stop_level")
    evidence = local(path.parent, row["evidence"])
    require(
        evidence != path.resolve() and digest(evidence) == row["sha256"],
        "retrospective evidence changed",
    )
    if level == "question":
        row["value_rationale"] = rq._text(case, "value_rationale")
    return dict(row, route=ROUTES[level], scope="retrospective")


def inspect(root):
    card = read(root / "idea.json")
    require(
        isinstance(card, dict)
        and type(card.get("version")) is int
        and card["version"] == 1,
        "expected idea.json version 1",
    )
    for key in (
        "question",
        "comparison",
        "abstract_problem",
        "borrowed_mechanism",
        "transfer_limit",
        "strongest_objection",
        "kill_criterion",
        "baseline",
        "probe",
        "budget",
        "prior_lesson",
        "data_origin",
        "scope",
        "support",
    ):
        rq._text(card, key)
    origin = card.get("generation")
    if "measurement" in card or (
        isinstance(origin, dict)
        and (origin.get("retrospectives") or "discovery" in origin)
    ):
        m = card.get("measurement")
        for field in ("observable", "strongest_claim", "unanswered", "control"):
            rq._text(m, field)
        require(
            rq._text(m, "readiness") == "ready",
            "measurement unresolved: document missing data or calibrate the control before freezing",
        )
    for key in rq.DIMENSIONS:
        rq._text(card.get("assessment"), key)
    names = {card["question"].strip().casefold()}
    for other in rq._items(card, "alternatives"):
        name = rq._text(other, "question").casefold()
        require(name not in names, "duplicate alternative")
        names.add(name)
        rq._text(other, "tradeoff")
    urls = set()
    for paper in rq._items(card, "papers"):
        url = urlsplit(rq._text(paper, "url"))
        require(url.scheme in ("https", "http") and url.hostname, "invalid paper URL")
        urls.add((url.hostname, url.path.rstrip("/"), url.query))
        for key in ("locator", "condition", "finding", "overlap", "gap"):
            rq._text(paper, key)
    require(len(urls) >= 2, "need two distinct paper links")
    predictions = rq._items(card, "rival_predictions")
    require(
        len(predictions) == 2
        and len(
            {rq._text({"prediction": x}, "prediction").casefold() for x in predictions}
        )
        == 2,
        "state two distinct predictions",
    )
    p = card.get("pass_probability")
    require(
        type(p) in (float, int) and 0 <= p <= 1,
        "forecast pilot pass probability in [0,1]",
    )
    require(
        card["scope"] in ("prospective", "replay"),
        "scope must be prospective or replay",
    )
    path = local(root, card["support"])
    check = support(
        path, card.get("design"), card.get("minimum_units"), card.get("minimum_gain")
    )
    if "challenge" in card:
        spec = card["challenge"]
        require(
            isinstance(spec, dict)
            and isinstance(spec.get("settings"), list)
            and all(isinstance(x, str) for x in spec["settings"]),
            "invalid challenge settings",
        )
        contrast = local(root, rq._text(spec, "file"))
        require(
            type(spec.get("minimum_units")) is int
            and type(spec.get("minimum_gain")) in (float, int),
            "invalid challenge thresholds",
        )
        test = generation.challenge(
            contrast, spec["settings"], spec["minimum_units"], spec["minimum_gain"]
        )
        check.update(challenge=test, challenge_hash=digest(contrast))
        if check["status"] == "inspect" and test["status"] != "inspect":
            check["status"] = test["status"]
    return dict(
        question=card["question"],
        scope=card["scope"],
        support=check,
        forecast=p,
        card_hash=digest(root / "idea.json"),
        support_hash=digest(path),
    )


def frozen(root):
    saved = read(root / "forecast.json")
    require(
        isinstance(saved, dict) and saved.get("check") == inspect(root),
        "forecast or inputs changed",
    )
    require(saved["check"]["support"]["status"] == "inspect", "support check failed")
    return saved["check"]


def history(roots):
    errors, records, seen = [], [], set()
    for root in roots:
        check = frozen(root)
        key = check["question"].strip().casefold()
        require(key not in seen, "duplicate question in history")
        seen.add(key)
        file = root / "observation.json"
        result = "pending"
        lesson = None
        if file.exists():
            r = read(file)
            require(isinstance(r, dict), "invalid observation")
            lesson = rq._text(r, "lesson")
            require(
                r["forecast_hash"] == digest(root / "forecast.json")
                and r["hash"] == digest(local(root, r["evidence"])),
                "observation evidence changed",
            )
            result = r["outcome"]
            require(result in ("pass", "fail", "inconclusive"), "invalid outcome")
            if check["scope"] == "prospective" and result != "inconclusive":
                errors.append((check["forecast"] - int(result == "pass")) ** 2)
        records.append(
            dict(
                question=check["question"],
                scope=check["scope"],
                prediction=check["forecast"],
                outcome=result,
                lesson=lesson,
            )
        )
    return dict(
        records=records,
        scored=len(errors),
        brier=math.fsum(errors) / len(errors) if errors else None,
    )


def validate_handoff(root, review):
    """A go decision for a linked candidate must describe the frozen pilot."""
    require(
        review.get("ideation_forecast_sha256") == digest(root / "forecast.json"),
        "missing or changed ideation forecast link",
    )
    record = history([root])["records"][0]
    require(
        record["scope"] == "prospective" and record["outcome"] == "pass",
        "need a passed prospective observation",
    )
    card = read(root / "idea.json")
    for key in (
        "question",
        "kill_criterion",
        "assessment",
        "alternatives",
        "strongest_objection",
    ):
        require(review.get(key) == card[key], f"handoff changed {key}")
    require(review.get("closest_work") == card["papers"], "handoff changed sources")
    outcome = read(root / "observation.json")
    require(
        review["pilot"]["sha256"] == outcome["hash"]
        and review["pilot"]["path"] == outcome["evidence"],
        "pilot must match observation evidence",
    )


def mine_table(path, workspace=None):
    """Screen paired hit counts. Only one-axis sign reversals become leads."""
    spec = read(path)
    common = generation.fields(
        spec, ("source", "sha256", "contrast", "budget", "unit", "denominator")
    )
    source = local(path.parent, common["source"])
    raw = source.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == common["sha256"], "table digest changed")
    data = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
    groups, measures = spec.get("populations"), spec.get("measures")
    require(
        isinstance(data, dict)
        and isinstance(groups, dict)
        and groups
        and set(groups) == set(data),
        "map every population exactly once",
    )
    require(isinstance(measures, list) and measures, "missing measures")
    labels = [generation.norm(rq._text(groups, k)) for k in data]
    require(len(set(labels)) == len(labels), "duplicate population label")

    def count(row, key):
        for part in key.split("."):
            require(isinstance(row, dict) and part in row, f"missing count {key}")
            row = row[part]
        require(type(row) is int and row >= 0, f"invalid count {key}")
        return row

    rows = []
    for group, values in data.items():
        n = count(values, common["denominator"])
        require(n > 0, "empty population")
        seen, cells = set(), set()
        for entry in measures:
            m = generation.fields(
                entry, ("base", "alternative", "metric", "conditions")
            )
            key = tuple(generation.norm(m[k]) for k in ("metric", "conditions"))
            refs = frozenset((m["base"], m["alternative"]))
            require(
                key not in seen
                and len(refs) == 2
                and refs not in cells
                and common["denominator"] not in refs,
                "duplicate or invalid comparison",
            )
            seen.add(key)
            cells.add(refs)
            a, b = count(values, m["base"]), count(values, m["alternative"])
            require(max(a, b) <= n, "count exceeds denominator")
            rows.append(
                dict(
                    source=str(source),
                    locator=f"{group}: {m['base']} → {m['alternative']} / {common['denominator']}",
                    contrast=common["contrast"],
                    budget=common["budget"],
                    unit=common["unit"],
                    population=groups[group],
                    metric=m["metric"],
                    conditions=m["conditions"],
                    direction="up" if b > a else "down" if a > b else "uncertain",
                    finding=f"{groups[group]}，{m['conditions']}，{m['metric']}从 {a}/{n} 变为 {b}/{n}。",
                    base=a,
                    alternative=b,
                    n=n,
                    delta_pp=100 * (b - a) / n,
                )
            )
    findings, pairs = generation.compare_findings(rows)
    leads = []
    for pair in pairs:
        if not pair["opposite"] or len(pair["differences"]) != 1:
            continue
        (axis,) = pair["differences"]
        i, j = pair["indices"]
        x, y = findings[i], findings[j]
        label = {"metric": "指标", "population": "样本", "conditions": "实验条件"}[axis]
        fixed = "、".join(
            x[k] for k in ("population", "conditions", "metric") if k != axis
        )
        question = f"在「{fixed}」下比较「{common['contrast']}」时，为什么在{label}「{x[axis]}」与「{y[axis]}」下观察到相反方向？"
        leads.append(
            dict(
                indices=[i, j],
                axis=axis,
                question=question,
                assumption=f"在记录的其他维度相同时，改变{label}不会改变差值方向。",
            )
        )
    report = dict(
        status="inspect",
        source_sha256=common["sha256"],
        mapping_sha256=digest(path),
        rows=rows,
        pairs_checked=len(pairs),
        opposite_pairs=sum(p["opposite"] for p in pairs),
        leads=leads,
    )
    return write_screen(report, workspace)


def write_screen(report, workspace):
    if workspace:
        workspace.mkdir(parents=True, exist_ok=False)
        put(workspace / "screen.json", report)
        for idx, lead in enumerate(report.get("leads", []), 1):
            selected = [report["rows"][k] for k in lead["indices"]]
            brief = dict(
                observation="".join(x["finding"] for x in selected),
                decision=lead["question"],
                mechanism="",
                rival="",
                perturbation="",
                prediction_if_mechanism="",
                prediction_if_rival="",
                source_sha256=report["source_sha256"],
                mapping_sha256=report["mapping_sha256"],
                discovery=dict(
                    stakeholder="",
                    assumption=lead["assumption"],
                    consequence="",
                    if_reversed="",
                    outcome="",
                    control="",
                    if_neither="",
                    mechanism_direction="",
                    rival_direction="",
                    findings=selected,
                ),
            )
            put(workspace / f"lead-{idx}.json", brief)
    return report


def generate_batch(root, brief_path, prior, cases=()):
    brief = read(brief_path)
    discovery = generation.discover(brief) if "discovery" in brief else None
    drafts = generation.generate(brief)
    retrospectives = [diagnose(path) for path in cases]
    lessons = history(prior)["records"] if prior else []
    require(not root.exists(), "choose a new batch directory")
    root.mkdir(parents=True, exist_ok=False)
    put(root / "brief.json", brief)
    if lessons:
        put(root / "prior.json", lessons)
    lines = ["# 候选问题初稿", "", brief["observation"], "", "## 先检查历史教训", ""]
    lines.extend("- " + r["lesson"] for r in lessons if r["lesson"])
    if not retrospectives and not any(r["lesson"] for r in lessons):
        lines.append("本批次未导入历史教训。")
    lines.extend(["", "禁止把历史结果当作前瞻验证。", ""])
    if discovery:
        put(root / "discovery.json", discovery)
        value = discovery["importance"]
        test = discovery["test"]
        lines.extend(
            [
                "## 先审问题，再选方法",
                "",
                "待检验假设：" + value["assumption"],
                "受影响者：" + value["stakeholder"],
                "判断成立：" + value["consequence"],
                "判断反转：" + value["if_reversed"],
                "",
                "以下编号对应 [discovery.json](discovery.json) 中从 0 开始的记录。",
            ]
        )
        for i, finding in enumerate(discovery["findings"]):
            lines.append(
                f"- 记录 {i} · {finding['finding']}（{finding['source']}，{finding['locator']}）"
            )
        labels = {
            "metric_change": "评价指标不同",
            "conditions_differ": "比较条件未对齐",
            "no_opposite_signs": "未见方向相反，仍需检查不确定性",
            "within_source_reversal": "同一来源内方向相反，需回看原文",
            "check_apparent_conflict": "跨来源方向相反，需核查原文和数据重叠",
        }
        for pair in discovery["comparisons"]:
            i, j = pair["indices"]
            diff = "、".join(pair["differences"])
            lines.append(
                f"- 记录 {i} 与 {j} · {labels[pair['relation']]}"
                + (f"（{diff}）" if diff else "")
            )
        lines.extend(
            [
                "",
                "同一干预：" + brief["perturbation"],
                "观察量：" + test["outcome"],
                "对照：" + test["control"],
                "预测一：" + brief["prediction_if_mechanism"],
                "预测二：" + brief["prediction_if_rival"],
                "两种预测均不符时：" + test["if_neither"],
                "",
            ]
        )
    if retrospectives:
        put(root / "retrospectives.json", retrospectives)
        lines.extend(["## 复盘与重开条件（不计入预测评分）", ""])
        for r in retrospectives:
            lines.extend(
                [
                    f"### {r['question']}",
                    r["finding"],
                    "证据边界：" + r["limit"],
                    f"停止范围（{r['stop_level']}）：" + r["stop"],
                    "重开条件：" + r["reopen"],
                    "",
                ]
            )
        lines.append("逐项填写每张卡的 measurement，检查新实验能否回答原问题。")
    for key, draft in drafts.items():
        card = template(draft["question"])
        card.update(draft)
        card["generation"]["brief_hash"] = digest(root / "brief.json")
        card["generation"]["history"] = lessons
        if discovery:
            card["generation"]["discovery"] = discovery
        if retrospectives:
            card["generation"]["retrospectives"] = retrospectives
        if discovery or retrospectives:
            card["measurement"] = dict(
                observable="",
                strongest_claim="",
                unanswered="",
                control="",
                readiness="unreviewed",
            )
        card["alternatives"] = [
            dict(question=v["question"], tradeoff="")
            for k, v in drafts.items()
            if k != key
        ]
        card["design"] = None
        path = root / key
        path.mkdir()
        put(path / "idea.json", card)
        lines.extend(
            [
                f"## [{key}]({key}/idea.json)",
                "",
                draft["question"],
                "",
                draft["probe"],
                "",
                *["- " + v for v in draft["rival_predictions"]],
                "",
                "主要反驳：" + draft["strongest_objection"],
                "",
                "负结果的价值：" + draft["generation"]["negative_result"],
                "",
            ]
        )
    lines.append("允许全部搁置。引用、数据、效应门槛、停止条件和事前概率仍待核对。")
    with (root / "CANDIDATES.md").open("x", encoding="utf8") as f:
        f.write("\n".join(lines) + "\n")
    return dict(
        status="draft",
        questions={k: v["question"] for k, v in drafts.items()},
        prior_records=len(lessons),
        retrospective_count=len(retrospectives),
        next="Edit the cards, justify data support and review. No pilots authorized.",
    )


def compare(roots):
    records = []
    seen = set()
    for root in roots:
        row = {"workspace": str(root)}
        try:
            card = read(root / "idea.json")
            question = rq._text(card, "question")
            key = " ".join(question.casefold().split())
            require(key not in seen, "duplicate candidate")
            seen.add(key)
            row.update(
                question=question,
                probe=card.get("probe"),
                baseline=card.get("baseline"),
                objection=card.get("strongest_objection"),
                budget=card.get("budget"),
                measurement=card.get("measurement"),
            )
            if (root / "forecast.json").exists():
                record = history([root])["records"][0]
                row.update(
                    record,
                    status="frozen" if record["outcome"] == "pending" else "observed",
                )
            else:
                require(
                    not (root / "observation.json").exists(),
                    "observation without forecast",
                )
                check = inspect(root)
                row.update(
                    status=check["support"]["status"],
                    support=check["support"],
                    scope=check["scope"],
                )
        except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
            row.update(status="incomplete", reason=str(exc))
        records.append(row)
    return dict(
        records=records,
        counts=dict(Counter(r["status"] for r in records)),
        next="Compare decision value, rival predictions and cost. No automatic approval.",
    )


def replication_screen(path, minimum_citations):
    """Screen a claim against reviewed runs, keeping search uncertainty visible."""
    require(minimum_citations >= 0, "negative citation floor")
    raw = path.read_bytes()
    review = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
    item = generation.fields(
        review,
        (
            "claim",
            "source",
            "locator",
            "doi",
            "snapshot",
            "snapshot_sha256",
            "search_date",
            "search_scope",
            "search_limit",
        ),
    )
    snapshot = local(path.parent, item["snapshot"]).read_bytes()
    require(
        hashlib.sha256(snapshot).hexdigest() == item["snapshot_sha256"],
        "citation snapshot changed",
    )
    meta = json.loads(snapshot.decode("utf8"), object_pairs_hook=rq._object)
    info = generation.fields(meta, ("id", "title", "doi", "updated_date"))
    require(
        info["id"].startswith("https://openalex.org/W")
        and info["doi"].casefold() == item["doi"].casefold(),
        "wrong OpenAlex work",
    )
    n = meta.get("cited_by_count")
    require(type(n) is int and n >= 0, "invalid cited_by_count")
    datetime.fromisoformat(info["updated_date"].replace("Z", "+00:00"))
    datetime.strptime(item["search_date"], "%Y-%m-%d")
    axes = ("task", "model", "contrast", "protocol", "metric")
    target = generation.fields(review.get("target"), axes)
    plan = generation.fields(
        review.get("boundary"),
        ("variable", "fixed", "prediction", "rival_prediction", "stop"),
    )
    require(
        generation.norm(plan["prediction"])
        != generation.norm(plan["rival_prediction"]),
        "indistinguishable boundary predictions",
    )
    runs = review.get("records")
    require(isinstance(runs, list), "expected reviewed records")
    seen = set()
    teams = set()
    rows = []
    for record in runs:
        row = generation.fields(
            record,
            (
                "work",
                "source",
                "locator",
                "kind",
                "team",
                "independence",
                "basis",
                "finding",
            ),
        )
        ids = {generation.norm(row[k]) for k in ("work", "source")}
        require(
            not ids.intersection(seen) and generation.norm(item["source"]) not in ids,
            "duplicate work or original paper",
        )
        seen.update(ids)
        require(
            row["kind"] in {"run", "related", "unresolved"}
            and row["independence"] in {"independent", "overlap", "unverified"},
            "invalid evidence classification",
        )
        category = row["kind"]
        if category == "run":
            protocol = record.get("protocol_match")
            require(
                isinstance(protocol, dict)
                and set(protocol) == set(axes)
                and all(v in ("same", "changed", "unknown") for v in protocol.values()),
                "classify all five protocol axes",
            )
            row["changed"] = [k for k in axes if protocol[k] == "changed"]
            row["unknown"] = [k for k in axes if protocol[k] == "unknown"]
            if row["independence"] != "independent":
                category = (
                    "independence_unconfirmed"
                    if row["independence"] == "unverified"
                    else "author_overlap"
                )
            elif row["changed"]:
                category = "changed_conditions"
            elif row["unknown"]:
                category = "protocol_unconfirmed"
            else:
                category = "direct"
                teams.add(generation.norm(row["team"]))
        rows.append(dict(row, category=category))
    counts = Counter(r["category"] for r in rows)
    if (
        not rows
        or counts["unresolved"]
        or counts["protocol_unconfirmed"]
        or counts["independence_unconfirmed"]
    ):
        route = "complete_evidence_review"
    elif not teams:
        route = "search_for_matched_runs"
    elif len(teams) == 1:
        route = "verify_independent_team_and_protocol"
    else:
        route = "compare_replications"
    return dict(
        status="inspect",
        claim=item["claim"],
        source=item["source"],
        locator=item["locator"],
        target=target,
        impact=dict(
            info,
            cited_by_count=n,
            minimum=minimum_citations,
            meets_floor=n >= minimum_citations,
        ),
        search={k: item[k] for k in ("search_date", "search_scope", "search_limit")},
        records=rows,
        counts=dict(counts),
        direct_teams=len(teams),
        next_step=route,
        boundary=plan,
        review_sha256=hashlib.sha256(raw).hexdigest(),
        scope="Reviewer-coded sample only. A missing match does not establish scarcity or novelty.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "audit", "check", "freeze", "handoff", "record"):
        cmd = sub.add_parser(name)
        cmd.add_argument("-w", "--workspace", type=Path, required=True)
        if name == "init":
            cmd.add_argument("--question", default="")
        elif name == "audit":
            cmd.add_argument(
                "--design", choices=("paired", "switch", "single"), required=True
            )
            cmd.add_argument("--minimum-units", type=int, required=True)
            cmd.add_argument("--minimum-gain", type=float)
        elif name == "record":
            cmd.add_argument(
                "--outcome", choices=("pass", "fail", "inconclusive"), required=True
            )
            cmd.add_argument("--evidence", required=True)
            cmd.add_argument("--lesson", required=True)
    for name in ("history", "compare"):
        sub.add_parser(name).add_argument("roots", nargs="+", type=Path)
    taste = sub.add_parser(
        "taste", help="Profile annotated research opportunities and approaches"
    )
    taste.add_argument("--corpus", type=Path, required=True)
    taste.add_argument("--reference", type=Path)
    transfer = sub.add_parser("transfer", help="Adapt research moves to a new task")
    transfer.add_argument("--spec", type=Path, required=True)
    transfer.add_argument("--output", type=Path, required=True)
    construct = sub.add_parser(
        "construct",
        help="Find conflicting cases and synthesize a conditional measurement policy",
    )
    construct.add_argument("--spec", type=Path, required=True)
    construct.add_argument("--output", type=Path, required=True)
    wf_cmd = sub.add_parser(
        "workflow",
        help="Run the multi-stage Idea Generation Workflow (prepare InsightPro+neighbors bundle, or audit+repair spec)",
    )
    wf_sub = wf_cmd.add_subparsers(dest="wf_action", required=True)
    wf_kt = wf_sub.add_parser("knowledge-tree", help="Stage 0: Build and SHA-256-seal a domain Knowledge Tree (evolution lineage + transfer vs fundamental split)")
    wf_kt.add_argument("--spec", type=Path, required=True)
    wf_kt.add_argument("--frontier-packet", type=Path, default=None)
    wf_kt.add_argument("--min-generations", type=int, default=3)
    wf_kt.add_argument("--output", type=Path, required=True)
    wf_kt.add_argument("--brief", type=Path, default=None)

    wf_prep = wf_sub.add_parser("prepare", help="Harvest InsightPro packet + pre-cutoff neighbors into a workspace")
    wf_prep.add_argument("--query", required=True)
    wf_prep.add_argument("--cross-query", default=None)
    wf_prep.add_argument("--domain", default=None)
    wf_prep.add_argument("--lang", choices=["en", "zh"], default="en")
    wf_prep.add_argument("--corpus", type=Path, nargs="+", default=None)
    wf_prep.add_argument("--cutoff", default=None)
    wf_prep.add_argument("--limit", type=int, default=2)
    wf_prep.add_argument("--exclude", nargs="+", default=[])
    wf_prep.add_argument("--base-url", default=None)
    wf_prep.add_argument("--memory", type=Path, default=None, help="Optional verified evolution_priors.json to inject into Stage 1")
    wf_prep.add_argument("--frontier-query", default=None, help="Live arXiv+OpenAlex frontier query to pull recent 2025-2026 papers before ideation")
    wf_prep.add_argument("--frontier-extra", action="append", default=[], help="Optional extra frontier sub-query (repeatable)")
    wf_prep.add_argument("--frontier-since-year", type=int, default=2025)
    wf_prep.add_argument("--frontier-limit", type=int, default=25)
    wf_prep.add_argument("-w", "--workspace", type=Path, required=True)

    wf_frontier = wf_sub.add_parser("frontier", help="Stage 1b: Live arXiv+OpenAlex 2025-2026 frontier literature radar")
    wf_frontier.add_argument("--query", required=True)
    wf_frontier.add_argument("--extra", action="append", default=[])
    wf_frontier.add_argument("--since-year", type=int, default=2025)
    wf_frontier.add_argument("--limit", type=int, default=25)
    wf_frontier.add_argument("--output", type=Path, required=True)
    wf_frontier.add_argument("--brief", type=Path, default=None)

    wf_distill = wf_sub.add_parser("distill", help="Stage 1c: Distill 2025-2026 frontier_papers.json into local InsightPro-style problem/assumption cards")
    wf_distill.add_argument("--frontier-packet", type=Path, required=True)
    wf_distill.add_argument("--min-year", type=int, default=2025)
    wf_distill.add_argument("--output", type=Path, required=True)
    wf_distill.add_argument("--brief", type=Path, default=None)

    wf_tourn = wf_sub.add_parser("tournament", help="Stage 1.5: Diverge-Kill-Redesign 4-axis adversarial tournament (kills Frankenstein combos & scoops)")
    wf_tourn.add_argument("--config", type=Path, required=True)
    wf_tourn.add_argument("--output", type=Path, required=True)
    wf_tourn.add_argument("--summary", type=Path, default=None)
    wf_tourn.add_argument("--min-candidates", type=int, default=4)
    wf_tourn.add_argument("--max-scoop-risk", type=int, default=50)
    wf_tourn.add_argument("--min-novelty-est", type=float, default=5.5)

    wf_scoop = wf_sub.add_parser("scoop", help="Stage 2a: Pre-commit cross-field & 2024-2026 mechanism scoop scanner (arXiv+OpenAlex)")
    wf_scoop.add_argument("--query", required=True, help="Drafted mechanism operator query")
    wf_scoop.add_argument("--cross-field", action="append", default=[], help="Cross-community synonym query (repeatable)")
    wf_scoop.add_argument("--frontier-since-year", type=int, default=2024)
    wf_scoop.add_argument("--limit", type=int, default=25)
    wf_scoop.add_argument("--output", type=Path, required=True)
    wf_scoop.add_argument("--brief", type=Path, default=None)

    wf_audit = wf_sub.add_parser("audit", help="Run hardened mechanism gate (+ strict-novelty, 2025-2026 frontier grounding & memory guards)")
    wf_audit.add_argument("--spec", type=Path, required=True)
    wf_audit.add_argument("--insightpro-packet", type=Path, default=None)
    wf_audit.add_argument("--frontier-packet", type=Path, default=None, help="Verified frontier_papers.json to enforce real >=2025 prior-art grounding")
    wf_audit.add_argument("--knowledge-tree", type=Path, default=None, help="Verified Stage 0 knowledge_tree.json to enforce lineage & open-problem grounding")
    wf_audit.add_argument("--pitch", type=Path, default=None, help="Optional pitch.md checked for explicit >=2025 frontier citations")
    wf_audit.add_argument("--memory", type=Path, default=None, help="Optional verified evolution_priors.json to block repeated dead ends")
    wf_audit.add_argument("--strict-novelty", action="store_true", help="Require dual-channel prior-art audit, domain_physics_gap, and matched_control_plan")
    wf_audit.add_argument("--output", type=Path, required=True)
    wf_audit.add_argument("--repair-brief", type=Path, default=None)

    wf_panel = wf_sub.add_parser("panel", help="Stage 2.5: Clean cold-start multi-model Area Chair review panel (Claude + Codex + optional extra JSON)")
    wf_panel.add_argument("--pitch", type=Path, required=True)
    wf_panel.add_argument("--output", type=Path, required=True)
    wf_panel.add_argument("--reviewers", nargs="*", default=None, help="Built-in reviewers to run (default: claude codex)")
    wf_panel.add_argument("--extra-review", type=Path, action="append", default=[], help="Optional external cold-start review JSON (e.g., isolated Gemini)")
    wf_panel.add_argument("--domain", default="general")
    wf_panel.add_argument("--title", default="")
    wf_panel.add_argument("--accept-threshold", type=float, default=6.5)

    wf_pilot = wf_sub.add_parser("pilot", help="Stage 3: Run paired multi-seed executable micro-pilots with deterministic kill-switch")
    wf_pilot.add_argument("--config", type=Path, required=True)
    wf_pilot.add_argument("--output", type=Path, required=True)
    wf_pilot.add_argument("--summary", type=Path, default=None)
    wf_pilot.add_argument("--min-seeds", type=int, default=3)

    wf_rec = wf_sub.add_parser("evolve-record", help="Stage 4a: Cryptographically verify receipts and append episode to evolution ledger")
    wf_rec.add_argument("--ledger", type=Path, required=True)
    wf_rec.add_argument("--spec", type=Path, required=True)
    wf_rec.add_argument("--gate", type=Path, required=True)
    wf_rec.add_argument("--pilot", type=Path, default=None)
    wf_rec.add_argument("--panel", type=Path, default=None)
    wf_rec.add_argument("--candidate-id", default=None)
    wf_rec.add_argument("--domain", default=None)
    wf_rec.add_argument("--lesson", default="")

    wf_cons = wf_sub.add_parser("evolve-consolidate", help="Stage 4b: Deterministically consolidate evolution ledger into bounded priors + lean brief")
    wf_cons.add_argument("--ledger", type=Path, required=True)
    wf_cons.add_argument("--output", type=Path, required=True)
    wf_cons.add_argument("--brief", type=Path, default=None)
    wf_cons.add_argument("--min-failures", type=int, default=2)
    wf_cons.add_argument("--max-rules", type=int, default=12)
    wf_cons.add_argument("--stagnation-window", type=int, default=4)

    insightpro_cmd = sub.add_parser(
        "insightpro",
        help="Harvest real domain problems & cross-domain insights from the public InsightPro API ahead of derive_v2",
    )
    insightpro_cmd.add_argument("--query", required=True, help="Target research question or topic")
    insightpro_cmd.add_argument("--cross-query", default=None, help="Optional mechanism query for cross-domain insight search")
    insightpro_cmd.add_argument("--domain", default=None, help="Optional explicit InsightPro domain_id")
    insightpro_cmd.add_argument("--lang", choices=["en", "zh"], default="en")
    insightpro_cmd.add_argument("--domain-limit", type=int, default=3)
    insightpro_cmd.add_argument("--overview-limit", type=int, default=8)
    insightpro_cmd.add_argument("--cross-limit", type=int, default=12)
    insightpro_cmd.add_argument("--resolve-papers", type=int, default=8)
    insightpro_cmd.add_argument("--base-url", default=None)
    insightpro_cmd.add_argument("--output", type=Path, required=True)
    insightpro_cmd.add_argument("--brief", type=Path, default=None, help="Optional path to write derive_v2 Markdown brief")
    derive_cmd = sub.add_parser(
        "derive",
        help="Audit a 5-stage algorithmic mechanism derivation against anti-wrapper, regime, and provenance checks",
    )
    derive_cmd.add_argument("--spec", type=Path, required=True)
    derive_cmd.add_argument(
        "--insightpro-packet",
        type=Path,
        default=None,
        help="Optional local InsightPro packet JSON to cryptographically verify insightpro_provenance",
    )
    derive_cmd.add_argument("--output", type=Path, required=True)
    neighbors = sub.add_parser(
        "neighbors", help="Find background before a cutoff in local arXiv metadata"
    )
    neighbors.add_argument("--corpus", type=Path, nargs="+", required=True)
    neighbors.add_argument("--query", required=True)
    neighbors.add_argument("--cutoff", required=True)
    neighbors.add_argument("--limit", type=int, default=5)
    neighbors.add_argument("--exclude", nargs="+", default=[])
    neighbors.add_argument(
        "--after",
        type=Path,
        help="Prior topic search to exclude for a mechanism search",
    )
    neighbors.add_argument("--output", type=Path, required=True)
    replay = sub.add_parser("replay", help="Transfer mechanisms from dated excerpts")
    replay.add_argument("--packet", type=Path, required=True)
    replay.add_argument("--output", type=Path, required=True)
    mode = replay.add_mutually_exclusive_group()
    mode.add_argument("--form", action="store_true")
    mode.add_argument("--review", type=Path, action="append")
    spark = sub.add_parser(
        "spark", help="Draft one diagnostic from paired evidence or system structure"
    )
    inputs = spark.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--seed", type=Path, help="Paired outcome specification")
    inputs.add_argument(
        "--structure", type=Path, help="Declared system dependencies or resource limits"
    )
    spark.add_argument(
        "--pipeline",
        type=Path,
        help="Read explicit dependencies from a Python function with --structure",
    )
    spark.add_argument("--output", type=Path, required=True)
    deepen = sub.add_parser(
        "deepen", help="Draft one paired downstream test for a metric reversal"
    )
    deepen.add_argument("--lead", type=Path, required=True)
    deepen.add_argument("--decision", required=True)
    deepen.add_argument("--outcome", required=True)
    deepen.add_argument("--output", type=Path, required=True)
    replicate = sub.add_parser(
        "replicate", help="Screen a claim for documented replication coverage"
    )
    replicate.add_argument("--review", type=Path, required=True)
    replicate.add_argument("--minimum-citations", type=int, required=True)
    synth = sub.add_parser(
        "synthesize", help="Verify cross-paper anchors and compare replication coverage"
    )
    synth.add_argument("--pdf", type=Path, nargs="+", required=True)
    synth.add_argument("--review", type=Path, required=True)
    papers = sub.add_parser(
        "papers", help="Inventory PDF evidence or screen reviewed table rows"
    )
    papers.add_argument("--pdf", type=Path, nargs="+", required=True)
    papers.add_argument("--mapping", type=Path)
    papers.add_argument("-w", "--workspace", type=Path)
    mine = sub.add_parser(
        "mine", help="Locate one-axis reversals in a pinned JSON count table"
    )
    mine.add_argument("--table", type=Path, required=True)
    mine.add_argument("-w", "--workspace", type=Path)
    discover = sub.add_parser(
        "discover",
        help="Review stakes, evidence comparability and rival predictions before proposing a method",
    )
    discover.add_argument("--brief", type=Path, required=True)
    diag = sub.add_parser(
        "diagnose", help="Check a retrospective and route the next action"
    )
    diag.add_argument("case", type=Path)
    gen = sub.add_parser(
        "generate", help="Draft four competing research questions from a brief"
    )
    gen.add_argument("-w", "--workspace", type=Path, required=True)
    gen.add_argument("--brief", type=Path, required=True)
    gen.add_argument(
        "--case",
        action="append",
        default=[],
        type=Path,
        help="Import a retrospective and request a measurement review per draft",
    )
    gen.add_argument("--history", nargs="+", type=Path)
    test = sub.add_parser(
        "challenge",
        help="Check paired utility against a simple control in each setting",
    )
    test.add_argument("--csv", type=Path, required=True)
    test.add_argument("--settings", nargs="+", required=True)
    test.add_argument("--minimum-units", type=int, required=True)
    test.add_argument("--minimum-gain", type=float, required=True)
    a = parser.parse_args()
    if a.action == "transfer":
        raw = a.spec.read_bytes()
        spec = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
        result = idea_transfer.propose(spec)
        result["spec_sha256"] = hashlib.sha256(raw).hexdigest()
        put(a.output, result)
        return result
    if a.action == "construct":
        raw = a.spec.read_bytes()
        spec = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
        result = idea_construct.construct(spec)
        result["spec_sha256"] = hashlib.sha256(raw).hexdigest()
        put(a.output, result)
        return result
    if a.action == "workflow":
        if a.wf_action == "knowledge-tree":
            tree = idea_knowledge.build_knowledge_tree(
                a.spec,
                output_path=a.output,
                brief_path=a.brief,
                frontier_packet_path=a.frontier_packet,
                min_generations=a.min_generations,
            )
            return dict(
                status="draft",
                domain=tree["domain"],
                generations=len(tree["generations"]),
                cross_domain_transfers=len(tree["cross_domain_transfer_limitations"]),
                fundamental_problems=len(tree["fundamental_problems"]),
                tree_sha256=tree["tree_sha256"],
                output=str(a.output),
                brief=str(a.brief) if a.brief else None,
            )
        if a.wf_action == "prepare":
            return idea_workflow.prepare_workflow(
                a.query,
                workspace=a.workspace,
                cross_query=a.cross_query,
                domain=a.domain,
                lang=a.lang,
                corpus=a.corpus,
                cutoff=a.cutoff,
                neighbor_limit=a.limit,
                exclude_ids=a.exclude,
                base_url=a.base_url,
                memory_priors_path=a.memory,
                frontier_query=a.frontier_query,
                frontier_extra_queries=a.frontier_extra,
                frontier_since_year=a.frontier_since_year,
                frontier_limit=a.frontier_limit,
            )
        if a.wf_action == "frontier":
            pkt = idea_frontier.harvest_frontier(
                a.query,
                since_year=a.since_year,
                limit=a.limit,
                extra_queries=a.extra,
            )
            idea_frontier.write_frontier_packet(pkt, a.output, a.brief)
            return dict(
                status="inspect",
                paper_count=pkt["paper_count"],
                year_counts=pkt["year_counts"],
                frontier_sha256=pkt["frontier_sha256"],
                output=str(a.output),
                brief=str(a.brief) if a.brief else None,
            )
        if a.wf_action == "distill":
            res = idea_frontier.distill_frontier_cards(
                a.frontier_packet,
                output_path=a.output,
                brief_path=a.brief,
                min_year=a.min_year,
            )
            return dict(
                status="inspect",
                card_count=res["card_count"],
                hot_clusters=len(res["hot_clusters"]),
                cards_sha256=res["cards_sha256"],
                output=str(a.output),
                brief=str(a.brief) if a.brief else None,
            )
        if a.wf_action == "tournament":
            return idea_tournament.run_tournament(
                a.config,
                output_path=a.output,
                summary_path=a.summary,
                min_candidates=a.min_candidates,
                max_scoop_risk=a.max_scoop_risk,
                min_novelty_est=a.min_novelty_est,
            )
        if a.wf_action == "scoop":
            pkt = idea_frontier.scan_mechanism_scoop(
                a.query,
                cross_field_queries=a.cross_field,
                frontier_since_year=a.frontier_since_year,
                limit=a.limit,
            )
            idea_frontier.write_frontier_packet(pkt, a.output, a.brief)
            return dict(
                status="inspect",
                paper_count=pkt["paper_count"],
                frontier_hits=len(pkt["frontier_papers"]),
                classic_hits=len(pkt["classic_papers"]),
                frontier_sha256=pkt["frontier_sha256"],
                output=str(a.output),
                brief=str(a.brief) if a.brief else None,
            )
        if a.wf_action == "audit":
            return idea_workflow.audit_workflow(
                a.spec,
                output_path=a.output,
                insightpro_packet_path=a.insightpro_packet,
                frontier_packet_path=a.frontier_packet,
                knowledge_tree_path=a.knowledge_tree,
                pitch_path=a.pitch,
                repair_brief_path=a.repair_brief,
                memory_priors_path=a.memory,
                strict_novelty=a.strict_novelty,
            )
        if a.wf_action == "panel":
            return idea_panel.run_panel(
                a.pitch,
                output_path=a.output,
                reviewers=a.reviewers,
                extra_review_paths=a.extra_review,
                domain=a.domain,
                idea_title=a.title,
                accept_threshold=a.accept_threshold,
            )
        if a.wf_action == "pilot":
            return idea_evolve.run_pilot(
                a.config,
                output_path=a.output,
                summary_path=a.summary,
                min_seeds=a.min_seeds,
            )
        if a.wf_action == "evolve-record":
            return idea_evolve.record_episode(
                ledger_path=a.ledger,
                spec_path=a.spec,
                gate_path=a.gate,
                pilot_path=a.pilot,
                panel_path=a.panel,
                candidate_id=a.candidate_id,
                domain=a.domain,
                lesson=a.lesson,
            )
        if a.wf_action == "evolve-consolidate":
            return idea_evolve.consolidate_memory(
                a.ledger,
                output_path=a.output,
                brief_path=a.brief,
                min_failures=a.min_failures,
                max_rules=a.max_rules,
                stagnation_window=a.stagnation_window,
            )
    if a.action == "insightpro":
        packet = idea_insightpro.harvest(
            a.query,
            cross_query=a.cross_query,
            domain=a.domain,
            lang=a.lang,
            domain_limit=a.domain_limit,
            overview_limit=a.overview_limit,
            cross_limit=a.cross_limit,
            resolve_papers=a.resolve_papers,
            base_url=a.base_url,
        )
        idea_insightpro.write_packet(packet, a.output, a.brief)
        return dict(
            status="inspect",
            primary_domain=packet["primary_domains"][0]["id"],
            problems=len(packet["problems"]),
            in_domain_insights=len(packet["in_domain_insights"]),
            cross_domain_insights=len(packet["cross_domain_insights"]),
            papers=len(packet["papers"]),
            packet_sha256=packet["packet_sha256"],
            output=str(a.output),
            brief=(str(a.brief) if a.brief else None),
        )
    if a.action == "derive":
        raw = a.spec.read_bytes()
        spec = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
        result = idea_mechanism.derive(
            spec,
            base_dir=a.spec.parent,
            insightpro_packet_path=a.insightpro_packet,
        )
        result["spec_sha256"] = hashlib.sha256(raw).hexdigest()
        put(a.output, result)
        return result
    if a.action == "neighbors":
        result = idea_neighbors.search(
            a.corpus, a.query, a.cutoff, a.limit, a.exclude, a.after
        )
        put(a.output, result)
        return dict(
            status="inspect", count=len(result["sources"]), output=str(a.output)
        )
    if a.action == "replay":
        run = idea_replay.build(read(a.packet))
        result = run
        if a.form:
            result = idea_replay.review_form(run)
        elif a.review:
            result = idea_replay.assess(run, [read(p) for p in a.review])
        put(a.output, result)
        return dict(
            status=result.get("status", "draft"),
            proposals=len(run["cards"]),
            batch=idea_replay.fingerprint(run),
            path=str(a.output),
        )
    if a.action == "taste":
        return idea_spark.taste(a.corpus, a.reference)
    if a.action == "spark":
        require(not a.pipeline or a.structure, "--pipeline requires --structure")
        if a.structure:
            raw = a.structure.read_bytes()
            spec = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
            if a.pipeline:
                source = a.pipeline.read_bytes()
                spec = idea_structure.from_pipeline(spec, source.decode("utf8"))
                spec["pipeline_sha256"] = hashlib.sha256(source).hexdigest()
            result = idea_structure.propose(spec)
            result.update(
                structure=spec, structure_sha256=hashlib.sha256(raw).hexdigest()
            )
            put(a.output, result)
            return dict(
                status=result["status"],
                path=str(a.output),
                facts=result["facts"],
                next=result["depth"]["question"]
                if "depth" in result
                else result["reason"],
            )
        seed_bytes = a.seed.read_bytes()
        seed = json.loads(seed_bytes.decode("utf8"), object_pairs_hook=rq._object)
        raw = local(a.seed.parent, rq._text(seed, "source")).read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        require(sha == rq._text(seed, "sha256"), "paired evidence changed")
        result = idea_spark.spark(seed, raw)
        result.update(
            source_sha256=sha,
            seed_sha256=hashlib.sha256(seed_bytes).hexdigest(),
            seed=seed,
        )
        put(a.output, result)
        return dict(
            status=result["status"],
            path=str(a.output),
            counts=result["counts"],
            next=result["depth"]["question"] if "depth" in result else result["reason"],
        )
    if a.action == "deepen":
        draft = generation.deepen(read(a.lead), a.decision, a.outcome)
        put(a.output, draft)
        return dict(
            status="draft",
            path=str(a.output),
            question=draft["depth"]["question"],
            next="Check matched units and metric orientation. Review the nearest result and counterevidence before discovery.",
        )
    if a.action == "replicate":
        return replication_screen(a.review, a.minimum_citations)
    if a.action == "synthesize":
        raw = a.review.read_bytes()
        review = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
        return dict(
            idea_papers.synthesize(a.pdf, review),
            review_sha256=hashlib.sha256(raw).hexdigest(),
        )
    if a.action == "papers":
        if not a.mapping:
            return write_screen(idea_papers.screen(a.pdf), a.workspace)
        raw = a.mapping.read_bytes()
        mapping = json.loads(raw.decode("utf8"), object_pairs_hook=rq._object)
        require(isinstance(mapping, list), "expected a list of mapped PDF rows")
        report = idea_papers.screen(a.pdf, mapping)
        report.update(
            mapping_sha256=hashlib.sha256(raw).hexdigest(),
            source_sha256=[item["sha256"] for item in report["papers"]],
        )
        return write_screen(report, a.workspace)
    if a.action == "mine":
        return mine_table(a.table, a.workspace)
    if a.action == "discover":
        return generation.discover(read(a.brief))
    if a.action == "generate":
        return generate_batch(a.workspace, a.brief, a.history, a.case)
    if a.action == "diagnose":
        return diagnose(a.case)
    if a.action == "challenge":
        return generation.challenge(a.csv, a.settings, a.minimum_units, a.minimum_gain)
    if a.action == "compare":
        return compare(a.roots)
    if a.action == "history":
        return history(a.roots)
    root = a.workspace
    if a.action == "init":
        root.mkdir(parents=True, exist_ok=True)
        put(root / "idea.json", template(a.question))
        return {"created": str(root / "idea.json")}
    if a.action == "audit":
        return support(
            local(root, "support.csv"), a.design, a.minimum_units, a.minimum_gain
        )
    if a.action in ("check", "freeze"):
        result = frozen(root) if (root / "forecast.json").exists() else inspect(root)
        if a.action == "freeze":
            require(result["support"]["status"] == "inspect", "support check failed")
            require(not (root / "observation.json").exists(), "existing observation")
            put(root / "forecast.json", dict(time=now(), check=result))
        return result
    check = frozen(root)
    if a.action == "record":
        source = local(root, a.evidence)
        spec = read(root / "idea.json").get("challenge")
        if spec:
            require(
                source != local(root, spec["file"]), "pilot cannot reuse challenge data"
            )
        require(
            source
            not in {
                (root / n).resolve()
                for n in (
                    "idea.json",
                    "forecast.json",
                    read(root / "idea.json")["support"],
                )
            },
            "pilot evidence must be separate",
        )
        row = dict(
            time=now(),
            outcome=a.outcome,
            lesson=rq._text(vars(a), "lesson"),
            evidence=a.evidence,
            hash=digest(source),
            forecast_hash=digest(root / "forecast.json"),
        )
        put(root / "observation.json", row)
        return row
    require(check["scope"] == "prospective", "replay cannot create a research question")
    require(not (root / "observation.json").exists(), "handoff precedes pilot")
    card = read(root / "idea.json")
    draft = rq.template(check["question"])
    for key in ("assessment", "alternatives", "strongest_objection", "kill_criterion"):
        draft[key] = card[key]
    draft.update(
        ideation_forecast_sha256=digest(root / "forecast.json"),
        closest_work=card["papers"],
        reason="Needs independent review and pilot evidence.",
    )
    put(root / "question.json", draft)
    return {"decision": "revise", "pilot": "pending"}


if __name__ == "__main__":
    try:
        output = main()
        print(json.dumps(output, indent=2, ensure_ascii=False, allow_nan=False))
        if output.get("support", output).get("status", "inspect") not in (
            "inspect",
            "draft",
        ):
            sys.exit(2)
    except (ValueError, OSError, KeyError, TypeError, csv.Error) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
