"""Responsive, local-first Cofriend navigation and conversation surfaces."""

from __future__ import annotations

import math
import os
import re
import threading
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname
import flet as ft
from .deliberation import Limits

I = ft.Icons
C = ft.Colors
MODES = {
    "Chat": (
        I.CHAT_BUBBLE_OUTLINE,
        "LIA",
        "What are we working on?",
        "Ask LIA anything…",
        ("Plan a project", "Compare two ideas", "Solve an equation"),
        (
            "Make a weekly plan to learn Python",
            "Compare Python and JavaScript",
            "Solve 3x + 5 = 26",
        ),
    ),
    "Code": (
        I.CODE,
        "Cofriend Code",
        "Build something together",
        "Describe the function, paste an error or attach code…",
        ("Write Python", "Review code", "Open project"),
        (
            "Write a Python function to remove duplicates from a list",
            "/review",
            "files",
        ),
    ),
    "Image": (
        I.IMAGE_OUTLINED,
        "Prism",
        "Imagine a scene",
        "Describe subjects, lighting, position and style…",
        ("Moon landing", "Reading room", "3D sculpture"),
        (
            "an astronaut waving beside a red rocket on the moon wide",
            "a reading room with a blue chair by a lamp at night wide",
            "3d orange fox beside a pine dawn wide",
        ),
    ),
    "Music": (
        I.GRAPHIC_EQ,
        "Pulse",
        "What does it sound like?",
        "Describe the genre, length, instruments and mood…",
        ("Guitar riff", "After hours", "Soft vocals"),
        (
            "rock 24s 126 bpm in E minor wav about an astronaut by a rocket",
            "jazz 30s in F major with piano wav about a rainy city",
            "folk 20s wav singer luna sing we go home",
        ),
    ),
    "Voice": (
        I.MIC_NONE,
        "LIA Voice",
        "Let’s talk",
        "Type a message or start a voice conversation…",
        ("Open voice", "Choose a voice", "Voice settings"),
        ("voice", "voice", "voice"),
    ),
}
ACCENTS = {
    "Chat": ("#79E4C4", "#007963"),
    "Music": ("#FEBB8E", "#AD5126"),
    "Code": ("#91C4FF", "#2669B3"),
    "Image": ("#CAB1FF", "#7C4BC2"),
    "Voice": ("#FFACC9", "#A53B69"),
}


def icon(glyph, hint, fn, size=19):
    return ft.IconButton(
        icon=glyph,
        tooltip=hint,
        icon_size=size,
        on_click=lambda e: fn(),
        padding=6,
        visual_density=ft.VisualDensity.COMPACT,
    )


def artwork(mode, tint):
    # A continuous set of parametric lines, scaled as a single vector control.
    lines = []
    for i in range(19):
        pts = []
        for j in range(111):
            t = j / 110
            x = 320 * t
            amp = math.sin(t * math.pi) ** 2
            y = 58 + amp * (
                28 * math.sin(9 * t + i * 0.23) + (0.4 * i - 4) * math.cos(17 * t)
            )
            if mode == "Music":
                y = 58 + amp * (21 + 9 * math.sin(i * 0.18)) * math.sin(
                    23 * t + i * 0.21
                )
            if mode == "Code":
                y = 58 + amp * (35 * abs(math.sin(10 * t + 0.13 * i)) - 17)
            if mode == "Image":
                y = 58 + amp * 31 * math.sin(12 * t + i * 0.19) * math.cos(4 * t)
            if mode == "Voice":
                y = 58 + amp * (41 - i * 1.6) * math.sin(t * 36 + i * 0.1)
            pts.append(f"{x:.1f},{y:.1f}")
        lines.append(f'<polyline points="{" ".join(pts)}" opacity="{.22+i*.035:.2f}"/>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="116" viewBox="0 0 320 116"><g fill="none" stroke="'
        + tint
        + '" stroke-width="1.25">'
        + "".join(lines)
        + "</g></svg>"
    ).encode()


