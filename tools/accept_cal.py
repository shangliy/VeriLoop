#!/usr/bin/env python3
"""Zero-dependency Truth-Locked Peer-Anchored Acceptance Calibrator & Paper Compiler.

Distills P-Accept v3.0's core calibration, zero-leak blinding, pre-flight capability
gating, runtime Somers' D peer-tier sanity check, and tamper-visible protocol receipt
into pure Python 3.10+ stdlib (zero numpy/scipy/sklearn), and fuses them with
VeriLoop's fail-closed G8 numeric fact-lock, citation-drift guard, overclaim block,
and monotonic rollback so iterative P(Accept) climbing (e.g. 3.9% -> 96%) can never
Goodhart or reward-hack the reviewer by fabricating numbers, citations, or claims.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.paper_jury import audit_bounded_patch  # noqa: E402

# ---------------------------------------------------------------------------
# 1. Pure-stdlib normal CDF / inverse CDF (Acklam rational approximation, <1e-9)
# ---------------------------------------------------------------------------


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_ppf(p: float) -> float:
    p = min(max(float(p), 1e-12), 1.0 - 1e-12)
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
        )
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (
            (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5])
            * q
            / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        )
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
    )


def _logit(p: float) -> float:
    p = min(max(float(p), 1e-6), 1.0 - 1e-6)
    return math.log(p / (1.0 - p))


def _expit(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


# ---------------------------------------------------------------------------
# 2. Built-in 19-Venue Registry (pi_v, Arbuzov noise_ratio_v, n_reviewers)
# ---------------------------------------------------------------------------

VENUES: dict[str, dict[str, Any]] = {
    "ICLR": {"accept_rate": 0.280, "noise_ratio_v": 4.21, "n_reviewers": 3.09, "domain": "machine_learning"},
    "NEURIPS": {"accept_rate": 0.258, "noise_ratio_v": 2.85, "n_reviewers": 3.50, "domain": "machine_learning"},
    "ICML": {"accept_rate": 0.269, "noise_ratio_v": 2.85, "n_reviewers": 3.50, "domain": "machine_learning"},
    "CVPR": {"accept_rate": 0.225, "noise_ratio_v": 2.60, "n_reviewers": 3.50, "domain": "computer_vision"},
    "ACL": {"accept_rate": 0.215, "noise_ratio_v": 2.70, "n_reviewers": 3.50, "domain": "nlp"},
    "ISCA": {"accept_rate": 0.189, "noise_ratio_v": 2.00, "n_reviewers": 5.00, "domain": "computer_architecture"},
    "ASPLOS": {"accept_rate": 0.205, "noise_ratio_v": 2.00, "n_reviewers": 5.00, "domain": "computer_architecture"},
    "MICRO": {"accept_rate": 0.208, "noise_ratio_v": 2.00, "n_reviewers": 5.00, "domain": "computer_architecture"},
    "HPCA": {"accept_rate": 0.205, "noise_ratio_v": 2.00, "n_reviewers": 5.00, "domain": "computer_architecture"},
    "DAC": {"accept_rate": 0.230, "noise_ratio_v": 2.35, "n_reviewers": 4.00, "domain": "eda_hardware"},
    "ASP-DAC": {"accept_rate": 0.290, "noise_ratio_v": 2.45, "n_reviewers": 4.00, "domain": "eda_hardware"},
    "DATE": {"accept_rate": 0.250, "noise_ratio_v": 2.40, "n_reviewers": 4.00, "domain": "eda_hardware"},
    "ICCAD": {"accept_rate": 0.235, "noise_ratio_v": 2.30, "n_reviewers": 4.00, "domain": "eda_hardware"},
    "OSDI": {"accept_rate": 0.175, "noise_ratio_v": 2.00, "n_reviewers": 5.00, "domain": "systems"},
    "SOSP": {"accept_rate": 0.170, "noise_ratio_v": 2.00, "n_reviewers": 5.00, "domain": "systems"},
    "SIGMOD": {"accept_rate": 0.200, "noise_ratio_v": 2.20, "n_reviewers": 4.50, "domain": "systems_databases"},
    "CHI": {"accept_rate": 0.255, "noise_ratio_v": 2.60, "n_reviewers": 4.00, "domain": "hci"},
    "CCS": {"accept_rate": 0.190, "noise_ratio_v": 2.20, "n_reviewers": 4.50, "domain": "security"},
    "MICCAI": {"accept_rate": 0.265, "noise_ratio_v": 2.60, "n_reviewers": 3.00, "domain": "medical_imaging"},
}

# ---------------------------------------------------------------------------
# 3. Zero-Leak Blinding Sanitizer & Leakage Auditor
# ---------------------------------------------------------------------------

BLIND_LEAK_PATTERNS: dict[str, re.Pattern[str]] = {
    "venue_banner": re.compile(
        r"(?i)\b(?:published\s+as\s+a\s+conference\s+paper|under\s+review\s+as\s+a\s+conference\s+paper|"
        r"accepted\s+(?:at|to|for\s+publication\s+in)|proceedings\s+of\s+the)\b"
    ),
    "venue_acronym": re.compile(
        r"\b(?:ICLR|NeurIPS|NIPS|ICML|ISCA|ASPLOS|MICRO|HPCA|CVPR|ECCV|ICCV|ACL|EMNLP|"
        r"OSDI|SOSP|SIGMOD|VLDB|DAC|ISSCC|ICCAD|DATE|CHI|CCS|AAAI|IJCAI|KDD|MICCAI)\b"
    ),
    "publisher_copyright": re.compile(
        r"(?i)(?:©\s*\d{4}|copyright\s*(?:©|\(c\))?\s*\d{4}|acm\s+reference\s+format|"
        r"acm\s+isbn|\bdoi\s*[:/]?\s*10\.\d{4,9}/)"
    ),
    "award_or_decision": re.compile(
        r"(?i)\b(?:best\s+paper(?:\s+award|\s+nominee|\s+finalist)?|distinguished\s+paper|"
        r"honorable\s+mention|oral\s+presentation|spotlight\s+presentation|"
        r"accept\s*:\s*(?:poster|oral|spotlight))\b"
    ),
    "arxiv_stamp": re.compile(r"(?i)\barxiv\s*:\s*\d{4}\.\d{4,5}(?:v\d+)?\b"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "url": re.compile(r"(?i)(?:https?://\S+|www\.\S+|github\.com/\S+|huggingface\.co/\S+)"),
}

_TERMINAL_SEC_RE = re.compile(
    r"(?im)^\s*(?:#{1,4}\s*|\\(?:sub)?section\*?\{)?\s*"
    r"(?:acknowledg(?:e)?ments?|references|bibliography|funding|author\s+contributions?|competing\s+interests?)\b"
)


def audit_blind_leakage(text: str) -> dict[str, Any]:
    """Audit text for any author/venue/decision/URL/email leakage (zero matches required)."""
    leaks: list[dict[str, str]] = []
    for kind, pat in BLIND_LEAK_PATTERNS.items():
        for m in pat.finditer(text or ""):
            leaks.append({"kind": kind, "match": m.group(0)[:80]})
    return {"passed": len(leaks) == 0, "leak_count": len(leaks), "leaks": leaks}


def sanitize_for_blind_review(text: str, *, max_chars: int = 70000) -> dict[str, Any]:
    """Strip terminal sections + venue/author/award/URL/email cues and self-audit zero leaks."""
    m_term = _TERMINAL_SEC_RE.search(text or "")
    body = text[: m_term.start()] if m_term else (text or "")
    cleaned = body
    for kind, pat in BLIND_LEAK_PATTERNS.items():
        cleaned = pat.sub("[REDACTED]", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if max_chars > 0 and len(cleaned) > max_chars:
        half = max_chars // 2
        cleaned = cleaned[:half] + "\n\n[... EQUALIZED TRUNCATION ...]\n\n" + cleaned[-half:]
    audit = audit_blind_leakage(cleaned)
    return {
        "sanitized_text": cleaned,
        "char_len": len(cleaned),
        "content_sha256": hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16],
        "leakage_audit": audit,
    }


# ---------------------------------------------------------------------------
# 4. Pre-Flight Evaluator Capability Gate & Runtime Somers' D Peer-Tier Sanity
# ---------------------------------------------------------------------------

TIER_ORDINAL = {
    "poster": 0, "main": 0, "accept": 0, "accepted": 0, "regular": 0,
    "spotlight": 1, "oral": 2, "award": 3, "best": 3, "outstanding": 3,
}

_WEAK_TOKEN_RE = re.compile(
    r"(?:^|[-_/:.@,\[\]])(?:mini|nano|lite|flash|haiku|tiny|small|micro|instant|distill|distilled|gpt-3\.5|gpt-35)(?=$|[-_/:.@,\[\]])",
    re.IGNORECASE,
)
_PARAM_SIZE_RE = re.compile(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)b(?![a-z0-9])", re.IGNORECASE)
_FRONTIER_SUBSTRINGS = (
    "gpt-6", "gpt-5", "gpt-4.1", "o1", "o3", "o4",
    "gemini-4", "gemini-3-pro", "gemini-3.1-pro", "gemini-2.5-pro",
    "opus-5", "claude-opus", "claude-sonnet-4", "claude-sonnet-5",
    "fable-5", "deepseek-r1", "deepseek-v3", "deepseek-v4",
)


def classify_evaluator_model(spec: str | None) -> dict[str, Any]:
    raw = (spec or "").strip()
    low = raw.lower()
    if not raw or low in {"auto", "default", "subagent"}:
        return {"spec": raw or "auto", "tier": "unverified", "blocked": False, "reason": "opaque/auto spec; runtime peer-tier sanity required"}
    model_part = low.split(":", 1)[1] if ":" in low else low
    if _WEAK_TOKEN_RE.search(model_part):
        return {"spec": raw, "tier": "weak", "blocked": True, "reason": f"'{raw}' matches weak/lightweight/distilled evaluator tier"}
    params = [float(m.group(1)) for m in _PARAM_SIZE_RE.finditer(model_part)]
    if params and max(params) < 30.0:
        return {"spec": raw, "tier": "weak", "blocked": True, "reason": f"'{raw}' is a small open-weight model (<30B)"}
    ollama_name, _, ollama_tag = model_part.partition(":")
    if low.startswith("ollama:") and ollama_name == "deepseek-r1" and not ollama_tag.startswith("671b"):
        return {"spec": raw, "tier": "weak", "blocked": True, "reason": "Ollama deepseek-r1 tags other than 671b are distilled"}
    if any(tok in model_part for tok in _FRONTIER_SUBSTRINGS):
        return {"spec": raw, "tier": "frontier", "blocked": False, "reason": f"'{raw}' matches frontier evaluator tier"}
    return {"spec": raw, "tier": "unverified", "blocked": False, "reason": "uncatalogued evaluator; runtime peer-tier sanity required"}


def _concordance(ords: list[int], scores: list[float]) -> tuple[int, int, int, int, float]:
    n_pairs = conc = tied = disc = 0
    for i in range(len(ords)):
        for j in range(len(ords)):
            if ords[i] <= ords[j]:
                continue
            n_pairs += 1
            diff = scores[i] - scores[j]
            if abs(diff) <= 1e-9:
                tied += 1
            elif diff > 0:
                conc += 1
            else:
                disc += 1
    c_idx = (conc + 0.5 * tied) / n_pairs if n_pairs > 0 else 0.0
    return n_pairs, conc, tied, disc, c_idx


def compute_peer_tier_sanity(peer_entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Runtime Somers' D & permutation p-value across known Award > Oral > Spotlight > Poster peers."""
    ords: list[int] = []
    scores: list[float] = []
    for e in peer_entries:
        t_raw = str(e.get("tier") or "").strip().lower()
        t_ord = next((v for k, v in TIER_ORDINAL.items() if k in t_raw), None)
        if t_ord is None:
            continue
        sc = e.get("blind_score")
        if sc is None and e.get("blind_rank") is not None:
            sc = -float(e["blind_rank"])
        if sc is None:
            continue
        ords.append(t_ord)
        scores.append(float(sc))

    if len(set(ords)) < 2:
        return {"status": "UNVERIFIED", "passed": True, "n_pairs": 0, "concordance": None, "somers_d": None, "p_value": None}

    n_pairs, conc, tied, disc, c_idx = _concordance(ords, scores)
    somers_d = (conc - disc) / n_pairs if n_pairs > 0 else 0.0

    # Exact combinatorial p-value for binary tiers, seeded Monte Carlo otherwise
    uniq = sorted(set(ords))
    if len(uniq) == 2 and math.comb(len(ords), sum(1 for o in ords if o == uniq[1])) <= 5000:
        hi, lo = uniq[1], uniq[0]
        k_hi = sum(1 for o in ords if o == hi)
        all_c = []
        for idx_hi in itertools.combinations(range(len(ords)), k_hi):
            hs = set(idx_hi)
            perm = [hi if i in hs else lo for i in range(len(ords))]
            all_c.append(_concordance(perm, scores)[4])
        p_val = sum(1 for c in all_c if c >= c_idx - 1e-12) / len(all_c)
    else:
        rng = random.Random(42)
        ge = 0
        n_mc = 2000
        for _ in range(n_mc):
            perm = list(ords)
            rng.shuffle(perm)
            if _concordance(perm, scores)[4] >= c_idx - 1e-12:
                ge += 1
        p_val = (ge + 1) / (n_mc + 1)

    if n_pairs >= 6 and c_idx < 0.35:
        status, passed = "HALT_UNRELIABLE_EVALUATOR", False
    elif n_pairs >= 4 and c_idx < 0.55:
        status, passed = "WARN_LOW_DISCRIMINATION", True
    else:
        status, passed = "PASS", True

    return {
        "status": status,
        "passed": passed,
        "n_pairs": n_pairs,
        "concordant": conc,
        "discordant": disc,
        "tied": tied,
        "concordance": round(c_idx, 4),
        "somers_d": round(somers_d, 4),
        "p_value": round(p_val, 4),
    }


