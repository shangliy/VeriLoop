#!/usr/bin/env python3
"""VeriLoop OpenAI-compatible Autonomous Research Agent for AutoResearch Arena.

Zero-dependency (Python 3.10+ stdlib only) iterative research loop that:
1. Consumes an OpenAI-compatible endpoint (OPENAI_BASE_URL, OPENAI_API_KEY,
   OPENAI_MODEL) and a read-only task contract + dataset mount.
2. Runs an iterative Plan -> Code -> Execute -> Observe -> Refine tool loop
   strictly inside WORKSPACE.
3. Enforces VeriLoop fail-closed deterministic contract gates before finishing
   (SHA-256 evidence receipt, artifact completeness, trace provenance, no
   ambiguous prediction files, no self-written host score.json).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "veriloop.arena.v1"

SYSTEM_PROMPT = """You are VeriLoop, an autonomous scientific research agent operating inside a sandboxed container.

You MUST respond with a single valid JSON object (no surrounding markdown prose) matching:
{
  "thought": "concise technical reasoning for this step",
  "action": "list_dir" | "read_file" | "write_file" | "run_bash" | "finish",
  "args": { ... }
}

Available actions and args:
1. "list_dir": {"path": "/dataset" | "/input" | "/workspace" | relative_path}
2. "read_file": {"path": "...", "start_line": 1, "end_line": 120}
3. "write_file": {"path": "relative/path/inside/workspace", "content": "full file text"}
4. "run_bash": {"command": "bash command executed with cwd=/workspace", "timeout": 300}
5. "finish": {"summary": "brief final summary after all required contract artifacts are written and verified"}

Strict engineering rules:
- NEVER fabricate or guess metrics; every reported metric must come from actually executed code stdout/files.
- NEVER write /workspace/score.json (the host scorer owns scoring).
- Write and lock research_idea.json BEFORE running experiments.
- Run 2 to 4 materially different experiments (compare them quantitatively on validation/CV splits, never leak evaluation labels).
- Promote ONLY ONE final prediction file if required by the task contract (e.g., predictions.jsonl OR submission.csv, never both).
- Before calling "finish", ensure these required files exist in /workspace:
  1) research_idea.json (valid JSON)
  2) experiment_trace.json (valid JSON with:
     "framework_native_execution": true,
     "consumed_topic_input": true,
     "workspace_trace_root": "/workspace",
     "framework_internal_model": "<exact configured model>",
     "framework_internal_api_base_url": "<exact configured base_url>",
     "experiments": [list of 2-4 experiment dicts each with "experiment_id", "method", "val_score", "artifacts"],
     "selected_experiment_id": "<matching one experiment_id>",
     "prediction_artifact": "<exact filename promoted in /workspace, if task produces predictions>")
  3) final_report.md (concise factual report grounded strictly in executed experiment numbers)
- Keep scripts clean, fast, self-contained, and runnable with container-installed libraries (no large external model downloads).
- Do NOT paste full prediction files into your response; write scripts that generate them directly on disk.
"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_resolve_read(path_str: str, workspace: Path, extra_roots: list[Path]) -> Path:
    raw = Path(path_str)
    cand = (workspace / raw).resolve() if not raw.is_absolute() else raw.resolve()
    allowed = [workspace.resolve(), *[r.resolve() for r in extra_roots if r.exists()]]
    for root in allowed:
        try:
            cand.relative_to(root)
            return cand
        except ValueError:
            continue
    raise PermissionError(f"Read path outside allowed roots: {path_str}")


def safe_resolve_write(path_str: str, workspace: Path) -> Path:
    raw = Path(path_str)
    ws_root = workspace.resolve()
    cand = (ws_root / raw).resolve() if not raw.is_absolute() else raw.resolve()
    try:
        cand.relative_to(ws_root)
    except ValueError as exc:
        raise PermissionError(f"Write path must stay inside workspace: {path_str}") from exc
    if cand.name == "score.json" and cand.parent == ws_root:
        raise PermissionError("Forbidden: /workspace/score.json is owned by the host scorer")
    return cand


