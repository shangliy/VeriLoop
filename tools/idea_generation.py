"""Draft falsifiable questions from a supplied observation. No model or network calls."""

import csv
import math
from collections import defaultdict
from itertools import combinations

if __package__:
    from . import research_question as rq
else:
    import research_question as rq


def norm(value):
    return " ".join(value.casefold().split())


def fields(obj, names):
    return {name: rq._text(obj, name) for name in names}


def compare_findings(sources):
    """Compare labels without inferring equivalent populations or independence."""

    axes = ("contrast", "population", "conditions", "budget", "metric", "unit")
    if not isinstance(sources, list) or len(sources) < 2:
        raise ValueError("supply at least two located findings")
    findings = []
    seen = set()
    for item in sources:
        row = fields(item, ("source", "locator", "finding", "direction", *axes))
        if row["direction"] not in {"up", "down", "flat", "uncertain"}:
            raise ValueError("invalid reported direction")
        key = tuple(norm(row[k]) for k in ("source", "locator", *axes))
        if key in seen:
            raise ValueError("duplicate finding")
        seen.add(key)
        findings.append(row)

    comparisons = []
    for (i, x), (j, y) in combinations(enumerate(findings), 2):
        differences = [k for k in axes if norm(x[k]) != norm(y[k])]
        opposite = {x["direction"], y["direction"]} == {"up", "down"}
        same_source = norm(x["source"]) == norm(y["source"])
        if differences:
            relation = (
                "metric_change" if differences == ["metric"] else "conditions_differ"
            )
        elif not opposite:
            relation = "no_opposite_signs"
        elif same_source:
            relation = "within_source_reversal"
        else:
            relation = "check_apparent_conflict"
        comparisons.append(
            dict(
                indices=[i, j],
                relation=relation,
                differences=differences,
                opposite=opposite,
                same_source=same_source,
            )
        )
    return findings, comparisons


def deepen(lead, decision, outcome):
    """Draft one diagnostic from a reversal. Keep scientific judgments open."""
    if not isinstance(lead, dict) or not isinstance(lead.get("discovery"), dict):
        raise ValueError("expected a lead with findings")
    rq._text({"decision": decision}, "decision")
    rq._text({"outcome": outcome}, "outcome")
    facts, pairs = compare_findings(lead["discovery"].get("findings"))
    if len(pairs) != 1:
        raise ValueError("select exactly two findings for one question")
    x, y = facts
    pair = pairs[0]
    if not pair["opposite"] or pair["differences"] != ["metric"]:
        raise ValueError(
            "this diagnostic requires opposite signs with only metric changed"
        )
    if not pair["same_source"]:
        raise ValueError(
            "verify matched units within one source before this diagnostic"
        )
    if x["direction"] == "down":
        x, y = y, x
    up, down = x["metric"], y["metric"]
    if norm(outcome) in {norm(up), norm(down)}:
        raise ValueError("choose a downstream outcome distinct from both proxy metrics")
    scope = f"{x['population']}，{x['conditions']}，{x['budget']}"
    contrast = x["contrast"]
    # For hit counts on a common denominator, quantify decision sensitivity.
    sensitivity = {}
    raw = lead["discovery"]["findings"]
    if any("n" in row for row in raw):
        for row in raw:
            if any(
                type(row.get(k)) is not int for k in ("base", "alternative", "n")
            ) or not (
                row["n"] > 0
                and 0 <= row["base"] <= row["n"]
                and 0 <= row["alternative"] <= row["n"]
            ):
                raise ValueError("expected valid paired counts")
            delta = row["alternative"] - row["base"]
            if not delta or (delta > 0) != (row["direction"] == "up"):
                raise ValueError("count direction mismatch")
        if raw[0]["n"] != raw[1]["n"]:
            raise ValueError("unequal denominators")
        changes = {r["direction"]: r["alternative"] - r["base"] for r in raw}
        sensitivity = dict(
            increasing_metric=up,
            decreasing_metric=down,
            gain=changes["up"],
            loss=-changes["down"],
            break_even_weight_on_increasing_metric=-changes["down"]
            / (changes["up"] - changes["down"]),
            assumption="仅对同尺度命中率的线性加权有效。权重不是用户偏好，也不是下游效果。",
        )

    question = f"在「{scope}」下，按「{up}」选择策略，是否比按「{down}」选择策略更能提高「{outcome}」？"
    return dict(
        observation=fields(lead, ("observation",))["observation"],
        decision=decision,
        mechanism=f"「{up}」捕捉到的收益足以抵消「{down}」上的损失。",
        rival=f"「{down}」下降造成的损失超过「{up}」上升带来的收益。",
        perturbation=f"在独立样本上沿用原研究「{scope}」的纳入规则和预算，固定下游评估器。按原顺序配对比较「{contrast}」，隐藏策略身份并随机呈现。对全部单位记录「{outcome}」和两个代理指标的变化。",
        prediction_if_mechanism=f"若代理指标反转复现，「{contrast}」对「{outcome}」的平均差高于预定正向实用阈值。",
        prediction_if_rival=f"若代理指标反转复现，「{contrast}」对「{outcome}」的平均差低于预定负向实用阈值。",
        discovery=dict(
            findings=lead["discovery"]["findings"],
            stakeholder="",
            assumption="两种代理指标在相同预算下给出相同的决策建议。",
            consequence="",
            if_reversed="",
            outcome=outcome,
            control="先核实两个指标在同一批单位上计算、越高越好且差值方向一致。主分析包含所有单位。另按两指标的联合变化报告收益和损失，不把事后分组解释为因果效应。",
            mechanism_direction="up",
            rival_direction="down",
            if_neither="先确认原反转是否复现。区分实用等效与精度不足。若仅观测到端点变化，不据此断言内部机制。",
        ),
        depth=dict(
            question=question,
            opportunity="metric_disagreement",
            approach="paired_downstream_evaluation",
            nearest_result="",
            remaining_gap="",
            contrary_evidence="",
            stop_if_known="",
            decisive_result=f"独立样本上「{contrast}」对「{outcome}」的配对差及区间。",
            **({"sensitivity": sensitivity} if sensitivity else {}),
        ),
        **{k: lead[k] for k in ("source_sha256", "mapping_sha256") if k in lead},
    )


