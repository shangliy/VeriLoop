"""Read-only matched audit of the two upstream DataLeakage collections."""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from tools.pdf_audit import UNRESOLVED_RE, OVERFULL_RE  # noqa: E402

UP = ROOT / "external/AIScientistPitfalls"
TRACE = ROOT / "skills/research-loop/scripts/trace_numbers.py"
REV = "2725bda6740ac5c788e3283ad74028d6c660f316"
NAMES = ["AI Scientist v2", "AgentLaboratory"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def measure(path, workflow):
    if workflow == NAMES[0]:
        candidates = sorted(path.glob("*reflection_final_page_limit.pdf")) or sorted(
            path.glob("*reflection1.pdf")
        )
        compile_log = path / "latex/template.log"
        logs = sorted((path / "logs").rglob("journal.json"))
    else:
        candidates = [path / "tex/temp.pdf"]
        compile_log = path / "tex/temp.log"
        logs = [path / "src/experiment_output.log"]
    if len(candidates) != 1 or not logs:
        raise ValueError(path)
    pdf = candidates[0]
    raw = pdf.read_bytes()
    text = subprocess.run(
        ["pdftotext", "-", "-"], input=raw, capture_output=True, check=True, timeout=30
    ).stdout
    if not text.strip():
        raise ValueError("empty report")
    hashes = {}
    output = []
    for log in logs:
        data = log.read_bytes()
        hashes[str(log.relative_to(path))] = sha(data)
        if workflow == NAMES[0]:
            for node in json.loads(data)["nodes"]:
                parts = node.get("_term_out") or []
                output.append("".join(parts))
        else:
            output.append(data.decode(errors="replace"))
    stdout = "\n".join(output)
    if not stdout.strip():
        raise ValueError(f"empty stdout: {path}")
    with tempfile.TemporaryDirectory() as td:
        report = Path(td) / "report.txt"
        report.write_bytes(text)
        log = Path(td) / "stdout.log"
        log.write_text(stdout)

        def trace_at(minimum):
            p = subprocess.run(
                [
                    sys.executable,
                    str(TRACE),
                    str(report),
                    "--logs",
                    str(log),
                    "--json",
                    "--min-decimals",
                    str(minimum),
                ],
                capture_output=True,
                text=True,
                timeout=90,
            )
            if p.returncode not in (0, 1):
                raise ValueError(p.stderr)
            trace = json.loads(p.stdout)
            checked = trace["traced"] + sum(
                len(trace[k]) for k in ("untraced", "wrong_logs", "sign_mismatches")
            )
            return dict(
                checked=checked, matched=trace["traced"], flagged=bool(p.returncode)
            )

        primary = trace_at(3)
        sensitivity = {str(n): trace_at(n) for n in (1, 2)}
    compile_data = compile_log.read_bytes()
    return dict(
        pdf=pdf.name,
        pdf_sha256=sha(raw),
        log_files=hashes,
        stdout_bytes=len(stdout.encode()),
        compile_sha256=sha(compile_data),
        unresolved=len(UNRESOLVED_RE.findall(text.decode())),
        overfull=sum(
            float(n) >= 10
            for n in OVERFULL_RE.findall(compile_data.decode(errors="replace"))
        ),
        **primary,
        sensitivity=sensitivity,
    )


def summarize(rows):
    return dict(
        n=len(rows),
        unresolved=sum(r["unresolved"] > 0 for r in rows),
        overfull=sum(r["overfull"] > 0 for r in rows),
        covered=sum(r["checked"] > 0 for r in rows),
        flagged=sum(r["flagged"] for r in rows if r["checked"]),
        checked=sum(r["checked"] for r in rows),
        matched=sum(r["matched"] for r in rows),
        stdout_bytes=sum(r["stdout_bytes"] for r in rows),
    )


def run():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(UP), *args], text=True).strip()

    if git("rev-parse", "HEAD") != REV or git("status", "--porcelain", "--ignored"):
        raise ValueError("unexpected upstream checkout")
    tasks = {}
    for workflow in NAMES:
        base = UP / workflow / "generated_research/DataLeakage"
        for path in sorted(base.glob("*/*")):
            if path.is_dir():
                tasks.setdefault(str(path.relative_to(base)), {})[workflow] = measure(
                    path, workflow
                )
    if len(tasks) != 20 or any(set(task) != set(NAMES) for task in tasks.values()):
        raise ValueError("incomplete paired corpus")
    return dict(
        revision=REV,
        tracer=sha(TRACE.read_bytes()),
        pdf_audit=sha((ROOT / "tools/pdf_audit.py").read_bytes()),
        summary={
            name: summarize([task[name] for task in tasks.values()]) for name in NAMES
        },
        tasks=tasks,
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
