"""Optional local second opinion for anchored claims. No gate or ledger writes."""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.source_audit import SPEC, audit, digest, parse_json, require  # noqa: E402

OPTIONS = dict(
    num_gpu=0, num_thread=4, temperature=0, seed=42, num_ctx=2048, num_predict=64
)


def local(endpoint, data=None):
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/" + endpoint,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.load(response)


def infer(model, source, claim, prefix=""):
    prompt = (
        prefix
        + "\nSource: "
        + source
        + "\nClaim: "
        + claim
        + "\nReturn PASS only if the entire claim is supported by the sole source. "
        "Otherwise return BLOCK. Use only the requested JSON verdict."
    )
    result = local(
        "generate",
        dict(
            model=model,
            prompt=prompt,
            stream=False,
            options=OPTIONS,
            format={
                "type": "object",
                "required": ["verdict"],
                "properties": {
                    "verdict": {"type": "string", "enum": ["PASS", "BLOCK"]}
                },
                "additionalProperties": False,
            },
        ),
    )
    return {
        k: result.get(k)
        for k in (
            "response",
            "prompt_eval_count",
            "eval_count",
            "total_duration",
            "done_reason",
        )
    }


def advice(row):
    if (
        row["done_reason"] != "stop"
        or type(row["prompt_eval_count"]) is not int
        or row["prompt_eval_count"] <= 0
        or row["prompt_eval_count"] >= OPTIONS["num_ctx"] - OPTIONS["num_predict"]
    ):
        return "UNRESOLVED"
    try:
        answer = parse_json(row["response"])
    except (ValueError, TypeError):
        return "UNRESOLVED"
    if answer == {"verdict": "PASS"}:
        return "NO_OBJECTION"
    if answer == {"verdict": "BLOCK"}:
        return "REVIEW"
    return "UNRESOLVED"


def opinions(ws, model):
    verified = audit(ws)
    raw = (ws / SPEC).read_bytes()
    require(digest(raw) == verified["spec_sha256"], "source spec changed")
    items = parse_json(raw)["claims"]
    require(
        verified["decision"] != "BLOCK",
        "resolve blocked audit entries before requesting an opinion",
    )
    models = {m["name"]: m["digest"] for m in local("tags")["models"]}
    require(model in models, "model must already be installed in Ollama")
    rows = {}
    for item in items:
        raw_result = infer(model, item["quote"], item["text"])
        rows[item["id"]] = dict(opinion=advice(raw_result), **raw_result)
    require(audit(ws) == verified, "audit changed during inference")
    return dict(
        advisory_only=True,
        model=model,
        model_digest=models[model],
        spec_sha256=verified["spec_sha256"],
        entries=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-w", "--workspace", type=Path, required=True)
    parser.add_argument("--model", default="qwen2.5:3b")
    args = parser.parse_args()
    try:
        print(json.dumps(opinions(args.workspace.resolve(), args.model), indent=2))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
