"""Structured algorithmic mechanism derivation, regime/anti-wrapper audit, and InsightPro provenance verification."""

import hashlib
import json
from pathlib import Path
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

# Clause-level negation patterns stripped BEFORE regime checks so phrases like
# "without fine-tuning or gradient updates" or "training-free" do not trigger false positives,
# while subsequent affirmative clauses ("while fine-tuning with backpropagation") remain intact.
_NEGATION_PATTERNS = (
    re.compile(
        r"\b(?:training|gradient|tuning|backprop|weight|parameter|finetun(?:e|ing))[- ]free\b",
        re.I,
    ),
    re.compile(
        r"\b(?:without|no|zero|never|avoid(?:s|ing)?|eliminat(?:e|es|ing)|forbid(?:s|ding)?|"
        r"free\s+of|instead\s+of|rather\s+than|non[- ]?)\s+"
        r"(?:(?!(?:[,;.:()\u2014]|\b(?:while|whereas|but|however|by|using|via|through|and\s+(?:then\s+)?(?:train|fine|updat|backprop|distill|optimiz)))).)+",
        re.I,
    ),
    re.compile(
        r"(?:无需|不做|免去|免训练|不依赖|不用|不进行|避免|冻结)[^，。；,.;()—]*(?=[，。；,.;()—]|而|但|仅|只|$)"
    ),
)

# Full inflected word-family patterns (NEVER truncated stem + trailing \b).
TRAINING_PATTERNS = (
    re.compile(
        r"\b(?:fine[- ]?tun(?:e|ed|es|ing|er)|lora|qlora|"
        r"backprop(?:agat(?:e|ed|es|ing|ion))?|"
        r"gradients?(?:\s+(?:descent|ascent|updates?|steps?|projection|clipping))?|"
        r"retrain(?:ed|ing|s)?|sft|rlhf|grpo|dpo|ppo|"
        r"distill(?:ed|ing|ation|s)?|"
        r"(?:parameter|weight)\s+updat(?:e|ed|es|ing)|"
        r"train(?:ed|ing)?\s+(?:the\s+)?(?:model|adapter|encoder|decoder|backbone|weights|parameters))\b",
        re.I,
    ),
    re.compile(r"(微调|低秩适配|反向传播|反传|重训|强化学习|蒸馏训练|参数更新|权重更新|梯度更新)"),
)

WHITEBOX_PATTERNS = (
    re.compile(
        r"\b(?:hidden[- ]?states?|kv[- ]?caches?|attention[- ]?(?:heads?|maps?|weights?|scores?|layers?)|"
        r"logits?|intermediate[- ]?layers?|internal[- ]?(?:activations?|representations?|layers?)|"
        r"linear[- ]?probes?|layer[- ]?activations?)\b",
        re.I,
    ),
    re.compile(r"(隐态|中间层|对数几率|logits|注意力头|注意力权重|键值缓存|探针|内部激活)"),
)

WRAPPER_PATTERNS = (
    re.compile(
        r"\b(?:post[- ]?hoc|wrappers?|reweight(?:ed|ing|er|ers|s)?|"
        r"filter(?:s|ed|ing)?|gat(?:e|ed|es|ing)|selectors?|routers?|"
        r"thresholds?|stopping[- ]?rules?|heuristics?|rerank(?:er|ers|ing|ed)?)\b",
        re.I,
    ),
    re.compile(r"(外挂|过滤|筛选器|选择器|路由器|门控|重加权|早停阈值|后处理|启发式阈值)"),
)

# Passive output-object phrases (e.g., "filter ... on embedding outputs") should NOT be counted
# as rewriting an internal operator when the wrapper only reads frozen outputs.
_PASSIVE_OUTPUT_REF_PATTERN = re.compile(
    r"\b(?:on|over|atop|after|above|to)\s+(?:frozen\s+|precomputed\s+|model\s+|the\s+)?"
    r"(?:embedding|representation|logit|softmax|attention|layer|token|codebook|graph)s?\s+"
    r"(?:outputs?|scores?|predictions?|candidates?|results?|vectors?)\b",
    re.I,
)

