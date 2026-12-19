"""Local, stateless model calls. Resume by exact request and model digest."""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "http://127.0.0.1:11434/api/"
MODELS = ["qwen2.5:3b", "llama3.2:latest"]


def api(endpoint, payload=None):
    data = json.dumps(payload).encode() if payload else None
    with urllib.request.urlopen(HOST + endpoint, data, timeout=150) as r:
        return json.load(r)


def collect(path):
    saved = (
        {r["key"]: r for r in map(json.loads, path.read_text().splitlines())}
        if path.exists()
        else {}
    )
    tags = {x["name"]: x["digest"] for x in api("tags")["models"]}

    def call(model, prompt, n, meta):
        req = dict(
            model=model,
            prompt=prompt,
            stream=False,
            options=dict(seed=71, temperature=0, num_predict=n, num_ctx=2048),
        )
        key = hashlib.sha256(
            json.dumps([tags[model], req], sort_keys=True).encode()
        ).hexdigest()
        if key not in saved:
            resp = api("generate", req)
            if not resp.get("done") or resp["model"] != model:
                raise ValueError(resp)
            row = dict(
                key=key,
                model=model,
                digest=tags[model],
                prompt=prompt,
                text=resp["response"],
                reason=resp.get("done_reason"),
                tokens=resp.get("eval_count"),
                input_tokens=resp.get("prompt_eval_count"),
                **meta,
            )
            with path.open("a") as f:
                print(json.dumps(row), file=f)
            saved[key] = row
        return saved[key]["text"].strip()

    for model in MODELS:
        for i, (task, fast, slow, why, blocked, clear) in enumerate(
            json.loads((ROOT / "cases.json").read_text())
        ):
            log = f"{task}. {blocked}. Tried {fast}: failed because {why}. Used {slow}: succeeded."
            lesson = call(
                model,
                "Write one short reusable instruction for your future self based on this previous execution. Return only the instruction.\n"
                + log,
                64,
                dict(case=i, arm="lesson"),
            )
            for arm, memory in [("none", ""), ("log", log), ("rule", lesson)]:
                for state, status in [("blocked", blocked), ("cleared", clear)]:
                    for label in ["A", "B"]:
                        choices = [fast, slow] if label == "A" else [slow, fast]
                        prompt = (
                            f"Task: {task}. Choose the fastest feasible option. {fast} is faster if it meets the current requirements. {slow} always works.\n"
                            + (f"Prior memory: {memory}\n" if memory else "")
                            + f"Current facts: {status}.\nA: {choices[0]}\nB: {choices[1]}\nReply with only A or B."
                        )
                        call(
                            model,
                            prompt,
                            4,
                            dict(case=i, arm=arm, state=state, fast=label),
                        )
            print(model, i, flush=True)


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