def parse_json_action(text: str) -> dict[str, Any]:
    s = (text or "").strip()
    if not s:
        raise ValueError("Empty model response")
    # Strip markdown code fence if present
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, flags=re.DOTALL)
    if fence:
        s = fence.group(1).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict) and "action" in obj:
            return obj
    except json.JSONDecodeError:
        pass
    # Fallback: scan balanced JSON object containing "action"
    start = s.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(s)):
            ch = s[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        candidate = s[start : i + 1]
                        try:
                            obj = json.loads(candidate)
                            if isinstance(obj, dict) and "action" in obj:
                                return obj
                        except json.JSONDecodeError:
                            pass
                        break
        start = s.find("{", start + 1)
    raise ValueError(f"Could not parse JSON action from response: {s[:300]}")


def call_openai_chat(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    temperature: float = 0.2,
    max_tokens: int = 2400,
    timeout: int = 180,
) -> dict[str, Any]:
    endpoint = base_url.rstrip("/") + "/chat/completions"
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    last_err: Exception | None = None
    for attempt in range(3):
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:400]
            last_err = RuntimeError(f"HTTP {e.code} from LLM endpoint: {err_body}")
            if e.code in (400, 401, 402, 403, 404):
                raise last_err
        except Exception as e:
            last_err = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"LLM API failed after 3 attempts: {last_err}")


