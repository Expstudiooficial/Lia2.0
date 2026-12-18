"""Flet GUI for LIA 2.0 (Windows + Android from one codebase).

MCC cell: CELL-011 (GUI)
The core engine stays UI-independent; this module is the only place that
imports Flet (UI infrastructure dependency, documented in pyproject.toml).
The engine runs in a background thread so the UI never blocks. Note: this
is in-app background work — an OS tray app / Android background service is
NOT implemented.
"""
from __future__ import annotations

import os
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import flet as ft

from . import __version__
from .app_features import (LANGUAGE_NAMES, SETTINGS_SCHEMA, THEMES,
                           AttachmentStore, apply_answer_style,
                           decode_message_details, encode_message_details,
                           branch_conversation, conversation_summary,
                           edit_last_user_message,
                           export_conversation_markdown, format_dashboard,
                           format_explore, format_library_stats,
                           format_relative_time, format_search_results,
                           format_settings, format_shortcuts,
                           format_tools, handle_app_command,
                           effort_label, import_archive, input_behavior,
                           input_hint, inspect_response, layout_plan,
                           responsive_bubble_width,
                           last_user_message, load_settings,
                           regenerate_last, save_settings,
                           search_conversations, set_setting_value,
                           settings_sections, shortcut_action,
                           suggest_prompts, theme_palette)
from .workbench import file_request
from .web_research import ResearchError, WebRequest, browser_search_url, parse_web_request, research, valid_source_url
from .engine import LiaEngine
from .nci import profile_for_engine
from .reactions import ALLOWED_EMOJIS, PinnedMessages, ReactionStore
from .reasoning import Effort
from .subagents import SubagentTeam, format_report

APP_VERSION = "1.4.0"
EFFORTS = [Effort.AUTO, Effort.LOW, Effort.MEDIUM, Effort.HIGH]


def storage_dir() -> Path:
    """Per-user app data directory (Flet storage env when packaged)."""
    env = os.environ.get("FLET_APP_STORAGE_DATA")
    if env:
        path = Path(env)
    elif sys.platform.startswith("win"):
        path = Path(os.environ.get("APPDATA", Path.home())) / "LIA2.0"
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "LIA2.0"
    else:
        path = Path(os.environ.get(
            "XDG_DATA_HOME", Path.home() / ".local" / "share")) / "lia2.0"
    path.mkdir(parents=True, exist_ok=True)
    return path


class LiaApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.engine: LiaEngine | None = None
        self.conversation_id: str | None = None
        self.settings = load_settings(storage_dir() / "settings.json")
        self.effort = Effort(self.settings["effort"])
        self.last_response = None
        self.last_message = ""
        self.voice_panel = None
        self._busy = False
        self.web_search_key = None
        # Message reactions + pins share one persisted chat-state file.
        _state = storage_dir() / "chat_state.json"
        self.reactions = ReactionStore(_state)
        self.pins = PinnedMessages(_state)
        self._bubble_seq = 0
        self._last_bubble_id: str | None = None
        self._last_bubble_text = ""
        self.clipboard = ft.Clipboard()
        self.url_launcher = ft.UrlLauncher()
        page.services.extend([self.clipboard, self.url_launcher])
        # Mega run 12: file attachments + picker (Claude Code style).
        self.attachments = AttachmentStore(
            max_bytes_each=self.settings.get("file_max_kb", 1024)
            * 1024)
        self.file_picker = ft.FilePicker()
        page.services.append(self.file_picker)
        page.title = "Cofriend"
        page.theme = ft.Theme(color_scheme_seed="#468F84")
        page.dark_theme = ft.Theme(color_scheme_seed="#80CABB")
        page.padding = 0
        page.spacing = 0
        self._input_focused = False
        self._apply_theme()
        page.on_keyboard_event = self._on_keyboard
        page.on_resize = self._on_resize
        self._build_layout()
        page.run_thread(self._init_engine)

    def _apply_theme(self) -> None:
        palette = theme_palette(self.settings.get("theme", "system"))
        self.page.theme_mode = {"dark": ft.ThemeMode.DARK,
                                "light": ft.ThemeMode.LIGHT}.get(
                                    palette["mode"], ft.ThemeMode.SYSTEM)
        self.page.bgcolor = palette["page_bg"]

    def _workspace_width(self) -> int:
        return min(1000, int(getattr(self.page, "width", 0) or 1000))

    def _bubble_width(self) -> int:
        return responsive_bubble_width(
            self._workspace_width(), self.settings.get("bubble_width", 640))

    def _on_resize(self, event) -> None:
        self.workspace.width = self._workspace_width()
        for row in self.chat_list.controls:
            row.controls[0].max_width = self._bubble_width()
        self.page.update()

    def _on_keyboard(self, event) -> None:
        if self.voice_panel is not None:return
        action = shortcut_action(
            getattr(event, "key", ""), ctrl=getattr(event, "ctrl", False),
            meta=getattr(event, "meta", False),
            alt=getattr(event, "alt", False),
            shift=getattr(event, "shift", False))
        if action is None:
            return
        # While typing, only global navigation shortcuts fire; editing
        # shortcuts (regen/edit/branch/…) must not hijack the composer.
        if self._input_focused and action not in {
                "search", "new", "settings", "help"}:
            return
        if self._require_engine() is None:
            return
        handlers = {
            "search": self._show_search,
            "new": self._new_conversation,
            "dashboard": self._show_dashboard,
            "regenerate": lambda: self._message_action("regen"),
            "edit_last": self._prefill_edit,
            "branch": lambda: self._message_action("branch"),
            "settings": self._show_settings,
            "subagents": lambda: self._add_bubble(
                "lia", self._slash_command("/subagents"), time.time()),
            "pins": self._show_pins,
            "open_file": self._pick_files,
            "files": lambda: self._add_bubble(
                "lia", self._slash_command("/attachments"),
                time.time()),
            "tools": lambda: self._add_bubble(
                "lia", format_tools(), time.time()),
            "grep": lambda: self._prefill("/grep "),
            "help": lambda: self._add_bubble(
                "lia", format_shortcuts(), time.time()),
        }
        handler = handlers.get(action)
        if handler is not None:
            handler()

    # ---------------------------------------------------------------- layout
    def _build_layout(self) -> None:
        """Center the transcript and keep the composer within reach."""
        page = self.page
        plan = layout_plan(getattr(page, "width", None),
                           getattr(page, "platform", None),
                           self.settings.get("bubble_width", 640))
        self._plan = plan
        behavior = input_behavior(getattr(page, "platform", None))
        icon = plan["toolbar_icon_size"]

        self.chat_list = ft.ListView(
            expand=True, spacing=12, auto_scroll=self.settings.get("auto_scroll", True),
            padding=ft.Padding.all(plan["chat_padding"]))
        self.status = ft.Text("Loading LIA engine…", size=11,
                              no_wrap=True, expand=True,
                              overflow=ft.TextOverflow.ELLIPSIS,
                              color=ft.Colors.ON_SURFACE_VARIANT)
        self.spinner = ft.ProgressRing(width=12, height=12, visible=True)
        self.effort_control = ft.Dropdown(
            value=self.effort.value, width=104, dense=True, border_radius=18,
            text_size=12, label="Effort",
            options=[ft.DropdownOption(key=e.value, text=effort_label(e.value))
                     for e in EFFORTS],
            on_select=self._on_effort_change)
        self.input_field = ft.TextField(
            hint_text=input_hint(self.settings.get("language_hint", "sk")),
            multiline=True, min_lines=1,
            max_lines=behavior["max_lines"], expand=True,
            dense=True, text_size=15, autofocus=False,
            filled=True, border_radius=20,
            keyboard_type=ft.KeyboardType.MULTILINE,
            text_input_action=(ft.TextInputAction.NEWLINE
                               if behavior["mobile"]
                               else ft.TextInputAction.SEND),
            content_padding=ft.Padding.symmetric(horizontal=12,
                                                 vertical=10),
            shift_enter=behavior["shift_enter"],
            on_submit=self._on_send,
            on_focus=lambda e: setattr(self, "_input_focused", True),
            on_blur=lambda e: setattr(self, "_input_focused", False))
        self.send_button = ft.IconButton(
            icon=ft.Icons.SEND, icon_size=20, tooltip="Send",
            on_click=self._on_send, disabled=True,
            padding=6, visual_density=ft.VisualDensity.COMPACT)
        self.attach_button = ft.IconButton(
            icon=ft.Icons.ATTACH_FILE, icon_size=20,
            tooltip="Attach files — code, docs, text, JSON, CSV",
            on_click=lambda e: self._pick_files(),
            padding=6, visual_density=ft.VisualDensity.COMPACT)
        self.attachments_row = ft.Row(controls=[], wrap=True,
                                      spacing=6, visible=False)
        self.suggestions_row = ft.Row(
            controls=self._suggestion_buttons(), wrap=False,
            scroll=ft.ScrollMode.AUTO, spacing=6)
        self.suggestions_row.visible = bool(
            self.suggestions_row.controls)

        def tool(icon_name, tooltip, handler):
            return ft.IconButton(
                icon=icon_name, icon_size=icon, tooltip=tooltip,
                on_click=lambda e: handler(), padding=4,
                visual_density=ft.VisualDensity.COMPACT)

        toolbar = ft.Row(spacing=4, controls=[
            self.effort_control,
            tool(ft.Icons.PUBLIC, "Search the web", self._show_web_search),
            tool(ft.Icons.TUNE, "Creative Studio", self._studio),
            tool(ft.Icons.FOLDER_OPEN, "Work with files", self._show_workbench),
            ft.PopupMenuButton(icon=ft.Icons.MORE_HORIZ, tooltip="Message actions", items=[
                ft.PopupMenuItem(content="Regenerate answer", on_click=lambda e: self._message_action("regen")),
                ft.PopupMenuItem(content="Edit last message", on_click=lambda e: self._prefill_edit()),
                ft.PopupMenuItem(content="Branch conversation", on_click=lambda e: self._message_action("branch")),
                ft.PopupMenuItem(content="Copy last answer", on_click=lambda e: self._copy_last()),
            ]),
            self.spinner, self.status,
        ])
        self.library = ft.AnimatedSwitcher(
            content=ft.Text("Opening local memory…", size=11),
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=self.settings.get("animation_ms", 220)
            if self.settings.get("animations", True) else 0)
        bottom_bar = ft.Container(
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), border_radius=20,
            margin=ft.Margin.only(left=8, right=8, bottom=8),
            padding=ft.Padding.only(left=10, right=10, top=8, bottom=8),
            content=ft.Column(spacing=4, controls=[
                self.suggestions_row,
                self.attachments_row,
                toolbar,
                ft.Row(spacing=2,
                       vertical_alignment=ft.CrossAxisAlignment.END,
                       controls=[self.attach_button, self.input_field,
                                 ft.IconButton(icon=ft.Icons.MIC,tooltip="LIA Voice",on_click=self._voice),
                                 self.send_button]),
            ]))

        self.search_field = ft.TextField(
            hint_text="Search conversations…",
            prefix_icon=ft.Icons.SEARCH,
            on_change=lambda e: self._refresh_drawer(e.control.value))
        self.drawer_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        page.drawer = ft.NavigationDrawer(controls=[
            ft.Container(content=ft.Text("Conversations", size=18,
                                         weight=ft.FontWeight.BOLD),
                         padding=ft.Padding.all(16)),
            ft.Container(content=self.search_field,
                         padding=ft.Padding.symmetric(horizontal=12)),
            ft.Container(
                content=ft.FilledButton(
                    content="New conversation", icon=ft.Icons.ADD,
                    on_click=lambda e: self._new_conversation()),
                padding=ft.Padding.all(12)),
            self.drawer_list,
        ])
        overflow = ft.PopupMenuButton(
            icon=ft.Icons.MORE_VERT, tooltip="More",
            items=[
                ft.PopupMenuItem(
                    content="Settings",
                    on_click=lambda e: self._show_settings()),
                ft.PopupMenuItem(
                    content="Search conversations",
                    on_click=lambda e: self._show_search()),
                ft.PopupMenuItem(content="Web research settings",
                                 on_click=lambda e: self._show_web_settings()),
                ft.PopupMenuItem(
                    content="Knowledge explorer",
                    on_click=lambda e: self._show_explorer()),
                ft.PopupMenuItem(
                    content="Attach files",
                    on_click=lambda e: self._pick_files()),
                ft.PopupMenuItem(
                    content="Work with files",
                    on_click=lambda e: self._show_workbench()),
                ft.PopupMenuItem(
                    content="Review Python attachments",
                    on_click=lambda e: self._send_suggestion("/review")),
                ft.PopupMenuItem(
                    content="Text tools",
                    on_click=lambda e: self._add_bubble(
                        "lia", format_tools(), time.time())),
                ft.PopupMenuItem(
                    content="Subagent team /subagents",
                    on_click=lambda e: self._add_bubble(
                        "lia", self._slash_command("/subagents"),
                        time.time())),
                ft.PopupMenuItem(
                    content="Pinned messages",
                    on_click=lambda e: self._show_pins()),
                ft.PopupMenuItem(
                    content="Template/NCI dashboard",
                    on_click=lambda e: self._show_dashboard()),
                ft.PopupMenuItem(
                    content="About / NCI",
                    on_click=lambda e: self._show_about()),
            ])
        actions = [ft.IconButton(
            icon=ft.Icons.ADD, tooltip="New conversation",
            on_click=lambda e: self._new_conversation())]
        if plan["appbar_extra_actions"]:
            actions += [
                ft.IconButton(icon=ft.Icons.SEARCH,
                              tooltip="Search conversations (Ctrl+K)",
                              on_click=lambda e: self._show_search()),
                ft.IconButton(icon=ft.Icons.SETTINGS, tooltip="Settings",
                              on_click=lambda e: self._show_settings()),
            ]
        actions.append(overflow)
        page.appbar = ft.AppBar(
            leading=ft.IconButton(
                icon=ft.Icons.MENU, tooltip="Conversations",
                on_click=lambda e: page.show_drawer()),
            title=ft.Text("Cofriend", weight=ft.FontWeight.BOLD),
            actions=actions)
        self.workspace = ft.Container(
            width=self._workspace_width(), content=ft.Column(expand=True, spacing=0, controls=[
                ft.Container(content=self.library, padding=ft.Padding.symmetric(horizontal=16, vertical=8)),
                self.chat_list, bottom_bar,
            ]))
        page.add(ft.Row(expand=True, alignment=ft.MainAxisAlignment.CENTER,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[self.workspace]))
        self._add_bubble(
            "lia",
            "**Cofriend** · LIA 2.0\n\n"
            "Ask a question, search the web, or attach a file to review.",
            time.time())

    # ---------------------------------------------------------------- engine
    def _init_engine(self) -> None:
        try:
            data = storage_dir()
            if input_behavior(getattr(self.page, "platform", None))["mobile"]:
                os.environ.setdefault("LIA_IMAGE_DIR", str(data/"Pictures"))
                os.environ.setdefault("LIA_MUSIC_DIR", str(data/"Music"))
                os.environ.setdefault("LIA_WAV_ONLY","1")
            engine = LiaEngine(
                memory_path=data / "memory.db",
                template_path=data / "templates.db",
                defer_packs=True,
                low_memory=True if self.settings.get("low_memory_mode")
                or input_behavior(getattr(self.page, "platform", None))["mobile"]
                else None)
            self.engine = engine
            conversations = engine.memory.list_conversations()
            if conversations:
                self.conversation_id = conversations[0]["id"]
                self._load_history()
            else:
                self.conversation_id = engine.memory.create_conversation(
                    "Conversation")
            self._refresh_drawer()
            self.spinner.visible = False
            self.send_button.disabled = False
            self.library.content = ft.Row(controls=[
                ft.ProgressRing(width=12, height=12, stroke_width=2),
                ft.Text("Core ready · indexing library in background", size=11)])
            self.status.value = (
                f"Ready · "
                f"{len(engine.kb)} facts · effort {self.effort.value}")
        except Exception as exc:  # surface errors, never hang silently
            self.spinner.visible = False
            self.status.value = f"Engine failed to start: {exc}"
            self.library.content = ft.Text("Startup failed", size=11)
            self.page.update()
            return
        self.page.update()
        self.page.run_thread(self._load_library)

    def _load_library(self):
        try:
            self.engine.finish_loading()
            self.library.content = ft.Row(spacing=6, controls=[
                ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=15, color=ft.Colors.PRIMARY),
                ft.Text(f"Local · {len(self.engine.templates):,} templates", size=11)])
        except Exception as exc:
            self.library.content = ft.Text(f"Core only · {exc}", size=11)

        self.page.update()

    def _require_engine(self) -> LiaEngine | None:
        if self.engine is None:
            self._snack("Engine is still loading…")
        return self.engine

    # ---------------------------------------------------------------- chat
    def _add_bubble(self, role: str, text: str, timestamp: float,
                    message_id=None, *, history=False, details=None) -> None:
        is_user = role == "user"
        self._bubble_seq += 1
        bubble_id = str(message_id) if message_id is not None else \
            f"{self.conversation_id or 'chat'}:{self._bubble_seq}"
        self._last_bubble_id = bubble_id
        self._last_bubble_text = text
        reaction_line = ft.Text(
            self.reactions.summary_line(bubble_id), size=13)
        pin_button = ft.IconButton(
            icon=(ft.Icons.PUSH_PIN if self.pins.is_pinned(bubble_id)
                  else ft.Icons.PUSH_PIN_OUTLINED),
            icon_size=14, tooltip="Pin / unpin message",
            on_click=lambda e, bid=bubble_id, t=text, r=role:
                self._toggle_pin(bid, t, r, e.control))

        def _react(emoji: str) -> None:
            self.reactions.react(bubble_id, emoji)
            reaction_line.value = self.reactions.summary_line(bubble_id)
            self.page.update()

        reaction_row = ft.Row(
            controls=[ft.TextButton(
                content=ft.Text(emoji, size=13),
                tooltip=f"React {emoji}",
                style=ft.ButtonStyle(
                    padding=ft.Padding.symmetric(horizontal=4,
                                                 vertical=2)),
                on_click=lambda e, em=emoji: _react(em))
                for emoji in ALLOWED_EMOJIS[:6]] + [reaction_line],
            spacing=2, wrap=True)
        palette = theme_palette(self.settings.get("theme", "system"))
        when = datetime.fromtimestamp(timestamp).strftime("%H:%M")
        animate = None
        if self.settings.get("animations", True):
            animate = ft.Animation(
                duration=int(self.settings.get("animation_ms", 220)),
                curve=ft.AnimationCurve.EASE_OUT)
        meta = [ft.Text("You" if is_user else "LIA", size=11,
                        weight=ft.FontWeight.BOLD)]
        if self.settings.get("show_timestamps", True):
            meta.append(ft.Text(
                when, size=11, color=ft.Colors.ON_SURFACE_VARIANT))
        meta += [ft.IconButton(
                     icon=ft.Icons.CONTENT_COPY, icon_size=14,
                     tooltip="Copy",
                     on_click=lambda e, t=text: self.page.run_task(
                         self._copy, t)),
                 pin_button]
        if not is_user:
            blocks = re.findall(r"^```[^\n]*\n(.*?)^```", text, re.M | re.S)
            if blocks:
                meta.append(ft.IconButton(
                    icon=ft.Icons.CODE, icon_size=16, tooltip="Copy code only",
                    on_click=lambda e: self.page.run_task(
                        self._copy, "\n\n".join(b.rstrip() for b in blocks))))
        if details:
            label, body = details
            meta.append(ft.Chip(label=ft.Text(label, size=11),
                                leading=ft.Icon(ft.Icons.PUBLIC if label == "Sources" else ft.Icons.PSYCHOLOGY, size=14),
                                visual_density=ft.VisualDensity.COMPACT,
                                on_click=lambda e: self._show_reply_details(label, body)))
        message_body = ft.Text(text, selectable=True, size=15) if is_user else ft.Markdown(
            text, selectable=True, auto_follow_links=False,
            on_tap_link=lambda e: self._open_source(e.data),
            extension_set=ft.MarkdownExtensionSet.GITHUB_FLAVORED)
        controls = [message_body, ft.Row(controls=meta, spacing=4, wrap=True)]
        if self.settings.get("show_reactions", True):
            reaction_row.visible = False

            def toggle_reactions(event):
                reaction_row.visible = not reaction_row.visible
                self.page.update()

            meta.append(ft.IconButton(icon=ft.Icons.ADD_REACTION_OUTLINED,
                                      tooltip="Reactions", icon_size=16,
                                      on_click=toggle_reactions))
            controls.append(reaction_row)
        compact = self.settings.get("compact_mode", False)
        bubble = ft.Container(
            content=ft.Column(spacing=2 if compact else 4,
                              controls=controls),
            bgcolor=(palette["user_bg" if is_user else "lia_bg"]
                     or (ft.Colors.PRIMARY_CONTAINER if is_user
                         else ft.Colors.SURFACE_CONTAINER)),
            border=(ft.Border.all(2, palette["bubble_border"])
                    if palette["bubble_border"] else None),
            border_radius=ft.BorderRadius.only(
                top_left=18, top_right=18, bottom_left=18 if is_user else 4,
                bottom_right=4 if is_user else 18),
            padding=ft.Padding.symmetric(
                horizontal=10 if compact else 14,
                vertical=6 if compact else 10),
            max_width=self._bubble_width(),
            animate=animate,
            animate_opacity=animate,
            animate_scale=animate,
            opacity=0 if animate and not history else 1,
            scale=1,
        )
        self.chat_list.controls.append(ft.Row(
            controls=[bubble],
            alignment=(ft.MainAxisAlignment.END if is_user
                       else ft.MainAxisAlignment.START)))
        if not history:
            if animate:
                self.page.update()
                bubble.opacity = 1
            self.page.update()

    async def _copy(self, text: str) -> None:
        await self.clipboard.set(text)
        self._snack("Copied")

    def _snack(self, message: str) -> None:
        self.page.show_dialog(ft.SnackBar(content=ft.Text(message)))

    def _on_effort_change(self, event) -> None:
        selected = event.control.value
        if selected:
            self.effort = Effort(selected)
            self.settings["effort"] = self.effort.value
            save_settings(storage_dir() / "settings.json", self.settings)
            self.status.value = f"Reasoning effort: {self.effort.value}"
            self.page.update()

    async def _focus_composer(self):
        try:
            await self.input_field.focus()
        except RuntimeError:
            # The composer may already have unmounted. Sending still works.
            return

    async def _voice(self,event):
        if self._busy or self.voice_panel or not self._require_engine():return
        try:
            from .voice_ui import VoicePanel
            self.voice_panel=VoicePanel(self)
            self.page.show_dialog(self.voice_panel.dialog)
        except ImportError:
            self._snack("Install flet-audio and flet-audio-recorder for voice mode.")

    def _on_send(self, event) -> None:
        message = (self.input_field.value or "").strip()
        if self._busy or not message or self._require_engine() is None:
            return
        self._busy = True
        self.input_field.value = ""
        self.send_button.disabled = True
        self._add_bubble("user", message, time.time())
        self.spinner.visible = True
        self.status.value = "Searching…" if parse_web_request(message) else "Thinking…"
        self.page.update()
        self.page.run_task(self._focus_composer)
        self.page.run_thread(self._respond, message)

    def _respond(self, message: str) -> None:
        engine = self.engine
        assert engine is not None
        chat = self.conversation_id
        details = None
        reply_id = None
        try:
            request = parse_web_request(message)
            if request:
                try:
                    result = research(request, self.web_search_key)
                except ResearchError as exc:
                    text = f"{exc} [Search in your browser](<{browser_search_url(request)}>)."
                    status = "Search unavailable"
                else:
                    text = result.render()
                    details = ("Sources", result.details())
                    status = f"{result.provider} · {len(result.sources)} sources"
                    if chat:
                        engine.memory.add_message(chat, "user", message)
                        reply_id = engine.memory.add_message(
                            chat, "lia", text, details=encode_message_details(*details))
                if chat != self.conversation_id:
                    return
                self.last_message = ""
                self.last_response = None
                self.status.value = status
            elif message.casefold().rstrip(".?!") in {"/sources", "show web sources"}:
                sources = self._last_web_sources()
                if sources:
                    self._show_reply_details(*sources)
                    text = "Opened the sources from this chat’s last web search."
                else:
                    text = "Search the web first to get source links."
                self.status.value = "Ready"
            elif message.startswith("/") and message.lower().split()[0] not in {"/music","/image"}:
                text = self._slash_command(message)
                self.status.value = "Ready"
            else:
                result = file_request(self.attachments, message)
                if result is not None:
                    self._add_bubble("lia", result, time.time())
                    self.status.value = "Local file result"
                    self.last_message = ""
                    self.last_response = None
                    return
                response = engine.respond(message, effort=self.effort,
                                          conversation_id=chat, store_as=message)
                if chat != self.conversation_id:
                    return
                text = apply_answer_style(response.text, self.settings)
                self.last_response = response
                self.last_message = message
                reply_id = response.message_id
                inspection = inspect_response(response, message)
                auto = SubagentTeam(engine=engine).auto_run(
                    message, run_task=message + "\n" + text,
                    mode=self.settings.get("subagents_mode", "auto"),
                    max_agents=int(self.settings.get("subagents_max_agents", 3)),
                    total_budget_ops=int(self.settings.get("subagents_budget_ops", 400)))
                report = auto["report"]
                if (report and any(r.status != "skipped" for r in report.results)
                        and self.settings.get("subagents_show_status", True)):
                    inspection += "\n\nHelper checks\n" + format_report(report, language="en")
                details = ("Reasoning", inspection)
                if self.settings.get("show_trace") and response.trace:
                    text += "\n\nTrace: " + " · ".join(response.trace)
                self.status.value = "Ready"
            self._add_bubble("lia", text, time.time(), message_id=reply_id, details=details)
            self._maybe_title_conversation(message)
            self.suggestions_row.controls = self._suggestion_buttons()
            self.suggestions_row.visible = bool(self.suggestions_row.controls)
            self._refresh_drawer()
        except Exception as exc:
            if chat == self.conversation_id:
                self._add_bubble("lia", f"Error: {exc}", time.time())
                self.status.value = "Ready"
        finally:
            self._busy = False
            self.spinner.visible = False
            self.send_button.disabled = False
            self.page.update()

    def _last_web_sources(self):
        if self.engine is None or not self.conversation_id:
            return None
        for message in reversed(self.engine.memory.history(self.conversation_id, limit=200)):
            details = decode_message_details(message.details)
            if details and details[0] == "Sources":
                return details
        return None

    def _open_source(self, url: str) -> None:
        from urllib.parse import urlparse
        from urllib.request import url2pathname
        import os
        from pathlib import Path
        parsed = urlparse(url)
        if parsed.scheme == "file" and not parsed.netloc:
            path = Path(url2pathname(parsed.path)).resolve()
            folder = Path(os.getenv("LIA_MUSIC_DIR") or Path.home()/"Music"/"LIA").resolve()
            pictures = Path(os.getenv("LIA_IMAGE_DIR") or Path.home()/"Pictures"/"LIA").expanduser().resolve()
            if path.is_file() and ((path.parent == pictures and path.name.startswith("Prism-")
                    and path.suffix in {".glb", ".blend", ".json"}) or
                    (path.parent == folder and path.name.startswith("Pulse-") and path.suffix in {".mid", ".json"})):
                self.page.run_task(self._save_prism_model, path)
                return
            if (os.getenv("LIA_WAV_ONLY")=="1" and path.is_file() and
                ((path.parent==folder and path.name.startswith("Pulse-") and path.suffix in {".wav",".png"}) or
                 (path.parent==pictures and path.match("Prism-*.png")))):
                self.page.run_task(self._save_prism_model,path)
                return
            if path.is_file() and ((path.parent == folder and (path.match("Pulse-*.mp4") or path.match("Pulse-*.wav") or path.match("Pulse-*.png")))
                                   or (path.parent == pictures and path.match("Prism-*.png"))):
                self.page.run_task(self.url_launcher.launch_url, path.as_uri())
        elif valid_source_url(url):
            self.page.run_task(self.url_launcher.launch_url, url)

    async def _save_prism_model(self, path):
        try:
            saved = await self.file_picker.save_file(
                dialog_title="Save creative file", file_name=path.name,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[path.suffix[1:]], src_bytes=path.read_bytes())
            if saved:
                self._snack(f"Saved {path.name}")
        except Exception:
            self._snack(f"Save dialog unavailable. The original is at {path}")

    def _show_reply_details(self, label: str, body: str) -> None:
        if label == "Sources":
            content = ft.Markdown(body, selectable=True, auto_follow_links=False,
                                  on_tap_link=lambda e: self._open_source(e.data))
        else:
            content = ft.Text(body, selectable=True, size=13)
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text(label),
            content=ft.Container(width=max(180, min(560, self._workspace_width() - 70)),
                                 max_height=440,
                                 content=ft.Column([content], tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton(content="Close", on_click=lambda e: self.page.pop_dialog())]))

    def _show_web_search(self) -> None:
        if self._busy or self._require_engine() is None:
            return
        query = ft.TextField(label="Search query", autofocus=True, max_length=350,
                             value=(self.input_field.value or "")[:350])
        mode = ft.Dropdown(label="Search mode", value="standard", options=[
            ft.DropdownOption(key="standard", text="Search"),
            ft.DropdownOption(key="deep", text="Deep search"),
            ft.DropdownOption(key="recent", text="Last month")])

        def submit(event):
            value = (query.value or "").strip()
            if not value:
                return
            flag = "" if mode.value == "standard" else f"--{mode.value} "
            self.page.pop_dialog()
            self._send_suggestion(f"/web {flag}{value}")

        def open_in_browser(event):
            value = (query.value or "").strip()
            if value:
                self._open_source(browser_search_url(WebRequest(value, mode.value or "standard")))

        query.on_submit = submit
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Web research"),
            content=ft.Column([query, mode, ft.Text("Your search query goes to the selected provider.", size=12)], tight=True),
            actions=[ft.TextButton(content="Provider", on_click=self._open_web_provider),
                     ft.TextButton(content="Open in browser", on_click=open_in_browser),
                     ft.FilledButton(content="Search", icon=ft.Icons.SEARCH, on_click=submit)]))

    def _open_web_provider(self, event) -> None:
        self.page.pop_dialog()
        self._show_web_settings()

    def _show_web_settings(self) -> None:
        key = ft.TextField(label="Brave Search API key", password=True,
                           can_reveal_password=False, max_length=300)

        def save(event):
            self.web_search_key = (key.value or "").strip()
            key.value = ""
            self.page.pop_dialog()
            self._snack("Brave Search enabled for this session" if self.web_search_key else "Keyless web search enabled")

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Search provider"),
            content=ft.Column([ft.Text("DuckDuckGo is tried without a key. If it is unavailable, you can open the same query in your browser. Wikipedia is the in-app fallback for undated searches. A Brave key is optional and stays in this session."), key], tight=True),
            actions=[ft.TextButton(content="Cancel", on_click=lambda e: self.page.pop_dialog()),
                     ft.FilledButton(content="Apply", on_click=save)]))

    def _maybe_title_conversation(self, first_message: str) -> None:
        engine = self.engine
        if engine is None or not self.conversation_id:
            return
        if engine.memory.message_count(self.conversation_id) <= 2:
            title = first_message.strip()[:48] or "Conversation"
            engine.memory.rename_conversation(self.conversation_id, title)

    # ------------------------------------------------------------ slash cmds
    def _slash_command(self, message: str) -> str:
        engine = self.engine
        if engine is None:
            return "LIA is still starting. Try again when the core is ready."
        command, _, rest = message[1:].partition(" ")
        command, rest = command.lower(), rest.strip()
        # Mega run 12 shared app commands (files/tools/settings).
        # Bare /settings still opens the dialog below.
        if not (command == "settings" and not rest):
            handled = handle_app_command(
                message, self.settings, self.attachments,
                storage_dir() / "settings.json")
            if handled is not None:
                reply, self.settings = handled
                self.effort = Effort(self.settings["effort"])
                self._apply_theme()
                self._refresh_attachments_row()
                return reply
        if command == "help":
            return ("Commands: /help /about /clear /new /effort [level] "
                    "/memory /history /settings /export /export-md "
                    "/import /explore <topic> /stats /dashboard /why /nci "
                    "/image forest sunset /music house 15s /search <text> /web [--deep|--recent] <query> /sources /regen /edit <text> /branch /copy "
                    "/theme [name] /lang [code] /shortcuts /quit\n"
                    "Files: /symbols /findtext query /patch file :: old :: new /savecopy token /discard /review /file <path> /summarize <path> "
                    "/outline <path> /attach <path> /attachments "
                    "/detach [name] /files [folder] /project [folder] "
                    "/grep <pattern> :: <folder> (Ctrl+O attach)\n"
                    "Settings/tools: /settings [section] "
                    "/set <key> <value> /tools /count /slug /json "
                    "/unit /color /ts …\n"
                    "Subagents: /subagents · /subagents run <task> · "
                    "/subagents <agent> <task> (Ctrl+U); auto mode "
                    "switches helpers on itself for code/reasoning/"
                    "plan tasks\n"
                    "Reactions/pins: react under any message, "
                    "/react <emoji> /pin /pins (Ctrl+P)\n"
                    "Try: remember that penguins are birds · "
                    "are penguins animals? · kolko je 12 * 8? · "
                    "ake je hlavne mesto francuzska?")
        if command == "about":
            return self._about_text()
        if command == "subagents":
            # Listing helpers needs no reasoning, archive or worker dispatch.
            if not rest:
                return SubagentTeam(engine).format_agents(language="en")
            return engine.respond(message).text
        if command == "react":
            if not rest or not self._last_bubble_id:
                return "Use /react <emoji> after a message."
            try:
                present = self.reactions.react(
                    self._last_bubble_id, rest.split()[0])
            except ValueError as exc:
                return f"Reaction failed: {exc}"
            summary = self.reactions.summary_line(self._last_bubble_id)
            return (f"Reaction {'added' if present else 'removed'}: "
                    f"{summary or '(none)'}")
        if command == "pin":
            if not self._last_bubble_id:
                return "No message to pin yet."
            pinned = self.pins.toggle_pin(
                self._last_bubble_id, self._last_bubble_text,
                conversation_id=self.conversation_id)
            return "Pinned." if pinned else "Unpinned."
        if command == "pins":
            return self._pins_text()
        if command == "explore":
            return format_explore(engine, rest) if rest else \
                "Use /explore <topic>, e.g. /explore penguin"
        if command == "stats":
            return format_library_stats(engine)
        if command == "dashboard":
            return format_dashboard(engine)
        if command == "search":
            return format_search_results(engine, rest) if rest else \
                "Use /search <text> (diacritics optional), or Ctrl+K."
        if command in {"regen", "regenerate"}:
            return self._message_action("regen")
        if command == "branch":
            return self._message_action("branch")
        if command == "edit":
            if not rest:
                self._prefill_edit()
                return ("Edit the prefilled /edit line and send it; the "
                        "edited question runs in a branched conversation.")
            return self._message_action("edit", rest)
        if command == "copy":
            self._copy_last()
            return "Last answer copied (if any)."
        if command == "shortcuts":
            return format_shortcuts()
        if command == "theme":
            if not rest:
                return (f"Theme: {self.settings['theme']} "
                        f"(options: {', '.join(THEMES)})")
            if rest.lower() not in THEMES:
                return f"Unknown theme. Options: {', '.join(THEMES)}"
            self.settings["theme"] = rest.lower()
            save_settings(storage_dir() / "settings.json", self.settings)
            self._apply_theme()
            self._load_history()
            return f"Theme set to {rest.lower()}."
        if command == "lang":
            if not rest:
                code = self.settings["language_hint"]
                return (f"Language: {code} ({LANGUAGE_NAMES[code]}). "
                        f"Options: {', '.join(LANGUAGE_NAMES)}")
            if rest.lower() not in LANGUAGE_NAMES:
                return f"Unknown language. Options: {', '.join(LANGUAGE_NAMES)}"
            self._set_language(rest.lower())
            return (f"Language set to {LANGUAGE_NAMES[rest.lower()]} "
                    f"(suggestions and hints updated).")
        if command == "why":
            self._show_reply_details("Reasoning", inspect_response(self.last_response, self.last_message))
            return "Opened reasoning details."
        if command == "export-md":
            if not self.conversation_id:
                return "No conversation to export."
            path = storage_dir() / "lia-conversation.md"
            path.write_text(export_conversation_markdown(
                engine, self.conversation_id), encoding="utf-8")
            return f"Exported conversation Markdown to {path}"
        if command == "import":
            path = Path(rest) if rest else storage_dir() / "lia-export.json"
            try:
                counts = import_archive(engine, path)
            except (OSError, ValueError, KeyError) as exc:
                return f"Import failed: {exc}"
            self._refresh_drawer()
            return (f"Imported {counts['conversations']} conversations, "
                    f"{counts['messages']} messages, "
                    f"{counts['long_term']} long-term entries.")
        if command == "nci":
            return profile_for_engine(engine).describe()
        if command == "clear":
            self.chat_list.controls.clear()
            return "Chat view cleared (archive kept)."
        if command == "new":
            self._new_conversation()
            return "Started a new conversation."
        if command == "effort":
            if rest:
                try:
                    self.effort = Effort(rest.lower())
                    self.effort_control.value = self.effort.value
                    return f"Reasoning effort set to {self.effort.value}."
                except ValueError:
                    return "Use /effort auto|low|medium|high"
            return f"Current reasoning effort: {self.effort.value}"
        if command == "memory":
            stored = engine.memory.all_long_term()
            if not stored:
                return "Long-term memory is empty."
            return "\n".join(f"- {k}: {v}" for k, v in stored.items())
        if command == "history":
            if not self.conversation_id:
                return "No conversation."
            return "\n".join(
                f"{m.role}: {m.text}"
                for m in engine.memory.history(self.conversation_id)) \
                or "History is empty."
        if command == "settings":
            self._show_settings()
            return "Settings opened."
        if command == "export":
            path = storage_dir() / "lia-export.json"
            engine.memory.export_json(path)
            return f"Exported archive to {path}"
        if command in {"quit", "exit"}:
            return ("Close the app window to quit. Your conversations are "
                    "saved in the local archive.")
        return f"Unknown command /{command}. Type /help."

    # ------------------------------------------------------------ files
    def _prefill(self, text: str) -> None:
        self.input_field.value = text
        self.page.update()

    def _studio(self):
        if self._busy or not self._require_engine():return
        from .studio_ui import Editor
        self.page.show_dialog(Editor(self).dialog)

    def _show_workbench(self):
        """Review and propose changes without sending file contents to chat."""
        if self._require_engine() is None:
            return
        files = self.attachments.list()
        if not files:
            self._snack("Attach a file with the paperclip first.")
            return
        selected = ft.Dropdown(
            label="File to edit", value=files[0]["name"],
            options=[ft.DropdownOption(key=n, text=n)
                     for n in dict.fromkeys(f["name"] for f in files)])
        query = ft.TextField(label="Find exact text", dense=True)
        replacement = ft.TextField(label="Replace with", dense=True)
        output = ft.Text(self.attachments.format_list(), selectable=True, size=13)
        save = ft.FilledButton(content="Save a copy", visible=False)

        def invalidate(event=None):
            self.attachments.workbench.pending = None
            save.visible = False
            output.value = "Preview to check the changes."
            self.page.update()

        def run(command):
            answer, _ = handle_app_command(command, self.settings, self.attachments)
            output.value = answer
            pending = self.attachments.workbench.pending
            save.visible = command.startswith("/patch ") and pending is not None
            if save.visible:
                save.on_click = lambda e: run("/savecopy " + pending.token)
            self.page.update()

        def close(event):
            self.attachments.workbench.pending = None
            self.page.pop_dialog()

        def preview(event):
            if not query.value or not replacement.value:
                self._snack("Enter both the search and replacement text.")
                return
            run(f"/patch {selected.value} :: {query.value} :: {replacement.value}")

        selected.on_select = query.on_change = replacement.on_change = invalidate
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Work with files"),
            content=ft.Column(width=520, tight=True, scroll=ft.ScrollMode.AUTO, controls=[
                ft.Row(wrap=True, controls=[
                    ft.TextButton(content="Symbols", on_click=lambda e: run("/symbols")),
                    ft.TextButton(content="Review Python", on_click=lambda e: run("/review"))]),
                selected, query, replacement,
                ft.Row(wrap=True, controls=[
                    ft.OutlinedButton(content="Find in all", on_click=lambda e:
                                      run("/findtext " + (query.value or ""))),
                    ft.OutlinedButton(content="Preview changes", on_click=preview)]),
                ft.Divider(), output]),
            actions=[ft.TextButton(content="Close", on_click=close), save]))

    def _pick_files(self) -> None:
        """Open the native file picker (multiple files allowed)."""
        self.page.run_task(self._choose_files)

    async def _choose_files(self):
        try:
            files = await self.file_picker.pick_files(
                dialog_title="Attach files for LIA",
                allow_multiple=True)
            self._on_files_picked(files)
        except (RuntimeError, ValueError, OSError):
            self._prefill("/attach ")
            self._snack("Type /attach <path> to attach a file")

    def _on_files_picked(self, files) -> None:
        notes = []
        for picked in files:
            path = getattr(picked, "path", None)
            if not path:
                notes.append(f"{getattr(picked, 'name', 'file')}: "
                             "no local path available")
                continue
            try:
                loaded = self.attachments.add(path)
                notes.append(f"Attached {loaded['name']} "
                             f"({loaded['language']}, "
                             f"{loaded['lines']} lines)")
            except (OSError, ValueError) as exc:
                notes.append(f"Error: {exc}")
        self._refresh_attachments_row()
        if notes:
            self._add_bubble("lia", "\n".join(notes), time.time())
        self.page.update()

    def _refresh_attachments_row(self) -> None:
        chips = []
        for item in self.attachments.list():
            name = item["name"]
            chips.append(ft.Chip(
                label=ft.Text(f"📎 {name} · {item['lines']} lines",
                              size=11),
                delete_icon=ft.Icons.CLOSE,
                on_delete=lambda e, n=name: (
                    self.attachments.remove(n),
                    self._refresh_attachments_row(),
                    self.page.update())))
        self.attachments_row.controls = chips
        self.attachments_row.visible = bool(chips)
        self.suggestions_row.controls = self._suggestion_buttons()
        self.suggestions_row.visible = bool(self.suggestions_row.controls)

    # ------------------------------------------------------ message actions
    def _message_action(self, action: str, text: str = "") -> str:
        """Regenerate / edit-last / branch; switches to the new branch.

        The original conversation is always kept (memory has no
        delete-message API), which the returned note says out loud.
        """
        engine = self._require_engine()
        if engine is None or not self.conversation_id:
            return "No conversation yet."
        try:
            if action == "regen":
                result = regenerate_last(engine, self.conversation_id,
                                         effort=self.effort)
                note = ("Regenerated in a branched conversation "
                        "(original kept).")
            elif action == "edit":
                result = edit_last_user_message(
                    engine, self.conversation_id, text, effort=self.effort)
                note = ("Edited question answered in a branched "
                        "conversation (original kept).")
            else:  # branch
                result = {"conversation_id": branch_conversation(
                    engine, self.conversation_id)}
                note = "Branched this conversation (original kept)."
        except ValueError as exc:
            return f"Cannot {action}: {exc}."
        self.conversation_id = result["conversation_id"]
        if "response" in result:
            self.last_response = result["response"]
            self.last_message = result["question"]
        self._load_history()
        self._refresh_drawer()
        self.page.update()
        return note

    def _prefill_edit(self) -> None:
        engine = self._require_engine()
        if engine is None or not self.conversation_id:
            return
        last = last_user_message(engine, self.conversation_id)
        if last is None:
            self._snack("No user message to edit yet")
            return
        self.input_field.value = f"/edit {last.text}"
        self.page.update()

    def _copy_last(self) -> None:
        if self.last_response is None:
            self._snack("No answer to copy yet")
            return
        self.page.run_task(self._copy, self.last_response.text)

    def _set_language(self, code: str) -> None:
        self.settings["language_hint"] = code
        save_settings(storage_dir() / "settings.json", self.settings)
        self.input_field.hint_text = input_hint(code)
        self.suggestions_row.controls = self._suggestion_buttons()
        self.page.update()

    def _toggle_pin(self, bubble_id: str, text: str, role: str,
                    button) -> None:
        pinned = self.pins.toggle_pin(
            bubble_id, text, conversation_id=self.conversation_id,
            role=role)
        button.icon = (ft.Icons.PUSH_PIN if pinned
                       else ft.Icons.PUSH_PIN_OUTLINED)
        self._snack("Pinned" if pinned else "Unpinned")
        self.page.update()

    def _pins_text(self) -> str:
        pins = self.pins.list()
        if not pins:
            return "No pinned messages yet. Pin one with the pin icon."
        lines = ["Pinned messages:"]
        for pin in pins:
            when = datetime.fromtimestamp(
                pin["pinned_at"]).strftime("%Y-%m-%d %H:%M")
            lines.append(f"- [{when}] {pin['snippet']}")
        stats = self.reactions.stats()
        lines.append(f"Reactions: {stats['total_reactions']} on "
                     f"{stats['reacted_messages']} message(s).")
        return "\n".join(lines)

    def _show_pins(self) -> None:
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Pinned messages"),
            content=ft.Column(tight=True, scroll=ft.ScrollMode.AUTO,
                              controls=[ft.Text(self._pins_text(),
                                                size=13,
                                                selectable=True)]),
            actions=[ft.TextButton(
                content="Close",
                on_click=lambda e: self.page.pop_dialog())]))

    def _show_search(self) -> None:
        engine = self._require_engine()
        if engine is None:
            return
        field = ft.TextField(label="Search titles and messages "
                                   "(diacritics optional)", autofocus=True)
        results = ft.Column(tight=True, scroll=ft.ScrollMode.AUTO)

        def search(event) -> None:
            hits = search_conversations(engine, field.value or "",
                                        limit=30)
            if not hits:
                results.controls = [ft.Text("No matches.")]
            else:
                results.controls = [
                    ft.ListTile(
                        title=ft.Text(hit["title"], max_lines=1),
                        subtitle=ft.Text(
                            f"{hit['matched_in']} · {hit['snippet']}",
                            size=12),
                        leading=ft.Icon(ft.Icons.CHAT),
                        on_click=lambda e, c=hit["conversation_id"]: (
                            self.page.pop_dialog(),
                            self._open_conversation(c)))
                    for hit in hits]
            self.page.update()

        field.on_submit = search
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Search conversations"),
            content=ft.Column(tight=True, controls=[
                field,
                ft.FilledButton(content="Search", icon=ft.Icons.SEARCH,
                                on_click=search),
                results]),
            actions=[ft.TextButton(
                content="Close",
                on_click=lambda e: self.page.pop_dialog())]))

    def _show_dashboard(self) -> None:
        engine = self._require_engine()
        if engine is None:
            return
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Template / NCI dashboard"),
            content=ft.Column(tight=True, scroll=ft.ScrollMode.AUTO,
                              controls=[ft.Text(format_dashboard(engine),
                                                size=12, selectable=True)]),
            actions=[ft.TextButton(
                content="Close",
                on_click=lambda e: self.page.pop_dialog())]))

    # ---------------------------------------------------------- conversations
    def _new_conversation(self) -> None:
        engine = self._require_engine()
        if engine is None:
            return
        self.conversation_id = engine.memory.create_conversation("Conversation")
        self.last_response = None
        self.last_message = ""
        self.chat_list.controls.clear()
        self._add_bubble("lia", "What would you like to work on?",
                         time.time())
        self._refresh_drawer()
        self.page.close_drawer()
        self.page.update()

    def _open_conversation(self, conversation_id: str) -> None:
        self.conversation_id = conversation_id
        self.last_response = None
        self.last_message = ""
        self._load_history()
        self.page.close_drawer()
        self.page.update()

    def _load_history(self) -> None:
        engine = self.engine
        if engine is None or not self.conversation_id:
            return
        self.chat_list.controls.clear()
        for msg in engine.memory.history(self.conversation_id, limit=200):
            self._add_bubble(msg.role, msg.text, msg.created_at,
                             message_id=msg.id, history=True,
                             details=decode_message_details(msg.details))
        if not self.chat_list.controls:
            self._add_bubble("lia", "Ask a question, search the web, or attach a file to review.",
                             time.time())

    def _refresh_drawer(self, query: str = "") -> None:
        engine = self.engine
        if engine is None:
            return
        conversations = engine.memory.list_conversations(
            include_archived=True)
        if query:
            hits = {m.conversation_id
                    for m in engine.memory.search(query, limit=100)}
            conversations = [c for c in conversations
                             if c["id"] in hits
                             or query.lower() in c["title"].lower()]
        tiles = []
        for conv in conversations[:50]:
            cid = conv["id"]
            summary = conversation_summary(engine, cid)
            last = (format_relative_time(summary["last_at"])
                    if summary["last_at"] else "bez správ")
            tiles.append(ft.ListTile(
                title=ft.Text(conv["title"], max_lines=1),
                subtitle=ft.Text(
                    f"{summary['messages']} správ · {last}", size=11),
                leading=ft.Icon(ft.Icons.CHAT),
                selected=cid == self.conversation_id,
                on_click=lambda e, c=cid: self._open_conversation(c),
                trailing=ft.PopupMenuButton(items=[
                    ft.PopupMenuItem(
                        content="Rename",
                        on_click=lambda e, c=cid: self._rename_dialog(c)),
                    ft.PopupMenuItem(
                        content="Delete",
                        on_click=lambda e, c=cid: self._delete_dialog(c)),
                ]),
            ))
        self.drawer_list.controls = tiles
        self.page.update()

    def _rename_dialog(self, conversation_id: str) -> None:
        engine = self._require_engine()
        if engine is None:
            return
        field = ft.TextField(label="Conversation title")

        def save(event) -> None:
            if field.value and field.value.strip():
                engine.memory.rename_conversation(
                    conversation_id, field.value.strip())
                self._refresh_drawer()
            self.page.pop_dialog()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Rename conversation"), content=field,
            actions=[ft.TextButton(content="Cancel",
                                   on_click=lambda e: self.page.pop_dialog()),
                     ft.FilledButton(content="Save", on_click=save)]))

    def _delete_dialog(self, conversation_id: str) -> None:
        engine = self._require_engine()
        if engine is None:
            return

        def delete(event) -> None:
            engine.memory.delete_conversation(conversation_id)
            if self.conversation_id == conversation_id:
                remaining = engine.memory.list_conversations()
                if remaining:
                    self.conversation_id = remaining[0]["id"]
                    self._load_history()
                else:
                    self.conversation_id = engine.memory.create_conversation(
                        "Conversation")
                    self.chat_list.controls.clear()
            self._refresh_drawer()
            self.page.pop_dialog()
            self._snack("Conversation deleted")

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Delete conversation?"),
            content=ft.Text("This permanently deletes its messages from "
                            "the local archive."),
            actions=[ft.TextButton(content="Cancel",
                                   on_click=lambda e: self.page.pop_dialog()),
                     ft.FilledButton(content="Delete", on_click=delete)]))

    # --------------------------------------------------------------- settings
    def _show_settings(self) -> None:
        """Sectioned settings dialog generated from SETTINGS_SCHEMA.

        All 45 validated options: switches for bools, dropdowns for
        choices, sliders for bounded ints. Opt-in roadmap toggles
        (voice/cofriend/screen) only record consent, default off.
        """
        engine = self._require_engine()
        if engine is None:
            return

        def apply_setting(key, value) -> None:
            try:
                self.settings = set_setting_value(
                    self.settings, key, value)
            except ValueError as exc:
                self._snack(str(exc))
                return
            save_settings(storage_dir() / "settings.json",
                          self.settings)
            if key == "theme":
                self._apply_theme()
                self._load_history()
            elif key == "language_hint":
                self.input_field.hint_text = input_hint(value)
                self.suggestions_row.controls = \
                    self._suggestion_buttons()
            elif key == "effort":
                self.effort = Effort(value)
                self.effort_control.value = value
            self.page.update()

        controls: list = []
        section_titles = {
            "appearance": "🎨 Appearance",
            "intelligence": "🧠 PI intelligence",
            "subagents": "🤖 Subagents (auto-activation)",
            "files": "📎 Files & project context",
            "memory": "💾 Memory & privacy",
            "opt_in": "✨ Opt-in (roast/voice/cofriend — off by default)",
            "input": "⌨️ Input",
        }
        for section, keys in settings_sections().items():
            controls.append(ft.Text(
                section_titles.get(section, section),
                weight=ft.FontWeight.BOLD, size=15))
            for key in keys:
                spec = SETTINGS_SCHEMA[key]
                value = self.settings.get(key, spec["default"])
                if spec["type"] == "bool":
                    controls.append(ft.Switch(
                        label=spec["label"], value=bool(value),
                        on_change=lambda e, k=key: apply_setting(
                            k, e.control.value)))
                elif spec["type"] == "choice":
                    labels = (LANGUAGE_NAMES if key == "language_hint"
                              else {})
                    controls.append(ft.Dropdown(
                        label=spec["label"], value=str(value),
                        options=[ft.DropdownOption(
                            key=choice,
                            text=labels.get(choice,
                                            choice.capitalize()))
                            for choice in spec["choices"]],
                        on_select=lambda e, k=key: apply_setting(
                            k, e.control.value)))
                else:  # bounded int slider
                    label = ft.Text(f"{spec['label']}: {value}",
                                    size=12)

                    def on_slider(event, k=key, lbl=label,
                                  text=spec["label"]) -> None:
                        number = int(round(event.control.value))
                        lbl.value = f"{text}: {number}"
                        apply_setting(k, number)

                    controls.append(label)
                    controls.append(ft.Slider(
                        min=spec["min"], max=spec["max"],
                        value=float(value),
                        divisions=max(1, spec["max"] - spec["min"]),
                        label="{value}", on_change_end=on_slider))
        memory_text = ft.Text(self._memory_summary(), size=13)

        def clear_memory(event) -> None:
            for key in list(engine.memory.all_long_term()):
                engine.memory.forget(key)
            memory_text.value = self._memory_summary()
            self.page.update()
            self._snack("Long-term memory cleared")

        def export(event) -> None:
            path = storage_dir() / "lia-export.json"
            engine.memory.export_json(path)
            self._snack(f"Exported to {path}")

        controls += [
            ft.Divider(),
            ft.Text(format_shortcuts(), size=11),
            ft.Text("Long-term memory", weight=ft.FontWeight.BOLD),
            memory_text,
            ft.Row(controls=[
                ft.OutlinedButton(content="Clear memory",
                                  on_click=clear_memory),
                ft.OutlinedButton(content="Export archive",
                                  icon=ft.Icons.DOWNLOAD,
                                  on_click=export),
                ft.OutlinedButton(content="Export chat (Markdown)",
                                  icon=ft.Icons.DOWNLOAD,
                                  on_click=lambda e: self._export_md()),
            ], wrap=True),
            ft.Text(f"Data directory: {storage_dir()}", size=11),
        ]
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Settings — PI model & app"),
            content=ft.Column(tight=True, scroll=ft.ScrollMode.AUTO,
                              controls=controls),
            actions=[ft.TextButton(
                content="Close",
                on_click=lambda e: self.page.pop_dialog())],
        ))

    def _suggestion_buttons(self) -> list:
        if not self.settings.get("show_suggestions", True):
            return []
        language = self.settings.get("language_hint", "sk")
        last_intent = self.last_response.intent if self.last_response else ""
        if len(self.attachments):
            prompts = ["Summarize files", "List symbols", "Review Python"]
        elif last_intent == "relation":
            prompts = ["Show evidence", "Which moons orbit Jupiter?", "Which countries border Slovakia?"]
        else:
            prompts = suggest_prompts(language, last_intent)
        return [ft.Chip(
                    label=ft.Text(prompt, size=12, no_wrap=True),
                    padding=ft.Padding.symmetric(horizontal=8,
                                                 vertical=2),
                    label_padding=ft.Padding.all(0),
                    visual_density=ft.VisualDensity.COMPACT,
                    on_click=lambda e, p=prompt: self._send_suggestion(p))
                for prompt in prompts]

    def _send_suggestion(self, prompt: str) -> None:
        draft = self.input_field.value
        self.input_field.value = prompt
        self._on_send(None)
        self.input_field.value = draft
        self.page.update()

    def _export_md(self) -> None:
        engine = self._require_engine()
        if engine is None or not self.conversation_id:
            return
        path = storage_dir() / "lia-conversation.md"
        path.write_text(export_conversation_markdown(
            engine, self.conversation_id), encoding="utf-8")
        self._snack(f"Exported to {path}")

    def _show_explorer(self) -> None:
        engine = self._require_engine()
        if engine is None:
            return
        field = ft.TextField(label="Topic, e.g. penguin / capitale / gravité")
        result = ft.Text(format_library_stats(engine), size=12,
                         selectable=True)

        def search(event) -> None:
            result.value = format_explore(engine, field.value or "")
            self.page.update()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Knowledge explorer"),
            content=ft.Column(tight=True, scroll=ft.ScrollMode.AUTO,
                              controls=[field,
                                        ft.FilledButton(
                                            content="Search",
                                            icon=ft.Icons.SEARCH,
                                            on_click=search),
                                        result]),
            actions=[ft.TextButton(content="Close",
                                   on_click=lambda e: self.page.pop_dialog())]))

    def _memory_summary(self) -> str:
        engine = self.engine
        if engine is None:
            return "loading…"
        stored = engine.memory.all_long_term()
        if not stored:
            return "Empty."
        return "\n".join(f"- {k}: {v}" for k, v in list(stored.items())[:10])

    # ------------------------------------------------------------------ about
    def _about_text(self) -> str:
        engine = self.engine
        if engine is None:
            return "LIA 2.0 (engine loading…)"
        profile = profile_for_engine(engine)
        return (
            f"Cofriend · LIA 2.0 — NTOC/PI intelligence system\n"
            f"App version {APP_VERSION} · engine {__version__}\n"
            f"No Training, Only Code: no pretrained models, no external "
            f"LLM APIs.\n"
            f"Templates: {len(engine.templates)} · "
            f"knowledge facts: {len(engine.kb)}\n"
            f"{profile.describe()}\n"
            f"Honest status: foundation system; it does not have 7M "
            f"templates yet and cannot do everything.")

    def _show_about(self) -> None:
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("About Cofriend"),
            content=ft.Text(self._about_text()),
            actions=[ft.TextButton(content="Close",
                                   on_click=lambda e: self.page.pop_dialog())]))


def main(page: ft.Page) -> None:
    LiaApp(page)


if __name__ == "__main__":
    ft.run(main)
