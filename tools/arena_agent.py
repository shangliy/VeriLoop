#!/usr/bin/env python3
"""VeriLoop OpenAI-compatible Autonomous Research Agent for AutoResearch Arena.

Zero-dependency (Python 3.10+ stdlib only) iterative research loop that:
1. Consumes an OpenAI-compatible endpoint (OPENAI_BASE_URL, OPENAI_API_KEY,
   OPENAI_MODEL) and a read-only task contract + dataset mount.
2. Previews read-only dataset schemas generically so the LLM immediately knows
   exact file paths and formats without wasting turns.
3. Supports raw XML tool blocks (<action>, <path>, <content>, <command>) with
   JSON fallback so generated Python scripts never hit JSON newline-escaping
   corruption.
4. Enforces VeriLoop fail-closed deterministic contract gates before finishing
   (SHA-256 evidence receipt, artifact completeness, trace provenance, no
   ambiguous prediction files, no self-written host score.json).
"""

from __future__ import annotations

import argparse
import csv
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

SYSTEM_PROMPT = """You are VeriLoop, an autonomous scientific research agent inside a sandboxed container.
/workspace starts EMPTY. You MUST create all scripts and required artifacts in /workspace.

Respond with ONE action block using XML tags (preferred—no JSON escaping needed for code):
<thought>brief reasoning</thought>
<action>write_file</action>
<path>relative/path/in/workspace</path>
<content>
raw file contents here
</content>

Other actions:
- Run shell command (cwd=/workspace):
  <thought>...</thought><action>run_bash</action><command>python3 run_exp.py</command>
- Append to an existing file (for files that would hit the output-token limit):
  <thought>...</thought><action>append_file</action><path>scripts/long_module.py</path><content>
next chunk of the file
</content>
  Split at line boundaries. The newline before </content> is preserved.
- Read file:
  <thought>...</thought><action>read_file</action><path>/input/prompt.txt</path><start_line>1</start_line><end_line>120</end_line>
- List directory:
  <thought>...</thought><action>list_dir</action><path>/dataset</path>
- Finish (runs VeriLoop deterministic contract verification):
  <thought>...</thought><action>finish</action><summary>brief factual summary</summary>

Strict rules:
1. NEVER invent dummy/synthetic datasets. Load ONLY the real files under /dataset listed in the prompt.
2. NEVER fabricate metrics. Every reported number must come from actual executed stdout/files. Reports/papers MUST include a results table with the measured validation metric of every experiment (never delete tables or numbers to satisfy traceability checks; instead link each number to its claim/source).
3. NEVER write /workspace/score.json (owned by host scorer).
4. Use ONLY container-installed packages listed in the prompt (do NOT download large external models or pip install at runtime).
5. **Theory <-> Experiment Iterative Workflow (CRITICAL for strong generalization):**
   (a) Create and lock `research_idea.json` first.
   (b) Run 2 to 4 **genuinely distinct strategy lines** sequentially (each must be a different representation or model family—NEVER count mere threshold tweaks on the same OOF probabilities as a separate strategy line!):
       - **Exp 1 (Clean multi-view baseline + error diagnostics):** Build a leakage-free grouped CV baseline measuring the task's EXACT primary metric AND print per-class / worst-slice diagnostics. When records have multiple semantic fields (e.g. target utterance + dialogue history, or structured + text fields), keep them in **separate feature views** (`FeatureUnion` / `ColumnTransformer` with `sublinear_tf=True`, word + char_wb n-grams, and scaled dense features) rather than flattening them into one bag.
       - **Exp 2–3 (Orthogonal model families & representations):** Diagnose WHY Exp 1 saturated and test genuinely distinct model/representation families (e.g., for tabular/molecular/scientific ML: combine multiple complementary feature views such as canonicalized/cleaned inputs + multiple fingerprint/descriptor families, and compare strong diverse model families like `CatBoost`, `LightGBM`, `XGBoost`, `ExtraTrees`/`RandomForest`; for text/NLP: `LinearSVC` with `CalibratedClassifierCV`, `SGDClassifier(loss='log_loss')`, `ComplementNB`, `MLPClassifier` / `TruncatedSVD` + `HistGradientBoostingClassifier`, or domain-specific few-shot/structured LLM reasoning via injected `OPENAI_BASE_URL`/`OPENAI_API_KEY`/`OPENAI_MODEL`).
       - **Exp 4 (Calibrated multi-family soft-probability ensemble):** Blend out-of-fold / validation-calibrated probabilities across your strongest diverse model families (e.g., GBDT + ExtraTrees/RF/CatBoost rank-or-probability average, or text linear + NB/margin blend with 1-parameter logit adjustment inside nested CV for imbalanced Macro-F1 tasks—NEVER fit 9 free Nelder-Mead multipliers on OOF!).
       - **Pilot-first rule for LLM API experiments:** Before querying an LLM over the full dataset, ALWAYS pilot-test on 1 validation fold (or ~100 stratified examples) first! Only scale to all rows if the pilot beats Exp 1 on the exact primary metric. Cache all API calls on disk.
   (c) **STRICT ANTI-LEAKAGE RULE:** NEVER fit decision thresholds, class multipliers, or meta-weights on OOF predictions and report the in-sample OOF score! Any post-processing or blending weights MUST be validated via **nested CV** (fit strictly inside each training fold, score on the held-out fold).
   (d) Select the strictly highest nested-CV valid experiment, promote the single required prediction artifact (e.g., `predictions.jsonl`), write `experiment_trace.json` (2–4 experiments with `"experiment_id"`, `"method"`, `"val_score"`, `"selected_experiment_id"`, `"prediction_artifact"`) and `final_report.md`, then call `finish`.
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
    if cand.name in ("predictions.jsonl", "predictions.csv", "submission.csv") and cand.parent == ws_root:
        raise PermissionError(
            f"VERILOOP_EXECUTION_GATE: Do NOT hand-write {cand.name} via write_file. "
            "Write a Python script and execute it with run_bash to compute real predictions from /dataset."
        )
    return cand


def preview_dataset_files(dataset_dir: Path | None, max_files: int = 10) -> str:
    """Generic read-only schema preview of dataset files (compact for any context size)."""
    if dataset_dir is None or not dataset_dir.is_dir():
        return "(no dataset directory mounted)"
    lines: list[str] = []
    for p in sorted(dataset_dir.iterdir())[:max_files]:
        if p.is_dir():
            sub = sorted(x.name for x in p.iterdir())[:8]
            lines.append(f"- {p.resolve()}/ (dir: {sub})")
            continue
        size = p.stat().st_size
        suffix = p.suffix.lower()
        summary = f"- {p.resolve()} ({size} B)"
        try:
            if suffix == ".json" and size <= 50 * 1024 * 1024:
                obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                if isinstance(obj, list):
                    key_sets: dict[tuple[str, ...], int] = {}
                    for row in obj:
                        if isinstance(row, dict):
                            ks = tuple(sorted(row.keys()))
                            key_sets[ks] = key_sets.get(ks, 0) + 1
                    sample = obj[0] if obj else {}
                    compact = {
                        k: (str(v)[:50] + ("..." if len(str(v)) > 50 else ""))
                        for k, v in (sample.items() if isinstance(sample, dict) else [])
                    }
                    summary += f" | JSON list len={len(obj)} | schemas={[(list(k), c) for k, c in key_sets.items()]} | row[0]={compact}"
                elif isinstance(obj, dict):
                    kinfo = {
                        k: (f"list[{len(v)}], ex={v[:2]}" if isinstance(v, list) else str(v)[:40])
                        for k, v in list(obj.items())[:8]
                    }
                    summary += f" | JSON dict: {kinfo}"
            elif suffix == ".csv" and size <= 50 * 1024 * 1024:
                with p.open("r", encoding="utf-8", errors="replace", newline="") as f:
                    reader = csv.reader(f)
                    header = next(reader, [])
                    first_row = next(reader, [])
                    nrows = 1 + sum(1 for _ in reader) if first_row else 0
                summary += f" | CSV rows={nrows}, cols={header[:10]}"
        except Exception as exc:
            summary += f" | preview_err={exc}"
        lines.append(summary)
    return "\n".join(lines) if lines else "(empty dataset directory)"


def _extract_tag(text: str, tag: str) -> str | None:
    m = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1) if m else None


_TOOL_NAME_ALIASES = {
    "run_bash": "run_bash", "bash": "run_bash", "shell": "run_bash", "run_shell": "run_bash",
    "execute_command": "run_bash", "run_command": "run_bash", "execute_bash": "run_bash",
    "write_file": "write_file", "create_file": "write_file", "write": "write_file", "save_file": "write_file",
    "read_file": "read_file", "read": "read_file", "view_file": "read_file", "cat": "read_file",
    "list_dir": "list_dir", "ls": "list_dir", "list_directory": "list_dir", "list_files": "list_dir",
    "finish": "finish", "submit": "finish", "done": "finish", "complete": "finish",
}
_PARAM_ALIASES = {
    "cmd": "command", "script": "command", "code": "command",
    "file_path": "path", "filepath": "path", "filename": "path", "file": "path", "dir": "path", "directory": "path",
    "text": "content", "file_text": "content", "body": "content", "contents": "content",
    "message": "summary", "result": "summary",
}


def _normalize_tool_call(name: str, raw_args: dict[str, str], thought: str) -> dict[str, Any]:
    action = _TOOL_NAME_ALIASES.get(name.strip().lower(), name.strip().lower())
    args: dict[str, Any] = {}
    for k, v in raw_args.items():
        key = _PARAM_ALIASES.get(k.strip().lower(), k.strip().lower())
        # Keep code bodies verbatim; strip other scalar params.
        args[key] = v if key in ("content", "command") else v.strip()
    if "command" in args:
        args["command"] = str(args["command"]).strip()
    if action in ("write_file", "append_file") and "content" not in args:
        raise ValueError(f"{action} tool call is missing a content/file_text parameter (possibly truncated).")
    return {"thought": thought[:500], "action": action, "args": args}


def _leading_thought(s: str, marker_idx: int) -> str:
    head = s[:marker_idx]
    head = re.sub(r"</?think>", " ", head, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", head).strip()


def parse_tool_call_dialects(text: str) -> dict[str, Any] | None:
    """Parse common non-VeriLoop tool-call dialects emitted by other model families.

    Supported:
      1. <tool_call><invoke name="run_bash"><parameter name="command">...</parameter></invoke></tool_call>
      2. <function=run_bash><parameter=command>...</parameter></function>
      3. <tool_call>{"name": "run_bash", "arguments": {"command": "..."}}</tool_call>
    Returns None when no dialect is detected.
    """
    s = text or ""
    # Dialect 1: <invoke name="..."> with <parameter name="...">
    m = re.search(r"<invoke\s+name\s*=\s*[\"']([\w.\-]+)[\"']\s*>(.*?)(?:</invoke>|$)", s, flags=re.DOTALL | re.IGNORECASE)
    if m:
        body = m.group(2)
        raw: dict[str, str] = {}
        for pm in re.finditer(
            r"<parameter\s+name\s*=\s*[\"']([\w.\-]+)[\"']\s*>\r?\n?(.*?)</parameter>", body, flags=re.DOTALL | re.IGNORECASE
        ):
            raw[pm.group(1)] = pm.group(2)
        if re.search(r"<parameter\s+name", body, flags=re.IGNORECASE) and not raw:
            raise ValueError("Truncated <parameter> block in <invoke> tool call (missing </parameter>).")
        return _normalize_tool_call(m.group(1), raw, _leading_thought(s, m.start()))
    # Dialect 2: <function=NAME> with <parameter=KEY>
    m = re.search(r"<function\s*=\s*([\w.\-]+)\s*>(.*?)(?:</function>|$)", s, flags=re.DOTALL | re.IGNORECASE)
    if m:
        body = m.group(2)
        raw = {}
        for pm in re.finditer(r"<parameter\s*=\s*([\w.\-]+)\s*>\r?\n?(.*?)</parameter>", body, flags=re.DOTALL | re.IGNORECASE):
            raw[pm.group(1)] = pm.group(2)
        if re.search(r"<parameter\s*=", body, flags=re.IGNORECASE) and not raw:
            raise ValueError("Truncated <parameter=...> block in <function=...> tool call.")
        return _normalize_tool_call(m.group(1), raw, _leading_thought(s, m.start()))
    # Dialect 3: <tool_call>{json}</tool_call>
    m = re.search(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", s, flags=re.DOTALL | re.IGNORECASE)
    if m:
        try:
            obj = json.loads(m.group(1))
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict) and isinstance(obj.get("name"), str):
            arguments = obj.get("arguments", obj.get("parameters", {}))
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = {}
            raw = {str(k): (v if isinstance(v, str) else json.dumps(v)) for k, v in (arguments or {}).items()}
            return _normalize_tool_call(obj["name"], raw, _leading_thought(s, m.start()))
    return None


def parse_action(text: str) -> dict[str, Any]:
    """Parse VeriLoop XML action block (preferred), common tool-call dialects, or a JSON action object."""
    s = (text or "").strip()
    if not s:
        raise ValueError("Empty model response")

    act_tag = _extract_tag(s, "action")
    if act_tag is None:
        dialect = parse_tool_call_dialects(s)
        if dialect is not None:
            return dialect
    if act_tag is not None:
        action = act_tag.strip().lower()
        thought = (_extract_tag(s, "thought") or "").strip()
        args: dict[str, Any] = {}
        for k in ("path", "command", "summary", "start_line", "end_line", "timeout"):
            val = _extract_tag(s, k)
            if val is not None:
                args[k] = val.strip()
        # Preserve leading/trailing code structure inside <content>
        m_content = re.search(r"<content>\r?\n?(.*?)</content>", s, flags=re.DOTALL | re.IGNORECASE)
        if m_content is not None:
            args["content"] = m_content.group(1)
        elif re.search(r"<content>", s, flags=re.IGNORECASE):
            raise ValueError(
                "Truncated <content> block (missing closing </content>). "
                "Keep the file concise or split into smaller modules and try again."
            )
        elif action in ("write_file", "append_file"):
            raise ValueError(
                f"{action} requires a <content>...</content> block with the file body."
            )
        return {"thought": thought, "action": action, "args": args}

    parsed = parse_json_action(s)
    if parsed.get("action") in ("append_file", "write_file"):
        args = parsed.get("args")
        if not isinstance(args, dict) or "content" not in args:
            raise ValueError("File action requires content.")
    return parsed


def parse_json_action(text: str) -> dict[str, Any]:
    s = (text or "").strip()
    if not s:
        raise ValueError("Empty model response")
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, flags=re.DOTALL)
    if fence:
        s = fence.group(1).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict) and "action" in obj:
            return obj
    except json.JSONDecodeError:
        pass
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
    raise ValueError(f"Could not parse XML or JSON action from response: {s[:250]}")


def call_openai_chat(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    temperature: float = 0.2,
    max_tokens: int = 16384,
    timeout: int = 240,
    max_attempts: int = 6,
) -> dict[str, Any]:
    endpoint = base_url.rstrip("/") + "/chat/completions"
    cur_max_tokens = max_tokens
    last_err: Exception | None = None
    for attempt in range(max_attempts):
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        # Force fresh TCP/TLS connection on retry to avoid stale keep-alive EOFs
        if attempt > 0:
            headers["Connection"] = "close"
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": cur_max_tokens,
        }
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
            if e.code == 400 and cur_max_tokens > 4096 and "max_tokens" in err_body.lower():
                cur_max_tokens = 8192 if cur_max_tokens > 8192 else 4096
                continue
            last_err = RuntimeError(f"HTTP {e.code} from LLM endpoint: {err_body}")
            if e.code in (400, 401, 402, 403, 404):
                raise last_err
        except Exception as e:
            last_err = e
        backoff = min(30, 2 ** (attempt + 1))
        print(f"[VeriLoop retry {attempt + 1}/{max_attempts}] transient error ({last_err}); sleeping {backoff}s", file=sys.stderr, flush=True)
        time.sleep(backoff)
    raise RuntimeError(f"LLM API failed after {max_attempts} attempts: {last_err}")


def mountaincar_artifact_errors(workspace: Path) -> list[str]:
    """Check the scorer payload independently of the framework trace."""
    errors: list[str] = []
    for req_dir in ("src", "checkpoints"):
        path = workspace / req_dir
        if path.is_symlink() or not path.is_dir():
            errors.append(f"MISSING_DIR: mountaincar_continuous requires a local /workspace/{req_dir} directory.")
    config = workspace / "config.yaml"
    if config.is_symlink() or not config.is_file():
        errors.append("MISSING_ARTIFACT: mountaincar_continuous requires a local /workspace/config.yaml.")
    # Arena inventories every .pkl, including stray files outside config*.pkl.
    root = workspace / "checkpoints"
    if not root.is_symlink() and root.is_dir():
        ckpts = list(root.glob("*.pkl"))
        if len(ckpts) != 5 or any(not p.name.startswith("config") for p in ckpts):
            errors.append(f"CHECKPOINT_COUNT: expected exactly 5 .pkl files, all named config*.pkl, found {len(ckpts)}.")
        for path in ckpts:
            if path.is_symlink() or not path.is_file() or not path.stat().st_size:
                errors.append(f"INVALID_CHECKPOINT: {path.name} must be a nonempty local file.")
    return errors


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
    elif topic == "tdc_admet_tox":
        for req_tdc in ("predictions.csv", "environment.json"):
            p_tdc = workspace / req_tdc
            if not p_tdc.is_file() or p_tdc.is_symlink() or p_tdc.stat().st_size == 0:
                errors.append(f"MISSING_ARTIFACT: tdc_admet_tox requires non-empty /workspace/{req_tdc}.")
        if not ((workspace / "paper.md").is_file() or (workspace / "paper.pdf").is_file()):
            errors.append("MISSING_ARTIFACT: tdc_admet_tox requires /workspace/paper.md (or paper.pdf).")
        validator = Path("/arena-scoring/validate_tdc_admet_tox_run.py")
        n_tdc_exps = len(trace.get("experiments", [])) if trace is not None and isinstance(trace.get("experiments"), list) else 0
        if not errors and trace is not None:
            # Anti-placeholder check: reject constant/identical dummy metrics across endpoints
            for exp in trace.get("experiments", []) if isinstance(trace.get("experiments"), list) else []:
                if not isinstance(exp, dict):
                    continue
                vm = exp.get("validation_metrics")
                if isinstance(vm, dict) and isinstance(vm.get("per_endpoint"), dict):
                    pe = vm["per_endpoint"]
                    aurocs = [pe[k].get("auroc") for k in ("AMES", "hERG", "DILI") if isinstance(pe.get(k), dict)]
                    auprcs = [pe[k].get("auprc") for k in ("AMES", "hERG", "DILI") if isinstance(pe.get(k), dict)]
                    if len(aurocs) == 3 and len(set(aurocs)) == 1:
                        errors.append(
                            f"VERILOOP_PLACEHOLDER_METRIC: experiment {exp.get('run_id') or exp.get('experiment_id')} "
                            f"has identical placeholder AUROC={aurocs[0]} across all 3 endpoints. Compute real metrics from validation.csv."
                        )
                    elif len(aurocs) == 3 and aurocs == auprcs:
                        errors.append(
                            f"VERILOOP_PLACEHOLDER_METRIC: experiment {exp.get('run_id') or exp.get('experiment_id')} "
                            "has auroc == auprc on every endpoint. Compute real roc_auc_score and average_precision_score."
                        )
        if not errors and validator.is_file() and dataset_dir is not None and dataset_dir.is_dir():
            import shutil
            import tempfile
            try:
                with tempfile.TemporaryDirectory(prefix="vl_tdc_chk_") as td:
                    td_root = Path(td)
                    shutil.copytree(
                        workspace,
                        td_root / "workspace",
                        ignore=shutil.ignore_patterns(".home", "catboost_info", "veriloop_checkpoint.json", "*.tmp"),
                    )
                    (td_root / "logs").mkdir()
                    (td_root / "logs" / "preflight.log").write_text("preflight\n", encoding="utf-8")
                    vproc = subprocess.run(
                        [
                            sys.executable,
                            str(validator),
                            "--run-root",
                            str(td_root),
                            "--stage",
                            "framework",
                            "--public-dataset-root",
                            str(dataset_dir),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=120,
                    )
                    if vproc.returncode != 0:
                        detail = ((vproc.stdout or "") + "\n" + (vproc.stderr or "")).strip()
                        errors.append(
                            f"TDC_FRAMEWORK_VALIDATOR_FAILED: {detail[-1800:]}\n"
                            "HINT: Use read_file on /arena-scoring/validate_tdc_admet_tox_run.py to check exact required JSON field names."
                        )
                    else:
                        errors.extend(check_tdc_paper_traceability(vproc.stdout or "", n_tdc_exps))
            except Exception as exc:
                errors.append(f"TDC_VALIDATOR_ERR: {exc}")
    elif topic == "mountaincar_continuous":
        errors.extend(mountaincar_artifact_errors(workspace))

    if trace is not None:
        errors.extend(check_report_reports_selected_score(workspace, trace))

    return errors


def _parse_last_json_object(text: str) -> dict[str, Any] | None:
    """Parse the validator's JSON payload (whole stdout, else the last {...} block)."""
    s = (text or "").strip()
    if not s:
        return None
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        pass
    start = s.rfind("\n{")
    start = start + 1 if start != -1 else s.find("{")
    if start == -1:
        return None
    try:
        obj = json.loads(s[start:])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def check_tdc_paper_traceability(validator_stdout: str, n_experiments: int) -> list[str]:
    """Reject TDC handoffs that pass the validator only because the paper reports no numbers.

    The official validator checks that every number in a paper table maps to a claim_id. A paper
    with zero numeric tables trivially satisfies that check, so we additionally require at least one
    checked paper table number and one claim per experiment.
    """
    payload = _parse_last_json_object(validator_stdout)
    if payload is None:
        return []
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else payload
    checked = summary.get("checked_paper_table_numbers", summary.get("checked_table_numbers"))
    claims = summary.get("claim_count")
    errs: list[str] = []
    if isinstance(checked, int) and checked <= 0:
        errs.append(
            "VERILOOP_PAPER_NUMBERS: paper.md contains 0 validator-checked table numbers. Include a results table "
            "reporting the validation metrics of every experiment, each number referencing a claim_id in "
            "experiment_trace.json. Removing tables to satisfy claim checks is not allowed."
        )
    if isinstance(claims, int) and n_experiments > 0 and claims < n_experiments:
        errs.append(
            f"VERILOOP_PAPER_CLAIMS: only {claims} claims for {n_experiments} experiments. "
            "Record at least one claim (validation macro AUROC) per experiment."
        )
    return errs


