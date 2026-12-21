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
        self.assertEqual(
            {e.key for e in self.a.effort_control.options}, {e.value for e in Effort}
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
