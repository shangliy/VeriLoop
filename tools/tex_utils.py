#!/usr/bin/env python3
"""Zero-dependency LaTeX recursive \\input / \\include expander & provenance helpers.

Ensures every VeriLoop manuscript auditor (`gate`, `doctor`, `accept-cal`, `jury`,
`rigor`, `checklist`, `submit-gate`) inspects the FULL expanded manuscript when given
a multi-file root `.tex` (e.g. `paper/main.tex` using `\\input{sec/...}`), preventing
silent false-passes on thin wrapper files.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

_INPUT_CMD_RE = re.compile(r"\\(?:input|include)\s*\{([^}]+)\}")


def _strip_unescaped_comment(line: str) -> str:
    """Return prefix of a LaTeX line before the first unescaped `%`."""
    idx = 0
    while idx < len(line):
        pos = line.find("%", idx)
        if pos == -1:
            return line
        bs = 0
        j = pos - 1
        while j >= 0 and line[j] == "\\":
            bs += 1
            j -= 1
        if bs % 2 == 0:
            return line[:pos]
        idx = pos + 1
    return line


def _resolve_tex_include(rel: str, current_dir: Path, root_dir: Path) -> Path | None:
    rel_clean = rel.strip()
    if not rel_clean:
        return None
    candidates = [rel_clean]
    if not rel_clean.endswith(".tex"):
        candidates.append(f"{rel_clean}.tex")
    for base in (current_dir, root_dir):
        for cand_name in candidates:
            p = (base / cand_name).resolve()
            if p.is_file():
                return p
    return None


def expand_latex_file(
    paper_path: Path,
    *,
    root_dir: Path | None = None,
    _visited: set[Path] | None = None,
) -> tuple[str, list[tuple[str, int, str]], list[str]]:
    """Recursively expand \\input{...} and \\include{...} in a LaTeX file.

    Returns:
      (expanded_text, line_map, included_files)
    where `line_map` is a list of `(source_label, line_no, line_text)` tuples and
    `included_files` lists resolved relative paths of all expanded child files.
    """
    resolved = paper_path.resolve()
    base_root = (root_dir or resolved.parent).resolve()
    visited = set(_visited or set())
    visited.add(resolved)

    try:
        src_label = str(resolved.relative_to(base_root))
    except ValueError:
        src_label = resolved.name

    raw = resolved.read_text(encoding="utf-8", errors="ignore")
    expanded_parts: list[str] = []
    line_map: list[tuple[str, int, str]] = []
    included_files: list[str] = []

    for lno, ln in enumerate(raw.splitlines(), 1):
        code_part = _strip_unescaped_comment(ln)
        matches = list(_INPUT_CMD_RE.finditer(code_part))
        if not matches:
            expanded_parts.append(ln)
            line_map.append((src_label, lno, ln))
            continue

        # Handle both standalone and inline \input{...} / \include{...}
        cursor = 0
        line_buf: list[str] = []
        expanded_any = False
        for m in matches:
            prefix = code_part[cursor:m.start()]
            if prefix:
                line_buf.append(prefix)
            target = _resolve_tex_include(m.group(1), resolved.parent, base_root)
            if target is not None and target not in visited:
                expanded_any = True
                if "".join(line_buf).strip():
                    pre_str = "".join(line_buf)
                    expanded_parts.append(pre_str)
                    line_map.append((src_label, lno, pre_str))
                    line_buf = []
                else:
                    line_buf = []
                try:
                    child_label = str(target.relative_to(base_root))
                except ValueError:
                    child_label = target.name
                included_files.append(child_label)
                c_txt, c_map, c_inc = expand_latex_file(target, root_dir=base_root, _visited=visited)
                expanded_parts.append(c_txt)
                line_map.extend(c_map)
                included_files.extend(c_inc)
            else:
                line_buf.append(m.group(0))
            cursor = m.end()

        suffix = ln[cursor:]
        if suffix:
            line_buf.append(suffix)
        tail = "".join(line_buf)
        if not expanded_any or tail.strip():
            expanded_parts.append(tail)
            line_map.append((src_label, lno, tail))

    return "\n".join(expanded_parts), line_map, included_files


def read_manuscript_text(path: str | Path) -> str:
    """Read `.tex` (with recursive \\input/\\include expansion) or plain text/Markdown."""
    p = Path(path)
    if p.suffix.lower() == ".tex":
        expanded, _, _ = expand_latex_file(p)
        return expanded
    return p.read_text(encoding="utf-8", errors="ignore")


def compute_manuscript_sha256(path: str | Path) -> str:
    """Compute canonical 16-hex SHA-256 over the full expanded manuscript."""
    txt = read_manuscript_text(path)
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()[:16]
