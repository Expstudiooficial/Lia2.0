"""Versioned project history and selective line-level undo (pure stdlib NTOC)."""

from __future__ import annotations

from dataclasses import dataclass
import difflib
import re
import time


@dataclass(frozen=True)
class Revision:
    rev_id: int
    label: str
    before: dict[str, str | None]
    after: dict[str, str | None]
    timestamp: float


def _tokens(text: str) -> set[str]:
    stop = {"the", "and", "for", "that", "this", "undo", "revert", "back", "remove", "change", "changes", "my", "it", "only", "keep", "please", "actually"}
    return {t for t in re.findall(r"[a-z0-9_]+", (text or "").lower()) if len(t) >= 2 and t not in stop}


def _reverse_patch(current: str, before: str, after: str) -> str:
    """Undo only the lines added/removed between `before` and `after` in `current`."""
    b_lines = before.splitlines(keepends=True)
    a_lines = after.splitlines(keepends=True)
    cur_lines = current.splitlines(keepends=True)
    sm = difflib.SequenceMatcher(a=b_lines, b=a_lines)
    removed_from_cur: list[str] = []
    replacements: list[tuple[list[str], list[str]]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        old_chunk = b_lines[i1:i2]
        new_chunk = a_lines[j1:j2]
        if tag == "insert":
            removed_from_cur.extend(new_chunk)
        else:
            replacements.append((new_chunk, old_chunk))
    # First revert exact replace/delete blocks if still present verbatim
    out_text = "".join(cur_lines)
    for new_chunk, old_chunk in replacements:
        ns = "".join(new_chunk)
        os_ = "".join(old_chunk)
        if ns and ns in out_text:
            out_text = out_text.replace(ns, os_, 1)
    # Remove inserted lines that still appear verbatim
    if removed_from_cur:
        lines = out_text.splitlines(keepends=True)
        for ins in removed_from_cur:
            for idx in range(len(lines) - 1, -1, -1):
                if lines[idx] == ins:
                    lines.pop(idx)
                    break
        out_text = "".join(lines)
    return out_text


class ProjectHistory:
    """In-memory versioned revision log supporting selective undo."""

    def __init__(self) -> None:
        self._revs: list[Revision] = []
        self._next_id = 1

    def record(
        self,
        label: str,
        before: dict[str, str | None],
        after: dict[str, str | None],
    ) -> Revision:
        rev = Revision(
            rev_id=self._next_id,
            label=label,
            before=dict(before),
            after=dict(after),
            timestamp=time.time(),
        )
        self._next_id += 1
        self._revs.append(rev)
        return rev

    def list_revisions(self) -> list[Revision]:
        return list(self._revs)

    def format_log(self) -> str:
        if not self._revs:
            return "No recorded revisions yet."
        lines = ["Project history:"]
        for r in reversed(self._revs[-20:]):
            files = ", ".join(sorted(r.after.keys()))
            lines.append(f"- #{r.rev_id}: {r.label} ({files})")
        return "\n".join(lines)

    def selective_undo(
        self,
        current_files: dict[str, str],
        query: str,
    ) -> tuple[Revision, list[tuple[str, str, str]]] | None:
        """Undo the most recent revision matching `query` while preserving unrelated later edits."""
        if not self._revs:
            return None
        q_toks = _tokens(query)
        target: Revision | None = None
        if not q_toks or re.search(r"\b(?:last|latest|previous)\b", query.lower()):
            target = self._revs[-1]
        else:
            for rev in reversed(self._revs):
                hay = _tokens(rev.label + " " + " ".join(rev.after.keys()))
                if q_toks & hay:
                    target = rev
                    break
        if target is None:
            return None
        edits: list[tuple[str, str, str]] = []
        for path, after_body in target.after.items():
            before_body = target.before.get(path)
            if before_body is None or path not in current_files:
                continue
            cur = current_files[path]
            if cur == after_body:
                reverted = before_body
            else:
                reverted = _reverse_patch(cur, before_body, after_body)
            if reverted != cur:
                edits.append((path, reverted, f"Selectively undo revision #{target.rev_id}: {target.label}"))
        if not edits:
            return None
        return target, edits