def discover(brief):
    """Compare reported directions under explicit conditions, before method selection."""

    core = fields(
        brief,
        (
            "observation",
            "decision",
            "mechanism",
            "rival",
            "perturbation",
            "prediction_if_mechanism",
            "prediction_if_rival",
        ),
    )
    for a, b in (
        ("mechanism", "rival"),
        ("prediction_if_mechanism", "prediction_if_rival"),
    ):
        if norm(core[a]) == norm(core[b]):
            raise ValueError(f"indistinguishable {a} and {b}")
    spec = brief.get("discovery")
    value = fields(spec, ("stakeholder", "assumption", "consequence", "if_reversed"))
    if norm(value["consequence"]) == norm(value["if_reversed"]):
        raise ValueError("explain what changes under the opposite result")
    test = fields(spec, ("outcome", "control", "if_neither"))
    for key in ("mechanism", "rival"):
        test[key] = rq._text(spec, key + "_direction")
        if test[key] not in {"up", "down", "flat"}:
            raise ValueError("expected up, down or flat for predicted direction")
    if test["mechanism"] == test["rival"]:
        raise ValueError("both explanations predict the same direction on this outcome")

    depth = {}
    if "depth" in brief:
        depth = fields(
            brief["depth"],
            (
                "question",
                "opportunity",
                "approach",
                "nearest_result",
                "remaining_gap",
                "contrary_evidence",
                "stop_if_known",
                "decisive_result",
            ),
        )
        if "sensitivity" in brief["depth"]:
            expected = deepen(brief, core["decision"], test["outcome"])["depth"].get(
                "sensitivity"
            )
            if not expected or expected != brief["depth"]["sensitivity"]:
                raise ValueError("sensitivity changed")
            depth["sensitivity"] = expected
    findings, comparisons = compare_findings(spec.get("findings"))
    return dict(
        status="inspect",
        question=core,
        importance=value,
        findings=findings,
        comparisons=comparisons,
        test=test,
        **({"depth": depth} if depth else {}),
    )


