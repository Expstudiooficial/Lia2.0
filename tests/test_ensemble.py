import unittest
from lia.music import parse, score, midi
from lia.genres import GENRES, spans
from lia.prism import cover_for


class Ensemble(unittest.TestCase):
    def test_instrumentation(self):
        fingerprints = set()
        for style, g in GENRES.items():
            s = parse(f"/music {style} 20s seed 786")
            self.assertEqual(s.style, style)
            ns = score(s)
            self.assertTrue(all(0 <= e.start < s.seconds and e.length > 0 for e in ns))
            self.assertIn(bytes([255, 88, 4, g.meter, 2, 24, 8]), midi(s, ns))
            fingerprints.add(
                tuple(
                    (e.track, round(e.start * s.bpm / 60 * 4), round(e.pitch))
                    for e in ns
                )
            )
            self.assertTrue(cover_for(s).scene)
        self.assertEqual(len(fingerprints), len(GENRES))
        self.assertGreaterEqual(len(fingerprints), 30)

    def test_edits(self):
        s = parse("/music pop 100s seed 11")
        self.assertEqual(parse("increase the tempo by eight bpm", s).bpm, s.bpm + 8)
        self.assertGreater(parse("make this song more energetic", s).energy, s.energy)
        self.assertTrue(parse("extend the ending", s).outro)
        a = parse("add a chorus after the second verse", s)
        self.assertEqual(a.form[3:6], ("verse", "chorus", "chorus"))
        self.assertEqual(spans(s)[:4], spans(a)[:4])
        for x, y in zip(score(s), score(parse("make the drums softer", s))):
            if x.track == "drums":
                self.assertLess(y.volume, x.volume)
            else:
                self.assertEqual(x, y)
        self.assertNotIn(
            "piano", {e.kind for e in score(parse("replace the piano with guitar", s))}
        )

    def test_subject_and_cover(self):
        s = parse("/music drum and bass about a red rocket next to an astronaut")
        self.assertEqual(s.style, "dnb")
        self.assertEqual({l.name for l in cover_for(s).layers}, {"astronaut", "rocket"})

    def test_legacy_read(self):
        from lia.projects import save, load
        import tempfile, json
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            f = save(parse("/music folk 7s seed 42"), Path(d) / "mix.wav")
            data = json.loads(f.read_text())
            del data["settings"]["arranger"]
            f.write_text(json.dumps(data))
            s = load(f)
            self.assertEqual(s.arranger, 1)
            self.assertTrue(score(s))
