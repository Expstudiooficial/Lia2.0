"""Bounded Persistent Mode with AST-verified, human-approved self-improvement proposals.

All scans and proposals are pure Python stdlib (100% NTOC/PI). Every check uses
Python's `ast` module so triple-quoted string literals and comments are never
misidentified as code. Nothing is ever written to disk without explicit user
approval through ProjectSpace.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
import re

from .project_actions import fix as diagnostics_fix
from .project_space import SENSITIVE

PROTECTED_NAMES = {"NTOC.md", ".gitignore"}
MAX_SCAN_BYTES = 200_000


@dataclass(frozen=True)
class Improvement:
    path: str
    rule: str
    summary: str
    before: str
    after: str


def _is_protected(rel_path: str) -> bool:
    p = Path(rel_path)
    if p.name in PROTECTED_NAMES:
        return True
    if any(part.startswith(".") for part in p.parts):
        return True
    if SENSITIVE.search(rel_path):
        return True
    return False


def _remove_lines(source: str, line_numbers: set[int]) -> str:
    lines = source.splitlines(keepends=True)
    return "".join(line for idx, line in enumerate(lines, start=1) if idx not in line_numbers)


def _remove_duplicate_imports(source: str, tree: ast.Module) -> tuple[str, str] | None:
    lines = source.splitlines()
    seen: set[str] = set()
    to_remove: list[int] = []
    for node in tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if node.end_lineno is None or node.lineno != node.end_lineno:
            continue
        raw_line = lines[node.lineno - 1]
        if "# noqa" in raw_line:
            continue
        key = ast.unparse(node)
        if key in seen:
            to_remove.append(node.lineno)
        else:
            seen.add(key)
    if not to_remove:
        return None
    after = _remove_lines(source, set(to_remove))
    try:
        ast.parse(after)
    except SyntaxError:
        return None
    lines_str = ", ".join(str(n) for n in to_remove[:5])
    return after, f"Remove duplicate top-level import line(s): {lines_str}."


def _replace_bare_except(source: str, tree: ast.Module) -> tuple[str, str] | None:
    bare_lines = {
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.ExceptHandler) and node.type is None
    }
    if not bare_lines:
        return None
    lines = source.splitlines(keepends=True)
    changed = 0
    for idx in bare_lines:
        if 1 <= idx <= len(lines):
            updated = re.sub(
                r"^([ \t]*)except\s*:",
                r"\1except Exception:",
                lines[idx - 1],
                count=1,
            )
            if updated != lines[idx - 1]:
                lines[idx - 1] = updated
                changed += 1
    if not changed:
        return None
    after = "".join(lines)
    try:
        ast.parse(after)
    except SyntaxError:
        return None
    return after, f"Replace {changed} bare `except:` clause(s) with `except Exception:`."


def _defines_dunder_all(tree: ast.Module) -> bool:
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                return True
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == "__all__":
                return True
    return False


def _collect_referenced_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    import_nodes = {
        id(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
    }

    def add_annotation_names(ann) -> None:
        if ann is None:
            return
        if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
            names.update(re.findall(r"\b[A-Za-z_][A-Za-z_0-9]*\b", ann.value))
        else:
            for sub in ast.walk(ann):
                if isinstance(sub, ast.Name):
                    names.add(sub.id)
                elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    names.update(re.findall(r"\b[A-Za-z_][A-Za-z_0-9]*\b", sub.value))

    for node in ast.walk(tree):
        if id(node) in import_nodes:
            continue
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            add_annotation_names(node.annotation)
        elif isinstance(node, ast.AnnAssign):
            add_annotation_names(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add_annotation_names(node.returns)
    return names


def _remove_unused_imports(source: str, path: str, tree: ast.Module) -> tuple[str, str] | None:
    if Path(path).name == "__init__.py" or _defines_dunder_all(tree):
        return None
    lines = source.splitlines()
    used = _collect_referenced_names(tree)
    to_remove: list[tuple[int, str]] = []
    for node in tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if node.end_lineno is None or node.lineno != node.end_lineno:
            continue
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        if len(node.names) != 1:
            continue
        alias = node.names[0]
        if alias.name == "*":
            continue
        raw_line = lines[node.lineno - 1]
        if "# noqa" in raw_line or "# type: ignore" in raw_line:
            continue
        bound = alias.asname or alias.name.split(".")[0]
        if bound not in used:
            to_remove.append((node.lineno, bound))
    if not to_remove:
        return None
    after = _remove_lines(source, {ln for ln, _ in to_remove})
    try:
        ast.parse(after)
    except SyntaxError:
        return None
    summary = ", ".join(f"{name} (L{ln})" for ln, name in to_remove[:5])
    return after, f"Remove unused top-level import(s): {summary}."


def _remove_redundant_pass(source: str, tree: ast.Module) -> tuple[str, str] | None:
    lines = source.splitlines()
    to_remove: list[int] = []
    for node in ast.walk(tree):
        for attr in ("body", "orelse", "finalbody"):
            suite = getattr(node, attr, None)
            if isinstance(suite, list) and len(suite) > 1:
                for stmt in suite:
                    if isinstance(stmt, ast.Pass) and stmt.lineno == stmt.end_lineno:
                        if "# noqa" not in lines[stmt.lineno - 1]:
                            to_remove.append(stmt.lineno)
    if not to_remove:
        return None
    after = _remove_lines(source, set(to_remove))
    try:
        ast.parse(after)
    except SyntaxError:
        return None
    lines_str = ", ".join(str(n) for n in sorted(set(to_remove))[:5])
    return after, f"Remove redundant `pass` statement(s) at line(s): {lines_str}."


def _check_file(path: str, body: str, rejected: set[tuple[str, str]]) -> list[Improvement]:
    found: list[Improvement] = []
    if _is_protected(path) or not path.endswith(".py"):
        return found
    if len(body.encode("utf-8", errors="ignore")) > MAX_SCAN_BYTES:
        return found

    if (path, "diagnostics_fix") not in rejected:
        try:
            repaired, note = diagnostics_fix(body, path)
            if repaired != body:
                ast.parse(repaired)
                found.append(
                    Improvement(
                        path=path,
                        rule="diagnostics_fix",
                        summary=note,
                        before=body,
                        after=repaired,
                    )
                )
        except Exception:
            pass

    try:
        tree = ast.parse(body)
    except SyntaxError:
        return found

    if (path, "duplicate_import") not in rejected:
        res = _remove_duplicate_imports(body, tree)
        if res is not None:
            after, note = res
            found.append(
                Improvement(
                    path=path,
                    rule="duplicate_import",
                    summary=note,
                    before=body,
                    after=after,
                )
            )

    if (path, "bare_except") not in rejected:
        res = _replace_bare_except(body, tree)
        if res is not None:
            after, note = res
            found.append(
                Improvement(
                    path=path,
                    rule="bare_except",
                    summary=note,
                    before=body,
                    after=after,
                )
            )

    if (path, "unused_import") not in rejected:
        res = _remove_unused_imports(body, path, tree)
        if res is not None:
            after, note = res
            found.append(
                Improvement(
                    path=path,
                    rule="unused_import",
                    summary=note,
                    before=body,
                    after=after,
                )
            )

    if (path, "redundant_pass") not in rejected:
        res = _remove_redundant_pass(body, tree)
        if res is not None:
            after, note = res
            found.append(
                Improvement(
                    path=path,
                    rule="redundant_pass",
                    summary=note,
                    before=body,
                    after=after,
                )
            )
    return found


def scan_improvements(project, rejected: set[tuple[str, str]] | None = None) -> list[Improvement]:
    """Scan all safe Python files in a ProjectSpace and return AST-verified proposals."""
    skip = rejected or set()
    items: list[Improvement] = []
    for path in getattr(project, "files", ()):
        if _is_protected(path) or not path.endswith(".py"):
            continue
        try:
            doc = project.read(path)
        except Exception:
            continue
        items.extend(_check_file(path, doc.body, skip))
    return items


def run_quick_eval(project) -> dict[str, object]:
    """Inspect available local eval/test entrypoints without running arbitrary code."""
    root = Path(getattr(project, "root", "."))
    has_evals = (root / "evals" / "run_evals.py").is_file()
    tests_dir = root / "tests"
    test_count = len(list(tests_dir.glob("test_*.py"))) if tests_dir.is_dir() else 0
    return {
        "has_evals": has_evals,
        "test_files": test_count,
        "eval_command": "python evals/run_evals.py" if has_evals else "",
        "test_command": "python -m unittest discover tests" if test_count else "",
    }


@dataclass
class PersistentSession:
    round_num: int = 0
    max_rounds: int = 25
    rejected: set[tuple[str, str]] = field(default_factory=set)
    applied: list[str] = field(default_factory=list)
    stopped: bool = False

    def reject(self, item: Improvement) -> None:
        self.rejected.add((item.path, item.rule))

    def next_improvement(self, project) -> Improvement | None:
        if self.stopped or self.round_num > self.max_rounds:
            return None
        for path in getattr(project, "files", ()):
            if _is_protected(path) or not path.endswith(".py"):
                continue
            try:
                doc = project.read(path)
            except Exception:
                continue
            candidates = _check_file(path, doc.body, self.rejected)
            if candidates:
                return candidates[0]
        return None

    def task_items(self, status_note: str = "") -> list[tuple[str, str]]:
        state = "done" if (self.stopped or self.round_num >= self.max_rounds) else "doing"
        items: list[tuple[str, str]] = [
            (state, f"Round {self.round_num}/{self.max_rounds} (bounded persistent loop)"),
            ("done", f"Approved & applied: {len(self.applied)} file(s)"),
            ("done", f"Rejected (skipped): {len(self.rejected)} rule(s)"),
        ]
        if status_note:
            items.append(("doing" if state == "doing" else "done", status_note))
        return items
