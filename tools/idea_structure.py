"""Propose one falsifiable diagnostic from declared dependencies or resource limits."""

import ast
import math
from graphlib import TopologicalSorter

if __package__:
    from . import idea_generation as gen
    from . import research_question as rq
else:
    import idea_generation as gen
    import research_question as rq


def _graph(spec):
    inputs, ops = spec.get("inputs"), spec.get("operations")
    if (
        not isinstance(inputs, dict)
        or not inputs
        or not isinstance(ops, dict)
        or not ops
    ):
        raise ValueError("supply named inputs and operations")
    nodes = list(inputs) + list(ops)
    if any(not k.strip() or k != k.strip() for k in nodes) or len(set(nodes)) != len(
        nodes
    ):
        raise ValueError("use distinct nonempty node names")
    if any(v not in ("stable", "request") for v in inputs.values()):
        raise ValueError("label inputs stable or request")
    for deps in ops.values():
        if (
            not isinstance(deps, list)
            or not deps
            or any(not isinstance(d, str) or d not in nodes for d in deps)
            or len(set(deps)) != len(deps)
        ):
            raise ValueError("invalid or duplicate dependency")
    target = rq._text(spec, "target")
    if target not in ops:
        raise ValueError("unknown target operation")
    order = list(TopologicalSorter(ops).static_order())
    ancestors = {k: set() for k in inputs}
    for k in order:
        if k in ops:
            ancestors[k] = set(ops[k]).union(*(ancestors[d] for d in ops[k]))
    return target, order, ancestors


def _flow(spec, metric):
    target, order, ancestors = _graph(spec)
    source = rq._text(spec, "signal")
    if source not in spec["inputs"]:
        raise ValueError("signal must be an input")
    ops = spec["operations"]
    # Intersection over reachable parents gives nodes on every directed signal path.
    common = {source: {source}}
    paths = {source: 1}
    for k in order:
        if k in ops:
            parents = [p for p in ops[k] if p in common]
            if parents:
                common[k] = {k} | set.intersection(*(common[p] for p in parents))
                paths[k] = sum(paths[p] for p in parents)
    mandatory = [
        k for k in order if k in common.get(target, set()) and k in ops and k != target
    ]
    facts = dict(
        signal=source,
        target=target,
        paths=paths.get(target, 0),
        mandatory=mandatory,
        downstream_of_signal=[k for k in order if source in ancestors[k]],
    )
    if target not in common:
        return dict(
            pattern="missing_path",
            opportunity="scope",
            approach="extend",
            facts=facts,
            question=f"让「{target}」读到「{source}」后，「{metric}」会提高吗？",
            mechanism="缺失的信息通路限制了决策质量。",
            rival="现有输入已经包含等价信息，补上通路没有实用收益。",
            probe=f"分别向「{target}」接入真实「{source}」和分层打乱的同型信号，保留原系统作第三组。配平训练、输入长度与推理预算。",
            control="先核查隐藏状态、缓存和共享特征中有无遗漏路径，确认信号在决策前可用。若存在未来信息，停止接入。",
            contrast="真实信号组减打乱组",
            stop="若只胜过打乱组而未胜过原系统，撤回改进主张。",
        )
    if mandatory:
        node = mandatory[-1]
        return dict(
            pattern="mediator",
            opportunity="explanation",
            approach="map",
            facts=facts,
            question=f"「{target}」是否利用了「{source}」经「{node}」传递的信息？",
            mechanism=f"「{node}」保留并传递了影响结果的信号。",
            rival="路径存在，但信号被丢弃或下游不依赖它。",
            probe=f"固定其他输入，在难度层内置换「{source}」。对同一任务分别在「{node}」恢复候选信息和等量无关信息，重算后续步骤并比较「{metric}」。",
            control="先定义能单独干预的信息，验证置换改变中间状态和表现。冻结参数，匹配编辑幅度与分布，避免注入答案。完整状态恢复仅作实现检查。",
            contrast="恢复候选信息组减恢复无关信息组",
            stop="若无法隔离候选信息或置换对结果没有实用影响，停止中介归因。若恢复越过未记录路径，先修订依赖图。",
        )
    return dict(
        pattern="signal_use",
        opportunity="explanation",
        approach="map",
        facts=facts,
        question=f"「{target}」的表现是否依赖「{source}」？",
        mechanism="可达信号提供了其他输入无法替代的信息。",
        rival="其余输入足以支持决策。",
        probe=f"在任务难度层内置换「{source}」，重算通向「{target}」的全部分支，比较配对「{metric}」。",
        control="另设无关信号置换与保持原值的对照，检查分布偏移和冗余路径。",
        contrast="原信号减置换信号",
        stop="若只有分布外扰动造成损失，不能归因于该信号。",
    )