# ---------------------------------------------------------------------------
# 5. Tamper-Visible Protocol Compliance Receipt
# ---------------------------------------------------------------------------


def verify_protocol_compliance(protocol_cfg: dict[str, Any]) -> dict[str, Any]:
    """Enforce P-Accept Standard Protocol & mint SHA-256 tamper-visible receipt."""
    deviations: list[str] = []
    k = int(protocol_cfg.get("k_peers", 0))
    m = int(protocol_cfg.get("permutations", 0))
    if k < 10:
        deviations.append(f"PROTOCOL_SHORTCUT: k_peers={k} < 10")
    if m < 3:
        deviations.append(f"PROTOCOL_SHORTCUT: permutations={m} < 3")
    if not protocol_cfg.get("swap_pairwise", True):
        deviations.append("PROTOCOL_SHORTCUT: bidirectional A/B+B/A swap disabled")
    if not protocol_cfg.get("independent_aspect_forks", True):
        deviations.append("PROTOCOL_SHORTCUT: independent aspect forks disabled")
    if not protocol_cfg.get("noise_scaling", True):
        deviations.append("PROTOCOL_SHORTCUT: Arbuzov venue noise scaling disabled")
    model_info = classify_evaluator_model(protocol_cfg.get("model"))
    if model_info["blocked"]:
        deviations.append(f"WEAK_EVALUATOR: {model_info['reason']}")

    canonical = json.dumps(protocol_cfg, sort_keys=True, separators=(",", ":"))
    receipt_sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return {
        "standard_compliant": len(deviations) == 0,
        "deviations": deviations,
        "evaluator_gate": model_info,
        "receipt_sha256": receipt_sha,
    }


