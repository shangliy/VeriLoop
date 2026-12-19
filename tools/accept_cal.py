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
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.paper_jury import audit_bounded_patch  # noqa: E402
from tools.tex_utils import read_manuscript_text  # noqa: E402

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
    "VLDB": {"accept_rate": 0.210, "noise_ratio_v": 2.20, "n_reviewers": 4.50, "domain": "systems_databases"},
    "SIGIR": {"accept_rate": 0.200, "noise_ratio_v": 2.40, "n_reviewers": 4.00, "domain": "information_retrieval"},
    "WSDM": {"accept_rate": 0.185, "noise_ratio_v": 2.40, "n_reviewers": 4.00, "domain": "information_retrieval"},
    "RECSYS": {"accept_rate": 0.215, "noise_ratio_v": 2.40, "n_reviewers": 4.00, "domain": "recommender_systems"},
    "WWW": {"accept_rate": 0.200, "noise_ratio_v": 2.50, "n_reviewers": 4.00, "domain": "web_ir"},
    "THEWEBCONF": {"accept_rate": 0.200, "noise_ratio_v": 2.50, "n_reviewers": 4.00, "domain": "web_ir"},
    "KDD": {"accept_rate": 0.200, "noise_ratio_v": 2.50, "n_reviewers": 4.00, "domain": "data_mining"},
    "EMNLP": {"accept_rate": 0.220, "noise_ratio_v": 2.70, "n_reviewers": 3.50, "domain": "nlp"},
    "NAACL": {"accept_rate": 0.225, "noise_ratio_v": 2.70, "n_reviewers": 3.50, "domain": "nlp"},
    "AAAI": {"accept_rate": 0.235, "noise_ratio_v": 2.80, "n_reviewers": 3.50, "domain": "ai"},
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
        r"\b(?:ICLR|NeurIPS|NIPS|ICML|ISCA|ASPLOS|MICRO|HPCA|CVPR|ECCV|ICCV|ACL|EMNLP|NAACL|COLM|"
        r"SIGIR|WSDM|RecSys|WWW|TheWebConf|CIKM|ECIR|"
        r"OSDI|SOSP|NSDI|USENIX|SIGMOD|VLDB|DAC|ISSCC|ICCAD|DATE|CHI|CCS|NDSS|AAAI|IJCAI|KDD|MICCAI|ICSE|FSE|PLDI|POPL)\b"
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
    raw_text = text or ""
    source_sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()[:16]
    m_term = _TERMINAL_SEC_RE.search(raw_text)
    body = raw_text[: m_term.start()] if m_term else raw_text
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
        "source_sha256": source_sha,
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
    if ("fatal" in sev or "critical" in sev) and tier_idx > 2:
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
    out: dict[str, Any] = {
        "venue": venue.upper(),
        "venue_accept_rate": round(pi_v, 4),
        "gamma_v": round(gamma_v, 4),
        "llr_vs_prior": round(scaled_llr, 4),
        "p_accept_single_shot": round(p_conf, 4),
        "p_accept_oracle": round(p_oracle, 4),
        "tier_key": t_key,
        "tier_label": t_label,
        "tier_index": tier_idx,
        "fatal_flaw_severity": sev,
        "champion_strength": champ,
        "veto_capped": veto_capped,
        "stage2_capped": stage2_capped,
    }
    if isinstance(features, dict) and features.get("source_sha256"):
        out["source_sha256"] = str(features["source_sha256"])
    if isinstance(features, dict) and features.get("blind_content_sha256"):
        out["blind_content_sha256"] = str(features["blind_content_sha256"])
    for meta_key in (
        "prompt_version",
        "prompt_sha256",
        "visual_pages_inspected",
        "visual_pages_count",
        "pdf_pages_sha256",
        "cyclic_consistency",
        "n_evaluators",
        "n_distinct_models",
        "evaluator_models",
        "inter_panel_spread",
        "peer_pool_size",
    ):
        if isinstance(features, dict) and features.get(meta_key) is not None:
            out[meta_key] = features[meta_key]
    return out


# ---------------------------------------------------------------------------
# 6b. Version-Locked Neutral Blind-Review Packet & Multi-Model Consensus Merge
# ---------------------------------------------------------------------------

BLIND_REVIEW_PROMPT_VERSION = "veriloop-blind-v1.0"