def _reuse(spec):
    target, order, ancestors = _graph(spec)
    changing = {k for k, v in spec["inputs"].items() if v == "request"}
    if not changing or not changing.intersection(ancestors[target]):
        raise ValueError("target must depend on a request input")
    stable = {
        k
        for k in ancestors[target]
        if k in spec["operations"] and not ancestors[k] & changing
    }
    # Last request-independent states feeding any request-dependent operation.
    frontier = [
        k
        for k in order
        if k in stable
        and any(
            k in spec["operations"][child]
            for child in (ancestors[target] | {target})
            if child in spec["operations"] and child not in stable
        )
    ]
    facts = dict(target=target, frontier=frontier)
    if not frontier:
        return dict(
            status="inspect",
            facts=facts,
            reason="No request-independent operation feeds the target.",
        )
    names = "、".join(frontier)
    return dict(
        pattern="relocate",
        opportunity="resource",
        approach="system",
        facts=facts,
        question=f"把「{names}」移到版本更新时预计算，能降低端到端成本吗？",
        mechanism="重复计算占主要成本，跨请求复用能节省资源。",
        rival="加载、更新和失效成本抵消收益。",
        probe=f"按真实时间顺序回放请求，在每次版本更新时预计算「{names}」，与逐请求计算配对比较。分层改变每次更新之间的请求量。",
        control="固定输入版本、随机性、精度和硬件，核对逐请求输出及并列顺序。计入存储、失效、冷启动与预计算成本。禁止跨用户复用私有状态。",
        contrast="逐请求方案减预计算方案",
        stop="若输出不可等价或依赖未建模的可变状态，先撤回复用方案。",
    )


def _revive(spec, metric):
    names = gen.fields(
        spec, ("classic", "baseline", "resource", "invariant", "reference")
    )
    if gen.norm(names["classic"]) == gen.norm(names["baseline"]):
        raise ValueError("specify a distinct baseline")
    old, required, new = (
        spec.get(k) for k in ("old_capacity", "required_capacity", "new_capacity")
    )
    if any(
        type(x) not in (int, float)
        or (type(x) is float and not math.isfinite(x))
        or x <= 0
        for x in (old, required, new)
    ):
        raise ValueError("positive finite capacities in the same unit required")
    facts = dict(names, old_capacity=old, required_capacity=required, new_capacity=new)
    if not old < required <= new:
        return dict(
            status="inspect",
            facts=facts,
            reason="The stated capacity threshold was not crossed.",
        )
    a, b = names["classic"], names["baseline"]
    return dict(
        pattern="revival",
        opportunity="scope",
        approach="extend",
        facts=facts,
        question=f"「{names['resource']}」扩大后，「{a}」相对「{b}」的优势是否增加？",
        mechanism="旧预算压制了经典方法的相对表现。",
        rival="两种方法同等受益，资源变化不足以改变相对表现。",
        probe=f"将「{a}」与「{b}」分别置于 {old} 和 {new} 两档「{names['resource']}」，固定「{names['invariant']}」，比较两档「{metric}」差值的变化。",
        control="先复现低预算基线。两种方法在两档都必须能运行，配平调参次数与数据。若低预算不可执行，只报告可行性变化。",
        contrast="新预算下经典方法相对基线的差值减旧预算下该差值",
        stop="若只有绝对性能改善而相对差距不变，停止资源特异性解释。",
    )