INTERNAL_OPERATOR_PATTERNS = (
    re.compile(
        r"\b(?:quantiz(?:e|ed|es|ing|ation|er)|codebooks?|fourier|frequency|hypercomplex|spectral|"
        r"logits?|softmax|normaliz(?:e|ed|es|ing|ation)|denominators?|losses?|loss\b|"
        r"gradients?|adapters?|lora|qlora|layers?|intermediate|early[- ]?exit(?:s|ing)?|"
        r"meta[- ]?matri(?:x|ces)|lookup[- ]?tables?|kernels?|graphs?|"
        r"partition(?:s|ed|ing)?|decod(?:e|ed|es|ing|er)|decompress(?:ed|ing|ion)?|"
        r"tokeniz(?:e|ed|es|ing|ation|er)|attention|embeddings?|projections?|"
        r"factoriz(?:e|ed|es|ing|ation)|invariance|temperature[- ]?scal(?:e|ing)|"
        r"subspaces?|kl[- ]?divergence|masked[- ]?kl|orthogonal)\b",
        re.I,
    ),
    re.compile(
        r"(码本|量化|频域|傅里叶|超复数|嵌入|表征|词元|损失|归一化|温度|梯度|对数几率|logits|"
        r"适配器|中间层|层内|早退|元矩阵|查表|隐式解压|内核|归约|图卷积|分区|解码|投影|低秩|注意力|正交)"
    ),
)

_INSIGHTPRO_CORE_KEYS = (
    "schema_version",
    "source",
    "base_url",
    "query",
    "cross_query",
    "lang",
    "primary_domains",
    "problems",
    "in_domain_insights",
    "cross_domain_insights",
    "papers",
    "search_log",
)


def _text(mapping, key):
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"missing non-empty string field: {key}")
    return val.strip()


def _has_any(text, patterns):
    return any(p.search(text) for p in patterns)


def _strip_negated_clauses(text):
    """Remove explicitly negated spans before running regime violation checks."""
    cleaned = text
    for pat in _NEGATION_PATTERNS:
        cleaned = pat.sub(" ", cleaned)
    return cleaned


def _canon_sha256(obj):
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def classify_operator(text):
    """Distinguish internal algorithmic operator rewrites from external wrappers."""
    scrubbed_for_internal = _PASSIVE_OUTPUT_REF_PATTERN.sub(" ", text)
    internal = _has_any(scrubbed_for_internal, INTERNAL_OPERATOR_PATTERNS)
    wrapper = _has_any(text, WRAPPER_PATTERNS)
    if internal and not wrapper:
        return "internal_operator"
    if internal and wrapper:
        return "hybrid_operator"
    if wrapper:
        return "external_wrapper"
    return "unspecified"


def _resolve_packet_path(raw_path, base_dir):
    p = Path(raw_path)
    if p.is_absolute():
        return p
    if base_dir is not None:
        cand = Path(base_dir) / p
        if cand.exists():
            return cand
    return p


