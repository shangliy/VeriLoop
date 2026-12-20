"""Structured algorithmic mechanism derivation and anti-wrapper audit."""

import re

BOTTLENECKS = (
    "representation",
    "compute_placement",
    "supervision_loss",
    "decoding_structure",
    "evaluation_boundary",
)

AXES = (
    "representation_transform",
    "compute_placement_shift",
    "supervision_loss_rewrite",
    "decoding_index_rewrite",
    "asymmetric_train_offline_bridge",
    "problem_reduction_isomorphism",
    "timing_boundary_shift",
)

REGIMES = (
    "trainable",
    "training_free_whitebox",
    "training_free_blackbox",
    "empirical_evaluation",
)

COST_DELTAS = ("lower", "equal", "higher")

TRAINING_PATTERNS = (
    re.compile(r"\b(fine[- ]?tun|lora|backprop|gradient|retrain|sft|rlhf|grpo|distill)\b", re.I),
    re.compile(r"(微调|低秩适配|反向传播|反传|重训|强化学习|蒸馏训练|参数更新)"),
)

WHITEBOX_PATTERNS = (
    re.compile(r"\b(hidden state|kv cache|attention head|logit|intermediate layer|probe)\b", re.I),
    re.compile(r"(隐态|中间层|对数几率|logits|注意力头|键值缓存|探针)"),
)

WRAPPER_PATTERNS = (
    re.compile(r"\b(post[- ]?hoc|wrapper|reweight|filter|gate|selector|router|threshold|stopping rule)\b", re.I),
    re.compile(r"(外挂|过滤|筛选器|选择器|路由器|门控|重加权|早停阈值|后处理)"),
)

INTERNAL_OPERATOR_PATTERNS = (
    re.compile(
        r"\b(quantiz|codebook|fourier|frequency|hypercomplex|spectral|logit|softmax|normalization|loss|"
        r"gradient|adapter|lora|layer|intermediate|early[- ]exit|meta[- ]matrix|lookup table|kernel|"
        r"graph|partition|decode|decompression|tokeniz|attention|embedding|projection|factoriz|invariance)\b",
        re.I,
    ),
    re.compile(
        r"(码本|量化|频域|傅里叶|超复数|嵌入|表征|词元|损失|归一化|温度|梯度|对数几率|logits|"
        r"适配器|中间层|层内|早退|元矩阵|查表|隐式解压|内核|归约|图卷积|分区|解码|投影|低秩|注意力)"
    ),
)


def _text(mapping, key):
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"missing non-empty string field: {key}")
    return val.strip()


def _has_any(text, patterns):
    return any(p.search(text) for p in patterns)


def classify_operator(text):
    """Distinguish internal algorithmic operator rewrites from external wrappers."""
    internal = _has_any(text, INTERNAL_OPERATOR_PATTERNS)
    wrapper = _has_any(text, WRAPPER_PATTERNS)
    if internal and not wrapper:
        return "internal_operator"
    if internal and wrapper:
        return "hybrid_operator"
    if wrapper:
        return "external_wrapper"
    return "unspecified"


