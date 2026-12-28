"""Cofriend Code. Open a directory explicitly, edit buffers, review and verify."""

from __future__ import annotations

from dataclasses import replace
import io
import keyword
from pathlib import Path
import re
import threading
import time
import tokenize
import flet as ft

from .project_space import ProjectSpace, inspect_file, redact, SENSITIVE
from .project_actions import ACTIONS, Runner, plan
from .project_blueprints import match_blueprint, format_checklist
from .project_history import ProjectHistory
from .project_upgrades import plan_upgrade, unsupported_upgrade_hint
from .self_improve import PersistentSession
from .shell_ui import icon

I = ft.Icons
C = ft.Colors
MONO = "monospace"


def text(value="", size=12, **kw):
    return ft.Text(value, size=size, font_family=MONO, selectable=True, **kw)


def row(controls):
    return ft.Row(controls, spacing=4, scroll=ft.ScrollMode.AUTO)


def button(label, fn, glyph=None):
    return ft.TextButton(content=label, on_click=lambda e: fn(), icon=glyph)


def pos16(source, index):
    return len(source[:index].encode("utf-16-le")) // 2


def offset(source, index):
    if index is None or index < 0:
        return len(source)
    return len(source.encode("utf-16-le")[: 2 * index].decode("utf-16-le", "ignore"))


def match_pair(source, at):
    """Match adjacent brackets, skipping Python comments and strings."""
    for pos in (at, at - 1):
        if not 0 <= pos < len(source) or source[pos] not in "{}[]()":
            continue
        lines = source.splitlines(keepends=True)
        offsets = [0]
        for line in lines:
            offsets.append(offsets[-1] + len(line))
        stack = []
        try:
            for tok in tokenize.generate_tokens(io.StringIO(source).readline):
                if tok.type != tokenize.OP:
                    continue
                k = offsets[tok.start[0] - 1] + tok.start[1]
                if tok.string in ("(", "[", "{"):
                    stack.append((tok.string, k))
                elif tok.string in (")", "]", "}"):
                    if not stack:
                        continue
                    op, start = stack.pop()
                    if op + tok.string not in ("()", "[]", "{}"):
                        continue
                    if pos in (start, k):
                        return (start, k + 1)
        except (tokenize.TokenError, IndentationError):
            pass


def listing(doc, fold=False, start=0, size=400):
    """Bound visual controls even for large files. Never pass project Markdown to a link renderer."""
    lines = doc.body.splitlines()
    ranges = inspect_file(doc).symbols if fold else ()
    hidden = set()
    for _, a, b in ranges:
        if b > a:
            hidden.update(range(a + 1, b + 1))
    mark = {a for _, a, b in ranges if b > a}
    quoted = {}
    if doc.name.endswith((".py", ".pyi")):
        try:
            for t in tokenize.generate_tokens(io.StringIO(doc.body).readline):
                if t.start[0] > start + size:
                    break
                if t.start[0] != t.end[0]:
                    continue
                color = {
                    tokenize.NUMBER: "#E8BC89",
                    tokenize.STRING: "#8BD2B0",
                    tokenize.COMMENT: "#8896AC",
                    tokenize.OP: "#B4BACE",
                }.get(t.type)
                if t.type == tokenize.NAME and keyword.iskeyword(t.string):
                    color = "#CAABF3"
                if color:
                    quoted.setdefault(t.start[0], []).append(
                        (t.start[1], t.end[1], color)
                    )
        except (tokenize.TokenError, IndentationError):
            pass
    spans = []
    for i, ln in enumerate(lines[start : start + size], start + 1):
        if i in hidden:
            continue
        spans.append(ft.TextSpan(f"{i:4}   ", style=ft.TextStyle(color="#77839B")))
        j = 0
        for a, b, color in quoted.get(i, []):
            if a > j:
                spans.append(ft.TextSpan(ln[j:a]))
            spans.append(ft.TextSpan(ln[a:b], style=ft.TextStyle(color=color)))
            j = b
        spans.append(ft.TextSpan(ln[j:] + ("  …" if i in mark else "") + "\n"))
    return text("", 13, spans=spans, no_wrap=True, color="#D6DEEB")


def diff_text(changes):
    chunks = []
    for line in changes.splitlines():
        color = (
            "#9BDEBF"
            if line.startswith("+")
            else (
                "#FFA8A8"
                if line.startswith("-")
                else "#98BBFF" if line.startswith("@@") else "#CFD7E8"
            )
        )
        chunks.append(ft.TextSpan(line + "\n", style=ft.TextStyle(color=color)))
    return text("", 13, spans=chunks, color="#E2E9F8")


ACCESS = {
    "ask": ("Ask", "Review each change and every command."),
    "edit": (
        "Accept edits",
        "Apply edits to project files. Ask before running commands.",
    ),
    "auto": (
        "Auto",
        "Apply edits, check changed files and reuse explicitly trusted test commands. New commands still ask.",
    ),
}