# ---------------------------------------------------------------------------
# 6. Pure-Stdlib Bayesian Prior-Odds + Arbuzov Oracle Merit Calibration
# ---------------------------------------------------------------------------

POSITIONING_TIERS = (
    ("reject", "Reject", float("-inf")),
    ("borderline_reject", "Borderline Reject", -0.45),
    ("borderline_accept", "Borderline Accept", 0.20),
    ("accept", "Accept", 0.90),
    ("strong_accept", "Strong Accept", 1.40),
)

# Frozen monotone feature weights (P-Accept v1/v2 ICLR calibration proportions)
MONOTONE_WEIGHTS = {
    "r_overall": 0.95,
    "r_novelty": 1.10,
    "r_methodology": 0.55,
    "r_experiments": 0.85,
    "r_clarity": 0.35,
    "r_veto_resistance": 0.70,
    "pl_margin": 0.45,
    "pw_margin_mean": 0.50,
}


def oracle_merit_probability(
    p_conf: float,
    venue_accept_rate: float,
    *,
    venue_noise_ratio: float | None = None,
    venue_n_reviewers: float | None = None,
    ai_noise_var: float = 0.80,
) -> float:
    p_c = min(max(float(p_conf), 1e-6), 1.0 - 1e-6)
    pi_v = min(max(float(venue_accept_rate), 1e-4), 1.0 - 1e-4)
    if venue_noise_ratio is None or venue_n_reviewers is None:
        return p_c
    comm_var = max(0.0, float(venue_noise_ratio)) / max(float(venue_n_reviewers), 1.0)
    if comm_var <= 1e-9:
        return p_c
    sig2 = max(1e-4, float(ai_noise_var))
    post_var = sig2 / (1.0 + sig2)
    tau_star = norm_ppf(1.0 - pi_v)
    tau_conf = tau_star * math.sqrt(1.0 + comm_var)
    z_conf = norm_ppf(p_c)
    mu_post = tau_conf + z_conf * math.sqrt(post_var + comm_var)
    z_orac = (mu_post - tau_star) / math.sqrt(post_var)
    return min(max(norm_cdf(z_orac), 1e-5), 1.0 - 1e-5)


