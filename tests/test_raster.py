"""Small synthetic fixtures for the non-destructive photo pipeline."""

import importlib.util
import tempfile
from pathlib import Path
import threading
import unittest

MEDIA = importlib.util.find_spec("PIL") and importlib.util.find_spec("numpy")


@unittest.skipUnless(MEDIA, "images extra")
class RasterTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image, ImageDraw
        from lia.pixels import Photo

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "source.png"
        fixture = Image.new("RGB", (208, 140), "#00ff00")
        ImageDraw.Draw(fixture).rectangle((51, 32, 144, 115), fill="#fa983c")
        fixture.save(self.path)
        self.src = self.path.read_bytes()
        self.photo = Photo.open(self.path)

    def test_mask_and_angle(self):
        masked = self.photo.edit(
            "inside polygon 0,0 128,0 128,110 0,110 feather 4 grayscale"
        )
        im = masked.render(self.path)
        self.assertEqual(len(set(im.getpixel((78, 54)))), 1)
        self.assertEqual(im.getpixel((159, 79)), (0, 255, 0))
        self.assertNotEqual(im.getpixel((127, 65)), im.getpixel((78, 54)))
        self.assertEqual(
            masked.edit("rotate 15 crop").render(self.path).size, (208, 140)
        )
        self.assertEqual(
            masked.edit("rotate 90 expand").render(self.path).size, (140, 208)
        )
        self.assertEqual(
            masked.edit("resize 120x100 fit").render(self.path).size, (120, 100)
        )
        self.assertEqual(
            masked.edit("resize 104x100").render(self.path).size, (104, 70)
        )

    def test_background_exchange_no_network(self):
        from unittest.mock import patch

        with patch("urllib.request.urlopen", side_effect=AssertionError):
            keyed = self.photo.edit(
                "key #00ff00 tolerance 14 with scene mountains dawn seed 4"
            )
            out = keyed.render(self.path)
            self.assertEqual(out.getpixel((81, 71)), (250, 152, 60))
            self.assertNotEqual(out.getpixel((8, 13)), (0, 255, 0))
            im = self.photo.edit("outside rect 60 49 90 81 fill #543210").render(
                self.path
            )
            self.assertEqual(im.getpixel((81, 71)), (250, 152, 60))
            self.assertEqual(im.getpixel((8, 13)), (84, 50, 16))
        self.assertRaises(
            ValueError,
            self.photo.edit("key #00ff00 0 scene web galaxy seed 1").render,
            self.path,
        )

    def test_insert_and_text_roundtrip(self):
        source = self.photo.edit(
            "insert red fox at 27% 76% size 35% opacity 86% angle 4 seed 144"
        )
        caption = source.edit('text "Coast Road" at 50% 24% size 18 #fffcf0')
        after = caption.edit("undo")
        project = self.root / "project.json"
        after.save(project)
        self.assertRaises(FileExistsError, after.save, project)
        loaded = self.photo.load(self.path, project)
        self.assertEqual(loaded, after)
        self.assertNotEqual(
            source.render(self.path).tobytes(), self.photo.render(self.path).tobytes()
        )
        self.assertEqual(
            loaded.edit("redo").render(self.path).tobytes(),
            caption.render(self.path).tobytes(),
        )
        self.assertEqual(caption.revise(1), source)
        self.assertEqual(
            caption.revise(1, move=0).steps, tuple(reversed(caption.steps))
        )
        self.assertEqual(self.path.read_bytes(), self.src)

    def test_cancel_replay_and_bounds(self):
        stop = threading.Event()
        stop.set()
        p = self.photo.edit("temperature 12").edit("sharpen 2").edit("exposure -0.5")
        self.assertRaises(InterruptedError, p.render, self.path, cancel=stop)
        seen = []
        p.render(self.path, progress=lambda i, n: seen.append((i, n)))
        self.assertEqual(seen, [(1, 3), (2, 3), (3, 3)])
        for cmd in (
            "inside polygon 0,0 8,71 tint red",
            "resize 8192x8192",
            "rotate 999",
            "insert dog at 101% 5% size 10%",
            "inside ellipse 7 9 16 400 grayscale",
            "key #00ff00 99 scene city night",
        ):
            with self.subTest(cmd=cmd):
                self.assertRaises(ValueError, self.photo.edit(cmd).render, self.path)
        self.assertEqual(self.path.read_bytes(), self.src)
