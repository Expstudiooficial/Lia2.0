from dataclasses import replace
from io import BytesIO
import wave, unittest, importlib.util
from lia.music import parse, score, midi
from lia.piano_roll import entries, edit, insert, snippet
from lia.projects import pack_spec, unpack_spec


class RollTests(unittest.TestCase):
    def setUp(self):
        self.p = parse("/music folk 15s 120 bpm seed 191")
        self.focus = next(
            x for x in entries(self.p) if x.note.track == "lead" and x.note.start > 1
        )

    def test_roundtrip(self):
        s = edit(self.p, self.focus.key, pitch=72, shift=1, stretch=150, volume=80)
        found = next(x for x in entries(s) if x.key == self.focus.key)
        self.assertAlmostEqual(found.note.start, self.focus.note.start + 0.125)
        self.assertEqual(found.note.pitch, 72)
        self.assertAlmostEqual(found.note.length, self.focus.note.length * 1.5)
        self.assertAlmostEqual(found.note.volume, self.focus.note.volume * 0.80)
        self.assertEqual(s, unpack_spec(pack_spec(s)))
        self.assertEqual(edit(s, found.key, reset=True), self.p)
        self.assertNotEqual(midi(s, score(s)), midi(self.p, score(self.p)))
        self.assertEqual(
            score(replace(s, solo="lead")), [n for n in score(s) if n.track == "lead"]
        )

    def test_insert_delete(self):
        s = insert(self.p, "lead", 5, 71, span=2)
        self.assertEqual(len(score(s)), len(score(self.p)) + 1)
        self.assertEqual(edit(s, ("lead", "new", 0), volume=0), self.p)
        s = edit(s, self.focus.key, volume=0)
        self.assertEqual(len(score(s)), len(score(self.p)))
        self.assertEqual(parse("reset piano roll", s), self.p)
        for kwargs in ({"pitch": 128}, {"volume": -1}, {"shift": -100}):
            with self.assertRaises(ValueError):
                edit(self.p, self.focus.key, **kwargs)
        with self.assertRaises(ValueError):
            insert(self.p, "test", -1, 52)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "optional audio")
    def test_preview_length(self):
        s = edit(self.p, self.focus.key, pitch=68)
        with wave.open(BytesIO(snippet(s, 2, 8))) as f:
            self.assertEqual(f.getnframes(), 4 * 44100)
            self.assertEqual(f.getnchannels(), 2)