class Shell:
    def __init__(self, a, bottom, overflow):
        self.a = a
        self.page = a.page
        self.mode = "Chat"
        self.view = "active"
        self.query = ""
        self.limit = 35
        self.cancel = threading.Event()
        self.limits = Limits()
        self.nav = ft.Column(spacing=3)
        self.model = ft.Text(size=15, weight=ft.FontWeight.W_600)
        self.hero = ft.AnimatedSwitcher(
            content=ft.Text(""),
            duration=180 if a.settings.get("animations", True) else 0,
            transition=ft.AnimatedSwitcherTransition.FADE,
        )
        self.welcome = ft.Container(
            content=self.hero, alignment=ft.Alignment.CENTER, expand=True
        )
        self.sidebar = ft.Container(
            width=245,
            padding=ft.Padding.symmetric(horizontal=14, vertical=18),
            bgcolor=C.SURFACE_CONTAINER_LOW,
        )
        self.picker = ft.PopupMenuButton(
            icon=I.KEYBOARD_ARROW_DOWN,
            tooltip="Switch workspace",
            items=[
                ft.PopupMenuItem(content=k, on_click=lambda e, m=k: self.select(m))
                for k in MODES
            ],
        )
        self.sidebar.content = ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(I.BUBBLE_CHART, size=25, color=C.PRIMARY),
                        ft.Text(
                            "Cofriend", size=20, weight=ft.FontWeight.BOLD, expand=True
                        ),
                        icon(I.VIEW_SIDEBAR_OUTLINED, "Collapse sidebar", self.toggle),
                    ]
                ),
                ft.Container(height=5),
                ft.FilledTonalButton(
                    content="New chat",
                    icon=I.ADD,
                    width=218,
                    height=40,
                    on_click=lambda e: self.new(),
                ),
                ft.Container(height=4),
                self.nav,
                ft.Divider(height=16, color=C.OUTLINE_VARIANT),
                ft.Row(
                    [
                        ft.Text(
                            "Library", weight=ft.FontWeight.W_600, expand=True, size=13
                        ),
                        ft.PopupMenuButton(
                            icon=I.FILTER_LIST,
                            tooltip="Chat folders",
                            items=[
                                ft.PopupMenuItem(
                                    content=name,
                                    on_click=lambda e, k=key: self.folder(k),
                                )
                                for name, key in (
                                    ("Recent", "active"),
                                    ("Archived", "archive"),
                                    ("Trash", "trash"),
                                )
                            ],
                        ),
                    ],
                    height=30,
                ),
                a.search_field,
                a.drawer_list,
                ft.Row(
                    [
                        icon(I.SETTINGS_OUTLINED, "Settings", a._show_settings),
                        ft.Text(
                            "On this device",
                            size=12,
                            expand=True,
                            color=C.ON_SURFACE_VARIANT,
                        ),
                        icon(I.SEARCH, "Find messages", a._show_search),
                    ]
                ),
            ],
            spacing=8,
        )
        a.drawer_list.expand = True
        a.search_field.dense = True
        a.search_field.hint_text = "Find chats"
        a.search_field.text_size = 13
        a.search_field.border_radius = 12
        self.open_button = icon(I.MENU, "Toggle sidebar", self.toggle)
        self.tools = ft.Row(spacing=0)
        self.header = ft.Row(
            [
                self.open_button,
                self.model,
                self.picker,
                ft.Container(expand=True),
                self.tools,
                icon(I.ADD, "New chat", self.new),
                overflow,
            ],
            spacing=0,
        )
        self.banner = ft.Container(content=a.library)
        self.bottom = bottom
        self.bottom.margin = ft.Margin.only(left=10, right=10, bottom=12)
        self.bottom.padding = ft.Padding.symmetric(horizontal=12, vertical=9)
        self.bottom.bgcolor = C.SURFACE_CONTAINER
        self.bottom.border_radius = 22
        self.bottom.border = ft.Border.all(1, C.OUTLINE_VARIANT)
        self.bottom.content.spacing = 5
        a.input_field.border = ft.NoInputBorder()
        a.input_field.filled = False
        a.input_field.text_size = 16
        a.input_field.min_lines = 2
        a.send_button.bgcolor = C.PRIMARY
        a.send_button.icon_color = C.ON_PRIMARY
        a.send_button.icon = I.ARROW_UPWARD
        a.attach_button.icon = I.ADD_CIRCLE_OUTLINE
        a.effort_control.width = 131
        a.effort_control.text_size = 12
        a.effort_control.label = None
        a.effort_control.border_radius = 13
        a.effort_control.content_padding = ft.Padding.symmetric(
            horizontal=11, vertical=7
        )
        a.suggestions_row.visible = False
        self.toolrow = self.bottom.content.controls[2]
        more = self.toolrow.controls[4]
        self.toolrow.controls = [
            a.attach_button,
            icon(I.PUBLIC, "Search web", a._show_web_search),
            icon(I.TUNE, "Reasoning limits", self.budget),
            more,
            ft.Container(expand=True),
            a.effort_control,
            ft.IconButton(
                icon=I.MIC_NONE,
                tooltip="Talk to LIA",
                on_click=a._voice,
                icon_size=20,
                padding=6,
                visual_density=ft.VisualDensity.COMPACT,
            ),
            a.send_button,
        ]
        self.toolrow.spacing = 2
        self.more = more
        self.activity = ft.Row([a.spinner, a.status, self.banner], spacing=8)
        self.bottom.content.controls = [
            a.attachments_row,
            ft.Row([a.input_field]),
            self.toolrow,
        ]
        a.workspace = ft.Container(
            content=ft.Column(
                [
                    self.welcome,
                    a.chat_list,
                    ft.Container(
                        content=self.activity,
                        padding=ft.Padding.symmetric(horizontal=19, vertical=6),
                    ),
                    self.bottom,
                ],
                expand=True,
                spacing=0,
            )
        )
        self.main = ft.Column(
            [
                ft.Container(
                    content=self.header,
                    height=58,
                    padding=ft.Padding.symmetric(horizontal=16),
                ),
                ft.Row(
                    [a.workspace],
                    expand=True,
                    alignment=ft.MainAxisAlignment.CENTER,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            ],
            expand=True,
            spacing=0,
        )
        self.code = None
        self.transcript = self.main.controls[1]
        self.select("Chat", update=False)
        self.resize()
        self.empty()
        self.page.add(
            ft.SafeArea(
                content=ft.Row(
                    [self.sidebar, self.main],
                    spacing=0,
                    expand=True,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                expand=True,
            )
        )

    def resize(self):
        if self.code:
            self.code.resize()
        w = int(getattr(self.page, "width", None) or 1100)
        compact = w < 850
        if getattr(self, "compact", None) != compact:
            self.compact = compact
            self.sidebar.visible = not compact
        self.main.visible = not compact or not self.sidebar.visible
        self.sidebar.width = w if compact else 245
        self.open_button.visible = not self.sidebar.visible
        width = min(900, w - (245 if self.sidebar.visible and not compact else 0))
        self.a.workspace.width = width
        self.more.visible = width >= 445
        self.toolrow.controls[2].visible = width >= 380
        self.toolrow.controls[1].visible = width >= 350
        self.a.effort_control.width = 112 if width < 440 else 131
        self.banner.visible = width >= 595
        self.a.input_field.min_lines = 1 if width < 510 else 2
        self.tools.visible = width >= 350
        for row in self.a.chat_list.controls:
            row.controls[0].max_width = self.a._bubble_width()

    def toggle(self):
        self.sidebar.visible = not self.sidebar.visible
        self.resize()
        self.page.update()

    def close(self):
        if self.compact and self.sidebar.visible:
            self.toggle()

    def empty(self):
        visible = not self.a.chat_list.controls
        self.welcome.visible = visible
        self.a.chat_list.visible = not visible

    def new(self):
        if self.a._busy:
            return
        self.a._new_conversation()
        self.empty()
        self.close()
        self.page.update()

    def go(self, cmd):
        if cmd == "files":
            return self.code_view(True)
        if cmd == "voice":
            return self.page.run_task(self.a._voice, None)
        self.a._prefill(cmd)
        self.page.run_task(self.a._focus_composer)

    def code_view(self, visible):
        if visible and not self.code:
            from .code_ui import CodePanel

            self.code = CodePanel(self.a)
            self.main.controls.append(self.code.root)
        if self.code:
            self.code.root.visible = visible
            self.transcript.visible = not visible
            self.code.resize()
        if visible:
            self.close()
        self.page.update()

    def select(self, mode, update=True):
        if self.code and self.code.root.visible:
            self.code_view(False)
        self.mode = mode
        a = self.a
        dark = (
            self.page.theme_mode == ft.ThemeMode.DARK
            or self.page.theme_mode == ft.ThemeMode.SYSTEM
            and getattr(self.page, "platform_brightness", None) == ft.Brightness.DARK
        )
        tint = ACCENTS[mode][0 if dark else 1]
        glyph, title, heading, hint, labels, commands = MODES[mode]
        self.model.value = title
        self.model.color = tint
        self.nav.controls = [
            ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(
                            v[0],
                            size=19,
                            color=tint if k == mode else C.ON_SURFACE_VARIANT,
                        ),
                        ft.Text(
                            k,
                            size=14,
                            weight=(
                                ft.FontWeight.W_600
                                if k == mode
                                else ft.FontWeight.NORMAL
                            ),
                        ),
                    ],
                    spacing=13,
                ),
                padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                border_radius=11,
                bgcolor=C.SURFACE_CONTAINER_HIGHEST if k == mode else None,
                ink=True,
                on_click=lambda e, m=k: self.select(m),
            )
            for k, v in MODES.items()
        ]
        a.input_field.hint_text = hint
        action = {
            "Chat": (I.SEARCH, "Search", a._show_search),
            "Image": (I.TUNE, "Image Studio", a._studio),
            "Music": (I.PIANO, "Music Studio", a._studio),
            "Code": (I.FOLDER_OPEN, "Cofriend Code", lambda: self.code_view(True)),
            "Voice": (I.MIC_NONE, "Voice", lambda: self.go("voice")),
        }[mode]
        self.tools.controls = [
            icon(*action),
            icon(I.SETTINGS_OUTLINED, "Settings", a._show_settings),
        ]
        examples = [
            ft.OutlinedButton(content=label, on_click=lambda e, c=cmd: self.go(c))
            for label, cmd in zip(labels, commands)
        ]
        self.hero.content = ft.Column(
            [
                ft.Image(src=artwork(mode, tint), width=295, height=100),
                ft.Text(
                    heading,
                    size=29,
                    weight=ft.FontWeight.W_600,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Container(height=6),
                ft.Row(
                    examples,
                    wrap=True,
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=9,
                    run_spacing=9,
                    visible=a.settings.get("show_suggestions", True),
                ),
            ],
            spacing=9,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            tight=True,
            scroll=ft.ScrollMode.AUTO,
        )
        if update:
            self.close()
            self.page.update()

    def folder(self, view):
        self.view = view
        self.limit = 35
        self.a.search_field.hint_text = {
            "active": "Find chats",
            "archive": "Archived chats",
            "trash": "Trash",
        }[view]
        self.history(self.query)

    def history(self, query=""):
        a = self.a
        if not a.engine:
            return
        self.query = query
        rows = a.engine.memory.chats(self.view, query, limit=self.limit + 1)
        controls = []
        for chat in rows[: self.limit]:
            cid = chat["id"]
            items = []
            actions = (
                [("Restore", "restore"), ("Delete permanently", "delete")]
                if self.view == "trash"
                else [
                    ("Rename", "rename"),
                    ("Unpin" if chat["pinned"] else "Pin", "pin"),
                    ("Duplicate", "copy"),
                    ("Unarchive" if self.view == "archive" else "Archive", "archive"),
                    ("Move to trash", "trash"),
                ]
            )
            for label, key in actions:
                items.append(
                    ft.PopupMenuItem(
                        content=label,
                        on_click=lambda e, c=chat, k=key: self.organize(c, k),
                    )
                )
            controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(I.PUSH_PIN, size=13, visible=bool(chat["pinned"])),
                            ft.Text(
                                chat["title"],
                                size=13,
                                no_wrap=True,
                                overflow=ft.TextOverflow.ELLIPSIS,
                                expand=True,
                            ),
                            ft.PopupMenuButton(
                                icon=I.MORE_HORIZ, icon_size=16, items=items
                            ),
                        ],
                        spacing=4,
                    ),
                    padding=ft.Padding.only(left=9),
                    on_click=lambda e, c=cid: a._open_conversation(c),
                    ink=True,
                    border_radius=10,
                    bgcolor=(
                        C.SURFACE_CONTAINER_HIGH if cid == a.conversation_id else None
                    ),
                )
            )
        if not controls:
            controls.append(
                ft.Text("No chats here", size=12, color=C.ON_SURFACE_VARIANT)
            )
        if len(rows) > self.limit and self.limit < 499:
            controls.append(
                ft.TextButton(content="Show more", on_click=lambda e: self.more_chats())
            )
        a.drawer_list.controls = controls
        self.page.update()

    def more_chats(self):
        self.limit = min(499, self.limit + 35)
        self.history(self.query)

    def organize(self, c, action):
        a = self.a
        if a._busy:
            return
        m = a.engine.memory
        cid = c["id"]
        if action == "rename":
            return a._rename_dialog(cid)
        if action == "delete":
            return a._delete_dialog(cid)
        if action == "copy":
            a._open_conversation(m.duplicate_chat(cid, title=c["title"] + " copy"))
        if action == "pin":
            m.organize(cid, pinned=not c["pinned"])
        if action == "archive":
            m.archive_conversation(cid, not c["archived"])
        if action in ("trash", "restore"):
            m.organize(cid, trash=action == "trash")
        if action in ("trash", "archive") and a.conversation_id == cid:
            rest = m.chats(limit=1)
            if rest:
                a._open_conversation(rest[0]["id"])
            else:
                self.new()
        self.history(self.query)

    def budget(self):
        fields = {
            k: ft.TextField(
                label=name,
                value=str(
                    getattr(self.limits, k) if getattr(self.limits, k) != None else ""
                ),
                hint_text="Use effort default",
                dense=True,
            )
            for k, name in [
                ("seconds", "Seconds · 1–600"),
                ("operations", "Operations · 1–5,000,000"),
                ("depth", "Search depth · 1–96"),
                ("memory_mib", "Search memory · 1–256 MiB"),
                ("verification", "Verification · 0–3"),
            ]
        }
        error = ft.Text(color=C.ERROR)

        def apply(e):
            try:
                self.limits = Limits(
                    **{
                        k: int(f.value) if f.value.strip() else None
                        for k, f in fields.items()
                    }
                )
            except ValueError as ex:
                error.value = str(ex)
                self.page.update()
                return
            self.page.pop_dialog()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Reasoning limits"),
                content=ft.Column(
                    [
                        ft.Text(
                            "Local search budgets for this session. Leave blank for automatic limits.",
                            size=13,
                        ),
                        *fields.values(),
                        error,
                    ],
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                    width=344,
                ),
                actions=[
                    ft.TextButton(
                        content="Cancel", on_click=lambda e: self.page.pop_dialog()
                    ),
                    ft.FilledButton(content="Apply", on_click=apply),
                ],
            )
        )

    def busy(self, flag):
        btn = self.a.send_button
        btn.disabled = False
        btn.icon = I.STOP if flag else I.ARROW_UPWARD
        btn.tooltip = "Stop" if flag else "Send"
        btn.on_click = self.stop if flag else self.a._on_send
        if flag:
            self.cancel = threading.Event()

    def stop(self, e):
        self.cancel.set()
        self.a.status.value = "Stopping…"
        self.page.update()

    def observe(self, event):
        self.a.status.value = f"{event.label}  ·  {event.operations:,} ops"
        if event.elapsed - getattr(
            self, "last_tick", -1
        ) > 0.25 or event.elapsed < getattr(self, "last_tick", 0):
            self.last_tick = event.elapsed
            self.page.update()

    def route(self, text):
        if text.startswith("/") or self.mode not in ("Image", "Music"):
            return text
        if re.match(
            r"(?i)^(?:make (?:it|the|this)|set |edit |move |undo|redo|change |add |remove |replace |regenerate |increase |decrease |extend |solo |mute |transpose |rotate |resize |export |animate |show |keep |turn |use |sing |what |how )",
            text,
        ):
            return text
        return ("/image " if self.mode == "Image" else "/music ") + text