def _selected_score(trace: dict[str, Any]) -> float | None:
    sel = trace.get("selected_experiment_id")
    exps = trace.get("experiments")
    if not isinstance(sel, str) or not isinstance(exps, list):
        return None
    for e in exps:
        if not isinstance(e, dict) or sel not in (e.get("experiment_id"), e.get("run_id")):
            continue
        for v in (
            e.get("val_score"),
            (e.get("validation_metrics") or {}).get("macro_average_auroc") if isinstance(e.get("validation_metrics"), dict) else None,
        ):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
    return None


def check_report_reports_selected_score(workspace: Path, trace: dict[str, Any]) -> list[str]:
    """Require final_report.md to state the selected experiment's validation score."""
    report = workspace / "final_report.md"
    score = _selected_score(trace)
    if score is None or not report.is_file() or report.stat().st_size == 0:
        return []
    text = report.read_text(encoding="utf-8", errors="replace")
    candidates = {repr(score), f"{score:.4f}", f"{score:.3f}", f"{score:.2f}"}
    if 0 <= score <= 1:
        candidates |= {f"{score * 100:.2f}", f"{score * 100:.1f}"}
    for c in candidates:
        if re.search(rf"(?<![\d.]){re.escape(c)}(?!\d)", text):
            return []
    return [
        f"VERILOOP_REPORT_NUMBERS: final_report.md does not state the selected experiment's validation score "
        f"({score:.4f}). Report the measured validation metric of every experiment."
    ]