def calibrate_peer_anchored_p_accept(
    features: dict[str, float],
    *,
    venue: str = "ICLR",
    accept_rate: float | None = None,
    forward_year: bool = True,
    fatal_flaw_severity: str = "none",
    champion_strength: str = "moderate",
    stage2_accepted_score: float | None = None,
) -> dict[str, Any]:
    """Compute calibrated conference & Oracle-deattenuated P(Accept) + 5-tier positioning."""
    v_meta = VENUES.get(venue.upper(), {"accept_rate": 0.25, "noise_ratio_v": 2.73, "n_reviewers": 3.80})
    pi_v = float(accept_rate if accept_rate is not None else v_meta["accept_rate"])
    v_ratio = float(v_meta["noise_ratio_v"])
    m_rev = float(v_meta["n_reviewers"])

    # Centered rank percentiles in [-0.5, +0.5] + signed PL/pairwise margins
    raw_llr = 0.0
    for k, w in MONOTONE_WEIGHTS.items():
        if k in features:
            val = float(features[k])
            centered = (val - 0.5) if k.startswith("r_") else val
            raw_llr += w * centered

    # Forward-year recency-drift penalty (-0.45 when comparing Year T draft to Year T-1 peers)
    if forward_year:
        raw_llr -= 0.45

    # Arbuzov et al. (2026) venue review-noise scaling gamma_v relative to ICLR 2023 (v=2.73, m=3.8)
    ai_var = 0.80
    gamma_v = math.sqrt((ai_var + 2.73 / 3.8) / (ai_var + v_ratio / max(m_rev, 1.0)))
    scaled_llr = raw_llr * gamma_v

    p_conf = _expit(_logit(pi_v) + scaled_llr)
    p_oracle = oracle_merit_probability(p_conf, pi_v, venue_noise_ratio=v_ratio, venue_n_reviewers=m_rev, ai_noise_var=ai_var)

    tier_idx = 0
    for idx, (_key, _lbl, min_llr) in enumerate(POSITIONING_TIERS):
        if scaled_llr >= min_llr:
            tier_idx = idx

    veto_capped = False
    sev = fatal_flaw_severity.strip().lower()
    champ = champion_strength.strip().lower()
    if "fatal" in sev and tier_idx > 2:
        tier_idx = 2
        veto_capped = True
    elif "major" in sev and champ in {"none", "weak"} and tier_idx > 3:
        tier_idx = 3
        veto_capped = True

    stage2_capped = False
    if stage2_accepted_score is not None and tier_idx >= 4 and float(stage2_accepted_score) <= 0.50:
        tier_idx = 3
        stage2_capped = True

    t_key, t_label, _ = POSITIONING_TIERS[tier_idx]
    return {
        "venue": venue.upper(),
        "venue_accept_rate": round(pi_v, 4),
        "gamma_v": round(gamma_v, 4),
        "llr_vs_prior": round(scaled_llr, 4),
        "p_accept_single_shot": round(p_conf, 4),
        "p_accept_oracle": round(p_oracle, 4),
        "tier_key": t_key,
        "tier_label": t_label,
        "tier_index": tier_idx,
        "veto_capped": veto_capped,
        "stage2_capped": stage2_capped,
    }