CANONICAL_BLIND_PROMPT_TEMPLATE = """You are an independent, zero-leak {venue} Program Committee Review Panel (3 reviewers: R1 Methods & Theory, R2 Experiments & Statistics, R3 Systems, Visuals & Reproducibility + 1 Senior Area Chair) evaluating an anonymous full-paper submission.

### STRICT ISOLATION & VERSION-LOCKED INTEGRITY RULES
- Prompt Version: {prompt_version} (sha256={prompt_sha256})
- Target Venue: {venue} (historical acceptance rate: {accept_rate_pct:.1f}%)
- Manuscript Source SHA-256: {source_sha256} | Blind Content SHA-256: {blind_content_sha256}
- You may ONLY read files inside the isolated blind packet directory:
  `{packet_dir}`
  Specifically `blind_manuscript.tex` and ALL rendered PDF pages (`page-01.png` .. `page-{pdf_page_count:02d}.png`; pdf_pages_sha256={pdf_pages_sha256}).
- {peer_pool_clause}
- DO NOT access any files, logs, scripts, or prior reviews outside `{packet_dir}`.
- You MUST visually inspect ALL rendered PDF pages (`page-01.png` .. `page-{pdf_page_count:02d}.png`) for figure/label collisions, legend overlap, table bolding errors, clipped text, and page-limit compliance.

### NEUTRAL CALIBRATION RUBRIC (FIXED — DO NOT DRIFT TONE)
Score objectively like a calibrated {venue} PC panel: NEITHER lenient/sycophantic NOR artificially hostile. Give credit for genuine strengths, transparency, and ablations, while strictly penalizing verified methodological confounders, data-vs-claim mismatches, and real visual/table errors.

Use `r_*` percentile scores in `[0.0, 1.0]` strictly aligned to this canonical scale:
- `0.30–0.44`: Clear Reject (fatal/unfixable flaw or weak contribution)
- `0.45–0.54`: Borderline Reject (substantive weaknesses outweigh strengths; below ~{accept_rate_pct:.0f}% bar)
- `0.55–0.63`: Borderline Accept (competitive strengths vs notable weaknesses; near accept boundary)
- `0.64–0.76`: Accept (solid contribution, rigorous evidence, clean visuals, no major veto)
- `0.77–0.92`: Strong Accept (top ~5–10% submission, clear champion, high veto resistance)

Severity rules:
- `fatal_flaw_severity` in `{{"none", "minor", "major", "critical", "fatal"}}`:
  - `"fatal"`/`"critical"`: broken core claim, invalid methodology, or fabricated/contradictory evidence.
  - `"major"`: unresolved substantive experimental confounder, severe metric regression contradicting a central claim, or major unfixed visual/table error that credibly blocks acceptance.
  - `"minor"`/`"none"`: well-scoped limitations that do not overturn headline claims.
- `champion_strength` in `{{"none", "weak", "moderate", "strong"}}`.
- `pl_margin` and `pw_margin_mean` in `[-1.5, +1.5]` (`0.0` = average {venue} submission; `+0.5..+1.0` = clearly above bar; `-0.5` = clearly below bar).
- `stage2_accepted_score` in `[0.0, 1.0]` (standing among accepted papers if accepted).

### MANDATORY CYCLIC-PERMUTATION POSITION-BIAS AUDIT
Evaluate the paper's disposition across 4 cyclic shifts of `[A=Reject, B=Borderline_Reject, C=Borderline_Accept, D=Accept]`:
- Shift 0: `(A, B, C, D)` -> 0-based slot index
- Shift 1: `(B, C, D, A)` -> 0-based slot index
- Shift 2: `(C, D, A, B)` -> 0-based slot index
- Shift 3: `(D, A, B, C)` -> 0-based slot index

### REQUIRED OUTPUT FORMAT
Return a single valid JSON object inside a ```json ... ``` fenced block with EXACTLY these top-level keys:
1. `"evaluator_model"`: string identifying the exact model executing this review.
2. `"prompt_version"`: `"{prompt_version}"`
3. `"prompt_sha256"`: `"{prompt_sha256}"`
4. `"source_sha256"`: `"{source_sha256}"`
5. `"blind_content_sha256"`: `"{blind_content_sha256}"`
6. `"pdf_pages_sha256"`: `"{pdf_pages_sha256}"`
7. `"visual_pages_inspected"`: boolean (`true` ONLY if you visually inspected every rendered page PNG).
8. `"visual_pages_count"`: integer (`{pdf_page_count}`).
9. `"cyclic_shift_picks"`: 4-element list of ints `[i0, i1, i2, i3]` in `0..3`.
10. `"features"`: object with keys `r_overall`, `r_novelty`, `r_methodology`, `r_experiments`, `r_clarity`, `r_veto_resistance`, `pl_margin`, `pw_margin_mean`, `fatal_flaw_severity`, `champion_strength`, `stage2_accepted_score`.
11. `"critiques"`: list of grounded objects, each with `id`, `severity` (`"fatal"|"major"|"minor"|"nit"`), `reviewer` (`"R1"|"R2"|"R3"|"SAC"`), `location`, `quote` (exact verbatim substring from `blind_manuscript.tex` or visual description of `page-XX.png`), `comment`, `fix_feasibility` (`"text_only"|"needs_new_experiment"|"structural_limit"`).
12. `"panel_summary"`: dict with keys `"R1"`, `"R2"`, `"R3"`, `"SAC_verdict"`.
"""

