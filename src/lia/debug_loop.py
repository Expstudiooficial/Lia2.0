"""AST codebase analyzer and bounded autonomous debug/repair loop (pure stdlib NTOC)."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys

from . import diagnostics
from .project_actions import fix as fix_python_source


@dataclass(frozen=True)
class DebugReport:
    passed: bool
    rounds: int
    repairs: tuple[str, ...]
    stdout: str
    stderr: str


def analyze_codebase(root: Path) -> dict:
    """Parse all Python files under `root` with `ast` and build a symbol & dependency map."""
    symbols: dict[str, list[str]] = {}
    imports: dict[str, list[str]] = {}
    test_files: list[str] = []
    for path in sorted(Path(root).rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        if any(part.startswith(".") or part == "__pycache__" for part in path.parts):
            continue
        if path.name.startswith("test_") or path.name.endswith("_test.py"):
            test_files.append(rel)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError):
            continue
        syms = []
        imps = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                syms.append(node.name)
            elif isinstance(node, ast.Import):
                imps.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imps.append(node.module)
        symbols[rel] = sorted(set(syms))
        imports[rel] = sorted(set(imps))
    return {"symbols": symbols, "imports": imports, "test_files": test_files}


def _run_unittests(root: Path, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", ".", "-v"],
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _try_repair_file(path: Path, stderr: str) -> str | None:
    try:
        before = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    # 1. Conservative AST/diagnostics repair (missing ':', NameError typo, etc.)
    try:
        after, note = fix_python_source(before, path.name)
        if after != before:
            ast.parse(after)
            path.write_text(after, encoding="utf-8")
            return f"{path.name}: {note}"
    except (ValueError, SyntaxError):
        pass
    # 2. Missing stdlib import detected from NameError in traceback
    m_name = re.search(r"NameError: name '([a-zA-Z_][a-zA-Z0-9_]*)' is not defined", stderr)
    if m_name:
        mod = m_name.group(1)
        if mod in {"math", "json", "re", "os", "sys", "time", "datetime", "pathlib", "csv", "collections", "itertools", "functools"}:
            if f"import {mod}" not in before:
                after = f"import {mod}\n" + before
                try:
                    ast.parse(after)
                    path.write_text(after, encoding="utf-8")
                    return f"{path.name}: added missing stdlib import '{mod}'."
                except SyntaxError:
                    return None
    return None


def run_debug_loop(root: Path, *, max_rounds: int = 5, timeout: int = 20) -> DebugReport:
    """Run unit tests, diagnose failures, apply safe checkpointed repairs, and re-verify."""
    root = Path(root)
    repairs: list[str] = []
    last_out = ""
    last_err = ""
    for round_idx in range(1, max_rounds + 1):
        proc = _run_unittests(root, timeout)
        last_out = proc.stdout
        last_err = proc.stderr
        if proc.returncode == 0:
            return DebugReport(True, round_idx, tuple(repairs), last_out, last_err)
        repaired = False
        for py in sorted(root.rglob("*.py")):
            if "__pycache__" in py.parts:
                continue
            backup = py.read_text(encoding="utf-8")
            note = _try_repair_file(py, last_err + "\n" + last_out)
            if note:
                # Guard: confirm no new syntax error introduced
                try:
                    found = diagnostics.inspect(py.read_text(encoding="utf-8"), py.name)
                    if any(f.code == "SyntaxError" for f in found):
                        py.write_text(backup, encoding="utf-8")
                        continue
                except Exception:
                    py.write_text(backup, encoding="utf-8")
                    continue
                repairs.append(note)
                repaired = True
                break
        if not repaired:
            break
    return DebugReport(False, max_rounds if repairs else 1, tuple(repairs), last_out, last_err)


def modify_python_project(
    root: Path,
    target_file: str,
    feature_prompt: str,
    test_code: str | None = None,
) -> DebugReport:
    """Synthesize a Python feature into `target_file`, optionally add tests, and run the debug loop."""
    from .code_synth import synthesize_code

    root = Path(root)
    target = root / target_file
    synth = synthesize_code(feature_prompt, "python")
    if synth is None:
        return DebugReport(False, 0, (), "", f"Could not synthesize feature for: {feature_prompt}")
    _sym, code, _note = synth
    orig = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text((orig.rstrip() + "\n\n" + code.strip() + "\n").lstrip(), encoding="utf-8")
    if test_code:
        test_path = root / f"test_added_{Path(target_file).stem}.py"
        test_path.write_text(test_code, encoding="utf-8")
    return run_debug_loop(root)
