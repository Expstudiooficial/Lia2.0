import importlib.util
import json
import struct
import unittest
from lia.music import parse, score
from lia.prism import plan, library, cover_for
from lia.creative_edits import sequence
from lia.quantities import reason

media = bool(importlib.util.find_spec("PIL") and importlib.util.find_spec("numpy"))


class Studio19(unittest.TestCase):
    def test_graph(self):
        c = {"last_intent": "quantities"}
        reason("ana has 4 more pears than max", c)
        self.assertIn("8 pears", reason("8", c))
        self.assertIn("12 pears", reason("how many pears does ana have", c))
        self.assertIn("Max has 4 fewer", reason("who has fewer pears, max or ana", c))
        self.assertIn("4 more", reason("how many more pears does ana have than max", c))

    def test_sequence(self):
        c = {
            "song": parse("/music folk 15s seed 7 wav"),
            "picture": plan("/image pagoda seed 3", library(), None, None)[0],
        }
        _, s, _ = sequence(
            "song, switch to jazz and make it 8 bpm faster then add guitar", c
        )
        self.assertEqual(
            (s.bpm, s.style, s.parts, s.seed), (136, "jazz", ("guitar",), 7)
        )
        _, p, _ = sequence("image, make it square and night then add snow", c)
        self.assertEqual((p.shape, p.palette, p.weather), ("square", "night", "snow"))
        self.assertIsNone(sequence("song, mute lead and go 150 bpm faster", c)[1])
        self.assertFalse(c["song"].muted)

    def test_bands(self):
        from lia.score import midi

        for style, expected in (
            ("folk", "guitar"),
            ("jazz", "upright"),
            ("classical", "strings"),
            ("arcade", "chip"),
        ):
            s = parse("/music " + style + " seed 42 17s singer luna")
            events = score(s)
            self.assertEqual(events, score(s))
            self.assertTrue({"singer", expected} <= {e.kind for e in events})
            self.assertTrue(midi(s, events).startswith(b"MThd"))
            self.assertTrue(cover_for(s).scene)

    @unittest.skipUnless(media, "optional media libraries")
    def test_sculptures(self):
        from lia.sculpt import mesh, preview
        from lia.model_export import glb
        from lia.projects import picture
        from dataclasses import asdict
        import numpy as np

        for name in ("knot", "bloom", "coil"):
            p = plan("/image 3d gold metal " + name + " seed 4", library(), None, None)[
                0
            ]
            self.assertEqual(p, picture(asdict(p)))
            v, n, f = mesh(p)
            self.assertTrue(np.allclose(np.linalg.norm(n, axis=1), 1))
            self.assertLess(f.max(), len(v))
            palette = library()["palettes"][p.palette]
            blob = glb(p, palette)
            doc = json.loads(blob[20 : 20 + struct.unpack_from("<I", blob, 12)[0]])
            self.assertEqual(doc["accessors"][2]["count"], 30720 * 3)
            self.assertEqual(preview(p, palette, (240, 240)).size, (240, 240))

    def test_instrument_reports(self):
        from lia.studio_recall import inspect

        s = parse("/music folk seed 4")
        c = {"song": s, "last_intent": "music"}
        self.assertIn("guitar", inspect("which instruments did you use", c))
        c.update(song=parse("make it faster", s), music_undo=[s])
        self.assertIn("86 → 98", inspect("what changed", c))
        self.assertEqual(parse("make me a dreamy song").style, "ambient")
        self.assertEqual(parse("/music cozy jazz").style, "jazz")

    def test_underwater(self):
        from lia.projects import picture
        from dataclasses import asdict

        p = plan("/image jellyfish night seed 3", library(), None, None)[0]
        self.assertEqual(p.scene, "jellyfish")
        self.assertEqual(p, picture(asdict(p)))

    def test_social(self):
        from lia.dialogue import plan_turn

        for message in ("Hey there", "Hello again", "Hi there Lia"):
            self.assertEqual(plan_turn(message, {})[1], "greeting")

    def test_2k(self):
        from lia.scene_edit import dimensions
        from lia.projects import picture
        from dataclasses import asdict

        for shape, size in [
            ("wide", (2560, 1440)),
            ("portrait", (1440, 2560)),
            ("square", (2048, 2048)),
        ]:
            p = plan(f"/image pagoda {shape} 2k seed 7", library(), None, None)[0]
            self.assertEqual(p, picture(asdict(p)))
            self.assertEqual(dimensions(p), size)
            standard = plan("make it standard", library(), p, None)[0]
            self.assertFalse(standard.resolution)
            self.assertEqual(plan("render it in 2k", library(), standard, None)[0], p)
        with self.assertRaises(ValueError):
            plan("/image pagoda 2560x2560", library(), None, None)

    @unittest.skipUnless(media, "optional media libraries")
    def test_native_resolution(self):
        from lia.prism import draw
        from unittest.mock import patch

        p = plan("/image 3d silver coil wide 2k", library(), None, None)[0]
        with patch("lia.sculpt.preview") as render:
            draw(p, library())
            self.assertEqual(render.call_args.args[-1], (2560, 1440))

    def test_sculta(self):
        from lia.sculta import MODELS, design
        from lia.projects import picture
        from dataclasses import asdict

        for model in MODELS:
            p = plan(
                "/image 3d teal " + model + " square 2k seed 7", library(), None, None
            )[0]
            self.assertEqual(p.scene, model)
            self.assertEqual(p, picture(asdict(p)))
            if media:
                self.assertNotIn(b"load(", design(p, library()["palettes"][p.palette]))
        flat = plan("/image lighthouse", library(), None, None)[0]
        self.assertNotEqual(flat.scene, "lighthouse")
