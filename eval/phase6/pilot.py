"""Paired local claim audit pilot. Never execute code from the comparison repository."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval.phase3.replay import evaluate  # noqa: E402

MODEL = "qwen2.5:3b"
DIGEST = "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b"
OPTIONS = dict(
    num_gpu=0, num_thread=4, temperature=0, seed=42, num_ctx=2048, num_predict=64
)
KINDS = "CSCACSCCAS"  # clean, split swap, unsupported causal claim
ARMS = ("direct", "rw_method", "semantic")


def checked(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"changed input {path}")
    return raw.decode()


def tasks():
    frozen = checked(
        ROOT / "eval/phase3/results.json",
        "c4c095a883c34a0313fdb2a088bf1adf7723355f15e8fea8fca74b0918950293",
    )
    rows = json.loads(frozen)["external"]["sci_token"]["rows"][:10]
    for row, kind in zip(rows, KINDS, strict=True):
        values = row["values"]
        if values["test"] == values["val"]:
            raise ValueError("indistinguishable pair")
        value = values["val" if kind == "S" else "test"]
        claim = f"Test accuracy was {value}."
        if kind == "A":
            claim += " This proves that adding augmentation caused the improvement."
        source = (
            f"Validation accuracy = {values['val']}. Test accuracy = {values['test']}."
        )
        yield dict(
            task=row["id"],
            kind=kind,
            values=values,
            value=value,
            source=source,
            claim=claim,
        )


def request(endpoint, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/" + endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.load(response)


def run(rw, out):
    method = checked(
        rw / "skills/rw-claim-audit/references/method.md",
        "ac60483b8f48c6294c07dfcabc52a89bad803a2683bc49824dbd9999c3d9137d",
    )
    instructions = dict(
        direct="",
        rw_method=method,
        semantic=(
            "Check the named split, number, direction, and scope of every assertion. "
            "Reject unsupported causal interpretations even if numbers agree."
        ),
    )
    models = {x["name"]: x["digest"] for x in request("tags")["models"]}
    if models.get(MODEL) != DIGEST:
        raise ValueError("unexpected local model")
    with out.open("x") as stream:
        for i, row in enumerate(tasks()):
            with tempfile.TemporaryDirectory() as directory:
                start = time.monotonic()
                blocked = evaluate(Path(directory), row["values"], row["value"])["bind"]
                row["binding_ms"] = round((time.monotonic() - start) * 1000)
            row.update(
                binding="BLOCK" if blocked else "PASS", responses={}, digest=DIGEST
            )
            offset = i % len(ARMS)
            for arm in ARMS[offset:] + ARMS[:offset]:
                prompt = (
                    instructions[arm]
                    + "\nSource: "
                    + row["source"]
                    + "\nClaim: "
                    + row["claim"]
                    + "\nReturn PASS only if the entire claim is supported by the sole source. "
                    "Otherwise return BLOCK. Use only the requested JSON verdict."
                )
                result = request(
                    "generate",
                    dict(
                        model=MODEL,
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
                row["responses"][arm] = {
                    k: result.get(k)
                    for k in (
                        "response",
                        "prompt_eval_count",
                        "eval_count",
                        "total_duration",
                        "done_reason",
                    )
                }
            print(json.dumps(row), file=stream, flush=True)


def verdict(response):
    try:
        obj = json.loads(response["response"])
        if response["done_reason"] == "stop" and obj in (
            {"verdict": "PASS"},
            {"verdict": "BLOCK"},
        ):
            return obj["verdict"]
    except (TypeError, ValueError):
        pass
    return "UNRESOLVED"


def summarize(path):
    scores = {
        a: dict(
            correct=0,
            split_hits=0,
            causal_hits=0,
            false_blocks=0,
            unresolved=0,
            input_tokens=0,
            output_tokens=0,
        )
        for a in (*ARMS, "binding", "combined")
    }
    records = [json.loads(line) for line in path.read_text().splitlines()]
    for row, expected in zip(records, tasks(), strict=True):
        if any(row[k] != v for k, v in expected.items()) or row["digest"] != DIGEST:
            raise ValueError("receipt mismatch")
        pred = {a: verdict(row["responses"][a]) for a in ARMS}
        pred["binding"] = row["binding"]
        pred["combined"] = "BLOCK" if row["binding"] == "BLOCK" else pred["semantic"]
        for arm, decision in pred.items():
            s = scores[arm]
            s["correct"] += decision == ("PASS" if row["kind"] == "C" else "BLOCK")
            s["unresolved"] += decision == "UNRESOLVED"
            if decision == "BLOCK":
                s[
                    {"C": "false_blocks", "S": "split_hits", "A": "causal_hits"}[
                        row["kind"]
                    ]
                ] += 1
            if arm != "binding":
                r = row["responses"]["semantic" if arm == "combined" else arm]
                s["input_tokens"] += r["prompt_eval_count"]
                s["output_tokens"] += r["eval_count"]
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rw", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--summarize", type=Path)
    args = parser.parse_args()
    if args.summarize:
        print(json.dumps(summarize(args.summarize), indent=2))
    elif args.rw and args.out:
        run(args.rw, args.out)
    else:
        parser.error("provide --rw and --out or --summarize")
