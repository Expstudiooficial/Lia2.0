import importlib.util
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from lia.engine import LiaEngine
from lia.music import compose, parse, render
from lia.prism import draw, library, plan, soundtrack


class CreativeTest(unittest.TestCase):
    def test_revision(self):
        base, _ = plan("/image forest night seed 215", library(), None, None)
        pic, _ = plan("add northern lights", library(), base, None)
        self.assertIn("choir", soundtrack(pic))
        self.assertEqual(plan("clear the sky", library(), pic, None)[0], base)
        with self.assertRaises(ValueError):
            plan("/image web rocket snow", library(), None, None)
        with self.assertRaises(ValueError):
            plan("/image city rain snow", library(), None, None)

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "images extra")
    def test_landscape_persists(self):
        base, _ = plan("/image mountains night seed 21", library(), None, None)
        aurora, _ = plan("add aurora", library(), base, None)
        a,b = [draw(p,library()) for p in (base,aurora)]
        self.assertEqual(a.crop((0,450,1600,600)).tobytes(),b.crop((0,450,1600,600)).tobytes())
        self.assertNotEqual(a.crop((0,0,1600,300)).tobytes(),b.crop((0,0,1600,300)).tobytes())

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "music extra")
    def test_wav(self):
        track = parse("/music ambient piano 2s seed 8")
        with tempfile.TemporaryDirectory() as folder, patch("lia.music.shutil.which",side_effect=AssertionError):
            path = render(parse("export it as wav",track),folder)
            with wave.open(str(path),"rb") as f:
                self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate()),(2,2,44100))
                self.assertEqual(f.readframes(f.getnframes()),compose(track).tobytes())

    @patch("lia.music.render",return_value=Path.cwd()/"Pulse-example.wav")
    @patch("lia.prism.draw")
    @unittest.skipUnless(importlib.util.find_spec("PIL"), "images extra")
    def test_recall(self, drawing, render_mock):
        import os
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LIA_IMAGE_DIR=tmp):
            engine = LiaEngine(defer_packs=True)
            a,b = [engine.memory.create_conversation(n) for n in ("A","B")]
            def ask(q):
                return engine.respond(q,conversation_id=a).text
            ask("/image forest night aurora seed 215")
            ask("make a soundtrack for it")
            self.assertEqual(render_mock.call_args.args[0].backdrop.weather,"aurora")
            self.assertIn("choir",ask("what did we make?"))
            self.assertNotIn("215",engine.respond("what did we make?",conversation_id=b).text)
            ask("set the tempo to 96 bpm")
            ask("export it as wav")
            revised=render_mock.call_args.args[0]
            self.assertEqual((revised.output,revised.bpm,revised.backdrop.seed),("wav",96,215))
            ask("make it 301 seconds")
            self.assertIn("96 BPM",ask("show my creative settings"))