class CodePanel:
    def __init__(self, app):
        self.app = app
        self.page = app.page
        self.owner = app.conversation_id
        self.access = "ask"
        self.permission_button = button("Ask", self.permissions, I.SHIELD_OUTLINED)
        self.permission_button.disabled = True
        self.project = None
        self.runner = None
        self.active = ""
        self.buffers = {}
        self.original = {}
        self.back = {}
        self.forward = {}
        self.recent = []
        self.cancel = threading.Event()
        self.pending = False
        self.results = {}
        self.rev_history = ProjectHistory()
        self.persistent = None
        self.folded = False
        self.viewing = True
        self.expanded = set()
        self.panel_width = 235
        self.console_height = 166
        self.tree_query = ft.TextField(
            hint_text="Search in files",
            dense=True,
            text_size=13,
            expand=True,
            on_submit=lambda e: self.find(),
        )
        self.tree = ft.ListView(expand=True, spacing=2, auto_scroll=False)
        self.tabs = row([])
        self.tasks_view = ft.Container(
            ft.Column([], spacing=2, tight=True),
            visible=False,
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            bgcolor=C.SURFACE_CONTAINER_LOW,
            border_radius=10,
        )
        self.title = ft.Text(
            "Cofriend Code",
            weight=ft.FontWeight.W_600,
            size=14,
            no_wrap=True,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        self.info = ft.Text(
            "No folder selected",
            size=11,
            color=C.ON_SURFACE_VARIANT,
            expand=True,
            no_wrap=True,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        self.output = text(
            "Open a folder to inspect code. Choose a test command to run it."
        )
        self.stop = icon(I.STOP, "Cancel task", self.cancel.set)
        self.stop.visible = False
        self.viewer = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=0)
        self.editor = ft.TextField(
            multiline=True,
            expand=True,
            min_lines=5,
            max_lines=None,
            border=ft.NoInputBorder(),
            autocorrect=False,
            enable_suggestions=False,
            text_size=13,
            text_style=ft.TextStyle(font_family=MONO, color="#E3E9F7"),
            cursor_color="#89D5BF",
            on_change=self.changed,
        )
        self.editor.visible = False
        self.editor_shell = ft.Container(
            ft.Column([self.editor, self.viewer], spacing=0, expand=True),
            expand=True,
            padding=10,
            bgcolor="#161C28",
            border_radius=12,
        )
        self.task = ft.TextField(
            dense=True,
            hint_text="Try fix, test fn(2) == 4, rename old to new, or write docs",
            expand=True,
            text_size=13,
            on_submit=lambda e: self.request(),
        )
        self.check = ft.Dropdown(
            value="Python tests",
            dense=True,
            width=160,
            text_size=12,
            options=[ft.DropdownOption(key=x, text=x) for x in ACTIONS],
        )
        self.save = ft.FilledTonalButton(
            content="Review",
            icon=I.DIFFERENCE_OUTLINED,
            on_click=lambda e: self.review(),
        )
        self.run_button = ft.FilledTonalButton(
            content="Run", icon=I.PLAY_ARROW, on_click=lambda e: self.prepare()
        )
        self.open_button = ft.OutlinedButton(
            content="Open folder", icon=I.FOLDER_OPEN, on_click=self.open
        )
        self.side = ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [
                            self.title,
                            icon(I.ADD, "New file", self.create),
                            icon(I.REFRESH, "Re-index files", self.refresh),
                        ]
                    ),
                    ft.Row(
                        [self.tree_query, icon(I.SEARCH, "Find text", self.find)],
                        spacing=1,
                    ),
                    row(
                        [
                            button("Files", self.files),
                            button("Symbols", lambda: self.find(True)),
                            button("Recent", self.open_recent),
                        ]
                    ),
                    self.tree,
                    row(
                        [
                            icon(
                                I.REMOVE, "Narrow explorer", lambda: self.adjust(-36, 0)
                            ),
                            icon(I.ADD, "Widen explorer", lambda: self.adjust(36, 0)),
                            button("Overview", self.summary),
                        ]
                    ),
                ],
                spacing=5,
            ),
            width=self.panel_width,
            padding=10,
            bgcolor=C.SURFACE_CONTAINER_LOW,
            border_radius=13,
        )
        self.mode_button = icon(I.EDIT_OUTLINED, "Edit buffer", self.flip)
        self.console = ft.Container(
            ft.Column(
                [
                    ft.Column(
                        [self.output], expand=True, scroll=ft.ScrollMode.AUTO, spacing=2
                    )
                ],
                expand=True,
            ),
            padding=10,
            height=self.console_height,
            bgcolor=C.SURFACE_CONTAINER_LOW,
            border_radius=10,
        )
        self.top = row(
            [
                icon(I.VIEW_SIDEBAR_OUTLINED, "Toggle explorer", self.toggle_side),
                self.open_button,
                self.permission_button,
                self.check,
                self.run_button,
                self.stop,
                button("Terminal", self.terminal, I.TERMINAL),
                button("Git", lambda: self.prepare("Git status"), I.CALL_SPLIT),
                button("Persistent", self.start_persistent, I.AUTORENEW),
                button("Restore", self.rollback, I.RESTORE),
                button("Code chat", self.back_to_chat, I.CHAT_BUBBLE_OUTLINE),
                button("Disconnect", self.app.shell.disconnect_project, I.LINK_OFF),
            ]
        )
        self.bar = row(
            [
                self.mode_button,
                icon(I.SEARCH, "Find and replace", self.replace_box),
                icon(I.UNFOLD_LESS, "Fold definitions", self.fold),
                icon(I.UNDO, "Undo edit", lambda: self.history(True)),
                icon(I.REDO, "Redo edit", lambda: self.history(False)),
                icon(
                    I.FORMAT_INDENT_INCREASE, "Indent selection", lambda: self.indent(1)
                ),
                icon(
                    I.FORMAT_INDENT_DECREASE,
                    "Unindent selection",
                    lambda: self.indent(-1),
                ),
                icon(I.DATA_OBJECT, "Select bracket pair", self.brackets),
                icon(I.AUTO_FIX_HIGH, "Complete a local symbol", self.complete),
                icon(I.BUG_REPORT_OUTLINED, "Inspect buffer", self.diagnostics),
                icon(I.CONTENT_COPY, "Copy buffer", self.copy),
                self.save,
            ]
        )
        self.footer = row(
            [
                button(
                    "Output",
                    lambda: self.show_output(
                        self.results.get(
                            "run", "Choose a command to verify this project."
                        )
                    ),
                ),
                button("Problems", self.problems),
                button("Activity", self.history_log),
                icon(I.REMOVE, "Shorter console", lambda: self.adjust(0, -45)),
                icon(I.ADD, "Taller console", lambda: self.adjust(0, 45)),
                icon(I.KEYBOARD_ARROW_DOWN, "Toggle console", self.toggle_console),
            ]
        )
        self.pane = ft.Column(
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                self.tabs,
                self.tasks_view,
                self.bar,
                self.editor_shell,
                ft.Row([self.info]),
                ft.Row(
                    [self.task, icon(I.ARROW_UPWARD, "Draft changes", self.request)]
                ),
                self.footer,
                self.console,
            ],
            expand=True,
            spacing=4,
        )
        self.split = ft.Row(
            [self.side, self.pane],
            expand=True,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=10,
        )
        self.root = ft.Container(
            ft.Column([self.top, self.split], expand=True, spacing=7),
            expand=True,
            padding=ft.Padding.only(left=12, right=12, bottom=12),
            visible=False,
        )
        self.welcome()
        self.resize()

    @property
    def access_label(self):
        return ACCESS[self.access][0]

    def current(self):
        return (
            self.owner == self.app.conversation_id
            and self.app.shell.code is self
            and self.app.shell.space == "code"
            and self.app.engine.memory.space(self.owner) == "code"
        )

    def close_access(self):
        if self.runner:
            self.runner.revoke()
        if self.project:
            self.project.pending = None
        self.project = self.runner = None
        self.recent.clear()
        self.buffers.clear()
        self.original.clear()
        self.results.clear()
        self.rev_history = ProjectHistory()
        self.back.clear()
        self.forward.clear()
        self.access = "ask"

    def set_access(self, mode):
        if not self.current() or not self.project or self.pending or mode not in ACCESS:
            return self.fail("Choose a project and finish any running task first.")
        self.runner.revoke()
        self.project.pending = None
        self.access = mode
        self.project.log("Changed folder permission", self.access_label)
        self.permission_button.content = self.access_label
        self.app.shell.sync_project()
        self.page.update()

    def permissions(self):
        if not self.current() or not self.project or self.pending:
            return
        project = self.project

        def choose(key):
            self.page.pop_dialog()
            if self.current() and self.project is project:
                self.set_access(key)

        options = [
            ft.Text(
                str(project.root), size=12, selectable=True, color=C.ON_SURFACE_VARIANT
            )
        ]
        for key, (title, note) in ACCESS.items():
            options.append(
                ft.Container(
                    ft.Row(
                        [
                            ft.Icon(
                                (
                                    I.CHECK_CIRCLE
                                    if self.access == key
                                    else I.RADIO_BUTTON_UNCHECKED
                                ),
                                size=21,
                                color=C.PRIMARY,
                            ),
                            ft.Column(
                                [
                                    ft.Text(title, weight=ft.FontWeight.W_600),
                                    ft.Text(note, size=12),
                                ],
                                expand=True,
                                spacing=3,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ink=True,
                    bgcolor=C.SURFACE_CONTAINER_HIGH if key == self.access else None,
                    padding=13,
                    border_radius=16,
                    on_click=lambda e, k=key: choose(k),
                )
            )
        options.append(
            ft.Text(
                "Local to this folder and thread. Rollbacks always ask. Closing the folder clears permissions.",
                size=12,
            )
        )
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Folder permissions"),
                content=ft.Column(
                    options,
                    height=368,
                    width=420,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                    spacing=7,
                ),
                actions=[button("Cancel", self.page.pop_dialog)],
            )
        )

    def welcome(self):
        self.viewer.controls = [
            ft.Container(
                ft.Column(
                    [
                        ft.Icon(I.TERMINAL, size=42, color="#85DABF"),
                        ft.Text(
                            "Open a local project",
                            size=22,
                            color="#E6EDF7",
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Text(
                            "Browse files, find symbols and preview changes. Commands require your approval.",
                            color="#AAB6C9",
                            size=13,
                        ),
                        ft.FilledTonalButton(
                            content="Choose a folder",
                            icon=I.FOLDER_OPEN,
                            on_click=self.open,
                        ),
                    ],
                    spacing=14,
                ),
                padding=24,
            )
        ]
        self.tabs.controls = [ft.Text("Workspace", size=13)]
        self.bar.visible = False

    def resize(self):
        w = int(getattr(self.page, "width", None) or 1100)
        compact = w < 950
        if getattr(self, "compact", None) != compact:
            self.compact = compact
            self.side.visible = not compact
        self.pane.visible = not self.compact or not self.side.visible
        self.side.width = (
            min(self.panel_width, w - 32) if not self.compact else min(600, w - 32)
        )
        h = int(getattr(self.page, "height", None) or 750)
        self.console.height = min(self.console_height, max(65, h // 3))
        if h < 525:
            self.console.visible = False
        self.footer.visible = h >= 450

    def toggle_side(self):
        self.side.visible = not self.side.visible
        self.resize()
        self.page.update()

    def toggle_console(self):
        self.console.visible = not self.console.visible
        self.page.update()

    def adjust(self, x, y):
        self.panel_width = max(190, min(365, self.panel_width + x))
        self.console_height = max(70, min(450, self.console_height + y))
        self.resize()
        self.page.update()

    def back_to_chat(self):
        self.app.shell.code_view(False)

    def show_tasks(self, title, tasks):
        rows = [
            ft.Row(
                [
                    ft.Text(title, size=12, weight=ft.FontWeight.W_600, expand=True),
                    icon(I.CLOSE, "Hide tasks", self.clear_tasks),
                ],
                spacing=4,
            )
        ]
        for status, label in tasks:
            glyph = (
                I.CHECK_CIRCLE
                if status == "done"
                else (I.PLAY_CIRCLE_OUTLINE if status == "doing" else I.RADIO_BUTTON_UNCHECKED)
            )
            color = C.PRIMARY if status == "done" else C.ON_SURFACE_VARIANT
            rows.append(
                ft.Row(
                    [
                        ft.Icon(glyph, size=14, color=color),
                        ft.Text(label, size=12, expand=True),
                    ],
                    spacing=6,
                )
            )
        self.tasks_view.content = ft.Column(rows, spacing=2, tight=True)
        self.tasks_view.visible = bool(tasks)
        self.page.update()

    def clear_tasks(self):
        self.tasks_view.visible = False
        self.page.update()

    def start_persistent(self):
        if not self.project or self.pending:
            return self.fail("Choose a project and finish any running task first.")
        if self.dirty():
            return self.fail(
                "Review unsaved buffers in the editor before starting Persistent Mode."
            )
        self.persistent = PersistentSession(max_rounds=25)
        self._persistent_step()

    def stop_persistent(self):
        if not self.persistent:
            return
        self.persistent.stopped = True
        self.show_tasks(
            "Persistent Self-Improve",
            self.persistent.task_items("Stopped by user."),
        )
        self.show_output(
            f"Persistent Mode stopped. Applied {len(self.persistent.applied)}, "
            f"rejected {len(self.persistent.rejected)}."
        )

    def _persistent_step(self):
        session = self.persistent
        project = self.project
        if not session or not project or not self.current():
            return
        if session.stopped or session.round_num >= session.max_rounds:
            note = (
                "Stopped by user."
                if session.stopped
                else f"Reached round limit ({session.max_rounds})."
            )
            self.show_tasks("Persistent Self-Improve", session.task_items(note))
            self.show_output(
                f"Persistent Mode finished: {note} "
                f"Applied {len(session.applied)}, rejected {len(session.rejected)}."
            )
            return
        session.round_num += 1
        self.show_tasks(
            "Persistent Self-Improve", session.task_items("Scanning project…")
        )
        item = session.next_improvement(project)
        if item is None:
            session.stopped = True
            self.show_tasks(
                "Persistent Self-Improve",
                session.task_items("All checks clean — 0 remaining auto-proposals."),
            )
            self.show_output(
                "Persistent Mode complete. All safe local checks are clean "
                f"(applied {len(session.applied)}, rejected {len(session.rejected)})."
            )
            return
        try:
            doc = project.read(item.path)
            proposal = project.propose([(doc, item.after, item.summary)])
        except Exception as exc:
            session.reject(item)
            self.show_output(f"Skipped {item.path} ({item.rule}): {exc}")
            self._persistent_step()
            return
        self.show_tasks(
            "Persistent Self-Improve",
            session.task_items(
                f"Waiting for Approve / Reject: {item.path} ({item.rule})"
            ),
        )
        body = ft.Column(
            [
                ft.Text(
                    f"Round {session.round_num}/{session.max_rounds} · {item.path} · {item.rule}\n{item.summary}",
                    size=13,
                ),
                ft.Container(
                    ft.Column([diff_text(proposal.report)], scroll=ft.ScrollMode.AUTO),
                    padding=13,
                    bgcolor="#161C28",
                    border_radius=12,
                    expand=True,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            width=720,
            height=min(500, int(getattr(self.page, "height", None) or 700) * 0.6),
        )

        def approve(e=None):
            self.page.pop_dialog()
            if not self.current() or self.project is not project:
                return
            names = project.apply(proposal.token)
            for k in names:
                if k in self.buffers and (project.root / k).exists():
                    self.original[k] = project.read(k)
                    self.buffers[k] = self.original[k].body
                    if self.active == k:
                        self.editor.value = self.buffers[k]
                        self.viewing = True
                        self.render()
            session.applied.extend(names)
            self.show_output(f"Approved and applied {', '.join(names)} ({item.rule}).")
            self._persistent_step()

        def reject(e=None):
            self.page.pop_dialog()
            session.reject(item)
            self.show_output(f"Rejected {item.path} ({item.rule}). Skipping in future rounds.")
            self._persistent_step()

        def stop_all(e=None):
            self.page.pop_dialog()
            self.stop_persistent()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Approve self-improvement?"),
                content=body,
                actions=[
                    ft.TextButton(content="Stop Persistent", on_click=stop_all),
                    ft.TextButton(content="Reject", on_click=reject),
                    ft.FilledTonalButton(content="Approve & Next", on_click=approve),
                ],
            )
        )

    def show_output(self, value):
        self.output.value = redact(value)[:30000]
        self.console.visible = True
        if self.compact:
            self.side.visible = False
        self.resize()
        self.page.update()

    def fail(self, error):
        self.app._snack(str(error)[:350])

    def message(self, title, content, confirm, fn, *, danger=False):
        def commit(e):
            self.page.pop_dialog()
            try:
                fn()
            except Exception as exc:
                self.fail(exc)

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title),
                content=content,
                actions=[
                    button("Cancel", self.page.pop_dialog),
                    ft.FilledButton(
                        content=confirm,
                        bgcolor=C.ERROR if danger else None,
                        on_click=commit,
                    ),
                ],
            )
        )

    def job(self, label, work, done):
        if self.pending:
            return self.fail("Finish or stop the running task first.")
        self.pending = True
        self.stop.visible = True
        self.cancel = threading.Event()
        self.info.value = label
        self.save.disabled = self.run_button.disabled = self.open_button.disabled = True
        self.page.update()

        def worker():
            try:
                result = work(self.cancel)
                self.info.value = "Ready"
                done(result)
            except Exception as exc:
                self.info.value = (
                    "Stopped" if isinstance(exc, InterruptedError) else "Task failed"
                )
                self.show_output(str(exc))
                if not self.root.visible:
                    self.fail(exc)
            finally:
                self.pending = False
                self.stop.visible = False
                self.save.disabled = self.run_button.disabled = (
                    self.open_button.disabled
                ) = False
                self.page.update()

        self.page.run_thread(worker)

    async def open(self, e=None):
        if self.pending or not self.current():
            return
        try:
            path = await self.app.file_picker.get_directory_path(
                dialog_title="Choose a local development folder"
            )
            if path and self.current():
                self.load(path)
        except Exception as exc:
            self.fail(
                f"Folder access is unavailable here. Open a regular chat to attach individual files. {exc}"
            )

    def load(self, path, confirmed=False):
        if self.pending or not self.current():
            return
        if not confirmed and self.project and (self.dirty() or self.project.undo):
            return self.message(
                "Switch project?",
                ft.Text(
                    "Unsaved buffers and this session’s undo points will be closed."
                ),
                "Switch",
                lambda: self.load(path, True),
            )

        def scan(cancel):
            from .gui import storage_dir

            p = ProjectSpace(path, storage_dir() / "audit")
            p.scan(cancel)
            return p

        def ready(p):
            if not self.current():
                return
            if self.runner:
                self.runner.revoke()
            if self.project:
                self.project.pending = None
            self.access = "ask"
            self.permission_button.content = "Ask"
            self.permission_button.disabled = False
            self.project = p
            self.runner = Runner(p)
            self.app.shell.sync_project()
            self.expanded.clear()
            self.recent = ([p.root] + [x for x in self.recent if x != p.root])[:8]
            self.buffers.clear()
            self.original.clear()
            self.back.clear()
            self.forward.clear()
            self.active = ""
            self.title.value = p.root.name
            self.tree_query.value = ""
            self.results.clear()
            self.files()
            self.summary()
            if p.files:
                name = next(
                    (
                        x
                        for x in p.files
                        if x.endswith(".py") and not Path(x).name.startswith("test_")
                    ),
                    p.files[0],
                )
                self.choose(name)
            else:
                self.welcome()
            self.app.shell.sync_project()

        self.job("Indexing the project…", scan, ready)

    def open_recent(self):
        self.tree.controls = [
            button(p.name, lambda p=p: self.load(p), I.FOLDER_OPEN) for p in self.recent
        ] or [ft.Text("Open a project first.", size=12)]
        self.page.update()

    def refresh(self):
        if not self.project:
            return
        self.job(
            "Re-indexing…",
            lambda cancel: self.project.scan(cancel),
            lambda files: (self.files(), self.summary()),
        )

    def summary(self):
        if self.project:
            self.show_output(self.project.summary())

    def dirty(self):
        return {
            k
            for k in self.original
            if self.original[k].body != self.buffers[k]
            or self.original[k].revision == "absent"
        }

    def files(self):
        if not self.project:
            return
        controls = []
        groups = set()

        def toggle(folder):
            self.expanded.symmetric_difference_update({folder})
            self.files()

        for name in self.project.files:
            nodes = name.split("/")
            visible = True
            for i, part in enumerate(nodes[:-1]):
                folder = "/".join(nodes[: i + 1])
                opened = folder in self.expanded
                if folder not in groups:
                    groups.add(folder)
                    label = ft.Text(
                        part,
                        size=12,
                        no_wrap=True,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    )
                    controls.append(
                        ft.Container(
                            ft.Row(
                                [
                                    ft.Icon(
                                        I.FOLDER_OPEN if opened else I.FOLDER_OUTLINED,
                                        size=16,
                                        color=C.PRIMARY,
                                    ),
                                    label,
                                ]
                            ),
                            padding=ft.Padding.only(
                                left=7 + min(i, 6) * 10, top=7, bottom=7
                            ),
                            on_click=lambda e, f=folder: toggle(f),
                            border_radius=8,
                            ink=True,
                            tooltip=folder,
                        )
                    )
                if not opened:
                    visible = False
                    break
            if not visible:
                continue
            label = ft.Text(
                nodes[-1],
                size=12,
                no_wrap=True,
                overflow=ft.TextOverflow.ELLIPSIS,
                expand=True,
            )
            controls.append(
                ft.Container(
                    ft.Row(
                        [
                            ft.Icon(I.TEXT_SNIPPET_OUTLINED, size=15, color=C.PRIMARY),
                            label,
                        ],
                        spacing=7,
                    ),
                    padding=ft.Padding.only(
                        left=8 + min(len(nodes) - 1, 6) * 10, top=8, bottom=8
                    ),
                    border_radius=8,
                    tooltip=name,
                    ink=True,
                    bgcolor=(
                        C.SURFACE_CONTAINER_HIGHEST if name == self.active else None
                    ),
                    on_click=lambda e, n=name: self.choose(n),
                )
            )
        self.tree.controls = controls
        self.page.update()

    def find(self, symbols=False):
        if not self.project:
            return self.fail("Open a folder to search it.")

        def found(hits):
            self.tree.controls = [
                ft.Container(
                    ft.Text(
                        f"{n}:{line}   {body}",
                        size=12,
                        max_lines=3,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    on_click=lambda e, k=n, i=line: self.choose(k, i),
                    ink=True,
                    padding=6,
                    border_radius=6,
                )
                for n, line, body in hits
            ] or [ft.Text("No matches", size=12)]
            self.page.update()

        self.job(
            "Finding references…",
            lambda cancel: self.project.search(
                self.tree_query.value or "", symbols=symbols, cancel=cancel
            ),
            found,
        )

    def choose(self, name, line=1, new=False):
        try:
            if name not in self.buffers:
                if len(self.buffers) >= 12:
                    raise ValueError("Close a tab before opening another file.")
                d = self.project.read(name, new)
                if new and d.revision != "absent":
                    raise ValueError("The file already exists.")
                self.original[name] = d
                self.buffers[name] = d.body
                self.back[name] = []
                self.forward[name] = []
            self.active = name
            nodes = name.split("/")
            self.expanded.update(
                "/".join(nodes[: j + 1]) for j in range(len(nodes) - 1)
            )
            if not self.tree_query.value:
                self.files()
            self.editor.value = self.buffers[name]
            self.editor.selection = None
            self.folded = False
            self.viewing = not new
            if self.compact:
                self.side.visible = False
            self.resize()
            self.render(line)
        except (ValueError, OSError) as exc:
            self.fail(exc)

    def close_tab(self, name, confirm=False):
        if name in self.dirty() and not confirm:
            return self.message(
                "Discard this buffer?",
                ft.Text(name),
                "Discard",
                lambda: self.close_tab(name, True),
                danger=True,
            )
        for group in (self.buffers, self.original, self.back, self.forward):
            group.pop(name, None)
        self.active = (
            next(iter(self.buffers), "") if name == self.active else self.active
        )
        if self.active:
            self.choose(self.active)
        else:
            self.editor.visible = False
            self.viewer.visible = True
            self.welcome()
            self.page.update()

    def doc(self):
        return replace(self.original[self.active], body=self.buffers[self.active])

    def render(self, line=1):
        self.app.shell.sync_project()
        if not self.active:
            return
        d = self.doc()
        self.bar.visible = True
        self.tabs.controls = []
        for k in self.buffers:
            self.tabs.controls.extend(
                [
                    ft.Container(
                        ft.Text(
                            ("● " if k in self.dirty() else "") + Path(k).name, size=12
                        ),
                        tooltip=k,
                        padding=9,
                        bgcolor=(
                            C.SURFACE_CONTAINER_HIGHEST
                            if k == self.active
                            else C.SURFACE_CONTAINER_LOW
                        ),
                        border_radius=9,
                        ink=True,
                        on_click=lambda e, n=k: self.choose(n),
                    ),
                    icon(I.CLOSE, "Close file", lambda n=k: self.close_tab(n), 15),
                ]
            )
        self.mode_button.icon = I.EDIT_OUTLINED if self.viewing else I.VISIBILITY
        self.mode_button.tooltip = (
            "Edit buffer" if self.viewing else "Show highlighted source"
        )
        self.editor.visible = not self.viewing
        self.viewer.visible = self.viewing
        n = d.body.count("\n") + 1
        self.info.value = f"{d.name}   ·   {n} lines   ·   {d.encoding}    {'Modified' if d.name in self.dirty() else 'On disk'}"
        if self.viewing:
            start = max(0, line - 1)
            controls = []
            if start:
                controls.append(
                    button("Earlier lines", lambda: self.render(max(1, line - 400)))
                )
            controls.append(row([listing(d, self.folded, start)]))
            if n > start + 400:
                controls.append(button("Next lines", lambda: self.render(start + 401)))
            self.viewer.controls = controls
        self.page.update()

    def flip(self):
        self.viewing = not self.viewing
        self.render()

    def fold(self):
        self.viewing = True
        self.folded = not self.folded
        self.render()

    def changed(self, e):
        if self.active:
            self.edit(e.control.value or "", False)

    def edit(self, body, refresh=True):
        name = self.active
        if not name or self.buffers[name] == body:
            return
        now = time.monotonic()
        if refresh or not self.back[name] or now - getattr(self, "last_edit", 0) > 0.55:
            self.back[name] = (self.back[name] + [self.buffers[name]])[
                -min(40, max(2, 1048576 // max(1, len(body)))) :
            ]
        self.last_edit = now
        self.forward[name].clear()
        self.buffers[name] = body
        self.editor.value = body
        self.info.value = f"{name} · Modified, review before applying"
        if refresh:
            self.render()

    def history(self, undo):
        old, new = (self.back, self.forward) if undo else (self.forward, self.back)
        k = self.active
        if k and old[k]:
            new[k].append(self.buffers[k])
            self.editor.value = self.buffers[k] = old[k].pop()
            self.render()

    def indices(self):
        sel = self.editor.selection
        s = self.buffers[self.active]
        return (
            sorted([offset(s, sel.base_offset), offset(s, sel.extent_offset)])
            if sel
            else (len(s), len(s))
        )

    def select(self, a, b):
        self.viewing = False
        s = self.buffers[self.active]
        self.editor.selection = ft.TextSelection(pos16(s, a), pos16(s, b))
        self.render()
        self.page.run_task(self.editor.focus)

    def indent(self, delta):
        if not self.active:
            return
        a, b = self.indices()
        s = self.buffers[self.active]
        a = s.rfind("\n", 0, a) + 1
        end = s.find("\n", b - 1 if b > a and s[b - 1 : b] == "\n" else b)
        if end < 0:
            end = len(s)
        new = "\n".join(
            ("    " + line if delta > 0 else re.sub(r"^(?: {1,4}|\t)", "", line))
            for line in s[a:end].split("\n")
        )
        self.edit(s[:a] + new + s[end:])
        self.select(a, a + len(new))

    def brackets(self):
        if not self.active:
            return
        pair = match_pair(self.buffers[self.active], self.indices()[0])
        if pair:
            self.select(*pair)
        else:
            self.fail("Place the caret beside a bracket in the editor.")

    def complete(self):
        if not self.active:
            return
        s = self.buffers[self.active]
        a, b = self.indices()
        m = re.search(r"[a-zA-Z_]\w*$", s[:a])
        if not m:
            return self.fail("Type the beginning of a symbol in the editor.")
        names = {
            n for summary in self.project.index.values() for n, _, _ in summary.symbols
        }
        options = sorted(x for x in names if x.startswith(m[0]) and x != m[0])[:16]

        def insert(value):
            self.page.pop_dialog()
            self.edit(s[: m.start()] + value + s[b:])
            self.select(m.start() + len(value), m.start() + len(value))

        if not options:
            return self.fail("No matching symbol.")
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Local completions"),
                content=ft.Column(
                    [button(x, lambda v=x: insert(v)) for x in options],
                    scroll=ft.ScrollMode.AUTO,
                    tight=True,
                ),
                actions=[button("Cancel", self.page.pop_dialog)],
            )
        )

    def replace_box(self):
        if not self.active:
            return
        before = ft.TextField(label="Find exact text")
        after = ft.TextField(label="Replacement")

        def update():
            if before.value:
                source = self.buffers[self.active]
                if before.value not in source:
                    return self.fail("No matching text.")
                if (
                    len(source)
                    + source.count(before.value)
                    * (len(after.value or "") - len(before.value))
                    > 524288
                ):
                    return self.fail("Result too large.")
                self.edit(source.replace(before.value, after.value or ""))

        self.message(
            "Replace in this buffer",
            ft.Column([before, after], tight=True),
            "Replace all",
            update,
        )

    def create(self):
        if not self.project:
            return self.fail("Choose a project folder first.")
        field = ft.TextField(label="Relative path", hint_text="tests/test_totals.py")
        self.message(
            "New file", field, "Open buffer", lambda: self.choose(field.value, new=True)
        )

    def diagnostics(self):
        if self.active:
            doc = self.doc()
            if SENSITIVE.search(doc.body):
                return self.fail("A possible credential was detected.")
            summary = inspect_file(doc)
            self.show_output(
                "\n".join(summary.problems)
                or f"{doc.name} · no findings in the available static checks.\n"
                + ", ".join(n for n, _, _ in summary.symbols)
            )

    def problems(self):
        if not self.project:
            return
        items = [f"{k}  {v}" for k, x in self.project.index.items() for v in x.problems]
        self.show_output(
            "\n".join(items[:150]) or "No findings in indexed source files."
        )

    def history_log(self):
        if not self.project:
            return
        self.show_output(
            "\n".join(
                f"{time.strftime('%H:%M:%S',time.localtime(x['at']))}  {x['task']}  {x['detail']}"
                for x in reversed(self.project.entries)
            )
        )

    def copy(self):
        if self.active:
            self.page.run_task(self.app._copy, self.buffers[self.active])

    def review(self):
        if not self.active:
            return
        try:
            name = self.active
            self.confirm(
                self.project.propose(
                    [(self.original[name], self.buffers[name], "Apply editor buffer.")]
                )
            )
        except Exception as e:
            self.fail(e)

    def request(self):
        if not self.active or self.pending:
            return self.fail("Open a file before drafting a change.")
        if self.dirty():
            return self.fail("Review modified buffers first.")
        try:
            self.confirm(plan(self.project, self.doc(), self.task.value or ""))
        except Exception as e:
            self.show_output(str(e))

    def rollback(self):
        if not self.project or self.pending:
            return
        if self.dirty():
            return self.fail("Review your unsaved edits before restoring files.")
        try:
            self.confirm(self.project.rollback())
        except Exception as e:
            self.fail(e)

    def confirm(self, proposal, *, report=None):
        if not self.current() or not self.project or self.pending:
            raise ValueError("This project session is no longer available.")
        project = self.project
        body = ft.Column(
            [
                ft.Text(
                    f"{len(proposal.edits)} file(s) · {self.project.root.name} · Recheck file contents before applying.",
                    size=13,
                ),
                ft.Container(
                    ft.Column([diff_text(proposal.report)], scroll=ft.ScrollMode.AUTO),
                    padding=13,
                    bgcolor="#161C28",
                    border_radius=12,
                    expand=True,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            width=720,
            height=min(520, int(getattr(self.page, "height", None) or 700) * 0.62),
        )

        def apply():
            if not self.current() or self.project is not project or self.pending:
                raise ValueError("This folder is no longer active.")
            names = project.apply(proposal.token)
            for k in names:
                if k in self.buffers:
                    if (self.project.root / k).exists():
                        self.original[k] = self.project.read(k)
                        self.editor.value = self.buffers[k] = self.original[k].body
                        self.back[k] = []
                        self.forward[k] = []
                    else:
                        self.close_tab(k, True)
            if self.active:
                self.editor.value = self.buffers[self.active]
                self.viewing = True
                self.render()
            self.task.value = ""
            status = (
                ("Restored " if proposal.reverse else "Applied ")
                + ", ".join(names)
                + "."
            )
            if self.access == "auto" and not proposal.reverse:
                analyzed = 0
                problems = []
                for name in names:
                    if Path(name).suffix in (".py", ".pyi", ".json"):
                        analyzed += 1
                        problems.extend(inspect_file(project.read(name)).problems)
                if analyzed:
                    status += f" Local checks on {analyzed} file(s) found {len(problems)} issue(s)."
                    if problems:
                        status += "\n" + "\n".join(problems[:4])
                else:
                    status += " No static checker for these file types."
            self.show_output(status + "\nRun the selected checks to verify the result.")
            if report:
                report(status)
            self.job(
                "Refreshing project…",
                lambda cancel: project.scan(cancel),
                lambda _: self.files(),
            )

        if (
            self.access in ("auto", "edit")
            and not proposal.reverse
            and all(
                edit.after is not None
                and (not edit.before or edit.after.strip())
                and not any(part.startswith(".") for part in Path(edit.name).parts)
                for edit in proposal.edits
            )
        ):
            apply()
            return True

        self.message(
            "Review rollback" if proposal.reverse else "Review changes",
            body,
            "Restore files" if proposal.reverse else "Apply changes",
            apply,
            danger=proposal.reverse,
        )

    def terminal(self):
        if not self.runner or self.pending:
            return self.fail("Choose a project and finish any running task.")
        field = ft.TextField(
            label="Command", hint_text="python main.py or git status", autofocus=True
        )
        seconds = ft.TextField(label="Timeout in seconds", value="60")

        def revoke():
            self.runner.revoke()
            self.page.pop_dialog()
            self.show_output("Command permissions cleared.")

        def send():
            cmd = self.runner.terminal(field.value or "", int(seconds.value))
            self.prepare(prepared=cmd)

        self.message(
            "Project terminal",
            ft.Column(
                [
                    ft.Text(
                        "Run Python or Node files and common build, test and Git commands. Shell operators and interactive input are disabled.",
                        size=13,
                    ),
                    field,
                    seconds,
                    button("Clear command trust", revoke),
                ],
                width=440,
                tight=True,
            ),
            "Review command",
            send,
        )

    def prepare(self, action=None, prepared=None):
        if not self.project or self.pending:
            return self.fail("Select a folder and finish the current task first.")
        if self.dirty():
            return self.fail(
                "This command uses files on disk. Review unsaved edits first."
            )
        try:
            cmd = prepared or self.runner.prepare(action or self.check.value)
        except Exception as exc:
            return self.fail(exc)
        if self.access == "auto" and self.runner.trusted(cmd):
            return self.execute(cmd, False)
        trust = ft.Checkbox(
            label="Trust this exact command until this project is closed",
            value=False,
            visible=self.access == "auto"
            and cmd.action
            in {
                "Python tests",
                "Pytest",
                "Node tests",
                "Go tests",
                "Rust tests",
                "Rust check",
            },
        )
        warning = (
            "This creates a local branch at the current commit. Uncommitted edits stay in the working tree."
            if cmd.action == "Git checkpoint"
            else "Only run trusted projects. Project code runs with your account’s permissions and can access other files or the network."
        )
        content = ft.Column(
            [
                ft.Text(warning),
                text(str(self.project.root)),
                ft.Text(f"Timeout {cmd.timeout} s · Output limit 256 KiB", size=12),
                ft.Container(
                    text(cmd.display, 12),
                    bgcolor=C.SURFACE_CONTAINER_LOW,
                    padding=10,
                    border_radius=10,
                ),
                trust,
            ],
            tight=True,
            scroll=ft.ScrollMode.AUTO,
            width=625,
            height=min(368, int(getattr(self.page, "height", None) or 700) * 0.55),
        )
        self.message(
            "Run " + cmd.action + "?",
            content,
            "Run command",
            lambda: self.execute(cmd, trust.visible and trust.value),
        )

    def execute(self, cmd, trust):
        if not self.current() or not self.runner:
            return
        runner = self.runner

        def done(result):
            report = (
                f"{result.action}  ·  {result.status}  ·  exit {result.code}  ·  {result.seconds:.2f} s\n"
                + result.output
            )
            self.results["run"] = report
            self.show_output(report)

        self.job(
            cmd.action + " running…",
            lambda cancel: runner.run(
                cmd.token, cancel, trust and self.access == "auto"
            ),
            done,
        )


def project_request(shell, message):
    """Route only explicit, complete project requests from the Code composer.

    File contents are never interpreted as instructions. Return plain text,
    not rendered project Markdown. Prepared edits still use ProjectSpace.
    """
    import re
    from .app_features import encode_message_details

    a = shell.a
    chat = a.conversation_id
    if shell.space != "code" or a.engine.memory.space(chat) != "code":
        return False
    q = re.sub(
        r"^(?:(?:can you|please|could you) )+", "", message.strip(), flags=re.I
    ).rstrip(".?!")
    verb = q.lower()
    panel = shell.code
    project = panel.project if panel and panel.current() else None
    explicit = verb.startswith(("/project ", "/code "))
    if explicit:
        q = q.partition(" ")[2].strip()
    verb = q.lower()
    edit = re.fullmatch(
        r"(?:(?:fix|repair)(?: (?:the |this |my |active )?(?:file|code|bug|crash|error))?|(?:rename|refactor) \w+ (?:to|as) \w+(?: across (?:the )?project| in project)?|(?:write|add|update) (?:api )?(?:documentation|docs)(?: for (?:this )?file)?|(?:(?:fix|repair)(?: and|,)? )?(?:add |write |generate )?(?:a )?(?:regression )?test(?: for)?[: ]+[^\n]+==[^\n]+)",
        q,
        re.I,
    )
    select = re.fullmatch(
        r"(?:open|select|switch to) (?:file )?([\w./ -]+\.\w{1,8})", q, re.I
    )
    find = re.fullmatch(
        r"(?:find|locate|search for) (?:the )?(?:function|symbol|class|method|definition of) ([\w.]+)(?: in (?:the )?(?:project|folder))?",
        q,
        re.I,
    )
    if verb in (
        "open project",
        "open folder",
        "choose a folder",
        "choose folder",
        "attach folder",
        "/folder",
    ):
        a.input_field.value = ""
        a.page.run_task(shell.pick_project, None)
        return True
    if verb in ("open editor", "/editor"):
        a.input_field.value = ""
        shell.code_view(True)
        return True
    if (
        verb in ("project permissions", "folder permissions", "/permissions")
        and project
    ):
        a.input_field.value = ""
        panel.permissions()
        return True
    summary = verb in (
        "overview",
        "/project",
        "project overview",
        "project summary",
        "summarize the project",
        "summarize this project",
        "what's in this folder",
        "what is in this project",
        "list files",
        "list project files",
        "show project files",
        "show files",
    )
    review = verb in (
        "review the active file",
        "review this file",
        "review my code",
        "review active file",
        "explain this file",
        "check this file",
        "check the active file",
        "show problems",
        "what's wrong with this file",
        "what is wrong with this file",
        "what file is open",
    )
    run = verb in (
        "run tests",
        "run the tests",
        "run project tests",
        "run checks",
        "git status",
        "git diff",
    )
    persistent_start = verb in (
        "persistent mode",
        "start persistent",
        "self improve",
        "self-improve",
        "self improvement",
        "improve project",
        "improve this project",
    )
    persistent_stop = verb in ("stop persistent", "stop self improve", "stop self-improve")
    show_history = verb in ("project history", "show history", "revision history", "history")
    selective_undo_req = bool(re.match(r"^(?:undo|revert)\b", verb)) and bool(project)
    blueprint = match_blueprint(q)
    upgrade = plan_upgrade(project, q, active_file=panel.active) if project else None
    upgrade_hint = None if upgrade else (unsupported_upgrade_hint(project, q) if project else None)
    if not (
        edit
        or select
        or find
        or summary
        or review
        or run
        or blueprint
        or upgrade
        or upgrade_hint
        or show_history
        or selective_undo_req
        or persistent_start
        or persistent_stop
        or explicit
    ):
        return False
    if not project and not (
        explicit
        or summary
        or select
        or review
        or run
        or find
        or blueprint
        or persistent_start
        or persistent_stop
    ):
        return False
    a.input_field.value = ""
    a._add_bubble("user", message, time.time())

    def post(body):
        if chat != a.conversation_id:
            return
        body = redact(body)[:5000]
        details = (
            "Project",
            "Local Code thread. Project files are read through the selected folder. Command output is available in the editor.",
        )
        mid = a.engine.memory.add_turn(
            chat, message, body, encode_message_details(*details)
        )
        a._add_bubble("lia", body, time.time(), message_id=mid, details=details)
        a._maybe_title_conversation(message)
        a.last_response = None
        a.last_message = ""
        a._refresh_drawer()
        a.page.update()

    if not project:
        post(
            "Choose a folder above the message box to use project tools in this Code thread."
        )
        return True
    try:
        if summary:
            post(project.summary() + "\n\n" + "\n".join(project.files[:30]))
        elif find:
            hits = project.search(find[1], symbols=True, limit=25)
            post(
                "\n".join(f"{path} · {line}  {symbol}" for path, line, symbol in hits)
                or "No matching symbol in the indexed files."
            )
        elif select:
            if select[1] not in project.files:
                raise ValueError("Use the relative name of an indexed file.")
            panel.choose(select[1])
            post(
                f"Active file · {panel.active}"
                if panel.active == select[1]
                else "Could not open that file. Check the editor."
            )
        elif run:
            if panel.dirty():
                raise ValueError("Review unsaved buffers in the editor first.")
            action = {"git status": "Git status", "git diff": "Git diff"}.get(verb)
            if not action:
                action = panel.check.value
                if action not in {
                    "Python tests",
                    "Pytest",
                    "Node tests",
                    "Go tests",
                    "Rust tests",
                    "Rust check",
                }:
                    raise ValueError("Select a test command in the editor first.")
            cmd = panel.runner.prepare(action)
            post(f"{action} · See the editor for approval and output.")
            shell.code_view(True)
            panel.prepare(prepared=cmd)
        elif persistent_start:
            shell.code_view(True)
            panel.start_persistent()
            post(
                "Started bounded Persistent Self-Improve Mode (up to 25 rounds). "
                "Every proposed diff is AST-verified and waits for your Approve, Reject, or Stop decision."
            )
        elif persistent_stop:
            panel.stop_persistent()
            post("Stopped Persistent Self-Improve Mode.")
        elif blueprint:
            if panel.dirty():
                raise ValueError(
                    "Review unsaved buffers in the editor before scaffolding a project."
                )
            panel.show_tasks(blueprint.title, blueprint.tasks)
            edits = [
                (project.read(name, new=True), content, f"Create {name} for {blueprint.title}.")
                for name, content in blueprint.files
            ]
            proposal = project.propose(edits)
            checklist = format_checklist(blueprint)

            def followup(body):
                if panel.access != "ask":
                    post(f"{blueprint.summary}\n\n{checklist}\n\n{body}")
                elif panel.current() and panel.project is project:
                    msg = redact(body)
                    mid = a.engine.memory.add_message(chat, "lia", msg)
                    a._add_bubble("lia", msg, time.time(), message_id=mid)

            shell.code_view(True)
            if not panel.confirm(proposal, report=followup):
                post(
                    f"{blueprint.summary}\n\n{checklist}\n\n"
                    "Review the proposed files ("
                    + ", ".join(c.name for c in proposal.edits)
                    + ") in the editor. No files changed yet."
                )
        elif show_history:
            post(panel.rev_history.format_log())
        elif selective_undo_req:
            cur_files = {
                name: project.read(name).body
                for name in list(project.files)[:120]
            }
            res = panel.rev_history.selective_undo(cur_files, q)
            if res is None:
                post("No matching revision found to undo. Use `project history` to inspect revisions.")
            else:
                rev, rev_edits = res
                edits = [
                    (project.read(name), content, note)
                    for name, content, note in rev_edits
                ]
                proposal = project.propose(edits)

                def followup_undo(body):
                    if panel.access != "ask":
                        post(f"Selectively undid revision #{rev.rev_id} ({rev.label}).\n\n{body}")
                    elif panel.current() and panel.project is project:
                        msg = redact(body)
                        mid = a.engine.memory.add_message(chat, "lia", msg)
                        a._add_bubble("lia", msg, time.time(), message_id=mid)

                shell.code_view(True)
                if not panel.confirm(proposal, report=followup_undo):
                    post(
                        f"Review selective undo of revision #{rev.rev_id} ({rev.label}) in the editor. No files changed yet."
                    )
        elif upgrade:
            if panel.dirty():
                raise ValueError(
                    "Review unsaved buffers in the editor before applying an upgrade."
                )
            panel.show_tasks(upgrade.title, upgrade.tasks)
            before_map = {
                name: (project.read(name).body if name in project.files else None)
                for name, _, _ in upgrade.edits
            }
            after_map = {name: content for name, content, _ in upgrade.edits}
            edits = [
                (
                    project.read(name, new=name not in project.files),
                    content,
                    note,
                )
                for name, content, note in upgrade.edits
            ]
            proposal = project.propose(edits)
            checklist = "Tasks:\n" + "\n".join(
                f"- [x] {label}" for _, label in upgrade.tasks
            )

            def followup(body):
                panel.rev_history.record(upgrade.title, before_map, after_map)
                if panel.access != "ask":
                    post(f"{upgrade.summary}\n\n{checklist}\n\n{body}")
                elif panel.current() and panel.project is project:
                    msg = redact(body)
                    mid = a.engine.memory.add_message(chat, "lia", msg)
                    a._add_bubble("lia", msg, time.time(), message_id=mid)

            shell.code_view(True)
            if not panel.confirm(proposal, report=followup):
                post(
                    f"{upgrade.summary}\n\n{checklist}\n\n"
                    "Review the proposed changes ("
                    + ", ".join(c.name for c in proposal.edits)
                    + ") in the editor. No files changed yet."
                )
        elif upgrade_hint:
            post(upgrade_hint)
        elif not panel.active:
            post("Open a file in the editor first.")
        elif review:
            report = inspect_file(panel.doc())
            parts = [
                f"{panel.active} · {report.lines} lines",
                f"{len(report.symbols)} declarations, {len(report.tests)} tests",
            ]
            if report.symbols:
                parts.extend(
                    f"{name} · lines {start}–{end}"
                    for name, start, end in report.symbols[:20]
                )
            if report.problems:
                parts.extend(report.problems[:12])
            else:
                parts.append("No findings from the local inspection. No code ran.")
            post("\n".join(parts))
        elif edit:
            if panel.dirty():
                raise ValueError(
                    "Review unsaved buffers in the editor before requesting another change."
                )
            proposal = plan(project, panel.doc(), q)

            def followup(body):
                if panel.access != "ask":
                    post(body)
                elif panel.current() and panel.project is project:
                    body = redact(body)
                    mid = a.engine.memory.add_message(chat, "lia", body)
                    a._add_bubble("lia", body, time.time(), message_id=mid)

            if not panel.confirm(proposal, report=followup):
                post(
                    "Review the proposed changes to "
                    + ", ".join(c.name for c in proposal.edits)
                    + ". No files changed yet."
                )
        else:
            post(
                "Try project summary, review this file, find function NAME, rename OLD to NEW, fix, write docs or run tests."
            )
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        post("Project action stopped. " + str(exc))
    return True