def generate(brief):
    """Generate different estimands and probes. Unresolved fields stay empty."""

    def get(key):
        return rq._text(brief, key)

    observation, decision, metric = map(get, ("observation", "decision", "metric"))
    action, baseline, simple = map(get, ("action", "baseline", "simple"))
    cause, rival, change = map(get, ("mechanism", "rival", "perturbation"))
    source, target = map(get, ("setting", "transfer"))
    signal, budget = map(get, ("signal", "budget"))
    for group in ((action, baseline, simple), (cause, rival), (source, target)):
        if len({x.casefold() for x in group}) != len(group):
            raise ValueError(f"need distinct inputs: {group}")
    predictions = (get("prediction_if_mechanism"), get("prediction_if_rival"))
    if predictions[0].casefold() == predictions[1].casefold():
        raise ValueError("the intervention needs distinguishable predictions")
    # Each row changes the quantity under study, not just the wording.
    rows = {
        "decision": (
            f"{decision} 以{budget}下的{metric}衡量。",
            f"同一批对象同时评估{action}、{baseline}和{simple}，计入准备和失败成本。",
            f"{action}超过两项对照。",
            f"{simple}足以重现相对{baseline}的收益。",
            "最便宜的对照可能已经解决问题。",
            "若简单对照足够，可节省额外投入。",
        ),
        "mechanism": (
            f"在{source}中，{cause}和{rival}，哪一个更能解释观察到的差异？",
            f"{change}。在{budget}下，仅改变这一项，比较两种解释的预测。",
            predictions[0],
            predictions[1],
            "干预可能同时改变两种解释所依赖的条件。",
            "若两种解释给出相同预测，应先重新设计干预。",
        ),
        "boundary": (
            f"从{source}换到{target}，比较「{action}」与「{simple}」时，结论会变吗？",
            f"固定{metric}定义、{budget}及策略。分别估计两个环境中的配对差和两组差值之差。",
            "两种环境的增益都达到预先设定的实际意义下限。",
            f"增益只在{source}达到下限。",
            "两组样本构成变化可能掩盖环境差异。",
            "可限定适用范围，避免不必要的迁移。",
        ),
        "selection": (
            f"能否用{signal}预判何时应从「{baseline}」切换到「{action}」？",
            f"用开发集估算可救回上界。按独立单位留组验证，比较选择策略、总用{action}、总用{baseline}和{simple}的{metric}。",
            f"用{signal}选出的子群在未见组中仍有净收益。",
            "事后可救回的样本很多，事前选择的净收益却不及固定策略。",
            "事后发现最佳动作不代表可以在决策前识别受益对象。",
            "可以区分潜在收益不足和缺少可用预测信息。",
        ),
    }
    return {
        name: dict(
            question=q,
            baseline=simple if name in ("mechanism", "boundary") else baseline,
            budget=budget,
            comparison=observation,
            probe=probe,
            rival_predictions=[a, b],
            strongest_objection=objection,
            generation=dict(
                lens=name,
                decision=decision,
                negative_result=value,
                simple_control=simple,
                setting=source,
                transfer=target,
                mechanism=cause,
                rival=rival,
                signal=signal,
                metric=metric,
                action=action,
                reference=baseline,
                perturbation=change,
            ),
        )
        for name, (q, probe, a, b, objection, value) in rows.items()
    }


def challenge(path, settings, minimum, gain):
    """Check paired development utility against both controls on identical units."""
    settings = [v.strip() for v in settings]
    if len(settings) < 2 or not all(settings) or len(set(settings)) != len(settings):
        raise ValueError("name at least two distinct settings")
    if minimum < 1 or not 0 < gain <= 1:
        raise ValueError("need positive minimum units and gain in (0,1]")
    groups = defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if rows.fieldnames != ["unit", "condition", "base", "simple", "alternative"]:
            raise ValueError("expected unit,condition,base,simple,alternative")
        for row in rows:
            if None in row or not all(v and v.strip() for v in row.values()):
                raise ValueError(f"malformed row {rows.line_num}")
            u, c = row["unit"].strip(), row["condition"].strip()
            if c not in settings or u in groups[c]:
                raise ValueError(
                    f"unexpected condition or duplicate unit at row {rows.line_num}"
                )
            scores = tuple(float(row[k]) for k in ("base", "simple", "alternative"))
            if not all(0 <= v <= 1 for v in scores):
                raise ValueError("expected finite utilities in [0,1]")
            groups[c][u] = scores
    units = set(groups[settings[0]])
    if not units or any(set(groups[c]) != units for c in settings):
        raise ValueError("all settings must contain identical nonempty unit sets")
    report = {}
    for c in settings:
        pairs = groups[c].values()
        means = [math.fsum(col) / len(units) for col in zip(*pairs)]
        report[c] = dict(
            base=means[0],
            simple=means[1],
            alternative=means[2],
            vs_base=means[2] - means[0],
            vs_simple=means[2] - means[1],
        )
    weakest = min(min(r["vs_base"], r["vs_simple"]) for r in report.values())
    status = "inspect"
    if len(units) < minimum:
        status = "insufficient_units"
    elif weakest <= 0 or (
        weakest < gain and not math.isclose(weakest, gain, abs_tol=1e-15, rel_tol=0)
    ):
        status = "revise"
    return dict(
        status=status,
        units=len(units),
        settings=report,
        worst_gain=weakest,
        minimum_gain=gain,
    )
