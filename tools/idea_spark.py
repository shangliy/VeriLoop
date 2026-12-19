"""Descriptive idea profiles and single-question probes from paired outcomes."""

import csv
import hashlib
import io
import json
from collections import Counter

if __package__:
    from . import idea_generation as gen
    from . import research_question as rq
else:
    import idea_generation as gen
    import research_question as rq

WHY = ("puzzle", "explanation", "scope", "evidence", "bridge", "risk", "resource")
HOW = ("synthesis", "extend", "robustify", "derive", "map", "system", "optimize")


def profile(path):
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if reader.fieldnames != ["id", "opportunity", "approach", "why", "how"]:
        raise ValueError("expected id,opportunity,approach,why,how")
    seen = set()
    pairs = Counter()
    for row in reader:
        if None in row:
            raise ValueError("extra CSV field")
        record = gen.fields(row, reader.fieldnames)
        if record["id"] in seen:
            raise ValueError("duplicate idea id")
        seen.add(record["id"])
        why, how = record["opportunity"], record["approach"]
        if why not in WHY or how not in HOW:
            raise ValueError("unrecognized axis code")
        pairs[why, how] += 1
    if not seen:
        raise ValueError("empty profile")
    return dict(
        n=len(seen),
        sha256=hashlib.sha256(raw).hexdigest(),
        opportunity={w: sum(pairs[w, h] for h in HOW) for w in WHY},
        approach={h: sum(pairs[w, h] for w in WHY) for h in HOW},
        joint={f"{w}/{h}": pairs[w, h] for w in WHY for h in HOW if pairs[w, h]},
        occupied_pairs=len(pairs),
    )


def taste(path, reference=None):
    result = profile(path)
    if reference:
        other = profile(reference)
        result["reference"] = other
        result["total_variation"] = {
            axis: sum(
                abs(
                    result[axis].get(k, 0) / result["n"]
                    - other[axis].get(k, 0) / other["n"]
                )
                for k in set(result[axis]) | set(other[axis])
            )
            / 2
            for axis in ("opportunity", "approach", "joint")
        }
    return result


def counts(seed, raw):
    group = rq._text(seed, "group")
    blocked = 0
    if seed.get("format") == "ordinal":
        data = json.loads(raw.decode(), object_pairs_hook=rq._object)
        sample = data.get(group) if isinstance(data, dict) else None
        if not isinstance(sample, dict):
            raise ValueError("missing group")
        m = sample.get("matrix")
        if (
            not isinstance(m, list)
            or len(m) < 2
            or any(
                not isinstance(r, list)
                or len(r) != len(m)
                or any(type(n) is not int or n < 0 for n in r)
                for r in m
            )
        ):
            raise ValueError("expected square nonnegative integer transition counts")
        if type(sample.get("n")) is not int or sum(map(sum, m)) != sample["n"]:
            raise ValueError("matrix total mismatch")
        cut = seed.get("success_from")
        if type(cut) is not int or not 0 < cut < len(m):
            raise ValueError("invalid success threshold")
        table = Counter()
        for i, row in enumerate(m):
            for j, n in enumerate(row):
                table[int(i >= cut), int(j >= cut)] += n
    elif seed.get("format") == "binary":
        table = Counter()
        if "prerequisite" not in seed:
            raise ValueError("declare a prerequisite field or explicit null")
        prerequisite = seed["prerequisite"]
        if prerequisite is not None:
            rq._text(seed, "prerequisite")
            rq._text(seed, "stage")
        seen = set()
        for line in raw.decode().splitlines():
            row = json.loads(line, object_pairs_hook=rq._object)
            if rq._text(row, "site") != group:
                continue
            unit = rq._text(row, "unit")
            if unit in seen:
                raise ValueError("duplicate paired unit")
            seen.add(unit)
            v = row.get("pairs")
            if (
                not isinstance(v, list)
                or len(v) < 2
                or any(type(x) is not int or x not in (0, 1) for x in v[:2])
            ):
                raise ValueError("expected binary pairs")
            eligible = 1 if prerequisite is None else row.get(prerequisite)
            if type(eligible) is not int or eligible not in (0, 1):
                raise ValueError("invalid prerequisite")
            blocked += 1 - eligible
            table[tuple(v[:2]) if eligible else (0, 0)] += 1
    else:
        raise ValueError("choose ordinal or binary")
    if not sum(table.values()):
        raise ValueError("empty paired sample")
    return table, blocked