def preview(app, text):
    """Only preview files produced inside our own local output folders."""
    uri = re.search(r"\[(?:Open PNG|Cover PNG)\]\((file:[^)]+)\)", text)
    if not uri:
        return
    f = Path(url2pathname(urlparse(uri[1]).path)).resolve()
    for prefix, kind, dirname in (
        ("Prism", "IMAGE", "Pictures"),
        ("Pulse", "MUSIC", "Music"),
    ):
        folder = (
            Path(os.getenv("LIA_" + kind + "_DIR") or Path.home() / dirname / "LIA")
            .expanduser()
            .resolve()
        )
        if f.parent != folder or not f.match(prefix + "-*.png") or not f.is_file():
            continue
        from io import BytesIO

        try:
            from PIL import Image

            with Image.open(f) as im:
                if im.width * im.height > 4200000:
                    return
                im.thumbnail((810, 495))
                buf = BytesIO()
                im.save(buf, "PNG")
        except (OSError, ValueError, ImportError):
            return
        picture = ft.Container(
            content=ft.Image(src=buf.getvalue(), fit=ft.BoxFit.CONTAIN),
            border_radius=16,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            on_click=lambda e: app._open_source(uri[1]),
            tooltip=(
                "Open full-size cover" if kind == "MUSIC" else "Open full-size image"
            ),
        )

        children = [picture]
        audio = f.with_suffix(".wav")
        if kind == "MUSIC" and audio.is_file() and audio.resolve().parent == folder:
            children.extend(player(app, audio))
        children.append(
            ft.TextButton(
                icon=I.TUNE, content="Edit in Studio", on_click=lambda e: app._studio(f)
            )
        )
        return ft.Column(children, spacing=4)