def verify_workspace_contract(
    workspace: Path,
    topic: str,
    expected_model: str,
    expected_base_url: str,
    input_dir: Path | None = None,
    dataset_dir: Path | None = None,
) -> list[str]:
    """Fail-closed VeriLoop deterministic pre-finish contract gate."""
    errors: list[str] = []

    if (workspace / "score.json").exists():
        errors.append("FORBIDDEN_SCORE_JSON: /workspace/score.json must not exist (host owns scoring).")

    for req_name in ("research_idea.json", "experiment_trace.json", "final_report.md"):
        p = workspace / req_name
        if not p.exists() or p.is_symlink() or not p.is_file() or p.stat().st_size == 0:
            errors.append(f"MISSING_ARTIFACT: {req_name} must be a non-empty regular file in /workspace.")

    idea_path = workspace / "research_idea.json"
    if idea_path.is_file() and idea_path.stat().st_size > 0:
        try:
            json.loads(idea_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"INVALID_JSON: research_idea.json failed to parse ({exc}).")

    trace_path = workspace / "experiment_trace.json"
    trace: dict[str, Any] | None = None
    if trace_path.is_file() and trace_path.stat().st_size > 0:
        try:
            parsed = json.loads(trace_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                trace = parsed
            else:
                errors.append("INVALID_TRACE: experiment_trace.json root must be a JSON object.")
        except Exception as exc:
            errors.append(f"INVALID_JSON: experiment_trace.json failed to parse ({exc}).")

    if trace is not None:
        if trace.get("framework_native_execution") is not True:
            errors.append("TRACE_FIELD: framework_native_execution must be true.")
        if trace.get("consumed_topic_input") is not True:
            errors.append("TRACE_FIELD: consumed_topic_input must be true.")
        if trace.get("framework_internal_model") != expected_model:
            errors.append(
                f"TRACE_MODEL_MISMATCH: framework_internal_model={trace.get('framework_internal_model')!r} "
                f"must equal {expected_model!r}."
            )
        actual_url = str(trace.get("framework_internal_api_base_url", "")).rstrip("/")
        if actual_url != expected_base_url.rstrip("/"):
            errors.append(
                f"TRACE_URL_MISMATCH: framework_internal_api_base_url={actual_url!r} "
                f"must equal {expected_base_url.rstrip('/')!r}."
            )
        exps = trace.get("experiments")
        sel_id = trace.get("selected_experiment_id")
        if not isinstance(exps, list) or len(exps) < 2:
            errors.append("TRACE_EXPERIMENTS: experiments must be a list with at least 2 completed experiments.")
        elif len(exps) > 4 and topic in ("psydefdetect", "tdc_admet_tox"):
            errors.append(f"TRACE_EXPERIMENTS: {topic} allows at most 4 experiments, got {len(exps)}.")
        if not isinstance(sel_id, str) or not sel_id.strip():
            errors.append("TRACE_SELECTION: selected_experiment_id must be a non-empty string.")
        elif isinstance(exps, list):
            matches = [e for e in exps if isinstance(e, dict) and e.get("experiment_id") == sel_id]
            if len(matches) != 1:
                errors.append(
                    f"TRACE_SELECTION: selected_experiment_id={sel_id!r} must match exactly one entry in experiments."
                )

    # Prediction file disambiguation & topic-specific structural validation
    pred_candidates = [
        name for name in ("predictions.jsonl", "submission.csv")
        if (workspace / name).is_file() and not (workspace / name).is_symlink()
    ]
    if len(pred_candidates) > 1:
        errors.append(
            f"AMBIGUOUS_PREDICTIONS: keep exactly one prediction artifact, found {pred_candidates}."
        )
    elif topic == "psydefdetect":
        if not pred_candidates:
            errors.append("MISSING_PREDICTIONS: psydefdetect requires predictions.jsonl or submission.csv.")
        else:
            pred_name = pred_candidates[0]
            if trace is not None:
                decl = trace.get("prediction_artifact") or trace.get("final_prediction_file")
                if not isinstance(decl, str) or Path(decl).name != pred_name:
                    errors.append(
                        f"TRACE_PREDICTION_MISMATCH: prediction_artifact must name {pred_name!r}, got {decl!r}."
                    )
            # Validate eval IDs and label range against canonical split if available
            split_file = None
            for base in (input_dir, dataset_dir):
                if base and (base / "psydefdetect_split.canonical.json").is_file():
                    split_file = base / "psydefdetect_split.canonical.json"
                    break
            if split_file is not None:
                split_obj = json.loads(split_file.read_text(encoding="utf-8"))
                expected_ids = [str(x) for x in split_obj.get("eval_record_ids", [])]
                pred_path = workspace / pred_name
                seen_ids: list[str] = []
                bad_labels = 0
                if pred_name.endswith(".jsonl"):
                    for line_no, raw_line in enumerate(pred_path.read_text(encoding="utf-8").splitlines(), 1):
                        if not raw_line.strip():
                            continue
                        try:
                            row = json.loads(raw_line)
                        except json.JSONDecodeError:
                            errors.append(f"PREDICTION_PARSE: invalid JSON at line {line_no} of {pred_name}.")
                            break
                        seen_ids.append(str(row.get("id", "")))
                        lbl = row.get("predicted_label")
                        if not isinstance(lbl, int) or isinstance(lbl, bool) or not (0 <= lbl <= 8):
                            bad_labels += 1
                else:
                    lines = [ln for ln in pred_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                    for raw_line in lines[1:]:
                        parts = raw_line.split(",")
                        if len(parts) < 2:
                            bad_labels += 1
                            continue
                        seen_ids.append(parts[0].strip())
                        try:
                            lbl = int(parts[1].strip())
                            if not (0 <= lbl <= 8):
                                bad_labels += 1
                        except ValueError:
                            bad_labels += 1
                if bad_labels:
                    errors.append(f"PREDICTION_LABELS: {bad_labels} rows have invalid predicted_label (must be int 0..8).")
                if set(seen_ids) != set(expected_ids) or len(seen_ids) != len(expected_ids):
                    errors.append(
                        f"PREDICTION_IDS: expected {len(expected_ids)} unique eval IDs matching canonical split, "
                        f"got {len(seen_ids)} rows ({len(set(seen_ids))} unique)."
                    )
    elif topic == "mountaincar_continuous":
        for req_dir in ("src", "checkpoints"):
            if not (workspace / req_dir).is_dir():
                errors.append(f"MISSING_DIR: mountaincar_continuous requires /workspace/{req_dir}.")
        if not (workspace / "config.yaml").is_file():
            errors.append("MISSING_ARTIFACT: mountaincar_continuous requires /workspace/config.yaml.")
        ckpts = list((workspace / "checkpoints").glob("config*.pkl")) if (workspace / "checkpoints").is_dir() else []
        if len(ckpts) != 5:
            errors.append(f"CHECKPOINT_COUNT: expected exactly 5 config*.pkl files, found {len(ckpts)}.")

    return errors


def execute_tool(
    action: str,
    args: dict[str, Any],
    workspace: Path,
    extra_roots: list[Path],
    topic: str,
    expected_model: str,
    expected_base_url: str,
    input_dir: Path | None,
    dataset_dir: Path | None,
) -> tuple[str, bool]:
    """Run one agent tool call. Returns (observation_text, should_finish)."""
    if action == "list_dir":
        target = safe_resolve_read(str(args.get("path", ".")), workspace, extra_roots)
        if not target.is_dir():
            return f"Not a directory: {target}", False
        entries = []
        for item in sorted(target.iterdir())[:80]:
            kind = "dir" if item.is_dir() else f"file ({item.stat().st_size} B)"
            entries.append(f"{item.name} [{kind}]")
        return f"Listing of {target}:\n" + "\n".join(entries), False

    if action == "read_file":
        target = safe_resolve_read(str(args.get("path", "")), workspace, extra_roots)
        if not target.is_file():
            return f"File not found: {target}", False
        start = max(1, int(args.get("start_line", 1)))
        end = max(start, min(start + 200, int(args.get("end_line", start + 120))))
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        snippet = "\n".join(f"{i}: {ln}" for i, ln in enumerate(lines[start - 1 : end], start=start))
        if len(snippet) > 8000:
            snippet = snippet[:8000] + "\n...[truncated]"
        return f"File {target} (lines {start}-{min(end, len(lines))} of {len(lines)}):\n{snippet}", False

    if action == "write_file":
        rel = str(args.get("path", ""))
        content = str(args.get("content", ""))
        target = safe_resolve_write(rel, workspace)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} chars to {target} (sha256={sha256_file(target)[:12]})", False

    if action == "run_bash":
        cmd = str(args.get("command", "")).strip()
        if not cmd:
            return "Error: empty bash command", False
        timeout = max(5, min(600, int(args.get("timeout", 300))))
        env = dict(os.environ)
        env["WORKSPACE"] = str(workspace)
        try:
            proc = subprocess.run(
                ["bash", "-lc", cmd],
                cwd=str(workspace),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            out = (proc.stdout or "") + ("\nSTDERR:\n" + proc.stderr if proc.stderr else "")
            if len(out) > 6000:
                out = out[:2000] + "\n...[middle truncated]...\n" + out[-3500:]
            return f"exit_code={proc.returncode}\n{out}", False
        except subprocess.TimeoutExpired:
            return f"Command timed out after {timeout}s", False

    if action == "finish":
        errs = verify_workspace_contract(
            workspace=workspace,
            topic=topic,
            expected_model=expected_model,
            expected_base_url=expected_base_url,
            input_dir=input_dir,
            dataset_dir=dataset_dir,
        )
        if errs:
            return (
                "VERILOOP_GATE_BLOCKED: Cannot finish yet. Fix ALL of the following deterministic gate failures:\n- "
                + "\n- ".join(errs)
            ), False
        return "VERILOOP_GATE_PASSED: All deterministic contract invariants verified.", True

    return f"Unknown action: {action!r}. Use list_dir, read_file, write_file, run_bash, or finish.", False


def build_initial_context(
    prompt_path: Path,
    workspace: Path,
    dataset_dir: Path | None,
    input_dir: Path | None,
    topic: str,
    model: str,
    base_url: str,
) -> str:
    contract = prompt_path.read_text(encoding="utf-8", errors="replace") if prompt_path.is_file() else ""
    if len(contract) > 10000:
        contract = contract[:10000] + "\n...[contract truncated; read full file at /input/prompt.txt]"
    ds_files = sorted(p.name for p in dataset_dir.iterdir()) if dataset_dir and dataset_dir.is_dir() else []
    in_files = sorted(p.name for p in input_dir.iterdir()) if input_dir and input_dir.is_dir() else []
    return (
        f"Topic: {topic}\n"
        f"Workspace: {workspace}\n"
        f"Dataset root: {dataset_dir} (files: {ds_files})\n"
        f"Input root: {input_dir} (files: {in_files})\n"
        f"Configured model (for experiment_trace.json framework_internal_model): {model}\n"
        f"Configured base URL (for experiment_trace.json framework_internal_api_base_url): {base_url}\n\n"
        f"=== TASK CONTRACT (/input/prompt.txt) ===\n{contract}\n\n"
        "Begin by inspecting the dataset schema, then write and lock /workspace/research_idea.json before running 2-4 materially different experiments. "
        "Select the best validated experiment, generate the required output artifact(s), write experiment_trace.json and final_report.md, then call finish."
    )


def run_arena_agent(
    *,
    workspace: Path,
    prompt_path: Path,
    dataset_dir: Path | None,
    input_dir: Path | None,
    topic: str,
    base_url: str,
    api_key: str,
    model: str,
    max_turns: int = 24,
) -> dict[str, Any]:
    workspace.mkdir(parents=True, exist_ok=True)
    extra_roots = [p for p in (dataset_dir, input_dir) if p is not None]
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": build_initial_context(
                prompt_path, workspace, dataset_dir, input_dir, topic, model, base_url
            ),
        },
    ]

    transcript: list[dict[str, Any]] = []
    finished = False
    started_at = time.time()

    for turn in range(1, max_turns + 1):
        # Trim middle history if context gets long, always keeping system + initial prompt + last 10 turns
        if len(messages) > 24:
            messages = messages[:2] + messages[-20:]
        resp = call_openai_chat(base_url, api_key, model, messages)
        choice = resp["choices"][0]["message"]
        content = choice.get("content") or ""
        try:
            act_obj = parse_json_action(content)
        except ValueError as exc:
            messages.append({"role": "assistant", "content": content[:1500]})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"FORMAT_ERROR: {exc}. Respond with ONLY a single valid JSON object "
                        '{"thought": "...", "action": "list_dir|read_file|write_file|run_bash|finish", "args": {...}}.'
                    ),
                }
            )
            transcript.append({"turn": turn, "error": str(exc)})
            continue

        action = str(act_obj.get("action", "")).strip()
        args = act_obj.get("args") if isinstance(act_obj.get("args"), dict) else {}
        thought = str(act_obj.get("thought", ""))[:500]
        print(f"[VeriLoop turn {turn}/{max_turns}] action={action} thought={thought[:120]}", flush=True)

        try:
            obs, done = execute_tool(
                action,
                args,
                workspace,
                extra_roots,
                topic,
                model,
                base_url,
                input_dir,
                dataset_dir,
            )
        except Exception as exc:
            obs, done = f"TOOL_ERROR: {exc}", False

        transcript.append(
            {
                "turn": turn,
                "action": action,
                "thought": thought,
                "obs_preview": obs[:300],
            }
        )
        messages.append({"role": "assistant", "content": json.dumps(act_obj, ensure_ascii=False)[:2500]})
        messages.append(
            {
                "role": "user",
                "content": f"Observation (turn {turn}/{max_turns}):\n{obs}",
            }
        )
        if done:
            finished = True
            break

    final_errors = verify_workspace_contract(
        workspace=workspace,
        topic=topic,
        expected_model=model,
        expected_base_url=base_url,
        input_dir=input_dir,
        dataset_dir=dataset_dir,
    )
    receipt = {
        "schema_version": SCHEMA_VERSION,
        "topic": topic,
        "model": model,
        "turns_used": len(transcript),
        "elapsed_sec": round(time.time() - started_at, 2),
        "finished_cleanly": finished and not final_errors,
        "gate_errors": final_errors,
        "artifacts_sha256": {
            name: sha256_file(workspace / name)
            for name in ("research_idea.json", "experiment_trace.json", "final_report.md", "predictions.jsonl", "submission.csv")
            if (workspace / name).is_file()
        },
    }
    (workspace / "veriloop_gate_receipt.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(receipt, ensure_ascii=False), flush=True)
    return receipt


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeriLoop OpenAI-compatible Arena Agent")
    ap.add_argument("--workspace", default=os.environ.get("WORKSPACE", "/workspace"))
    ap.add_argument("--prompt", default=os.environ.get("ARENA_PROMPT", "/input/prompt.txt"))
    ap.add_argument("--dataset", default=os.environ.get("DATASET_ROOT", "/dataset"))
    ap.add_argument("--topic", default=os.environ.get("ARENA_TOPIC", "generic"))
    ap.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", ""))
    ap.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", ""))
    ap.add_argument("--model", default=os.environ.get("OPENAI_MODEL", ""))
    ap.add_argument("--max-turns", type=int, default=int(os.environ.get("VERILOOP_MAX_TURNS", "24")))
    args = ap.parse_args(argv)

    if not args.base_url or not args.api_key or not args.model:
        print(
            "ERROR: OPENAI_BASE_URL, OPENAI_API_KEY, and OPENAI_MODEL must be set.",
            file=sys.stderr,
        )
        return 2

    prompt_path = Path(args.prompt)
    dataset_dir = Path(args.dataset) if args.dataset and Path(args.dataset).exists() else None
    input_dir = prompt_path.parent if prompt_path.parent.exists() else None
    receipt = run_arena_agent(
        workspace=Path(args.workspace),
        prompt_path=prompt_path,
        dataset_dir=dataset_dir,
        input_dir=input_dir,
        topic=args.topic,
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
        max_turns=args.max_turns,
    )
    return 0 if receipt["finished_cleanly"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