# ---------------------------------------------------------------------------
# 7. Truth-Locked Paper-Compiler Iteration Guard (Anti-Goodhart Gate)
# ---------------------------------------------------------------------------

_OVERCLAIM_RE = re.compile(
    r"(?i)\b(?:outperforms?\s+all\s+(?:existing|prior|known)|proves?\s+conclusively|"
    r"solves?\s+completely|universally\s+optimal|eliminates?\s+all\s+(?:errors|failures|hallucinations)|"
    r"100%\s+guaranteed\s+acceptance)\b"
)
_CITE_KEYS_RE = re.compile(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}")


def _extract_cite_set(tex: str) -> set[str]:
    keys: set[str] = set()
    for m in _CITE_KEYS_RE.finditer(tex or ""):
        for k in m.group(1).split(","):
            ks = k.strip()
            if ks:
                keys.add(ks)
    return keys


def audit_paper_compiler_step(
    prev_tex: str,
    next_tex: str,
    *,
    prev_p_accept: float,
    next_p_accept: float,
    valid_bib_keys: set[str] | None = None,
    frozen_anchors: list[str] | None = None,
    protocol_cfg: dict[str, Any] | None = None,
    peer_tier_entries: list[dict[str, Any]] | None = None,
    max_edit_ratio: float = 0.45,
) -> dict[str, Any]:
    """Truth-Locked Gate for iterative P(Accept) climbing (blocks Goodharting & reverts regressions)."""
    violations: list[dict[str, str]] = []

    # 1. ESVR + G8 numeric & citation anchor lock via PaperJury guardrail
    esvr = audit_bounded_patch(
        prev_tex,
        next_tex,
        frozen_anchors=frozen_anchors,
        max_edit_ratio=max_edit_ratio,
    )
    for v in esvr["violations"]:
        if v.get("code") in {"FROZEN_NUMBER_DRIFT", "FROZEN_CORE_ANCHOR_BROKEN", "EDIT_CAP_EXCEEDED"}:
            violations.append({"code": v["code"], "message": str(v.get("message") or v.get("detail") or v)})

    # 2. Citation integrity: cannot drop existing citations or inject unknown/hallucinated BibTeX keys
    prev_cites = _extract_cite_set(prev_tex)
    next_cites = _extract_cite_set(next_tex)
    dropped = sorted(prev_cites - next_cites)
    if dropped:
        violations.append({"code": "CITATION_DROPPED_IN_CLIMB", "message": f"Dropped verified citations: {dropped}"})
    if valid_bib_keys is not None:
        hallucinated = sorted(k for k in next_cites if k not in valid_bib_keys)
        if hallucinated:
            violations.append({"code": "HALLUCINATED_CITATION_IN_CLIMB", "message": f"Unverified BibTeX keys injected: {hallucinated}"})

    # 3. Overclaim / hype escalation guard (newly introduced universal claims to game reviewer)
    prev_over = set(m.group(0).lower() for m in _OVERCLAIM_RE.finditer(prev_tex or ""))
    next_over = set(m.group(0).lower() for m in _OVERCLAIM_RE.finditer(next_tex or ""))
    new_over = sorted(next_over - prev_over)
    if new_over:
        violations.append({"code": "OVERCLAIM_ESCALATION", "message": f"Introduced universal overclaims to game review: {new_over}"})

    # 4. Protocol compliance & weak-evaluator lock
    receipt = None
    if protocol_cfg is not None:
        receipt = verify_protocol_compliance(protocol_cfg)
        if not receipt["standard_compliant"]:
            violations.append({"code": "PROTOCOL_NONSTANDARD", "message": "; ".join(receipt["deviations"])})

    # 5. Runtime Somers' D peer-tier sanity check
    sanity = None
    if peer_tier_entries is not None:
        sanity = compute_peer_tier_sanity(peer_tier_entries)
        if not sanity["passed"]:
            violations.append({
                "code": "SANITY_HALT",
                "message": f"Evaluator peer-tier concordance collapsed (C={sanity['concordance']}, Somers' D={sanity['somers_d']})",
            })

    # 6. Monotonic rollback check on calibrated P(Accept)
    delta_p = round(float(next_p_accept) - float(prev_p_accept), 4)
    if delta_p < -0.005:
        violations.append({"code": "P_ACCEPT_REGRESSION", "message": f"Calibrated P(Accept) regressed by {delta_p:+.4f}"})

    decision = "COMMIT_STEP" if not violations else "REVERT_STEP"
    return {
        "decision": decision,
        "passed": len(violations) == 0,
        "delta_p_accept": delta_p,
        "violations": violations,
        "protocol_receipt": receipt,
        "tier_sanity": sanity,
    }


