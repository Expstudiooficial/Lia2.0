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
        "Ask about your project or describe a change…",
        ("Write Python", "Review file", "Open editor"),
        (
            "Write a Python function to remove duplicates from a list",
            "Review the active file",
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
        self.last = {}
        self.drafts = {}
        self.shared_mode = "Chat"
        self.new_button = ft.FilledTonalButton(
            content="New chat",
            icon=I.EDIT_OUTLINED,
            width=218,
            height=42,
            on_click=lambda e: self.new(),
        )
        self.library_label = ft.Text(
            "Chats", weight=ft.FontWeight.W_600, expand=True, size=13
        )
        self.file_label = ft.Text(
            "Choose folder",
            size=13,
            no_wrap=True,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        self.file_button = ft.Container(
            ft.Row(
                [ft.Icon(I.FOLDER_OPEN_ROUNDED, size=17), self.file_label], spacing=7
            ),
            border_radius=18,
            ink=True,
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            bgcolor=C.SURFACE_CONTAINER_HIGH,
            on_click=self.pick_project,
            expand=True,
        )
        self.grant = ft.TextButton(
            content="Ask",
            icon=I.SHIELD_OUTLINED,
            tooltip="Folder permissions",
            on_click=lambda e: self.permissions(),
        )
        self.disconnect = icon(I.LINK_OFF, "Disconnect folder", self.disconnect_project)
        self.project_bar = ft.Row(
            [self.file_button, self.grant, self.disconnect], spacing=5, visible=False
        )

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
            tooltip="Switch tools in this conversation",
            items=[
                ft.PopupMenuItem(
                    content=v[1], icon=v[0], on_click=lambda e, m=k: self.select(m)
                )
                for k, v in MODES.items()
                if k != "Code"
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
                self.new_button,
                ft.Container(height=4),
                self.nav,
                ft.Divider(height=16, color=C.OUTLINE_VARIANT),
                ft.Row(
                    [
                        self.library_label,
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
        a.search_field.border_radius = 22
        a.search_field.border = ft.OutlineInputBorder()
        a.search_field.border_color = C.TRANSPARENT
        a.search_field.bgcolor = C.SURFACE_CONTAINER_HIGH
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
        self.bottom.margin = ft.Margin.only(left=12, right=12, bottom=16)
        self.bottom.padding = ft.Padding.symmetric(horizontal=12, vertical=9)
        self.bottom.bgcolor = C.SURFACE_CONTAINER
        self.bottom.border_radius = 27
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
        self.effort_bar = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(I.AUTO_AWESOME, size=12, color="#459EFF"),
                            a.effort_caption,
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=5,
                    ),
                    ft.Row([a.effort_control], spacing=0),
                ],
                spacing=0,
                tight=True,
            ),
            width=210,
            theme=ft.Theme(
                slider_theme=ft.SliderTheme(
                    track_height=14,
                    active_tick_mark_color="#8FC9FF",
                    inactive_tick_mark_color=C.ON_SURFACE_VARIANT,
                    inactive_track_color=C.SURFACE_CONTAINER_HIGHEST,
                )
            ),
        )
        self.mic_button = icon(I.MIC_NONE, "Talk to LIA", lambda: self.go("voice"), 21)
        self.limits_button = icon(I.ALL_INCLUSIVE, "Reasoning limits", self.budget, 19)
        a.suggestions_row.visible = False
        self.toolrow = self.bottom.content.controls[2]
        more = self.toolrow.controls[4]
        self.toolrow.controls = [
            a.attach_button,
            icon(I.PUBLIC, "Search web", a._show_web_search),
            more,
            ft.Container(expand=True),
            self.effort_bar,
            self.limits_button,
            self.mic_button,
            a.send_button,
        ]
        self.toolrow.spacing = 2
        self.more = more
        self.activity = ft.Row([a.spinner, a.status, self.banner], spacing=8)
        self.bottom.content.controls = [
            self.project_bar,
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
        self.more.visible = width >= 495
        self.toolrow.controls[1].visible = width >= 425
        self.effort_bar.width = max(
            104,
            min(226, width - (278 if width >= 495 else 225 if width >= 425 else 204)),
        )
        self.limits_button.visible = width >= 330
        self.mic_button.visible = self.mode != "Code"
        self.bottom.margin = ft.Margin.only(
            left=7 if width < 490 else 12,
            right=7 if width < 490 else 12,
            bottom=9 if width < 490 else 16,
        )
        self.nav.visible = (getattr(self.page, "height", None) or 700) > 360
        self.sidebar.content.spacing = (
            4 if (getattr(self.page, "height", None) or 700) < 670 else 8
        )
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
        self.a._new_conversation()

    @property
    def space(self):
        return "code" if self.mode == "Code" else "chat"

    def blocked(self, internal=False):
        if (
            self.a._busy
            and not internal
            or self.a.voice_panel
            or (self.code and self.code.pending)
        ):
            self.a._snack("Finish the current task first.")
            return True
        return False

    def forget(self, cid):
        self.drafts.pop(cid, None)
        for key, value in list(self.last.items()):
            if value == cid:
                self.last.pop(key, None)
        if self.code and self.code.owner == cid:
            self.detach()

    def detach(self):
        if self.code:
            self.code.close_access()
            self.main.controls.remove(self.code.root)
            self.transcript.visible = True
            self.code = None
        self.sync_project()

    def sync_thread(self):
        if self.a.conversation_id:
            self.last[self.space] = self.a.conversation_id
        self.sync_project()

    def activate(
        self,
        mode,
        *,
        cid=None,
        new=False,
        restore=False,
        internal=False,
        confirmed=False,
    ):
        """Switch tools inside a normal chat, or open a separate Code history."""
        if self.blocked(internal) or not self.a._require_engine():
            return
        a = self.a
        memory = a.engine.memory
        target = "code" if mode == "Code" else "chat"
        if cid is not None and memory.space(cid) != target:
            return
        if not (new or restore or cid or target != self.space):
            self._display(mode)
            return
        if not new and cid is None:
            remembered = self.last.get(target)
            items = memory.chats(limit=500, space=target)
            cid = next(
                (x["id"] for x in items if x["id"] == remembered),
                items[0]["id"] if items else None,
            )
        if self.code and (target != "code" or cid != self.code.owner):
            if (
                self.code.project
                and (self.code.dirty() or self.code.project.undo)
                and not confirmed
            ):
                return self.code.message(
                    "Close the project session?",
                    ft.Text(
                        "Unsaved buffers and undo points will close. Files on disk and the conversation will stay intact."
                    ),
                    "Close session",
                    lambda: self.activate(
                        mode,
                        cid=cid,
                        new=new,
                        restore=restore,
                        internal=internal,
                        confirmed=True,
                    ),
                )
            self.detach()
        if cid is None:
            cid = memory.create_conversation(
                "New project" if target == "code" else "Conversation", space=target
            )
        if a.conversation_id != cid:
            if a.conversation_id and memory.space(a.conversation_id):
                draft = a.input_field.value or ""
                if draft:
                    self.drafts[a.conversation_id] = draft
                else:
                    self.drafts.pop(a.conversation_id, None)
            a.input_field.value = self.drafts.pop(cid, "")
            self.view = "active"
            self.query = ""
            self.limit = 35
            a.search_field.value = ""
            self._display(mode, update=False)
            a._switch_thread(cid)
            self.sync_thread()
        else:
            self._display(mode, update=False)
        self.empty()
        self.close()
        self.page.update()

    def ensure_code(self):
        if (
            self.space != "code"
            or not self.a.engine
            or self.a.engine.memory.space(self.a.conversation_id) != "code"
        ):
            return
        if not self.code:
            from .code_ui import CodePanel

            self.code = CodePanel(self.a)
            self.code.root.visible = False
            self.main.controls.append(self.code.root)
        return self.code

    def sync_project(self):
        panel = getattr(self, "code", None)
        project = panel.project if panel else None
        self.disconnect.visible = bool(project)
        self.file_label.value = (
            (project.root.name + ("  /  " + panel.active if panel.active else ""))
            if project
            else "Choose folder"
        )
        self.file_button.tooltip = (
            "Change project folder"
            if project
            else "Give this thread access to a folder"
        )
        self.grant.content = panel.access_label if panel else "Ask"
        self.grant.disabled = not project

    async def pick_project(self, event):
        if not self.blocked() and (code := self.ensure_code()):
            await code.open()

    def permissions(self):
        if self.code and self.code.project:
            self.code.permissions()

    def disconnect_project(self):
        if self.blocked() or not self.code:
            return

        def disconnect():
            self.detach()
            self.page.update()

        if self.code.dirty() or self.code.project.undo:
            return self.code.message(
                "Disconnect folder?",
                ft.Text("Unsaved buffers and undo points will close."),
                "Disconnect",
                disconnect,
            )
        disconnect()

    def project_request(self, message):
        if self.space != "code":
            return False
        from .code_ui import project_request

        return project_request(self, message)

    def go(self, cmd):
        if cmd == "files":
            return self.code_view(True)
        if cmd == "voice":
            return self.page.run_task(self.a._voice, None)
        self.a._prefill(cmd)
        self.page.run_task(self.a._focus_composer)

    def code_view(self, visible):
        if visible and not self.ensure_code():
            return
        if self.code:
            self.code.root.visible = visible
            self.transcript.visible = not visible
            self.code.resize()
        if visible:
            self.close()
        self.sync_project()
        self.page.update()

    def select(self, mode, update=True):
        if mode not in MODES:
            return
        if update:
            return self.activate(mode)
        self._display(mode, False)

    def _display(self, mode, update=True):
        if self.code and self.code.root.visible:
            self.code_view(False)
        self.mode = mode
        a = self.a
        if mode != "Code":
            self.shared_mode = mode
        self.picker.visible = mode != "Code"
        self.new_button.content = "New Code thread" if mode == "Code" else "New chat"
        self.library_label.value = "Code threads" if mode == "Code" else "Chats"
        a.search_field.hint_text = (
            "Find Code threads" if mode == "Code" else "Find chats"
        )
        a.attach_button.tooltip = (
            "Choose project folder" if mode == "Code" else "Attach files"
        )
        self.project_bar.visible = mode == "Code"
        self.mic_button.visible = mode != "Code"
        self.sync_project()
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
                            "Cofriend Code" if k == "Code" else k,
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
                border_radius=20,
                bgcolor=C.with_opacity(0.13, tint) if k == mode else None,
                animate=(
                    ft.Animation(155, ft.AnimationCurve.EASE_OUT)
                    if a.settings.get("animations", True)
                    else None
                ),
                ink=True,
                on_click=lambda e, m=k: self.select(m),
            )
            for k in ("Chat", "Image", "Music", "Voice", "Code")
            for v in (MODES[k],)
        ]
        self.nav.controls.insert(-1, ft.Divider(height=15, color=C.OUTLINE_VARIANT))
        a.input_field.hint_text = hint
        action = {
            "Chat": (I.SEARCH, "Search", a._show_search),
            "Image": (I.TUNE, "Image Studio", a._studio),
            "Music": (I.PIANO, "Music Studio", a._studio),
            "Code": (
                I.CODE_ROUNDED,
                "Toggle code editor",
                lambda: self.code_view(not (self.code and self.code.root.visible)),
            ),
            "Voice": (I.MIC_NONE, "Voice", lambda: self.go("voice")),
        }[mode]
        self.tools.controls = [
            icon(*action),
            icon(I.SETTINGS_OUTLINED, "Settings", a._show_settings),
        ]
        examples = [
            ft.FilledTonalButton(content=label, on_click=lambda e, c=cmd: self.go(c))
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
            "active": "Find Code threads" if self.space == "code" else "Find chats",
            "archive": "Archived chats",
            "trash": "Trash",
        }[view]
        self.history(self.query)

    def history(self, query=""):
        a = self.a
        if not a.engine:
            return
        self.query = query
        rows = a.engine.memory.chats(
            self.view, query, limit=self.limit + 1, space=self.space
        )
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

    def organize(self, c, action, confirmed=False):
        a = self.a
        if self.blocked():
            return
        m = a.engine.memory
        cid = c["id"]
        if (
            action in ("archive", "trash")
            and cid == a.conversation_id
            and self.code
            and self.code.project
        ):
            if (self.code.dirty() or self.code.project.undo) and not confirmed:
                return self.code.message(
                    "Close the project session?",
                    ft.Text(
                        "This closes unsaved buffers and undo points. Files on disk stay intact."
                    ),
                    "Close session",
                    lambda: self.organize(c, action, True),
                )
            self.detach()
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
            rest = m.chats(limit=1, space=self.space)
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
                old.on_state_change = None
                await old.release()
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
