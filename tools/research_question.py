"""Check a recorded research decision. Scientific merit remains a reviewer judgment."""

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

DIMENSIONS = ("importance", "novelty", "surprise", "generality", "mechanism", "impact")
FILE = "question.json"


def template(idea=""):
    return {
        "version": 1,
        "question": idea.strip(),
        "alternatives": [{"question": "", "tradeoff": ""}],
        "assessment": {k: "" for k in DIMENSIONS},
        "closest_work": [{"url": "", "overlap": "", "gap": ""}],
        "strongest_objection": "",
        "kill_criterion": "",
        "pilot": {"outcome": "pending", "path": "", "sha256": "", "interpretation": ""},
        "decision": "revise",
        "reason": "",
    }


def _object(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def _text(obj, key):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, str) or value.strip().casefold() in (
        "",
        "todo",
        "tbd",
        "n/a",
        "...",
        "pending",
        "unknown",
    ):
        raise ValueError(f"missing or unfinished {key}")
    return value.strip()


def _items(obj, key):
    items = obj.get(key)
    if not isinstance(items, list) or not items:
        raise ValueError(f"missing {key}")
    return items


def check(workspace: Path, idea="", locked=None):
    """Return a fail-closed decision, including on resume and malformed input."""
    try:
        record = json.loads(
            (workspace / FILE).read_text(encoding="utf-8"), object_pairs_hook=_object
        )
        if (
            not isinstance(record, dict)
            or type(record.get("version")) is not int
            or record["version"] != 1
        ):
            raise ValueError("expected question.json version 1")
        question = _text(record, "question")
        if idea.strip() and question != idea.strip():
            raise ValueError("--idea differs from reviewed question")
        decision = _text(record, "decision")
        reason = _text(record, "reason")
        if decision in ("revise", "drop"):
            return dict(decision=decision, question=question, reason=reason)
        if decision != "go":
            raise ValueError("decision must be go, revise or drop")
        for key in DIMENSIONS:
            _text(record.get("assessment"), key)
        seen = {question.casefold()}
        for item in _items(record, "alternatives"):
            other = _text(item, "question").casefold()
            if other in seen:
                raise ValueError("duplicate question")
            seen.add(other)
            _text(item, "tradeoff")
        for paper in _items(record, "closest_work"):
            url = urlsplit(_text(paper, "url"))
            if url.scheme not in ("http", "https") or not url.hostname:
                raise ValueError("invalid closest work URL")
            _text(paper, "overlap")
            _text(paper, "gap")
        _text(record, "strongest_objection")
        kill = _text(record, "kill_criterion")
        pilot = record.get("pilot")
        if _text(pilot, "outcome") != "pass":
            raise ValueError("pilot has not passed")
        _text(pilot, "interpretation")
        location = Path(_text(pilot, "path"))
        evidence = (workspace / location).resolve()
        if location.is_absolute() or not evidence.is_relative_to(workspace.resolve()):
            raise ValueError("pilot artifact must be inside workspace")
        if not evidence.is_file() or not evidence.stat().st_size:
            raise ValueError("missing or empty pilot artifact")
        if hashlib.sha256(evidence.read_bytes()).hexdigest() != _text(pilot, "sha256"):
            raise ValueError("pilot artifact digest mismatch")
        if "ideation_forecast_sha256" in record or (
            (workspace / "idea.json").exists()
            and (workspace / "forecast.json").exists()
        ):
            if __package__:
                from . import ideate
            else:
                import ideate
            try:
                ideate.validate_handoff(workspace, record)
            except (KeyError, TypeError, ideate.csv.Error) as exc:
                raise ValueError("invalid ideation handoff") from exc
        digest = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        if locked and digest != locked:
            raise ValueError("review changed after registration; use a new workspace")
        existing = workspace / "claims.json"
        if existing.is_file():
            try:
                claims = json.loads(
                    existing.read_text(encoding="utf-8"), object_pairs_hook=_object
                )
                primary = claims["claims"]["C1_Primary"]
                if (primary["text"], primary["kill"]) != (question, kill):
                    raise ValueError("different primary claim")
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(
                    "existing C1_Primary does not match question.json"
                ) from exc
        return dict(
            decision=decision,
            question=question,
            reason=reason,
            sha256=digest,
            kill_criterion=kill,
        )
    except (ValueError, OSError, RuntimeError) as exc:
        return dict(decision="blocked", reason=str(exc))