def derive(spec):
    """Validate a 5-stage algorithmic mechanism derivation and run anti-wrapper checks."""
    if not isinstance(spec, dict):
        raise ValueError("expected a JSON object")

    task = _text(spec, "task")
    bottleneck = _text(spec, "bottleneck_object")
    if bottleneck not in BOTTLENECKS:
        raise ValueError(f"bottleneck_object must be one of {list(BOTTLENECKS)}")
    baseline_op = _text(spec, "baseline_operator")

    ce = spec.get("anti_wrapper_counterexample")
    if not isinstance(ce, dict):
        raise ValueError("missing anti_wrapper_counterexample object")
    ce_clean = {
        k: _text(ce, k)
        for k in ("setup", "baseline_failure", "wrapper_failure", "why_wrapper_fails")
    }

    moves = spec.get("operator_moves")
    if not isinstance(moves, list) or len(moves) < 3:
        raise ValueError("operator_moves must explore at least 3 distinct axes")

    parsed_moves = []
    seen_axes = set()
    for idx, item in enumerate(moves, 1):
        if not isinstance(item, dict):
            raise ValueError(f"operator_moves[{idx}] must be an object")
        axis = _text(item, "axis")
        if axis not in AXES:
            raise ValueError(f"operator_moves[{idx}].axis must be one of {list(AXES)}")
        if axis in seen_axes:
            raise ValueError(f"duplicate axis in operator_moves: {axis}")
        seen_axes.add(axis)
        op_desc = _text(item, "internal_operator")
        replaced = _text(item, "replaced_or_removed_step")
        cost = _text(item, "online_cost_delta")
        if cost not in COST_DELTAS:
            raise ValueError(f"online_cost_delta must be one of {list(COST_DELTAS)}")
        breaks = item.get("breaks_counterexample")
        if type(breaks) is not bool:
            raise ValueError(f"operator_moves[{idx}].breaks_counterexample must be boolean")
        parsed_moves.append(
            dict(
                axis=axis,
                internal_operator=op_desc,
                replaced_or_removed_step=replaced,
                online_cost_delta=cost,
                breaks_counterexample=breaks,
                operator_class=classify_operator(op_desc),
            )
        )

    selected_axis = _text(spec, "selected_axis")
    chosen = next((m for m in parsed_moves if m["axis"] == selected_axis), None)
    if chosen is None:
        raise ValueError("selected_axis must match an entry in operator_moves")

    mechanism = _text(spec, "mechanism")
    cheapest_rival = _text(spec, "cheapest_rival")
    prediction = _text(spec, "distinguishing_prediction")
    if mechanism == cheapest_rival:
        raise ValueError("mechanism must differ from cheapest_rival")

    mech_class = classify_operator(mechanism + " " + chosen["internal_operator"])
    findings = []

    regime = spec.get("deployment_regime")
    if regime is not None:
        if regime not in REGIMES:
            raise ValueError(f"deployment_regime must be one of {list(REGIMES)}")
        combined_text = mechanism + " " + chosen["internal_operator"]
        if regime in ("training_free_whitebox", "training_free_blackbox") and _has_any(
            combined_text, TRAINING_PATTERNS
        ):
            findings.append(
                dict(
                    code="REGIME_TRAINING_VIOLATION",
                    detail=f"Task deployment_regime={regime} forbids training/fine-tuning/backprop operations.",
                )
            )
        if regime == "training_free_blackbox" and _has_any(combined_text, WHITEBOX_PATTERNS):
            findings.append(
                dict(
                    code="REGIME_WHITEBOX_VIOLATION",
                    detail="Task deployment_regime=training_free_blackbox forbids hidden-state/logit/layer internal access.",
                )
            )

    first_order = spec.get("first_order_rewrite")
    if first_order is not None:
        if not isinstance(first_order, str) or not first_order.strip():
            raise ValueError("first_order_rewrite must be a non-empty string when provided")
        second_bottleneck = spec.get("second_order_bottleneck")
        if not isinstance(second_bottleneck, str) or not second_bottleneck.strip():
            findings.append(
                dict(
                    code="MISSING_SECOND_ORDER_BOTTLENECK",
                    detail="first_order_rewrite declared without second_order_bottleneck explaining why the obvious rewrite still hits a ceiling.",
                )
            )

    if not chosen["breaks_counterexample"]:
        findings.append(
            dict(
                code="COUNTEREXAMPLE_UNBROKEN",
                detail="Selected axis does not break the declared anti-wrapper counterexample.",
            )
        )

    if mech_class == "external_wrapper":
        findings.append(
            dict(
                code="EXTERNAL_WRAPPER_ONLY",
                detail="Selected mechanism only wraps the baseline externally without rewriting an internal operator, representation, loss, or compute stage.",
            )
        )

    cheaper_internal = [
        m
        for m in parsed_moves
        if m["axis"] != selected_axis
        and m["breaks_counterexample"]
        and m["operator_class"] in ("internal_operator", "hybrid_operator")
        and COST_DELTAS.index(m["online_cost_delta"]) < COST_DELTAS.index(chosen["online_cost_delta"])
    ]
    if chosen["online_cost_delta"] == "higher":
        just = spec.get("cost_justification")
        if not isinstance(just, str) or not just.strip():
            findings.append(
                dict(
                    code="MISSING_COST_JUSTIFICATION",
                    detail="Higher online cost requires explicit cost_justification explaining why no equal/lower-cost internal rewrite works.",
                )
            )
        if cheaper_internal:
            findings.append(
                dict(
                    code="CHEAPER_INTERNAL_REWRITE_AVAILABLE",
                    detail=f"Lower-cost internal rewrite(s) already break the counterexample: {[m['axis'] for m in cheaper_internal]}",
                )
            )

    ip_prov = spec.get("insightpro_provenance")
    ip_clean = None
    if ip_prov is not None:
        if not isinstance(ip_prov, dict):
            raise ValueError("insightpro_provenance must be an object when provided")
        sha = _text(ip_prov, "packet_sha256")
        if len(sha) != 64 or any(c not in "0123456789abcdefABCDEF" for c in sha):
            findings.append(
                dict(
                    code="INVALID_INSIGHTPRO_SHA256",
                    detail="insightpro_provenance.packet_sha256 must be a valid 64-hex SHA-256 digest.",
                )
            )
        prob_ids = ip_prov.get("problem_ids") or []
        ins_ids = ip_prov.get("insight_ids") or []
        if not (isinstance(prob_ids, list) and prob_ids and all(isinstance(x, str) and x.strip() for x in prob_ids)):
            findings.append(
                dict(
                    code="MISSING_INSIGHTPRO_PROBLEM_IDS",
                    detail="insightpro_provenance.problem_ids must list at least one real InsightPro problem entry ID.",
                )
            )
        if not (isinstance(ins_ids, list) and ins_ids and all(isinstance(x, str) and x.strip() for x in ins_ids)):
            findings.append(
                dict(
                    code="MISSING_INSIGHTPRO_INSIGHT_IDS",
                    detail="insightpro_provenance.insight_ids must list at least one real InsightPro insight entry ID.",
                )
            )
        ip_clean = {
            "packet_sha256": sha,
            "problem_ids": [str(x).strip() for x in prob_ids if isinstance(x, str) and x.strip()],
            "insight_ids": [str(x).strip() for x in ins_ids if isinstance(x, str) and x.strip()],
        }

    status = "draft" if not findings else "inspect"
    out = dict(
        status=status,
        task=task,
        bottleneck_object=bottleneck,
        baseline_operator=baseline_op,
        anti_wrapper_counterexample=ce_clean,
        explored_axes=len(parsed_moves),
        operator_moves=parsed_moves,
        selected_axis=selected_axis,
        selected_operator_class=mech_class,
        deployment_regime=regime,
        mechanism=mechanism,
        cheapest_rival=cheapest_rival,
        distinguishing_prediction=prediction,
        findings=findings,
        next_step=(
            "Run `./veriloop ideate neighbors --after TOPIC_JSON` keyed on the drafted internal operator to verify no prior work already uses it, then freeze before piloting."
            if status == "draft"
            else "Resolve the listed findings before advancing to prior-neighbor check or pilot."
        ),
    )
    if ip_clean is not None:
        out["insightpro_provenance"] = ip_clean
    return out