def _verify_insightpro_provenance(ip_prov, findings, base_dir=None, packet_override=None):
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
    clean_probs = [str(x).strip() for x in prob_ids if isinstance(x, str) and x.strip()] if isinstance(prob_ids, list) else []
    clean_ins = [str(x).strip() for x in ins_ids if isinstance(x, str) and x.strip()] if isinstance(ins_ids, list) else []
    if not clean_probs:
        findings.append(
            dict(
                code="MISSING_INSIGHTPRO_PROBLEM_IDS",
                detail="insightpro_provenance.problem_ids must list at least one real InsightPro problem entry ID.",
            )
        )
    if not clean_ins:
        findings.append(
            dict(
                code="MISSING_INSIGHTPRO_INSIGHT_IDS",
                detail="insightpro_provenance.insight_ids must list at least one real InsightPro insight entry ID.",
            )
        )

    pkt_ref = packet_override if packet_override is not None else ip_prov.get("packet_path")
    verified_packet = False
    resolved_path_str = None
    if not pkt_ref or not str(pkt_ref).strip():
        findings.append(
            dict(
                code="UNVERIFIED_INSIGHTPRO_PACKET",
                detail="insightpro_provenance requires a real local packet_path (or --insightpro-packet) so packet_sha256 and entry IDs can be cryptographically verified.",
            )
        )
    else:
        pkt_path = _resolve_packet_path(str(pkt_ref).strip(), base_dir)
        resolved_path_str = str(pkt_path)
        if not pkt_path.is_file():
            findings.append(
                dict(
                    code="UNVERIFIED_INSIGHTPRO_PACKET",
                    detail=f"InsightPro packet file not found: {pkt_path}",
                )
            )
        else:
            try:
                pkt = json.loads(pkt_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                findings.append(
                    dict(
                        code="UNVERIFIED_INSIGHTPRO_PACKET",
                        detail=f"Failed to read InsightPro packet JSON ({pkt_path}): {exc}",
                    )
                )
                pkt = None

            if isinstance(pkt, dict):
                core = {k: pkt[k] for k in _INSIGHTPRO_CORE_KEYS if k in pkt}
                recomputed = _canon_sha256(core)
                declared_pkt_sha = str(pkt.get("packet_sha256") or "")
                if recomputed != declared_pkt_sha or recomputed.lower() != sha.lower():
                    findings.append(
                        dict(
                            code="INSIGHTPRO_SHA256_MISMATCH",
                            detail=f"Claimed packet_sha256 ({sha[:12]}...) does not match recomputed packet digest ({recomputed[:12]}...).",
                        )
                    )
                real_probs = {
                    str(e.get("id", "")).strip()
                    for e in (pkt.get("problems") or [])
                    if isinstance(e, dict) and e.get("id")
                }
                real_ins = {
                    str(e.get("id", "")).strip()
                    for pool in (pkt.get("in_domain_insights") or [], pkt.get("cross_domain_insights") or [])
                    for e in pool
                    if isinstance(e, dict) and e.get("id")
                }
                missing_p = [pid for pid in clean_probs if pid not in real_probs]
                missing_i = [iid for iid in clean_ins if iid not in real_ins]
                if missing_p or missing_i:
                    findings.append(
                        dict(
                            code="INSIGHTPRO_ID_NOT_IN_PACKET",
                            detail=f"Entry ID(s) not found in local InsightPro packet: problems={missing_p}, insights={missing_i}",
                        )
                    )
                if not missing_p and not missing_i and recomputed == declared_pkt_sha and recomputed.lower() == sha.lower():
                    verified_packet = True

    return {
        "packet_sha256": sha,
        "packet_path": resolved_path_str,
        "problem_ids": clean_probs,
        "insight_ids": clean_ins,
        "packet_verified": verified_packet,
    }


_PHYSICS_WASHING_RE = re.compile(
    r"\b(?:phase\s+transition|scaling\s+law|universal\s+law|impossibility\s+theorem|exact\s+law)\b"
    r"|(?:相变定律|相变|标度律|普适定律|不可能定理)",
    re.I,
)


def _norm_title_for_match(text: str) -> str:
    return re.sub(r"\W+", " ", (text or "").casefold()).strip()


def _paper_matches_text(paper: dict, text: str, norm_text: str) -> bool:
    pid = str(paper.get("id") or "").strip()
    aid = str(paper.get("arxiv_id") or "").strip()
    oid = str(paper.get("openalex_id") or "").strip()
    if aid and aid in text:
        return True
    if pid and pid.casefold() in text.casefold():
        return True
    if oid and oid in text:
        return True
    title = _norm_title_for_match(str(paper.get("title") or ""))
    # Match full title or distinctive prefix (>= 22 chars) or colon acronym prefix (e.g., "cobra", "liger")
    if len(title) >= 18 and title in norm_text:
        return True
    words = title.split()
    if len(words) >= 4:
        prefix = " ".join(words[:4])
        if len(prefix) >= 20 and prefix in norm_text:
            return True
    raw_title = str(paper.get("title") or "")
    if ":" in raw_title:
        lead = raw_title.split(":", 1)[0].strip()
        if 3 <= len(lead) <= 24 and re.search(rf"\b{re.escape(lead)}\b", text):
            return True
    return False


def _verify_frontier_provenance(
    spec: dict,
    findings: list[dict],
    *,
    base_dir=None,
    frontier_packet_path=None,
    pitch_path=None,
    min_cited_frontier: int = 2,
    min_year: int = 2025,
) -> dict | None:
    """Cryptographically verify 2025-2026 frontier_papers.json grounding in BOTH spec.json and optional pitch.md."""
    prov = spec.get("frontier_provenance")
    if prov is None and frontier_packet_path is None:
        return None

    pkt_path = None
    claimed_sha = None
    claimed_ids: list[str] = []
    if isinstance(prov, dict):
        claimed_sha = str(prov.get("frontier_sha256") or "").strip() or None
        raw_ids = prov.get("cited_paper_ids") or []
        if isinstance(raw_ids, list):
            claimed_ids = [str(x).strip() for x in raw_ids if str(x).strip()]
        if prov.get("packet_path"):
            p = Path(str(prov["packet_path"]))
            pkt_path = p if p.is_absolute() else ((base_dir / p) if base_dir else p)
    elif prov is not None:
        findings.append(dict(code="INVALID_FRONTIER_PROVENANCE", detail="frontier_provenance must be a JSON object."))
        return None

    if frontier_packet_path is not None:
        pkt_path = Path(frontier_packet_path)

    if pkt_path is None or not pkt_path.is_file():
        findings.append(
            dict(
                code="UNVERIFIED_FRONTIER_PACKET",
                detail=f"Frontier packet JSON not found on disk ({pkt_path}); run `./veriloop ideate workflow frontier` first.",
            )
        )
        return {"packet_verified": False, "packet_path": str(pkt_path) if pkt_path else None}

    try:
        try:
            import idea_frontier
        except ImportError:
            from tools import idea_frontier
        pkt = idea_frontier.verify_frontier_packet(pkt_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        findings.append(dict(code="FRONTIER_SHA256_MISMATCH", detail=str(exc)))
        return {"packet_verified": False, "packet_path": str(pkt_path)}

    real_sha = pkt["frontier_sha256"]
    if claimed_sha and claimed_sha.lower() != real_sha.lower():
        findings.append(
            dict(
                code="FRONTIER_SHA256_MISMATCH",
                detail=f"Claimed frontier_sha256 ({claimed_sha[:12]}...) != verified packet digest ({real_sha[:12]}...).",
            )
        )

    papers = [p for p in (pkt.get("papers") or []) if isinstance(p, dict)]
    recent_papers = [p for p in papers if isinstance(p.get("year"), int) and int(p["year"]) >= min_year]
    by_any_id: dict[str, dict] = {}
    for p in papers:
        for k in ("id", "arxiv_id", "openalex_id"):
            v = str(p.get(k) or "").strip()
            if v:
                by_any_id[v.casefold()] = p

    # Verify explicitly claimed IDs exist in packet and meet recency
    missing_ids = []
    old_ids = []
    for cid in claimed_ids:
        hit = by_any_id.get(cid.casefold())
        if hit is None:
            missing_ids.append(cid)
        elif not isinstance(hit.get("year"), int) or int(hit["year"]) < min_year:
            old_ids.append(f"{cid} (year={hit.get('year')})")
    if missing_ids:
        findings.append(
            dict(
                code="FRONTIER_ID_NOT_IN_PACKET",
                detail=f"Claimed frontier cited_paper_ids not found in verified frontier packet: {missing_ids}",
            )
        )
    if old_ids:
        findings.append(
            dict(
                code="FRONTIER_CITATION_TOO_OLD",
                detail=f"Claimed frontier papers are older than {min_year}: {old_ids}",
            )
        )

    # Check prior_art_audit.frontier_2025_2026 actually cites >= min_cited_frontier verified >=2025 papers
    paa = spec.get("prior_art_audit") if isinstance(spec.get("prior_art_audit"), dict) else {}
    frontier_entries = paa.get("frontier_2025_2026") if isinstance(paa.get("frontier_2025_2026"), list) else []
    spec_frontier_text = "\n".join(str(x) for x in frontier_entries)
    spec_norm = _norm_title_for_match(spec_frontier_text)
    matched_in_spec = [
        p["id"] for p in recent_papers if _paper_matches_text(p, spec_frontier_text, spec_norm)
    ]
    if len(matched_in_spec) < min_cited_frontier:
        findings.append(
            dict(
                code="UNVERIFIED_FRONTIER_CITATION",
                detail=(
                    f"`prior_art_audit.frontier_2025_2026` must cite at least {min_cited_frontier} real >={min_year} "
                    f"papers from verified frontier_papers.json (found {len(matched_in_spec)}: {matched_in_spec})."
                ),
            )
        )

    matched_in_pitch = None
    if pitch_path is not None:
        pp = Path(pitch_path)
        if not pp.is_file():
            findings.append(dict(code="PITCH_MISSING_FRONTIER_GROUNDING", detail=f"Pitch file not found: {pp}"))
        else:
            ptxt = pp.read_text(encoding="utf-8")
            pnorm = _norm_title_for_match(ptxt)
            matched_in_pitch = [p["id"] for p in recent_papers if _paper_matches_text(p, ptxt, pnorm)]
            if len(matched_in_pitch) < min_cited_frontier:
                findings.append(
                    dict(
                        code="PITCH_MISSING_FRONTIER_GROUNDING",
                        detail=(
                            f"Pitch ({pp.name}) must explicitly name and differentiate against at least {min_cited_frontier} "
                            f"verified >={min_year} frontier papers (found {len(matched_in_pitch)}: {matched_in_pitch})."
                        ),
                    )
                )

    # Algebraic invariance sanity check (prevents R5 shift-invariance / R4 sign-flip blunders)
    alg_chk = str(spec.get("algebraic_invariance_check") or "").strip()
    if len(alg_chk) < 24 or len(alg_chk.split()) < 5:
        findings.append(
            dict(
                code="MISSING_ALGEBRAIC_SANITY_CHECK",
                detail=(
                    "Frontier-grounded audit requires `algebraic_invariance_check` (>=5 words) explicitly verifying "
                    "non-cancellation (e.g., softmax shift-invariance, normalization noise blowup, RL advantage sign)."
                ),
            )
        )

    return {
        "packet_verified": (not missing_ids) and (not claimed_sha or claimed_sha.lower() == real_sha.lower()),
        "packet_path": str(pkt_path),
        "frontier_sha256": real_sha,
        "packet_recent_count": len(recent_papers),
        "matched_in_spec": matched_in_spec,
        "matched_in_pitch": matched_in_pitch,
        "has_algebraic_invariance_check": len(alg_chk.split()) >= 5,
    }


def _check_strict_novelty(spec: dict, findings: list[dict], *, strict_novelty: bool) -> dict | None:
    """Enforce dual-channel prior-art audit, domain-physics gap, matched-control plan, and anti-physics-washing."""
    combined_claim = " ".join(
        str(spec.get(k) or "") for k in ("mechanism", "distinguishing_prediction", "title")
    )
    extrap = str(spec.get("extrapolation_prediction") or "").strip()
    if _PHYSICS_WASHING_RE.search(combined_claim):
        if len(extrap) < 24 or len(extrap.split()) < 5:
            findings.append(
                dict(
                    code="UNVERIFIED_LAW_CLAIM",
                    detail=(
                        "Claim invokes grand-law terminology (phase transition / scaling law / universal law / theorem) "
                        "without a concrete out-of-sample `extrapolation_prediction` (>=5 words) specifying what "
                        "held-out (N, K, regime) test point would falsify it."
                    ),
                )
            )

    if not strict_novelty:
        return None

    # 1. Domain-physics gap (prevent toy-model -> LLM relabeling)
    dpg = spec.get("domain_physics_gap")
    if (
        not isinstance(dpg, dict)
        or not str(dpg.get("abstract_model_assumption") or "").strip()
        or not str(dpg.get("target_system_physics") or "").strip()
        or len(str(dpg.get("why_mechanism_needs_target_physics") or "").strip().split()) < 5
    ):
        findings.append(
            dict(
                code="MISSING_DOMAIN_PHYSICS_GAP",
                detail=(
                    "Strict novelty mode requires `domain_physics_gap` with `abstract_model_assumption`, "
                    "`target_system_physics`, and `why_mechanism_needs_target_physics` (>=5 words) to prevent "
                    "relabeling classic toy models onto LLM/real systems."
                ),
            )
        )

    # 2. Dual-channel prior-art audit (classic foundations + 2025-2026 frontier)
    paa = spec.get("prior_art_audit")
    classic = paa.get("classic_foundations") if isinstance(paa, dict) else None
    frontier = paa.get("frontier_2025_2026") if isinstance(paa, dict) else None
    diff_txt = str(paa.get("explicit_differentiation") or "").strip() if isinstance(paa, dict) else ""
    if (
        not isinstance(paa, dict)
        or not isinstance(classic, list)
        or not any(str(x).strip() for x in classic)
        or not isinstance(frontier, list)
        or not any(str(x).strip() for x in frontier)
        or len(diff_txt) < 24
        or len(diff_txt.split()) < 5
    ):
        findings.append(
            dict(
                code="MISSING_DUAL_CHANNEL_PRIOR_ART",
                detail=(
                    "Strict novelty mode requires `prior_art_audit` listing BOTH `classic_foundations` (pre-2020) "
                    "and `frontier_2025_2026` papers plus `explicit_differentiation` (>=5 words)."
                ),
            )
        )

    # 3. Selection-intensity / compute-matched unstructured control plan
    ctrl = str(spec.get("matched_control_plan") or "").strip()
    if len(ctrl) < 20 or len(ctrl.split()) < 4:
        findings.append(
            dict(
                code="MISSING_MATCHED_CONTROL_PLAN",
                detail=(
                    "Strict novelty mode requires `matched_control_plan` (>=4 words) naming the selection-intensity "
                    "or compute-matched unstructured control that rules out trivial confounds."
                ),
            )
        )

    return dict(
        strict_novelty=True,
        has_domain_physics_gap=isinstance(dpg, dict),
        classic_prior_count=len(classic) if isinstance(classic, list) else 0,
        frontier_prior_count=len(frontier) if isinstance(frontier, list) else 0,
        has_matched_control_plan=bool(ctrl),
        has_extrapolation_prediction=bool(extrap),
    )


def derive(
    spec,
    *,
    base_dir=None,
    insightpro_packet_path=None,
    strict_novelty=False,
    frontier_packet_path=None,
    pitch_path=None,
):
    """Validate a 5-stage algorithmic mechanism derivation and run hardened anti-wrapper, regime, and provenance checks."""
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

    combined_text = mechanism + " " + chosen["internal_operator"]
    mech_class = classify_operator(combined_text)
    findings = []

    # 1. Mandatory deployment_regime check (no silent opt-out) + negation-aware pattern check
    regime = spec.get("deployment_regime")
    if regime is None or (isinstance(regime, str) and not regime.strip()):
        findings.append(
            dict(
                code="MISSING_DEPLOYMENT_REGIME",
                detail=f"deployment_regime must be explicitly declared ({list(REGIMES)}) to enforce deployment permissions.",
            )
        )
    else:
        if regime not in REGIMES:
            raise ValueError(f"deployment_regime must be one of {list(REGIMES)}")
        affirmative_text = _strip_negated_clauses(combined_text)
        if regime in ("training_free_whitebox", "training_free_blackbox") and _has_any(
            affirmative_text, TRAINING_PATTERNS
        ):
            findings.append(
                dict(
                    code="REGIME_TRAINING_VIOLATION",
                    detail=f"Task deployment_regime={regime} forbids training/fine-tuning/backprop operations.",
                )
            )
        if regime == "training_free_blackbox" and _has_any(affirmative_text, WHITEBOX_PATTERNS):
            findings.append(
                dict(
                    code="REGIME_WHITEBOX_VIOLATION",
                    detail="Task deployment_regime=training_free_blackbox forbids hidden-state/logit/layer internal access.",
                )
            )

    # 2. Mandatory first-order & second-order bottleneck check (no silent opt-out)
    first_order = spec.get("first_order_rewrite")
    second_bottleneck = spec.get("second_order_bottleneck")
    if not isinstance(first_order, str) or not first_order.strip():
        findings.append(
            dict(
                code="MISSING_FIRST_ORDER_REWRITE",
                detail="Declare first_order_rewrite (the most obvious baseline improvement) to verify second-order depth.",
            )
        )
    if not isinstance(second_bottleneck, str) or not second_bottleneck.strip():
        findings.append(
            dict(
                code="MISSING_SECOND_ORDER_BOTTLENECK",
                detail="Declare second_order_bottleneck explaining why first_order_rewrite still hits a structural ceiling.",
            )
        )

    # 3. Anti-wrapper, hybrid-wrapper, and unspecified-operator checks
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
    elif mech_class == "hybrid_operator":
        w_just = spec.get("wrapper_component_justification")
        if not isinstance(w_just, str) or not w_just.strip():
            findings.append(
                dict(
                    code="HYBRID_WRAPPER_REQUIRES_JUSTIFICATION",
                    detail="Selected mechanism mixes wrapper terms with internal terms; either absorb the wrapper into an internal operator or provide wrapper_component_justification.",
                )
            )
    elif mech_class == "unspecified" and regime != "empirical_evaluation":
        findings.append(
            dict(
                code="UNSPECIFIED_INTERNAL_OPERATOR",
                detail="Selected mechanism names no concrete internal operator, representation, loss, or decoding rewrite.",
            )
        )

    # 4. Online-cost dominance check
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

    # 5. Cryptographic & entry-membership InsightPro provenance check
    ip_prov = spec.get("insightpro_provenance")
    ip_clean = None
    if ip_prov is not None:
        ip_clean = _verify_insightpro_provenance(
            ip_prov, findings, base_dir=base_dir, packet_override=insightpro_packet_path
        )

    # 6. Anti-physics-washing + strict dual-channel prior-art & domain-physics gap audit
    nov_clean = _check_strict_novelty(spec, findings, strict_novelty=strict_novelty)

    # 7. Cryptographic 2025-2026 live frontier literature & pitch grounding + algebraic sanity check
    frontier_clean = _verify_frontier_provenance(
        spec,
        findings,
        base_dir=base_dir,
        frontier_packet_path=frontier_packet_path,
        pitch_path=pitch_path,
    )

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
            "Run `./veriloop ideate workflow panel` for clean cold-start multi-model scoop & soundness review before piloting."
            if status == "draft"
            else "Resolve the listed findings before advancing to panel review or pilot."
        ),
    )
    if ip_clean is not None:
        out["insightpro_provenance"] = ip_clean
    if nov_clean is not None:
        out["strict_novelty_audit"] = nov_clean
    if frontier_clean is not None:
        out["frontier_provenance"] = frontier_clean
    return out
