"""Exercise the same controls that are staged in the native builds."""

from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import flet as ft
from lia.gui import LiaApp
from lia.reasoning import Effort
from lia.shell_ui import MODES, preview, player


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.page = SimpleNamespace(
            width=1366,
            height=800,
            services=[],
            update=lambda: None,
            add=lambda c: None,
            run_thread=lambda *a: None,
            platform="windows",
            platform_brightness=ft.Brightness.DARK,
            run_task=lambda *a: None,
            show_dialog=lambda c: setattr(self, "dialog", c),
            pop_dialog=lambda: None,
        )
        config = patch("lia.gui.storage_dir", return_value=self.root)
        config.start()
        self.addCleanup(config.stop)
        self.a = LiaApp(self.page)
        self.a._init_engine()
        self.addCleanup(self.a.engine.close)
        self.shell = self.a.shell

    def test_mobile_and_navigation(self):
        self.assertTrue(self.shell.sidebar.visible)
        for width in (320, 390, 718, 1280):
            self.page.width = width
            self.a._on_resize(None)
            self.assertEqual(self.shell.sidebar.visible, width >= 850)
            self.assertTrue(self.shell.main.visible)
            if width < 850:
                self.shell.toggle()
                self.assertFalse(self.shell.main.visible)
                self.shell.close()
        for mode in MODES:
            self.shell.select(mode)
            self.assertEqual(self.shell.route("/help"), "/help")
        self.shell.select("Music")
        self.assertEqual(
            self.shell.route("bossa in f major"), "/music bossa in f major"
        )
        self.assertEqual(
            self.shell.route("make the drums softer"), "make the drums softer"
        )
        self.shell.select("Image")
        self.assertTrue(self.shell.route("3d blue cube").startswith("/image "))
        slider = self.a.effort_control
        self.assertIsInstance(slider, ft.Slider)
        self.assertEqual(slider.divisions, len(Effort) - 1)
        for pos, level in enumerate(Effort):
            slider.value = pos
            slider.on_change(SimpleNamespace(control=slider))
            slider.on_change_end(SimpleNamespace(control=slider))
            self.assertEqual(self.a.effort, level)
            self.assertEqual(self.a.settings["effort"], level.value)
            self.assertIn(
                level.value.replace("_", " ").lower(),
                self.a.effort_caption.value.lower(),
            )
        self.shell.budget()
        self.assertTrue(self.dialog.content)

    def test_stream_and_cancel(self):
        self.a.input_field.value = "Solve 5x + 4 = 39"
        self.a._on_send(None)
        self.assertFalse(self.shell.welcome.visible)
        self.assertEqual(self.a.send_button.tooltip, "Stop")
        self.shell.stop(None)
        self.assertTrue(self.shell.cancel.is_set())
        self.a._respond("Solve 5x + 4 = 39")
        self.assertEqual(self.a.send_button.tooltip, "Send")
        self.assertEqual(self.a.engine.memory.message_count(self.a.conversation_id), 0)
        self.a.input_field.value = "Solve 4x + 4 = 32"
        self.a._on_send(None)
        self.a._respond("Solve 4x + 4 = 32")
        self.assertIn("7", self.a.last_response.text)
        self.shell.new()
        self.assertTrue(self.shell.welcome.visible)

    def test_preview_bounds(self):
        self.assertIsNone(preview(self.a, "[Open PNG](file:///tmp/unrelated.png)"))
        self.assertIsNone(preview(self.a, "[Open PNG](https://example.org/a.png)"))

    def test_code_workspace_diff_and_run(self):
        from lia.code_ui import match_pair

        self.assertEqual(match_pair("total([2,4])", 5), (5, 12))
        self.page.run_thread = lambda fn, *args: fn(*args)
        self.shell.select("Code")
        self.shell.code_view(True)
        editor = self.shell.code
        base = self.root / "project"
        base.mkdir()
        (base / "invoice.py").write_text("def total(prices):\n    return sum(prcies)\n")
        editor.load(base)
        self.assertEqual(editor.active, "invoice.py")
        editor.task.value = "fix and add a regression test for total([2,4,8]) == 14"
        editor.request()
        self.assertEqual(self.dialog.title.value, "Review changes")
        self.assertFalse((base / "test_invoice_total.py").exists())
        self.dialog.actions[-1].on_click(None)
        self.assertTrue((base / "test_invoice_total.py").exists())
        editor.prepare()
        self.assertIn("Python tests", self.dialog.title.value)
        self.dialog.actions[-1].on_click(None)
        self.assertIn("exit 0", editor.output.value)
        self.assertIn("Ran 1 test", editor.output.value)
        editor.rollback()
        self.dialog.actions[-1].on_click(None)
        self.assertFalse((base / "test_invoice_total.py").exists())
        editor.back_to_chat()
        self.assertTrue(self.shell.transcript.visible)

    def test_code_space_and_draft_boundaries(self):
        chat = self.a.conversation_id
        self.a.input_field.value = "chat draft"
        for mode in ("Image", "Voice", "Music", "Chat"):
            self.shell.select(mode)
            self.assertEqual(self.a.conversation_id, chat)
        self.shell.select("Code")
        code = self.a.conversation_id
        self.assertNotEqual(chat, code)
        self.assertEqual(self.a.engine.memory.space(code), "code")
        self.assertFalse(self.shell.picker.visible)
        self.assertFalse(self.shell.mic_button.visible)
        self.assertFalse(self.a.input_field.value)
        self.a.input_field.value = "code draft"
        self.a._open_conversation(chat)
        self.assertEqual(self.a.conversation_id, code)
        self.shell.select("Image")
        self.assertEqual(self.a.conversation_id, chat)
        self.assertEqual(self.a.input_field.value, "chat draft")
        self.shell.select("Code")
        self.assertEqual(self.a.conversation_id, code)
        self.assertEqual(self.a.input_field.value, "code draft")
        self.shell.new()
        self.assertNotEqual(self.a.conversation_id, code)
        self.assertEqual(self.a.engine.memory.space(self.a.conversation_id), "code")

    def test_code_permission_and_revocation(self):
        self.page.run_thread = lambda fn, *args: fn(*args)
        self.shell.select("Code")
        code = self.a.conversation_id
        panel = self.shell.ensure_code()
        project = self.root / "project"
        project.mkdir()
        target = project / "invoice.py"
        target.write_text("def calculate(prices):\n    return sum(prices)\n")
        panel.load(project)
        self.assertEqual(panel.access, "ask")

        def ask(text):
            self.a.input_field.value = text
            self.a._on_send(None)
            return self.a.engine.memory.history(code)[-1].text

        self.assertIn("invoice.py", ask("project summary"))
        self.assertIn("calculate", ask("review this file"))
        self.assertIn("invoice.py", ask("find function calculate"))
        self.assertIn("indexed", ask("open ../outside.py"))
        self.assertIn("Review", ask("rename calculate to total"))
        self.assertIn("calculate", target.read_text())
        self.dialog.actions[-1].on_click(None)
        self.assertIn("total", target.read_text())
        panel.set_access("edit")
        self.assertIn("Applied", ask("rename total to amount"))
        self.assertIn("amount", target.read_text())
        panel.set_access("auto")
        self.assertIn("Local checks", ask("rename amount to subtotal"))
        self.assertIn("subtotal", target.read_text())
        panel.prepare("Python tests")
        self.assertIn("Run Python tests?", self.dialog.title.value)
        panel.rollback()
        self.assertIn("Review rollback", self.dialog.title.value)
        self.shell.select("Chat")
        self.assertEqual(self.dialog.title.value, "Close the project session?")
        self.dialog.actions[-1].on_click(None)
        self.assertIsNone(self.shell.code)
        self.assertIsNone(panel.project)
        self.assertFalse(panel.current())
        self.assertIsNone(panel.runner)
        self.shell.select("Code")
        self.assertEqual(code, self.a.conversation_id)
        self.assertIn("Choose a folder", ask("list project files"))
        self.assertEqual(self.shell.ensure_code().access, "ask")

    def test_artifact_from_real_code_turn_and_revision(self):
        from lia.snippet_ui import one_file, open_draft, save_as
        import asyncio
        from unittest.mock import AsyncMock

        self.page.run_thread = lambda fn, *args: fn(*args)
        self.shell.select("Code")
        self.a.effort = Effort.ULTRA_HIGH
        owner = self.a.conversation_id
        for message, filename in (
            ("hi code me a cool html website", "index.html"),
            ("code a website", "index.html"),
            ("code me a website using python", "app.py"),
            ("code", "app.py"),
        ):
            self.a.input_field.value = message
            self.a._on_send(None)
            self.assertIsNotNone(self.a.last_response)
            self.assertEqual(self.a.last_response.intent, "how_to_code")
            # Verify what was rendered as well as what the engine stored.
            self.assertNotIn("Error:", self.a._last_bubble_text)
            name, body, *_ = one_file(self.a._last_bubble_text)
            self.assertEqual(name, filename)
            self.assertIn("<!doctype html>", body)
        self.assertIn("127.0.0.1", body)
        self.a._snack = lambda *args: None
        picker = AsyncMock(return_value="saved")
        self.a.file_picker = SimpleNamespace(save_file=picker)
        asyncio.run(save_as(self.a, name, body))
        self.assertEqual(picker.await_args.kwargs["src_bytes"], body.encode())
        self.assertEqual(picker.await_args.kwargs["file_name"], "app.py")
        panel = self.shell.ensure_code()
        base = self.root / "grant"
        base.mkdir()
        (base / "app.py").write_text("print(17)")
        open_draft(self.a, owner, name, body)
        self.assertFalse(panel.buffers)
        panel.load(base)
        open_draft(self.a, "stale", name, body)
        self.assertFalse(panel.dirty())
        open_draft(self.a, owner, name, body)
        self.assertEqual(panel.active, "app-2.py")
        self.assertEqual(panel.buffers[panel.active], body)
        self.assertEqual((base / "app.py").read_text(), "print(17)")
        self.assertFalse((base / "app-2.py").exists())
        open_draft(self.a, owner, name, body)
        self.assertEqual(panel.active, "app-3.py")
        self.assertFalse((base / "app-3.py").exists())
        self.assertIsNone(one_file("```html\nhello\n```\n```html\nsecond\n```"))
