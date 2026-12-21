"""Score invariants, prompt boundaries and expressive synthesis."""

import importlib.util
import unittest
from dataclasses import replace
from lia.music import parse, score, compose
from lia.performance import vocals
from lia.genres import GENRES
from lia.projects import pack_spec, unpack_spec


class Performance(unittest.TestCase):
    def test_literal_words(self):
        song = parse(
            "/music folk 9s 115 bpm swing 42 about a jazz piano with a red rose singer af_heart sing the swing of the guitar"
        )
        self.assertEqual(song.style, "folk")
        self.assertEqual(song.swing, 42)
        self.assertEqual(song.theme, "a jazz piano with a red rose")
        self.assertEqual(song.parts, ())
        self.assertEqual(song.syllables, ("the", "swing", "of", "the", "guitar"))
        self.assertEqual(parse("/music swing 16s").style, "jazz")
        self.assertFalse(parse("/music pop singer af_heart sing without vocals").parts)
        self.assertIn(
            "voice",
            parse("/music pop singer af_heart sing your voice is lovely").syllables,
        )

    def test_literal_no_vocals_in_sung_lyrics(self):
        song = parse("/music folk singer af_heart sing without vocals")
        self.assertEqual(song.syllables, ("without", "vocals"))
        self.assertEqual(song.singer, "af_heart")
        self.assertFalse(parse("/music folk no vocals").singer)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "audio extra")
    def test_connected_phrase_tuning_and_cache(self):
        import numpy as np
        from unittest.mock import patch
        from lia.phrase_voice import recording, perform
        from lia.performance import Gesture

        recording.cache_clear()
        self.addCleanup(recording.cache_clear)
        rate = 24000
        x = np.sin(2 * np.pi * 175 * np.arange(2 * rate) / rate)
        with patch("lia.speech.speak", return_value=(x, rate)) as synth:
            take = recording("af_heart", ("under", "the", "sky"))
            self.assertTrue(all(b > a for a, b in zip(take.edges, take.edges[1:])))
            g = Gesture(0, 0, 0, 5, 0, False)
            y = perform(take, 0, 240, g, 0.85, True)
            f = np.argmax(abs(np.fft.rfft(y))) * rate / len(y)
            self.assertLess(abs(f - 240), 4)
            s = parse("/music folk 9s seed 1 singer af_heart sing under the sky")
            pcm = compose(s)
            self.assertTrue(np.isfinite(pcm).all())
            synth.assert_called_once_with("under the sky.", "af_heart", 0.80)

    def test_replay_versions(self):
        for v in (1, 2, 3):
            song = replace(parse("/music jazz wav 15s seed 4"), arranger=v)
            self.assertEqual(score(unpack_spec(pack_spec(song))), score(song))
        self.assertEqual(parse("set swing to 35", song).arranger, 3)

    def test_phrase_shape(self):
        for style in GENRES:
            s = parse(f"/music {style} 10s 145 bpm seed 29")
            notes = score(s)
            self.assertTrue(
                all(
                    0 <= n.start and n.start + n.length <= s.seconds + 0.00001
                    for n in notes
                )
            )
            line = [n.pitch for n in notes if n.track == "lead"]
            self.assertTrue(all(abs(p - q) <= 12 for p, q in zip(line, line[1:])))
            self.assertEqual(score(s), notes)

    def test_independent_edits(self):
        s = parse("/music jazz 35s 130 bpm in D minor seed 134")
        voices = lambda s: [n for n in score(s) if n.track != "drums"]
        self.assertEqual(voices(s), voices(parse("replace the drums", s)))
        self.assertEqual(voices(s), voices(parse("mute drums", s)))
        self.assertGreater(
            len(
                {
                    tuple(
                        round(n.start * 8)
                        for n in score(replace(s, seed=i))
                        if n.track == "lead"
                    )
                    for i in range(7)
                }
            ),
            4,
        )

    def test_contour(self):
        s = parse(
            "/music pop 23s 120 bpm harmonies singer af_heart seed 3 sing time to go home"
        )
        notes = score(s)
        gs = vocals(s, notes)
        self.assertEqual(sum(n.kind == "singer" for n in notes), len(gs))
        self.assertTrue(any(g.punctuation for g in gs.values()))
        self.assertTrue(any(n.pan > 0 for n in notes if n.kind == "singer"))
        self.assertTrue(
            all(0.9 < g.ratio(t * 0.1, 1) < 1.1 for t in range(11) for g in gs.values())
        )

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "audio extra")
    def test_pcm(self):
        import numpy as np

        for style in ["metal", "soul", "jazz", "folk"]:
            song = parse(
                f"/music {style} 3s wav seed 54 singer nova sing the blue moon"
            )
            samples = compose(song)
            self.assertLessEqual(abs(samples.astype("i")).max(), 22000)
            self.assertGreater(samples.std(), 20)
            np.testing.assert_array_equal(samples, compose(song))
