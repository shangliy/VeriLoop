"""Optional advisory screening. Never sets the source gate decision."""

import hashlib
import re
from pathlib import Path

from tools.source_audit import CAUSAL, DIRECTIONS, NEGATION, NUM

# Keep bare years, bracketed measurements, decimal ranges and confidence intervals.
AUTHOR = r"[A-Z][a-zA-Z'’-]+(?: et al\.| (?:and|&) [A-Z][a-zA-Z'’-]+)?"
YEAR = r"(?:19|20)\d\d[a-z]?"
CITATION = re.compile(
    rf"\({AUTHOR},?\s+{YEAR}(?:;\s*{AUTHOR},?\s+{YEAR})*\)"
    rf"|[A-Z][a-zA-Z’'-]+ (?:et al\.|(?:and|&) [A-Z][a-zA-Z’'-]+)\s+\({YEAR}\)"
    r"|\\(?:cite[pt]?|ref)\{[^{}\n]+\}"
    r"|\b(?:[Rr]efs?\.?|[Rr]eferences?)\s*\[\d+(?:\s*[,–-]\s*\d+)*\]"
)
# Require a bibliographic cue for unqualified bracketed numbers.
TRAILING = re.compile(
    r"\b(studies|literature|authors|previous work|reported previously)\s+\[[1-9]\d{0,2}\]",
    re.I,
)
WORD = re.compile(r"[a-z][a-z0-9-]{2,}", re.I)
STOP = set(
    "and are for the with from this that was were have has can had not without never failed than these there their which".split()
)
BOUNDARY = re.compile(
    r"(?<=[.!?])\s+(?=[A-Z0-9])|[;。！？；]|,\s+(?=(?:but|whereas|while)\b)", re.I
)


def prose(text):
    text = CITATION.sub(" ", text)
    return TRAILING.sub(r"\1", text)


def terms(text):
    return set(WORD.findall(text.lower())) - STOP


def focus(claim, source):
    """Use a local clause only for a single claim with a unique lexical anchor."""
    parts = [v.strip() for v in BOUNDARY.split(source) if v.strip()]
    if len(parts) < 2 or len([v for v in BOUNDARY.split(claim) if v.strip()]) > 1:
        return source
    words = terms(claim)
    ranked = sorted(((len(words & terms(s)), s) for s in parts), reverse=True)
    n, s = ranked[0]
    if n >= 2 and 2 * n >= len(words) and n > ranked[1][0]:
        return s
    return source


def wording(source, claim):
    src, statement = prose(source), prose(claim)
    local = focus(statement, src)
    flags = []
    if set(NUM.findall(statement)) - set(NUM.findall(src)):
        flags.append("number")
    if CAUSAL.search(statement) and not CAUSAL.search(local):
        flags.append("causal")
    if bool(NEGATION.search(statement)) != bool(NEGATION.search(local)):
        flags.append("negation")
    if any(
        a.search(statement) and b.search(local)
        for a, b in (DIRECTIONS, DIRECTIONS[::-1])
    ):
        flags.append("direction")
    return dict(
        flags=flags,
        localized=local != src,
        metadata_removed=src != source or statement != claim,
    )


def interpret(logits, length):
    import math

    if type(length) is not int or length < 1:
        raise ValueError("invalid token length")
    if length > 512:
        return "TRUNCATED"
    if len(logits) != 3 or any(
        type(v) is not float or not math.isfinite(v) for v in logits
    ):
        raise ValueError("invalid NLI scores")
    if logits.count(max(logits)) > 1:
        return "NEUTRAL"
    return ("CONTRADICTION", "ENTAILMENT", "NEUTRAL")[logits.index(max(logits))]


def verify_files(folder):
    manifest = Path(__file__).resolve().parents[1] / "eval/phase10/model.sha256"
    for line in manifest.read_text().splitlines():
        expected, name = line.split()
        with (folder / name).open("rb") as f:
            h = hashlib.sha256()
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest() != expected:
            raise ValueError("model mismatch: " + name)
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


def classify(folder, pairs):
    """Predict (evidence, claim) pairs offline. Never silently truncate evidence."""
    verify_files(folder)
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification

    tok = AutoTokenizer.from_pretrained(
        folder, local_files_only=True, trust_remote_code=False
    )
    model = AutoModelForSequenceClassification.from_pretrained(
        folder, local_files_only=True, trust_remote_code=False, use_safetensors=True
    ).eval()
    if model.config.id2label != {0: "contradiction", 1: "entailment", 2: "neutral"}:
        raise ValueError("wrong model labels")
    rows = []
    with torch.inference_mode():
        for source, claim in pairs:
            data = tok(
                source, claim, truncation=False, verbose=False, return_tensors="pt"
            )
            size = data["input_ids"].shape[1]
            scores = [] if size > 512 else model(**data).logits[0].tolist()
            rows.append(
                dict(length=size, logits=scores, signal=interpret(scores, size))
            )
    verify_files(folder)
    return rows
