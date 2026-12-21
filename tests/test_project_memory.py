"""Portable creative documents survive restart without reopening paths or executing prompts."""

from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from lia import LiaEngine
from lia.music import parse
from lia.prism import plan, library
from lia.working import serialize, restore


class ProjectMemory(unittest.TestCase):
    def test_roundtrip(self):
        song = parse("/music rock in e minor seed 23")
        picture = plan(
            "/image 3d a blue rocket beside an astronaut seed 15", library(), None, None
        )[0]
        song = replace(song, backdrop=picture)
        text = serialize(
            {
                "last_intent": "image",
                "last_reply": "/private/path",
                "picture": picture,
                "song": song,
                "image_undo": [replace(picture, seed=i) for i in range(13)],
            }
        )
        self.assertNotIn("/private/path", text)
        data = restore(text)
        self.assertEqual(data["song"], song)
        self.assertEqual(data["picture"], picture)
        self.assertEqual([x.seed for x in data["image_undo"]], [9, 10, 11, 12])

    def test_resume_and_cancel(self):
        with tempfile.TemporaryDirectory() as d:
            fn = Path(d) / "chat.db"
            song = parse("/music pop seed 42")
            e = LiaEngine(memory_path=fn, defer_packs=True)
            a = e.memory.create_conversation()
            b = e.memory.create_conversation()
            try:
                with patch("lia.music.render", return_value=Path(d) / "sample.mp4"):
                    e.render_project(a, song)
                self.assertIsNone(e.studio_snapshot(b)["song"])
                stop = threading.Event()
                stop.set()
                with self.assertRaises(InterruptedError):
                    e.render_project(a, replace(song, seed=12), stop)
                self.assertEqual(e.memory.message_count(a), 1)
            finally:
                e.close()
            e = LiaEngine(memory_path=fn, defer_packs=True)
            try:
                self.assertEqual(e.studio_snapshot(a)["song"], song)
                with patch("lia.music.render", return_value=Path(d) / "sample.mp4"):
                    e.render_project(a, replace(song, seed=84))
                self.assertEqual(e.studio_snapshot(a)["song"].seed, 84)
                self.assertEqual(e.memory.message_count(a), 2)
                self.assertIsNone(e.studio_snapshot(b)["song"])
            finally:
                e.close()