CANONICAL_BLIND_PROMPT_SHA256 = hashlib.sha256(
    CANONICAL_BLIND_PROMPT_TEMPLATE.encode("utf-8")
).hexdigest()[:16]

_SEV_ORDER = {"none": 0, "minor": 1, "major": 2, "critical": 3, "fatal": 4}
_SEV_BY_RANK = {v: k for k, v in _SEV_ORDER.items()}
_CHAMP_ORDER = {"none": 0, "weak": 1, "moderate": 2, "strong": 3}
_CHAMP_BY_RANK = {v: k for k, v in _CHAMP_ORDER.items()}


def _compute_cyclic_consistency_from_picks(picks: list[int], n_options: int = 4) -> float:
    if not picks or len(picks) != n_options:
        return 0.0
    canon = [(int(slot) + shift) % n_options for shift, slot in enumerate(picks)]
    modal = max(canon.count(x) for x in set(canon))
    return round(modal / float(n_options), 4)


def build_blind_review_packet(
    *,
    tex_path: Path,
    out_dir: Path,
    venue: str = "SIGIR",
    pdf_path: Path | None = None,
    peer_pool_dir: Path | None = None,
    dpi: int = 140,
    allow_no_pdf: bool = False,
) -> dict[str, Any]:
    """Build a zero-leak blind review packet with rendered PDF pages and a SHA-256-locked neutral prompt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    res = sanitize_for_blind_review(read_manuscript_text(tex_path))
    if not res["leakage_audit"]["passed"]:
        raise ValueError(f"Zero-leak blinding failed with {res['leakage_audit']['leak_count']} leak(s).")

    blind_tex = out_dir / "blind_manuscript.tex"
    blind_tex.write_text(res["sanitized_text"], encoding="utf-8")

    # Render compiled PDF pages so visual QA is mandatory in every blind review
    page_files: list[Path] = []
    pdf_pages_sha = "none"
    if pdf_path is not None:
        if not pdf_path.is_file():
            raise FileNotFoundError(f"Compiled PDF not found: {pdf_path}")
        shutil.copy2(pdf_path, out_dir / "manuscript.pdf")
        for old_png in out_dir.glob("page-*.png"):
            old_png.unlink()
        if shutil.which("pdftoppm"):
            proc = subprocess.run(
                ["pdftoppm", "-png", "-r", str(dpi), str(pdf_path), str(out_dir / "page")],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"pdftoppm failed (rc={proc.returncode}): {proc.stderr.strip()}")
            page_files = sorted(out_dir.glob("page-*.png"))
        else:
            raise RuntimeError("pdftoppm is required to render mandatory PDF visual audit pages.")
        h = hashlib.sha256()
        for pf in page_files:
            h.update(pf.name.encode("utf-8"))
            h.update(hashlib.sha256(pf.read_bytes()).digest())
        pdf_pages_sha = h.hexdigest()[:16]
    elif not allow_no_pdf:
        raise ValueError("--pdf is required for blind review packets (pass allow_no_pdf=True only in text-only tests).")

    # Optional anonymized peer-pool papers for pairwise peer-anchored comparison
    peer_files: list[str] = []
    if peer_pool_dir is not None and peer_pool_dir.is_dir():
        dest_peers = out_dir / "peer_pool"
        dest_peers.mkdir(parents=True, exist_ok=True)
        for idx, pf in enumerate(sorted(peer_pool_dir.glob("*")), start=1):
            if pf.is_file() and pf.suffix.lower() in {".txt", ".md", ".tex", ".pdf"}:
                anon_name = f"peer_{idx:02d}{pf.suffix.lower()}"
                shutil.copy2(pf, dest_peers / anon_name)
                peer_files.append(anon_name)

    peer_clause = (
        f"Peer-Pool Comparison: `{out_dir / 'peer_pool'}` contains {len(peer_files)} anonymized {venue} peer papers "
        f"({', '.join(peer_files[:5])}{'...' if len(peer_files) > 5 else ''}); perform bidirectional A/B pairwise comparisons "
        f"against these peers to ground `r_*`, `pl_margin`, and `pw_margin_mean`."
        if peer_files
        else "Peer-Pool Comparison: No external peer pool supplied; anchor strictly to the canonical rubric below and report honest margins."
    )

    v_meta = VENUES.get(venue.upper(), {"accept_rate": 0.25})
    accept_pct = float(v_meta["accept_rate"]) * 100.0
    rendered_prompt = CANONICAL_BLIND_PROMPT_TEMPLATE.format(
        venue=venue.upper(),
        prompt_version=BLIND_REVIEW_PROMPT_VERSION,
        prompt_sha256=CANONICAL_BLIND_PROMPT_SHA256,
        accept_rate_pct=accept_pct,
        source_sha256=res["source_sha256"],
        blind_content_sha256=res["content_sha256"],
        packet_dir=str(out_dir.resolve()),
        pdf_page_count=len(page_files),
        pdf_pages_sha256=pdf_pages_sha,
        peer_pool_clause=peer_clause,
    )
    prompt_path = out_dir / "locked_prompt.txt"
    prompt_path.write_text(rendered_prompt, encoding="utf-8")

    manifest = {
        "venue": venue.upper(),
        "prompt_version": BLIND_REVIEW_PROMPT_VERSION,
        "prompt_sha256": CANONICAL_BLIND_PROMPT_SHA256,
        "source_sha256": res["source_sha256"],
        "blind_content_sha256": res["content_sha256"],
        "leakage_audit": res["leakage_audit"],
        "pdf_page_count": len(page_files),
        "pdf_pages_sha256": pdf_pages_sha,
        "peer_pool_size": len(peer_files),
        "packet_dir": str(out_dir.resolve()),
        "locked_prompt_path": str(prompt_path.resolve()),
    }
    (out_dir / "packet_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def merge_blind_panel_reviews(
    panel_reviews: list[dict[str, Any]],
    *,
    venue: str = "SIGIR",
    accept_rate: float | None = None,
    forward_year: bool = True,
    max_r_spread: float = 0.15,
    require_locked_prompt: bool = True,
    require_visual_audit: bool = True,
) -> dict[str, Any]:
    """Merge 1+ independent version-locked blind reviews into a consensus calibrated receipt + jury ledger."""
    if not panel_reviews:
        raise ValueError("At least one panel review JSON is required.")

    errors: list[str] = []
    source_shas = {str(r.get("source_sha256") or r.get("features", {}).get("source_sha256") or "").strip() for r in panel_reviews}
    source_shas.discard("")
    if len(source_shas) != 1:
        errors.append(f"SOURCE_SHA256_MISMATCH: panelists disagree on source_sha256: {sorted(source_shas)}")
    source_sha = next(iter(source_shas)) if len(source_shas) == 1 else ""

    blind_shas = {str(r.get("blind_content_sha256") or r.get("features", {}).get("blind_content_sha256") or "").strip() for r in panel_reviews}
    blind_shas.discard("")
    blind_sha = next(iter(blind_shas)) if len(blind_shas) == 1 else ""

    pdf_shas = {str(r.get("pdf_pages_sha256") or "").strip() for r in panel_reviews}
    pdf_shas.discard("")
    pdf_shas.discard("none")
    pdf_pages_sha = next(iter(pdf_shas)) if len(pdf_shas) == 1 else (None if not pdf_shas else "MISMATCH")
    if pdf_pages_sha == "MISMATCH":
        errors.append(f"PDF_PAGES_SHA256_MISMATCH: {sorted(pdf_shas)}")

    for idx, r in enumerate(panel_reviews):
        psha = str(r.get("prompt_sha256") or "").strip()
        if require_locked_prompt and psha != CANONICAL_BLIND_PROMPT_SHA256:
            errors.append(
                f"BLIND_PROMPT_DRIFT: panelist[{idx}] prompt_sha256={psha!r} != canonical {CANONICAL_BLIND_PROMPT_SHA256!r}"
            )
        if require_visual_audit and r.get("visual_pages_inspected") is not True:
            errors.append(f"MISSING_VISUAL_PAGE_AUDIT: panelist[{idx}] did not verify visual PDF pages.")

    if errors:
        raise ValueError("; ".join(errors))

    numeric_keys = (
        "r_overall",
        "r_novelty",
        "r_methodology",
        "r_experiments",
        "r_clarity",
        "r_veto_resistance",
        "pl_margin",
        "pw_margin_mean",
        "stage2_accepted_score",
    )
    merged_feats: dict[str, Any] = {}
    dim_spreads: dict[str, float] = {}
    for k in numeric_keys:
        vals = [
            float(r["features"][k])
            for r in panel_reviews
            if isinstance(r.get("features"), dict) and r["features"].get(k) is not None
        ]
        if vals:
            merged_feats[k] = round(sum(vals) / len(vals), 4)
            dim_spreads[k] = round(max(vals) - min(vals), 4)

    r_overall_spread = dim_spreads.get("r_overall", 0.0)
    max_r_dim_spread = max((dim_spreads.get(k, 0.0) for k in numeric_keys if k.startswith("r_")), default=0.0)

    # Conservative consensus on severity & champion strength
    sev_ranks = [
        _SEV_ORDER.get(str(r.get("features", {}).get("fatal_flaw_severity", "none")).strip().lower(), 0)
        for r in panel_reviews
    ]
    champ_ranks = [
        _CHAMP_ORDER.get(str(r.get("features", {}).get("champion_strength", "moderate")).strip().lower(), 2)
        for r in panel_reviews
    ]
    # Fail-safe: take ceiling of mean severity (so if one of 2 evaluators flags 'major' and the other 'minor',
    # surface 'major' rather than hiding it); take floor of mean champion strength.
    consensus_sev = _SEV_BY_RANK[min(4, math.ceil(sum(sev_ranks) / len(sev_ranks)))]
    consensus_champ = _CHAMP_BY_RANK[max(0, math.floor(sum(champ_ranks) / len(champ_ranks)))]

    cyc_vals: list[float] = []
    for r in panel_reviews:
        if isinstance(r.get("cyclic_shift_picks"), list) and len(r["cyclic_shift_picks"]) == 4:
            cyc_vals.append(_compute_cyclic_consistency_from_picks(r["cyclic_shift_picks"], 4))
        elif r.get("cyclic_consistency") is not None:
            cyc_vals.append(float(r["cyclic_consistency"]))
        elif isinstance(r.get("features"), dict) and r["features"].get("cyclic_consistency") is not None:
            cyc_vals.append(float(r["features"]["cyclic_consistency"]))
    min_cyc = round(min(cyc_vals), 4) if cyc_vals else None

    models = [str(r.get("evaluator_model") or f"panelist_{i+1}").strip() for i, r in enumerate(panel_reviews)]
    distinct_models = sorted(set(models))

    merged_feats.update({
        "source_sha256": source_sha,
        "blind_content_sha256": blind_sha or None,
        "prompt_version": BLIND_REVIEW_PROMPT_VERSION,
        "prompt_sha256": CANONICAL_BLIND_PROMPT_SHA256,
        "visual_pages_inspected": all(r.get("visual_pages_inspected") is True for r in panel_reviews),
        "visual_pages_count": max((int(r.get("visual_pages_count") or 0) for r in panel_reviews), default=0),
        "pdf_pages_sha256": pdf_pages_sha,
        "cyclic_consistency": min_cyc,
        "n_evaluators": len(panel_reviews),
        "n_distinct_models": len(distinct_models),
        "evaluator_models": models,
        "inter_panel_spread": {
            "r_overall_spread": r_overall_spread,
            "max_r_dim_spread": max_r_dim_spread,
            "high_variance_warning": r_overall_spread > max_r_spread,
            "threshold": max_r_spread,
            "per_dim": dim_spreads,
        },
        "peer_pool_size": max((int(r.get("peer_pool_size") or 0) for r in panel_reviews), default=0),
    })

    cal = calibrate_peer_anchored_p_accept(
        merged_feats,
        venue=venue,
        accept_rate=accept_rate,
        forward_year=forward_year,
        fatal_flaw_severity=consensus_sev,
        champion_strength=consensus_champ,
        stage2_accepted_score=merged_feats.get("stage2_accepted_score"),
    )

    # Merge grounded critiques into a deduplicated PaperJury ledger
    merged_items: list[dict[str, Any]] = []
    for p_idx, r in enumerate(panel_reviews):
        m_name = models[p_idx]
        for c in (r.get("critiques") or []):
            if not isinstance(c, dict):
                continue
            item = dict(c)
            item["id"] = f"P{p_idx+1}-{item.get('id', f'C{len(merged_items)+1}')}"
            item["evaluator_model"] = m_name
            item.setdefault("status", "open")
            merged_items.append(item)

    jury_ledger = {
        "manuscript_source_sha256": source_sha,
        "prompt_version": BLIND_REVIEW_PROMPT_VERSION,
        "prompt_sha256": CANONICAL_BLIND_PROMPT_SHA256,
        "evaluator_models": models,
        "items": merged_items,
    }
    return {
        "calibration": cal,
        "merged_features": merged_feats,
        "jury_ledger": jury_ledger,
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


def _parse_bib_keys(bib_path: Path) -> set[str]:
    raw = bib_path.read_text(encoding="utf-8", errors="ignore")
    return {m.group(1).strip() for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", raw)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop Truth-Locked Peer-Anchored Acceptance Calibrator (P-Accept + G8/ESVR)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_bl = sub.add_parser("blind", help="Sanitize manuscript for zero-leak blind peer comparison (auto-expands \\input)")
    p_bl.add_argument("input", help="Input text/markdown/tex file")
    p_bl.add_argument("--out", default=None)
    p_bl.add_argument("--out-meta", default=None, help="Optional JSON path to save blind metadata + source_sha256")

    p_pkt = sub.add_parser("packet", help="Build zero-leak blind review packet (rendered PDF pages + version-locked neutral prompt)")
    p_pkt.add_argument("--tex", required=True, help="Main manuscript .tex or .md file")
    p_pkt.add_argument("--pdf", default=None, help="Compiled PDF for mandatory visual page rendering")
    p_pkt.add_argument("--venue", default="SIGIR", help="Target conference venue (e.g. SIGIR, ICLR, NEURIPS)")
    p_pkt.add_argument("--peer-pool", default=None, help="Optional directory of real peer papers for A/B comparison")
    p_pkt.add_argument("--dpi", type=int, default=140)
    p_pkt.add_argument("--allow-no-pdf", action="store_true", help="Allow text-only packet (testing only)")
    p_pkt.add_argument("--out-dir", required=True, help="Output directory for isolated blind review packet")

    p_mrg = sub.add_parser("merge-panel", help="Merge 1+ version-locked blind reviews (dual-model consensus + variance check)")
    p_mrg.add_argument("--inputs", nargs="+", required=True, help="Panelist review JSON files")
    p_mrg.add_argument("--venue", default="SIGIR")
    p_mrg.add_argument("--accept-rate", type=float, default=None)
    p_mrg.add_argument("--same-year", action="store_true")
    p_mrg.add_argument("--max-r-spread", type=float, default=0.15)
    p_mrg.add_argument("--allow-unlocked-prompt", action="store_true")
    p_mrg.add_argument("--allow-no-visual-audit", action="store_true")
    p_mrg.add_argument("--out", required=True, help="Output merged calibration JSON path")
    p_mrg.add_argument("--out-jury", default=None, help="Optional output merged PaperJury ledger JSON path")

    p_san = sub.add_parser("sanity", help="Pre-flight model gate + runtime Somers' D peer-tier sanity check")
    p_san.add_argument("--model", required=True)
    p_san.add_argument("--peers-json", default=None)

    p_cal = sub.add_parser("calibrate", help="Compute Bayesian prior-odds + Arbuzov Oracle P(Accept)")
    p_cal.add_argument("--features-json", required=True)
    p_cal.add_argument("--venue", default="ICLR")
    p_cal.add_argument("--accept-rate", type=float, default=None)
    p_cal.add_argument("--same-year", action="store_true")
    p_cal.add_argument("--fatal-flaw-severity", default=None, help="Override fatal_flaw_severity from features JSON")
    p_cal.add_argument("--champion-strength", default=None, help="Override champion_strength from features JSON")
    p_cal.add_argument("--stage2-score", type=float, default=None, help="Override stage2_accepted_score from features JSON")
    p_cal.add_argument("--out", default=None, help="Optional JSON path to save calibration output")

    p_step = sub.add_parser("guard-step", help="Truth-lock a P(Accept) Paper-Compiler revision round (anti-Goodhart)")
    p_step.add_argument("--prev", required=True)
    p_step.add_argument("--next", required=True)
    p_step.add_argument("--prev-p", type=float, required=True)
    p_step.add_argument("--next-p", type=float, required=True)
    p_step.add_argument("--anchors", nargs="*", default=[])
    p_step.add_argument("--bib", default=None, help="Optional .bib file to block hallucinated citations")
    p_step.add_argument("--protocol-json", default=None, help="Optional protocol config JSON for standard-compliance lock")
    p_step.add_argument("--peers-json", default=None, help="Optional peer-tier JSON for runtime Somers' D sanity lock")
    p_step.add_argument("--max-edit-ratio", type=float, default=0.45)

    args = ap.parse_args(argv)
    if args.cmd == "blind":
        res = sanitize_for_blind_review(read_manuscript_text(Path(args.input)))
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(res["sanitized_text"], encoding="utf-8")
        meta = {k: v for k, v in res.items() if k != "sanitized_text"}
        if args.out_meta:
            Path(args.out_meta).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_meta).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(meta, indent=2))
        return 0 if res["leakage_audit"]["passed"] else 1

    if args.cmd == "packet":
        manifest = build_blind_review_packet(
            tex_path=Path(args.tex),
            out_dir=Path(args.out_dir),
            venue=args.venue,
            pdf_path=Path(args.pdf) if args.pdf else None,
            peer_pool_dir=Path(args.peer_pool) if args.peer_pool else None,
            dpi=args.dpi,
            allow_no_pdf=args.allow_no_pdf,
        )
        print(json.dumps(manifest, indent=2))
        return 0

    if args.cmd == "merge-panel":
        reviews = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.inputs]
        merged = merge_blind_panel_reviews(
            reviews,
            venue=args.venue,
            accept_rate=args.accept_rate,
            forward_year=not args.same_year,
            max_r_spread=args.max_r_spread,
            require_locked_prompt=not args.allow_unlocked_prompt,
            require_visual_audit=not args.allow_no_visual_audit,
        )
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(merged["calibration"], indent=2) + "\n", encoding="utf-8")
        if args.out_jury:
            jp = Path(args.out_jury)
            jp.parent.mkdir(parents=True, exist_ok=True)
            jp.write_text(json.dumps(merged["jury_ledger"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(merged["calibration"], indent=2))
        return 0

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
        fatal_sev = args.fatal_flaw_severity if args.fatal_flaw_severity is not None else str(feats.get("fatal_flaw_severity", "none"))
        champ_str = args.champion_strength if args.champion_strength is not None else str(feats.get("champion_strength", "moderate"))
        s2_score = args.stage2_score if args.stage2_score is not None else feats.get("stage2_accepted_score")
        res = calibrate_peer_anchored_p_accept(
            feats,
            venue=args.venue,
            accept_rate=args.accept_rate,
            forward_year=not args.same_year,
            fatal_flaw_severity=fatal_sev,
            champion_strength=champ_str,
            stage2_accepted_score=float(s2_score) if s2_score is not None else None,
        )
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "guard-step":
        valid_bib = _parse_bib_keys(Path(args.bib)) if args.bib else None
        proto_cfg = json.loads(Path(args.protocol_json).read_text(encoding="utf-8")) if args.protocol_json else None
        peers_cfg = json.loads(Path(args.peers_json).read_text(encoding="utf-8")) if args.peers_json else None
        res = audit_paper_compiler_step(
            read_manuscript_text(Path(args.prev)),
            read_manuscript_text(Path(args.next)),
            prev_p_accept=args.prev_p,
            next_p_accept=args.next_p,
            valid_bib_keys=valid_bib,
            frozen_anchors=args.anchors,
            protocol_cfg=proto_cfg,
            peer_tier_entries=peers_cfg,
            max_edit_ratio=args.max_edit_ratio,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