def propose(spec):
    data = gen.fields(spec, ("goal", "decision", "observation", "metric", "budget"))
    metric = data["metric"]
    if data["goal"] == "explain":
        plan = _flow(spec, metric)
    elif data["goal"] == "reuse":
        plan = _reuse(spec)
    elif data["goal"] == "revisit":
        plan = _revive(spec, metric)
    else:
        raise ValueError("goal must be explain, reuse or revisit")
    if plan.get("status") == "inspect":
        return plan
    contrast = plan["contrast"]
    effect = f"「{metric}」的{contrast}"
    return dict(
        status="draft",
        pattern=plan["pattern"],
        facts=plan["facts"],
        observation=data["observation"],
        decision=data["decision"],
        mechanism=plan["mechanism"],
        rival=plan["rival"],
        perturbation=plan["probe"] + f" 预算约束为「{data['budget']}」。",
        prediction_if_mechanism=effect + "超过预设最小收益。",
        prediction_if_rival=effect + "落入预设等效区间。",
        discovery=dict(
            findings=[],
            stakeholder="",
            assumption=plan["mechanism"],
            consequence="",
            if_reversed="",
            outcome=effect,
            control=plan["control"],
            mechanism_direction="up",
            rival_direction="flat",
            if_neither=plan["stop"] + " 若估计不精确，保留未决结论。",
        ),
        depth=dict(
            question=plan["question"],
            opportunity=plan["opportunity"],
            approach=plan["approach"],
            nearest_result="",
            remaining_gap="",
            contrary_evidence="",
            stop_if_known="",
            decisive_result=effect + "及其配对区间。",
        ),
    )


def from_pipeline(spec, source):
    """Read explicit dataflow from a straight-line Python function without running it."""
    name = rq._text(spec, "function")
    if "operations" in spec or "target" in spec:
        raise ValueError("pipeline supplies operations and target")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError("invalid Python pipeline") from exc
    found = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    if len(found) != 1:
        raise ValueError("expected one named top-level function")
    fn = found[0]
    args = fn.args
    inputs = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
    if (
        fn.decorator_list
        or args.vararg
        or args.kwarg
        or not isinstance(spec.get("inputs"), dict)
        or inputs != spec["inputs"].keys()
    ):
        raise ValueError("label every fixed parameter of an undecorated function")
    ops, locations = {}, {}
    for stmt in fn.body[:-1]:
        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        if not (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and isinstance(stmt.value, ast.Call)
            and isinstance(stmt.value.func, ast.Name)
        ):
            raise ValueError("expected name = function(previous_names) on each line")
        key, call = stmt.targets[0].id, stmt.value
        if (
            key in inputs
            or key in ops
            or call.func.id in inputs
            or call.func.id in ops
            or any(kw.arg is None for kw in call.keywords)
        ):
            raise ValueError("ambiguous binding or unpacking")
        deps = []
        for arg in call.args + [kw.value for kw in call.keywords]:
            if isinstance(arg, ast.Constant):
                continue
            if not isinstance(arg, ast.Name) or (
                arg.id not in inputs and arg.id not in ops
            ):
                raise ValueError("expected explicit earlier inputs")
            if arg.id not in deps:
                deps.append(arg.id)
        if not deps:
            raise ValueError("operation has no explicit dependencies")
        ops[key] = deps
        locations[key] = dict(line=stmt.lineno, call=call.func.id)
    last = fn.body[-1]
    if (
        not isinstance(last, ast.Return)
        or not isinstance(last.value, ast.Name)
        or last.value.id not in ops
    ):
        raise ValueError("return a single operation name")
    return dict(spec, operations=ops, target=last.value.id, locations=locations)
