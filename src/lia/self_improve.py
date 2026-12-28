"""Bounded Persistent Mode with human-approved self-improvement proposals.

All scans and proposals are pure Python stdlib (100% NTOC/PI). Every edit
is AST-verified before it can be shown, and nothing is ever written to disk
without explicit user approval through ProjectSpace.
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


def _remove_duplicate_imports(source: str) -> tuple[str, str] | None:
    lines = source.splitlines(keepends=True)
    seen: set[str] = set()
    kept: list[str] = []
    removed: list[int] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if (
            not line.startswith((" ", "\t"))
            and re.match(r"^(?:import|from)\s+[A-Za-z_][\w.,\s*]+$", stripped)
            and "#" not in stripped
            and "(" not in stripped
        ):
            key = " ".join(stripped.split())
            if key in seen:
                removed.append(idx)
                continue
            seen.add(key)
        kept.append(line)
    if not removed:
        return None
    after = "".join(kept)
    try:
        ast.parse(after)
    except SyntaxError:
        return None
    lines_str = ", ".join(str(n) for n in removed[:5])
    return after, f"Remove duplicate top-level import line(s): {lines_str}."


def _replace_bare_except(source: str) -> tuple[str, str] | None:
    pattern = re.compile(r"^([ \t]*)except\s*:\s*(#.*)?$", re.M)
    count = 0

    def repl(m):
        nonlocal count
        count += 1
        comment = f"  {m.group(2)}" if m.group(2) else ""
        return f"{m.group(1)}except Exception:{comment}"

    after = pattern.sub(repl, source)
    if not count or after == source:
        return None
    try:
        ast.parse(after)
    except SyntaxError:
        return None
    return after, f"Replace {count} bare `except:` clause(s) with `except Exception:`."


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

    if (path, "duplicate_import") not in rejected:
        res = _remove_duplicate_imports(body)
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
        res = _replace_bare_except(body)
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