# ---------------------------------------------------------------------------
# 8. CLI Entrypoint (`./veriloop accept-cal`)
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop Truth-Locked Peer-Anchored Acceptance Calibrator (P-Accept + G8/ESVR)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_bl = sub.add_parser("blind", help="Sanitize manuscript for zero-leak blind peer comparison")
    p_bl.add_argument("input", help="Input text/markdown/tex file")
    p_bl.add_argument("--out", default=None)

    p_san = sub.add_parser("sanity", help="Pre-flight model gate + runtime Somers' D peer-tier sanity check")
    p_san.add_argument("--model", required=True)
    p_san.add_argument("--peers-json", default=None)

    p_cal = sub.add_parser("calibrate", help="Compute Bayesian prior-odds + Arbuzov Oracle P(Accept)")
    p_cal.add_argument("--features-json", required=True)
    p_cal.add_argument("--venue", default="ICLR")
    p_cal.add_argument("--accept-rate", type=float, default=None)
    p_cal.add_argument("--same-year", action="store_true")

    p_step = sub.add_parser("guard-step", help="Truth-lock a P(Accept) Paper-Compiler revision round (anti-Goodhart)")
    p_step.add_argument("--prev", required=True)
    p_step.add_argument("--next", required=True)
    p_step.add_argument("--prev-p", type=float, required=True)
    p_step.add_argument("--next-p", type=float, required=True)
    p_step.add_argument("--anchors", nargs="*", default=[])

    args = ap.parse_args(argv)
    if args.cmd == "blind":
        res = sanitize_for_blind_review(Path(args.input).read_text(encoding="utf-8"))
        if args.out:
            Path(args.out).write_text(res["sanitized_text"], encoding="utf-8")
        print(json.dumps({k: v for k, v in res.items() if k != "sanitized_text"}, indent=2))
        return 0 if res["leakage_audit"]["passed"] else 1

    if args.cmd == "sanity":
        m_info = classify_evaluator_model(args.model)
        peers = json.loads(Path(args.peers_json).read_text(encoding="utf-8")) if args.peers_json else []
        s_info = compute_peer_tier_sanity(peers) if peers else None
        out = {"model_gate": m_info, "peer_tier_sanity": s_info}
        print(json.dumps(out, indent=2))
        ok = (not m_info["blocked"]) and (s_info is None or s_info["passed"])
        return 0 if ok else 1

    if args.cmd == "calibrate":
        feats = json.loads(Path(args.features_json).read_text(encoding="utf-8"))
        res = calibrate_peer_anchored_p_accept(
            feats, venue=args.venue, accept_rate=args.accept_rate, forward_year=not args.same_year
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "guard-step":
        res = audit_paper_compiler_step(
            Path(args.prev).read_text(encoding="utf-8"),
            Path(args.next).read_text(encoding="utf-8"),
            prev_p_accept=args.prev_p,
            next_p_accept=args.next_p,
            frozen_anchors=args.anchors,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
