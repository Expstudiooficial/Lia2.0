import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path
from lia.engine import LiaEngine
from lia.music import parse
from lia.prism import cover_for, plan, library
from lia.singers import VOICES, MALE, FEMALE
from lia.grooves import rhythm


class Variety(unittest.TestCase):
    def test_arrangements(self):
        for style in ("house","lofi","synthwave","ambient","trap"):
            patterns = [rhythm(style,i,0) for i in range(10)]
            self.assertGreater(len({tuple(p[4]) for p in patterns}),5)
            self.assertGreater(len({p[3] for p in patterns}),1)

    def test_control(self):
        song = parse("make a song about a snowy forest with a female voice")
        self.assertIn(song.singer,FEMALE)
        self.assertEqual(cover_for(song).scene,"forest")
        self.assertIn(parse("use a male voice",song).singer,MALE)
        self.assertEqual(parse("use singer Kai",song).singer,"kai")
        self.assertFalse(parse("remove the singer",song).singer)
        with self.assertRaises(ValueError):
            parse("use singer Inexistent",song)

    def test_character(self):
        pic,_ = plan("draw a 3d robot waving seed 23",library(),None,None)
        turn,_ = plan("turn it left",library(),pic,None)
        self.assertEqual((turn.view,turn.pose,turn.seed),("left","wave",23))
        self.assertEqual(cover_for(parse("/music house about a neon robot")).scene,"robot")

    @patch("lia.music.render",return_value=Path.cwd()/"Pulse-example.mp4")
    def test_conversation(self,render):
        e=LiaEngine(defer_packs=True)
        e.respond("/music trap singer Nova seed 142")
        self.assertIn("Nova",e.respond("who is singing?").text)
        self.assertEqual(render.call_count,1)
        e.respond("use singer Leo")
        self.assertEqual(render.call_args.args[0].singer,"leo")
        e.respond("try another arrangement")
        self.assertEqual(render.call_args.args[0].singer,"leo")
        self.assertNotEqual(render.call_args.args[0].seed,142)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"music extra")
    def test_singers(self):
        import numpy as np
        from lia.singers import sing
        t=np.arange(22050)/44100
        outputs=[sing(name,"la",t,220,.5) for name in VOICES]
        self.assertTrue(all(np.isfinite(s).all() and s.std()>.01 for s in outputs))
        self.assertEqual(len({s.tobytes() for s in outputs}),36)

    def test_phrase(self):
        song = parse("/music lofi 12s about a snowy forest singer nova seed 43 sing we go home")
        self.assertEqual(song.syllables, ("we","go","home"))
        self.assertEqual(cover_for(song).weather, "snow")
        self.assertEqual(parse("use singer Leo",song).syllables, song.syllables)
        with self.assertRaises(ValueError):
            parse("sing unrecognized",song)
