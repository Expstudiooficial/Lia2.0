import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lia.engine import LiaEngine
from lia.music import parse
from lia.prism import library, plan, source, verify, image_turn


class PrismTests(unittest.TestCase):
    def test_archive(self):
        for entry in library()["photos"].values():
            valid = source(entry, False)
            with self.assertRaisesRegex(ValueError, "reviewed"):
                verify(valid[:-1],entry)
            with self.assertRaisesRegex(ValueError, "metadata"):
                verify(valid + b"Stable Diffusion",entry)
        with patch("urllib.request.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = b"changed"
            with self.assertRaises(ValueError):
                source(library()["photos"]["galaxy"],True)
            with self.assertRaises(ValueError):
                plan("/image web forest",library(),None,None)
            self.assertEqual(opener.return_value.open.call_count,1)

    def test_music(self):
        song = parse("/music house marimba in Bb minor 15s seed 8")
        self.assertEqual((song.key,song.dark,song.parts),("bb",True,("marimba",)))
        new = parse("transpose it to F# major",song)
        self.assertEqual((new.key,new.dark,new.seed,new.bpm),("f#",False,8,124))
        self.assertIsNone(image_turn("draw a graph in Python",None,None))

    @unittest.skipUnless(importlib.util.find_spec("PIL"),"requires images extra")
    def test_pictures(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,LIA_IMAGE_DIR=folder):
            for name in library()["scenes"]:
                msg,spec=image_turn(f"/image {name} portrait seed 1",None,None)
                path=Path(msg.split("\n\n")[2])
                with Image.open(path) as im:
                    self.assertEqual(im.size,(900,1600))
                    self.assertIn("Prism",im.info["Software"])
                    im.verify()
                self.assertEqual(spec.scene,name)

    @unittest.skipUnless(importlib.util.find_spec("PIL"),"requires images extra")
    @patch("lia.music.render",return_value=Path.cwd()/"Pulse-example.mp4")
    def test_crossover(self, render):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,LIA_IMAGE_DIR=folder):
            e=LiaEngine(defer_packs=True)
            a,b=[e.memory.create_conversation(n) for n in ("A","B")]
            e.respond("draw a neon city seed 94",conversation_id=a)
            e.respond("make a soundtrack for it",conversation_id=b)
            render.assert_not_called()
            e.respond("make a soundtrack for it",conversation_id=a)
            self.assertEqual(render.call_args.args[0].seed,94)
            self.assertIn("square",e.respond("make an album cover for it",conversation_id=a).text)
            self.assertIn("94",e.respond("/image remix dawn",conversation_id=a).text)
