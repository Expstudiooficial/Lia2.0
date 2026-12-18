"""Run after staging with PYTHONPATH=build/native/src."""

import os
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from lia import LiaEngine
from lia.studio_ui import Editor, timeline
from lia.music import parse
from lia.prism import plan, library


class InlinePage:
    def update(self):
        pass

    def pop_dialog(self):
        pass

    def run_thread(self, fn):
        fn()


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.engine = LiaEngine(defer_packs=True)
        self.cid = self.engine.memory.create_conversation("Studio test")
        self.engine.respond("Hi", conversation_id=self.cid)
        self.messages = []
        self.app = SimpleNamespace(
            engine=self.engine,
            page=InlinePage(),
            conversation_id=self.cid,
            _busy=False,
            _add_bubble=lambda _, text, t: self.messages.append(text),
            _snack=self.fail,
        )

    def tearDown(self):
        self.engine.close()

    def test_image(self):
        pic = plan(
            "/image template character/fox/crown 160x160 seed 1", library(), None, None
        )[0]
        self.engine._context.update(picture=pic, last_intent="image")
        editor = Editor(self.app)
        editor.body.controls[5].controls[0].on_click(None)
        self.assertEqual(editor.p.layers[0].color, "red")
        editor.history(True)
        self.assertEqual(editor.p, pic)
        editor.history(False)
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, LIA_IMAGE_DIR=d),
        ):
            editor.export(None)
            self.assertTrue(list(Path(d).glob("*.png")))
            self.assertIn("Project", self.messages[0])

    def test_track(self):
        song = parse("/music piano 18s 99 bpm seed 33 wav intro verse chorus")
        self.engine._context.update(song=song, last_intent="music")
        editor = Editor(self.app)
        ranges = timeline(editor.p)
        self.assertEqual(ranges[-1][-1], 18)
        self.assertEqual(ranges[0][1], 0)
        self.assertEqual([x[0] for x in ranges], ["intro", "verse", "chorus"])
        editor.body.controls[5].controls[1].on_click(None)
        self.assertTrue(editor.p.muted)
        editor.cancel.set()
        editor.export(None)
        self.assertFalse(self.messages)
        self.assertFalse(self.app._busy)