def spark(seed, raw):
    """One evidence-conditioned diagnostic. Do not treat an upper bound as a forecast."""
    data = gen.fields(
        seed, ("decision", "group", "base", "alternative", "metric", "unit", "budget")
    )
    a, b = data["base"], data["alternative"]
    if gen.norm(a) == gen.norm(b):
        raise ValueError("identical policies")
    floor = seed.get("minimum_extra")
    if type(floor) is not int or floor < 1:
        raise ValueError("specify a positive minimum extra success count")
    t, blocked = counts(seed, raw)
    n = sum(t.values())
    if floor > n:
        raise ValueError("threshold exceeds sample")
    gain, loss = t[0, 1], t[1, 0]
    headroom = min(gain, loss)
    has_gate = seed["format"] == "binary" and seed["prerequisite"] is not None
    stats = dict(
        n=n,
        both=t[1, 1],
        neither=t[0, 0],
        blocked=blocked if has_gate else None,
        neither_after_prerequisite=t[0, 0] - blocked if has_gate else None,
        gain=gain,
        loss=loss,
        net=gain - loss,
        oracle_extra=headroom,
        minimum_extra=floor,
    )
    group, metric = data["group"], data["metric"]
    if "group_label" in seed:
        group = rq._text(seed, "group_label")
    observation = f"{group} 共 {n} 个单位。按「{metric}」从「{a}」切换到「{b}」，新增 {gain}，损失 {loss}，两者均失败 {t[0, 0]}。"
    if blocked:
        observation += f"其中 {blocked} 个未满足「{seed['stage']}」，另有 {t[0, 0] - blocked} 个满足前置条件后仍失败。"
    if headroom < floor and (not t[0, 0] or seed.get("candidate_pool") is not True):
        return dict(
            status="inspect",
            observation=observation,
            counts=stats,
            reason="Insufficient switch headroom. A coverage probe needs joint failures and a declared candidate pool.",
        )
    if headroom < floor and blocked * 2 > t[0, 0]:
        pattern, why, how = "prerequisite", "explanation", "map"
        stage = seed["stage"]
        question = (
            f"在「{group}」中，单独修复「{stage}」能挽回多少原本两种策略均失败的单位？"
        )
        mechanism = "前置步骤阻止了原本可成功的下游处理。"
        rival = "即使满足前置条件，下游仍缺少其他必要信息。"
        change = f"另取新样本，对事前定义的前置失败单位做配对干预。固定{data['budget']}和下游规则，仅以满足「{stage}」的输入替换原输入，对照为同成本但仍未满足条件的替换。"
        control = "避免直接注入最终答案。分别核验前置条件与下游独立成功率，保留未干预单位作整体估计。若无法隔离两步，停止因果归因。"
        stop = "若修复只改变计分资格，未改善独立下游表现，停止归因。"
    elif headroom < floor:
        pattern, why, how = "reachability", "resource", "map"
        question = f"在「{group}」中，两种策略均失败时，瓶颈在候选覆盖还是最终选择？"
        mechanism = "现有输入经常缺少满足目标所需的候选。"
        rival = "必要候选已经存在，主要损失发生在后续选择。"
        change = f"在新样本中按事先规则识别两者均失败的单位。固定{data['budget']}和选择器，随机补入缺失的有效候选或等长无关候选，替换同一位置。对原本已覆盖的单位保持原输入。"
        control = "盲核标注与替代答案，排除选择器在已知充分输入上也无法完成任务的情况。注入候选仅用于诊断。"
        stop = "若无法判定充分输入，先补标注。若没有共同失败单位，停止此诊断。"
    elif gain == loss:
        pattern, why, how = "cancellation", "puzzle", "map"
        question = f"「{a}」与「{b}」总分相同时，各自独赢的单位能否事前识别？"
        mechanism = "两个方法的相对优势随可观测的任务属性稳定变化。"
        rival = "独赢集合主要来自不稳定的试次波动。"
        change = "以独立任务族切分开发与留出集。按事前特征学习二选一策略，对照保持切换比例不变的随机分配。"
        control = "独立重跑两种方法，比较最佳固定策略，计入路由成本。禁止用本轮结果作为输入特征。"
        stop = "若独赢方向在同条件重测时不稳定，先测量噪声。"
    else:
        pattern, why, how = "hidden_losses", "risk", "robustify"
        winner, other = (b, a) if gain > loss else (a, b)
        question = (
            f"「{winner}」整体更好，却在哪些事前可识别的单位上应保留「{other}」？"
        )
        mechanism = "总体更优的方案存在稳定且可预判的局部退化。"
        rival = "观察到的退化无法用决策时可见的信号稳定定位。"
        change = f"开发集上预先锁定一条回退规则。对未见任务族，比较定向回退到「{other}」与等频随机回退。"
        control = f"保留「{winner}」作为固定基线，报告全部单位的救回数、误回退损失和成本。禁止用事后独赢标签路由。"
        stop = "若只胜过随机回退却不胜过固定基线，停止部署主张。"
    contrast = (
        "有效候选补入减无关候选补入"
        if pattern == "reachability"
        else "定向选择减等频随机选择"
    )
    if pattern == "prerequisite":
        contrast = "前置修复减等成本对照"
        metric = rq._text(seed, "downstream_metric")
        if gen.norm(metric) == gen.norm(data["metric"]):
            raise ValueError("downstream metric must exclude the prerequisite")
    findings = []
    evidence = [("新增", gain), ("损失", loss)]
    if blocked:
        evidence.extend(
            [("前置失败", blocked), ("满足前置仍均失败", t[0, 0] - blocked)]
        )
    for label, num in evidence:
        findings.append(
            dict(
                source=seed["source"],
                locator=f"{seed['group']} / {label}",
                finding=f"{label} {num}/{n}",
                direction="uncertain",
                population=group,
                conditions="配对统计",
                unit=data["unit"],
                budget=data["budget"],
                metric=label,
                contrast=f"{b} 减 {a}",
            )
        )
    return dict(
        status="draft",
        observation=observation,
        decision=data["decision"],
        mechanism=mechanism,
        rival=rival,
        perturbation=change,
        prediction_if_mechanism=f"「{contrast}」在「{metric}」上超过预定实用增益。",
        prediction_if_rival=f"「{contrast}」在「{metric}」上落入预先规定的等效区间。",
        discovery=dict(
            findings=findings,
            stakeholder="",
            consequence="",
            if_reversed="",
            assumption=mechanism,
            control=control,
            outcome=f"{metric}（{contrast}）",
            mechanism_direction="up",
            rival_direction="flat",
            if_neither=stop + " 区间过宽时保留未决结论。",
        ),
        depth=dict(
            question=question,
            opportunity=why,
            approach=how,
            nearest_result="",
            remaining_gap="",
            contrary_evidence="",
            stop_if_known="",
            decisive_result=f"独立样本上「{contrast}」的配对差及区间。",
        ),
        pattern=pattern,
        counts=stats,
    )