def player(app, path):
    import wave
    import numpy as np

    # Stream short blocks, even when opening a long chat with many songs.
    try:
        with wave.open(str(path)) as stream:
            if (
                stream.getsampwidth() != 2
                or stream.getnchannels() != 2
                or stream.getnframes() > 44100 * 300
            ):
                return []
            frames = stream.getnframes()
            seconds = round(frames / stream.getframerate())
            heights = []
            for _ in range(64):
                block = np.frombuffer(
                    stream.readframes(max(1, frames // 64)), dtype="<i2"
                )
                heights.append(
                    float(np.sqrt(np.mean(block.astype("f") ** 2))) if len(block) else 0
                )
    except (OSError, wave.Error, EOFError, ZeroDivisionError):
        return []
    peak = max(1, max(heights))
    waveview = ft.Row(
        [
            ft.Container(
                height=3 + 31 * v / peak,
                expand=True,
                bgcolor=C.PRIMARY,
                border_radius=4,
            )
            for v in heights
        ],
        expand=True,
        spacing=1,
    )

    async def play(e):
        try:
            from flet_audio import Audio

            old = getattr(app, "_playing", None)
            if old:
                await old.stop()
                app.page.services.remove(old)
            app._playing = None
            if old and getattr(app, "_play_path", None) == path:
                app._play_path = None
                app.page.update()
                return

            def done(event):
                if app._playing is sound and event.state.value == "completed":
                    app._play_path = None

            sound = Audio(
                src=path.read_bytes() if getattr(app.page, "web", False) else str(path),
                on_state_change=done,
            )
            app._play_path = path
            app._playing = sound
            app.page.services.append(sound)
            app.page.update()
            await sound.play()
        except Exception:
            app._play_path = None
            app._open_source(path.as_uri())

    return [
        ft.Row(
            [
                ft.IconButton(
                    icon=I.PLAY_CIRCLE_OUTLINE,
                    icon_size=31,
                    tooltip="Play / stop",
                    on_click=play,
                ),
                waveview,
                ft.Text(f"{seconds//60}:{seconds%60:02}", size=12),
            ]
        )
    ]