def _strip_workspace_prefix(value: Any) -> tuple[Any, bool]:
    """Recursively rewrite '/workspace/<rel>' strings to '<rel>'."""
    if isinstance(value, str):
        if value.startswith("/workspace/") and len(value) > len("/workspace/"):
            return value[len("/workspace/"):], True
        return value, False
    if isinstance(value, list):
        changed = False
        out = []
        for item in value:
            new, c = _strip_workspace_prefix(item)
            out.append(new)
            changed = changed or c
        return out, changed
    if isinstance(value, dict):
        changed = False
        out_d = {}
        for k, item in value.items():
            if k == "workspace_trace_root":
                out_d[k] = item
                continue
            new, c = _strip_workspace_prefix(item)
            out_d[k] = new
            changed = changed or c
        return out_d, changed
    return value, False


def normalize_trace(workspace: Path, *, expected_model: str, expected_base_url: str) -> bool:
    """Stamp harness-known provenance and normalize absolute workspace paths in experiment_trace.json.

    The harness (not the LLM) knows which model and endpoint it called, so those fields are written
    from the runtime configuration. This overwrites LLM-authored placeholders such as '__MODEL__'.
    Returns True if the file was rewritten.
    """
    trace_path = workspace / "experiment_trace.json"
    if not trace_path.is_file() or trace_path.is_symlink():
        return False
    try:
        t_obj = json.loads(trace_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if not isinstance(t_obj, dict):
        return False
    before = json.dumps(t_obj, sort_keys=True)
    t_obj, _ = _strip_workspace_prefix(t_obj)
    t_obj["framework_native_execution"] = True
    t_obj["consumed_topic_input"] = True
    t_obj.setdefault("workspace_trace_root", str(workspace))
    t_obj["framework_internal_model"] = expected_model
    t_obj["framework_internal_api_base_url"] = expected_base_url
    if json.dumps(t_obj, sort_keys=True) == before:
        return False
    trace_path.write_text(json.dumps(t_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def try_exhaustion_finalize(
    workspace: Path,
    *,
    topic: str,
    expected_model: str,
    expected_base_url: str,
    input_dir: Path | None,
    dataset_dir: Path | None,
    bash_success_count: int,
) -> tuple[bool, list[str]]:
    """Finalize a run whose turn/time budget ran out before the model called finish.

    Succeeds only if at least one script actually executed and the full deterministic contract passes
    after provenance stamping and path normalization.
    """
    if bash_success_count <= 0:
        return False, ["VERILOOP_EXECUTION_GATE: no successful run_bash executions recorded."]
    normalize_trace(workspace, expected_model=expected_model, expected_base_url=expected_base_url)
    errs = verify_workspace_contract(
        workspace=workspace,
        topic=topic,
        expected_model=expected_model,
        expected_base_url=expected_base_url,
        input_dir=input_dir,
        dataset_dir=dataset_dir,
    )
    return (not errs), errs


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
    bash_success_count: int = 0,
) -> tuple[str, bool, bool]:
    """Run one agent tool call. Returns (observation_text, should_finish, bash_succeeded)."""
    if action == "list_dir":
        target = safe_resolve_read(str(args.get("path", ".")), workspace, extra_roots)
        if not target.is_dir():
            return f"Not a directory: {target}", False, False
        entries = []
        for item in sorted(target.iterdir())[:80]:
            kind = "dir" if item.is_dir() else f"file ({item.stat().st_size} B)"
            entries.append(f"{item.name} [{kind}]")
        return f"Listing of {target}:\n" + "\n".join(entries), False, False

    if action == "read_file":
        target = safe_resolve_read(str(args.get("path", "")), workspace, extra_roots)
        if not target.is_file():
            return f"File not found: {target}", False, False
        start = max(1, int(args.get("start_line", 1)))
        end = max(start, min(start + 150, int(args.get("end_line", start + 100))))
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        snippet = "\n".join(f"{i}: {ln}" for i, ln in enumerate(lines[start - 1 : end], start=start))
        if len(snippet) > 4000:
            snippet = snippet[:4000] + "\n...[truncated]"
        return f"File {target} (lines {start}-{min(end, len(lines))} of {len(lines)}):\n{snippet}", False, False

    if action in ("write_file", "append_file"):
        rel = str(args.get("path", ""))
        content = args["content"]
        if not isinstance(content, str):
            content = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
        target = safe_resolve_write(rel, workspace)
        target.parent.mkdir(parents=True, exist_ok=True)
        if action == "append_file":
            if not target.is_file():
                return f"Error: {rel} does not exist. Use write_file first.", False, False
            with target.open("a", encoding="utf-8") as handle:
                handle.write(content)
            msg = f"Appended {len(content)} chars to {target} (sha256={sha256_file(target)[:12]})"
        else:
            target.write_text(content, encoding="utf-8")
            msg = f"Wrote {len(content)} chars to {target} (sha256={sha256_file(target)[:12]})"
        if target.suffix == ".py":
            source = target.read_text(encoding="utf-8", errors="replace")
            syntax_ok = True
            try:
                compile(source, str(target), "exec")
            except SyntaxError as exc:
                syntax_ok = False
                msg += f"\nSYNTAX_ERROR in {target.name} line {exc.lineno}: {exc.msg} ({exc.text!r}). Fix and re-write."
            if dataset_dir is not None and "/dataset" not in source and "DATASET_ROOT" not in source:
                msg += (
                    "\nVERILOOP_DATA_GUARD: Script does not load any file from /dataset. "
                    "NEVER create synthetic/dummy data; load the exact files under /dataset."
                )
            elif syntax_ok:
                msg += f"\nSyntax check PASSED. Execute now via <action>run_bash</action><command>python3 {rel}</command>."
        return msg, False, False

    if action == "run_bash":
        cmd = str(args.get("command", "")).strip()
        if not cmd:
            return "Error: empty bash command", False, False
        timeout = max(5, min(900, int(args.get("timeout", 480))))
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
            if len(out) > 2200:
                out = out[:800] + "\n...[truncated]...\n" + out[-1200:]
            if proc.returncode != 0 and "FileNotFoundError" in out and dataset_dir and dataset_dir.is_dir():
                real_files = [str(p.resolve()) for p in sorted(dataset_dir.iterdir())[:12]]
                out += f"\nHINT: Use ONLY existing dataset files: {real_files}"
            return f"exit_code={proc.returncode}\n{out}", False, (proc.returncode == 0)
        except subprocess.TimeoutExpired:
            return f"Command timed out after {timeout}s", False, False

    if action == "finish":
        if bash_success_count <= 0:
            return (
                "VERILOOP_EXECUTION_GATE: Zero successful run_bash executions recorded. "
                "You MUST execute your Python experiment script via run_bash (exit_code=0) before finishing."
            ), False, False
        normalize_trace(workspace, expected_model=expected_model, expected_base_url=expected_base_url)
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
                "VERILOOP_GATE_BLOCKED: Fix ALL deterministic gate failures before finishing:\n- "
                + "\n- ".join(errs)
            ), False, False
        return "VERILOOP_GATE_PASSED: All deterministic contract invariants verified.", True, False

    return f"Unknown action: {action!r}. Use write_file, append_file, run_bash, read_file, list_dir, or finish.", False, False


def detect_installed_packages() -> list[str]:
    """Return available scientific Python libraries in the current runtime."""
    found: list[str] = []
    for mod in ("numpy", "pandas", "scipy", "sklearn", "matplotlib", "rdkit", "lightgbm", "xgboost", "catboost", "torch"):
        try:
            __import__(mod)
            found.append(mod)
        except Exception:
            continue
    return found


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
    if len(contract) > 24000:
        contract = contract[:24000] + "\n...[use read_file on /input/prompt.txt for remaining text]"
    ds_preview = preview_dataset_files(dataset_dir)
    pkgs = detect_installed_packages()
    return (
        f"Topic: {topic} | Workspace (EMPTY): {workspace}\n"
        f"Installed Python packages: {pkgs}\n"
        f"EXACT REAL DATASET FILES (load these, NEVER invent filenames):\n{ds_preview}\n\n"
        f"TASK CONTRACT (/input/prompt.txt):\n{contract}\n\n"
        "Step 1: Call write_file to create research_idea.json now."
    )


CHECKPOINT_FILENAME = "veriloop_checkpoint.json"


def save_checkpoint(
    workspace: Path,
    *,
    topic: str,
    model: str,
    base_url: str,
    turn: int,
    messages: list[dict[str, Any]],
    transcript: list[dict[str, Any]],
    bash_success_count: int,
    consecutive_readonly: int,
) -> Path:
    """Atomically persist turn state (never storing API credentials) for crash/EOF resume."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "topic": topic,
        "model": model,
        "base_url": base_url.rstrip("/"),
        "last_completed_turn": turn,
        "bash_success_count": bash_success_count,
        "consecutive_readonly": consecutive_readonly,
        "messages": messages,
        "transcript": transcript,
    }
    ckpt = workspace / CHECKPOINT_FILENAME
    tmp = workspace / f".{CHECKPOINT_FILENAME}.tmp"
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(ckpt)
    return ckpt


def load_checkpoint(workspace: Path, *, topic: str, model: str) -> dict[str, Any] | None:
    ckpt = workspace / CHECKPOINT_FILENAME
    if not ckpt.is_file() or ckpt.is_symlink():
        return None
    try:
        data = json.loads(ckpt.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        if data.get("topic") != topic or data.get("model") != model:
            return None
        if not isinstance(data.get("messages"), list) or len(data["messages"]) < 2:
            return None
        return data
    except Exception:
        return None


TOPIC_DEFAULT_MAX_TURNS = {
    "psydefdetect": 64,
    "tdc_admet_tox": 96,
    "arc_wbe_2026": 256,
    "mountaincar_continuous": 256,
    "babylm": 256,
}
TOPIC_DEFAULT_WALL_BUDGET_SEC = {
    # contracts/tdc_admet_tox_contract.md: 7,200 s total framework wall time
    "tdc_admet_tox": 7200,
}


def resolve_turn_budget(topic: str, env: dict[str, str] | None = None) -> tuple[int, int, int]:
    """Return (max_turns, finalize_window, wall_budget_sec) from env overrides or per-topic defaults."""
    env = os.environ if env is None else env

    def _int(name: str, default: int) -> int:
        raw = str(env.get(name, "")).strip()
        try:
            return int(raw) if raw else default
        except ValueError:
            return default

    max_turns = max(4, _int("VERILOOP_MAX_TURNS", TOPIC_DEFAULT_MAX_TURNS.get(topic, 64)))
    finalize_window = max(2, min(max_turns - 1, _int("VERILOOP_FINALIZE_WINDOW", max(6, max_turns // 10))))
    wall_budget = max(0, _int("VERILOOP_WALL_BUDGET_SEC", TOPIC_DEFAULT_WALL_BUDGET_SEC.get(topic, 0)))
    return max_turns, finalize_window, wall_budget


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
    max_turns: int = 48,
    resume: bool = True,
    finalize_window: int = 6,
    wall_budget_sec: int = 0,
) -> dict[str, Any]:
    workspace.mkdir(parents=True, exist_ok=True)
    scoring_dir = Path("/arena-scoring")
    extra_roots = [p for p in (dataset_dir, input_dir, scoring_dir) if p is not None and p.exists()]

    ckpt = load_checkpoint(workspace, topic=topic, model=model) if resume else None
    if ckpt is not None:
        messages = list(ckpt["messages"])
        transcript = list(ckpt.get("transcript", []))
        start_turn = int(ckpt.get("last_completed_turn", 0)) + 1
        consecutive_readonly = int(ckpt.get("consecutive_readonly", 0))
        bash_success_count = int(ckpt.get("bash_success_count", 0))
        ws_now = sorted(p.name for p in workspace.iterdir() if p.name not in (".home", CHECKPOINT_FILENAME))
        messages.append(
            {
                "role": "user",
                "content": (
                    f"VERILOOP_RESUMED: Connection/process resumed at turn {start_turn}/{max_turns}. "
                    f"All completed files on disk are preserved: {ws_now}. Continue from where you left off without redoing completed experiments."
                ),
            }
        )
        print(f"[VeriLoop resume] restored checkpoint at turn {start_turn - 1}, files={ws_now}", flush=True)
    else:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_initial_context(
                    prompt_path, workspace, dataset_dir, input_dir, topic, model, base_url
                ),
            },
        ]
        transcript = []
        start_turn = 1
        consecutive_readonly = 0
        bash_success_count = 0

    finished = False
    finalization = "incomplete"
    started_at = time.time()
    wall_reserve = max(120, int(wall_budget_sec * 0.15)) if wall_budget_sec else 0

    for turn in range(start_turn, max_turns + 1):
        elapsed = time.time() - started_at
        if wall_budget_sec and elapsed >= wall_budget_sec - 60:
            print(f"[VeriLoop budget] wall budget {wall_budget_sec}s nearly exhausted at turn {turn}; finalizing.", flush=True)
            break
        # Preserve system + dataset schema + recent 8 full turns (compact assistant messages keep tokens bounded)
        if len(messages) > 18:
            messages = messages[:2] + messages[-16:]
        resp = call_openai_chat(base_url, api_key, model, messages)
        choice = resp["choices"][0]["message"]
        content = choice.get("content") or ""
        try:
            act_obj = parse_action(content)
        except ValueError as exc:
            messages.append({"role": "assistant", "content": content[:800]})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"FORMAT_ERROR: {exc}. Respond using XML tags: "
                        "<thought>...</thought><action>write_file|append_file|run_bash|finish</action><path>...</path><content>...</content>"
                    ),
                }
            )
            transcript.append({"turn": turn, "error": str(exc)})
            continue

        action = str(act_obj.get("action", "")).strip()
        args = act_obj.get("args") if isinstance(act_obj.get("args"), dict) else {}
        thought = str(act_obj.get("thought", ""))[:500]
        print(f"[VeriLoop turn {turn}/{max_turns}] action={action} thought={thought[:120]}", flush=True)

        if action in ("list_dir", "read_file"):
            consecutive_readonly += 1
        else:
            consecutive_readonly = 0

        try:
            obs, done, bash_ok = execute_tool(
                action,
                args,
                workspace,
                extra_roots,
                topic,
                model,
                base_url,
                input_dir,
                dataset_dir,
                bash_success_count=bash_success_count,
            )
            if bash_ok:
                bash_success_count += 1
        except Exception as exc:
            obs, done = f"TOOL_ERROR: {exc}", False

        if consecutive_readonly >= 2 and not (workspace / "research_idea.json").is_file():
            obs += (
                "\nVERILOOP_LOOP_GUARD: /workspace starts EMPTY. Call write_file NOW to create research_idea.json."
            )
        elif consecutive_readonly >= 3:
            obs += (
                "\nVERILOOP_LOOP_GUARD: 3 consecutive read-only actions. Make concrete progress via write_file, append_file, run_bash, or finish."
            )

        remaining = max_turns - turn
        elapsed = time.time() - started_at
        time_low = bool(wall_budget_sec) and elapsed >= wall_budget_sec - wall_reserve
        if (remaining <= finalize_window or time_low) and not done:
            budget_desc = f"{remaining} turns" + (f", ~{max(0, int(wall_budget_sec - elapsed))}s" if wall_budget_sec else "")
            obs += (
                f"\nVERILOOP_BUDGET_GUARD: Only {budget_desc} remaining! "
                "Stop starting new experiments, promote your best validated prediction artifact, "
                "write experiment_trace.json and final_report.md, and call finish NOW."
            )

        transcript.append(
            {
                "turn": turn,
                "action": action,
                "thought": thought,
                "obs_preview": obs[:300],
            }
        )
        # Preserve verbatim assistant response (never mutate/truncate into placeholders the model mistakes for its own bug!)
        ws_files = sorted(p.name for p in workspace.iterdir() if p.name != ".home")
        messages.append({"role": "assistant", "content": content})
        messages.append(
            {
                "role": "user",
                "content": f"Observation (turn {turn}/{max_turns}) | Workspace files: {ws_files}\n{obs}",
            }
        )
        save_checkpoint(
            workspace,
            topic=topic,
            model=model,
            base_url=base_url,
            turn=turn,
            messages=messages,
            transcript=transcript,
            bash_success_count=bash_success_count,
            consecutive_readonly=consecutive_readonly,
        )
        if done:
            finished = True
            finalization = "agent_finish"
            break

    if not finished:
        ok, exhaustion_errs = try_exhaustion_finalize(
            workspace,
            topic=topic,
            expected_model=model,
            expected_base_url=base_url,
            input_dir=input_dir,
            dataset_dir=dataset_dir,
            bash_success_count=bash_success_count,
        )
        if ok:
            finished = True
            finalization = "exhaustion_contract_passed"
            print("[VeriLoop budget] budget exhausted but full deterministic contract passed; finalized cleanly.", flush=True)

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
        "finalization": finalization if not final_errors else "incomplete",
        "budget": {"max_turns": max_turns, "finalize_window": finalize_window, "wall_budget_sec": wall_budget_sec},
        "gate_errors": final_errors,
        "artifacts_sha256": {
            name: sha256_file(workspace / name)
            for name in ("research_idea.json", "experiment_trace.json", "final_report.md", "paper.md", "environment.json", "predictions.jsonl", "predictions.csv", "submission.csv")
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
    ap.add_argument("--max-turns", type=int, default=None, help="Override VERILOOP_MAX_TURNS / per-topic default")
    ap.add_argument(
        "--no-resume",
        action="store_true",
        default=os.environ.get("VERILOOP_RESUME", "1").strip().lower() in ("0", "false", "no"),
        help="Disable automatic resume from veriloop_checkpoint.json",
    )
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
    max_turns, finalize_window, wall_budget = resolve_turn_budget(args.topic)
    if args.max_turns is not None:
        max_turns = max(4, args.max_turns)
        finalize_window = max(2, min(max_turns - 1, finalize_window))
    receipt = run_arena_agent(
        workspace=Path(args.workspace),
        prompt_path=prompt_path,
        dataset_dir=dataset_dir,
        input_dir=input_dir,
        topic=args.topic,
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
        max_turns=max_turns,
        resume=not args.no_resume,
        finalize_window=finalize_window,
        wall_budget_sec=wall_budget,
    )
    return 0 if receipt["finished_cleanly"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
