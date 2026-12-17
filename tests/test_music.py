import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from lia.engine import LiaEngine
from lia.music import parse


class PulseTests(unittest.TestCase):
    def test_controls(self):
        song = parse("Make me a 30-second synthwave song at 112 bpm seed 83")
        self.assertEqual((song.seconds, song.bpm, song.seed), (30,112,83))
        self.assertEqual(parse("make it faster", song).bpm, 124)
        dub = parse("/music remix house no drums", song)
        self.assertEqual((dub.style, dub.drums, dub.seed), ("house",False,83))
        for prompt in ("make a music player", "how do I make a song?", "make it faster"):
            self.assertIsNone(parse(prompt))
        for control in ("301s", "0s", "-5s", "2.5s", "5 minutes 1 second", "5:01", "6m", "1:60", "200 bpm", "seed 4294967296"):
            with self.assertRaises(ValueError):
                parse("/music house " + control)

    @patch("lia.music.render", return_value=Path.cwd()/"Pulse-example.mp4")
    def test_chats(self, render):
        engine = LiaEngine(defer_packs=True)
        a,b = [engine.memory.create_conversation(name) for name in ("A","B")]
        engine.respond("/music trap seed 123", conversation_id=a)
        engine.respond("/music remix faster", conversation_id=b)
        self.assertEqual(render.call_count, 1)
        engine.respond("/music remix slower", conversation_id=a)
        self.assertEqual(render.call_args.args[0].bpm, 132)
        self.assertEqual(render.call_args.args[0].seed, 123)

    @unittest.skipUnless(importlib.util.find_spec("numpy") and shutil.which("ffmpeg")
                         and shutil.which("ffprobe"), "optional media tools")
    def test_media(self):
        import numpy as np
        from lia.music import compose, render
        with tempfile.TemporaryDirectory() as folder:
            for style in ("house","trap","lofi","synthwave","ambient"):
                song = parse(f"/music {style} 1s seed 1")
                audio = compose(song)
                self.assertEqual(audio.shape, (44100,2))
                self.assertGreater(audio.std(), 500)
                np.testing.assert_array_equal(audio, compose(song))
            path = render(song, folder)
            info = subprocess.check_output(["ffprobe","-v","error","-show_entries",
                "stream=codec_name,duration","-of","csv=p=0",path],text=True)
            self.assertIn("h264,1.000000",info)
            self.assertIn("aac,1.000000",info)
