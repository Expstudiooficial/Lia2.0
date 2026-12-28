"""One-file code answers. Use an explicit save dialog or an unsaved editor buffer."""

from __future__ import annotations

import re
from pathlib import Path
import flet as ft

FILES = {
    "html": "index.html",
    "python": "app.py",
    "py": "app.py",
    "js": "main.js",
    "javascript": "main.js",
    "css": "style.css",
    "sql": "query.sql",
    "json": "data.json",
    "typescript": "main.ts",
    "rust": "main.rs",
    "ruby": "main.rb",
    "go": "main.go",
    "java": "Main.java",
    "cpp": "main.cpp",
    "c": "main.c",
}


def one_file(text):
    blocks = list(
        re.finditer(r"^```([A-Za-z]+)[ \t]*\r?\n(.*?)^```[ \t]*$", text, re.M | re.S)
    )
    if len(blocks) != 1:
        return None
    match = blocks[0]
    name = FILES.get(match[1].lower())
    if not name or not match[2].strip():
        return None
    if name == "main.js" and 'require("node:http")' in match[2]:
        name = "server.cjs"
    if name == "app.py":
        known = re.search(
            r"\b(game|quiz|calculator|main|example|todo|report|script|solution)\.py\b",
            text[: match.start()],
        )
        if known:
            name = known[0]
    return name, match[2], text[: match.start()].strip(), text[match.end() :].strip()


async def save_as(app, name, body):
    try:
        path = await app.file_picker.save_file(
            dialog_title="Save code as",
            file_name=name,
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=[Path(name).suffix[1:]],
            src_bytes=body.encode("utf-8"),
        )
        if path:
            app._snack(f"Saved {name}")
    except Exception:
        app._snack(
            "Couldn’t open the save dialog. Copy the code to your editor instead."
        )


def open_draft(app, owner, name, body):
    """Prefer a new buffer even when an existing on-disk file has the same name."""
    shell = app.shell
    if owner != app.conversation_id or shell.space != "code" or shell.blocked():
        return
    panel = shell.ensure_code()
    if not panel or not panel.current():
        return
    if not panel.project:
        app._snack("Choose a folder in this Code thread first, or use Save as.")
        return
    try:
        stem, suffix = Path(name).stem, Path(name).suffix
        taken = {k.casefold() for k in (*panel.buffers.keys(), *panel.project.files)}
        for i in range(1, 101):
            candidate = name if i == 1 else f"{stem}-{i}{suffix}"
            if (
                candidate.casefold() not in taken
                and panel.project.read(candidate, True).revision == "absent"
            ):
                break
        else:
            raise ValueError("Choose a different name using Save as.")
        panel.choose(candidate, new=True)
        if panel.active == candidate and panel.current():
            panel.edit(body)
            shell.code_view(True)
            app._snack(f"Opened {candidate} as a draft. Review before saving.")
    except (OSError, ValueError) as exc:
        app._snack(str(exc))


def file_card(app, parts):
    name, source, before, after = parts
    owner = app.conversation_id
    lines = source.splitlines()
    large = len(lines) > 18 or len(source) > 1350
    preview = (
        "\n".join(line[:160] for line in lines[:7]) + "\n…"
        if large
        else source.rstrip()
    )
    content = ft.Text(preview, selectable=True, font_family="monospace", size=13)

    def expand(event):
        collapsed = content.value == preview
        content.value = source.rstrip() if collapsed else preview
        event.control.content = "Collapse" if collapsed else "Show all"
        app.page.update()

    buttons = [
        ft.TextButton(
            content="Save as",
            icon=ft.Icons.DOWNLOAD_OUTLINED,
            on_click=lambda e: app.page.run_task(save_as, app, name, source),
        ),
    ]
    if app.shell.space == "code" and name != "server.cjs":
        buttons.append(
            ft.TextButton(
                content="Open draft",
                icon=ft.Icons.EDIT_NOTE,
                on_click=lambda e: open_draft(app, owner, name, source),
            )
        )
    if large:
        buttons.append(ft.TextButton(content="Show all", on_click=expand))
    head = ft.Row(
        [
            ft.Icon(ft.Icons.CODE, size=18),
            ft.Text(name, size=14, weight=ft.FontWeight.W_600),
            ft.Text(
                f"· {len(lines)} lines", size=12, color=ft.Colors.ON_SURFACE_VARIANT
            ),
        ],
        wrap=True,
        spacing=7,
    )
    body = ft.Column(
        [
            head,
            ft.Container(
                content=content, padding=12, bgcolor=ft.Colors.SURFACE, border_radius=10
            ),
            ft.Row(buttons, spacing=2, wrap=True),
        ],
        spacing=8,
    )
    card = ft.Container(
        content=body,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
        padding=12,
        border_radius=16,
    )

    def note(s):
        return ft.Markdown(
            s,
            selectable=True,
            auto_follow_links=False,
            on_tap_link=lambda e: app._open_source(e.data),
            extension_set=ft.MarkdownExtensionSet.GITHUB_FLAVORED,
        )

    return ft.Column(
        ([note(before)] if before else []) + [card] + ([note(after)] if after else []),
        spacing=9,
    )
