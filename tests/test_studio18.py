import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lia.prism import plan, library
from lia.music import parse, compose, score, render
from lia.sequencer import edit, read_midi
from lia.score import midi

MEDIA = all(importlib.util.find_spec(m) for m in ("PIL", "numpy"))


class CreativeTools(unittest.TestCase):
    def test_trace_camera(self):
        p = plan(
            "/image 3d robot blue path traced high angle seed 17", library(), None, None
        )[0]
        self.assertEqual((p.traced, p.camera), (True, "high"))
        self.assertFalse(plan("/image remix raster", library(), p, None)[0].traced)
        with self.assertRaises(ValueError):
            plan("/image city cycles", library(), None, None)

    def test_midi_edit_isolation(self):
        song = parse("/music lofi guitar piano 15s seed 1")
        notes = score(song)
        after = edit(notes, "guitar", shift=7, gain=0.5, kind="strings")
        self.assertTrue(any(e.track == "guitar" for e in notes))
        for x, y in zip(notes, after):
            if x.track == "guitar":
                self.assertEqual(y.kind, "strings")
                self.assertEqual(y.pitch, x.pitch + 7)
                self.assertEqual(y.volume, x.volume * 0.5)
            else:
                self.assertEqual(x, y)
        with self.assertRaises(ValueError):
            edit(notes, "piano", offset=-99)

    @unittest.skipUnless(importlib.util.find_spec("mido"), "optional mido")
    def test_midi_read(self):
        song = parse("/music house marimba 23s seed 12")
        notes = score(song)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "track.mid"
            f.write_bytes(midi(song, notes))
            loaded, played = read_midi(f)
            self.assertEqual(len(notes), len(played))
            self.assertEqual(loaded.seconds, song.seconds)
            for x, y in zip(sorted(notes, key=lambda e: e.start), played):
                self.assertLess(abs(x.start - y.start), 0.002)

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_photo_mask(self):
        from PIL import Image
        from lia.pixels import Photo

        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.png"
            Image.new("RGB", (60, 80), "red").save(f)
            original = Photo.open(f)
            masked = original.edit("grayscale ellipse 10 10 50 50")
            result = masked.render(f)
            self.assertEqual(result.getpixel((10, 10)), (255, 0, 0))
            self.assertEqual(len(set(result.getpixel((30, 30)))), 1)
            self.assertEqual(
                masked.edit("undo").render(f).tobytes(), original.render(f).tobytes()
            )
            self.assertEqual(masked.edit("undo").edit("redo"), masked)
            self.assertEqual(masked.edit("extend to 16:9").render(f).size, (144, 81))
            with self.assertRaises(ValueError):
                masked.edit("crop rect 5 5 400 400").render(f)
            Image.new("RGB", (60, 80), "blue").save(f)
            with self.assertRaises(ValueError):
                masked.render(f)

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_mix_audit(self):
        import numpy as np
        from lia.quality import audit

        song = parse("/music lofi guitar 4s wav seed 240")
        audio = compose(song)
        self.assertFalse(audit(audio, 4, 44100, score(song))["silent_seconds"])
        audio[0, 0] = -32768
        with self.assertRaises(ValueError):
            audit(audio, 4, 44100, score(song))
        with tempfile.TemporaryDirectory() as d:
            p = render(song, d)
            report = json.loads(p.with_suffix(".json").read_text())["analysis"]
            self.assertEqual(report["sample_frames"], 176400)
            self.assertEqual(report["peak"], 22000)

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_mobile_audio(self):
        from lia.music import music_turn

        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict("os.environ", LIA_MUSIC_DIR=d, LIA_WAV_ONLY="1"),
        ):
            text, song = music_turn("/music house 2s", None)
            self.assertIn("Open WAV", text)
            self.assertEqual(song.output, "wav")

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_motion(self):
        from dataclasses import replace
        from lia.motion import Motion
        from lia.projects import save, load

        p = plan(
            "/image template fantasy/shuttle/planet night seed 42",
            library(),
            None,
            None,
        )[0]
        song = replace(parse("/music house 10s seed 1"), backdrop=p)
        animated = parse("animate layer 1 orbit from beat 3", song)
        anim = Motion(p, animated.motion)
        self.assertEqual(anim.frame(0).tobytes(), anim.frame(2).tobytes())
        self.assertNotEqual(anim.frame(3).tobytes(), anim.frame(5).tobytes())
        self.assertEqual(score(song), score(animated))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load(save(animated, Path(tmp) / "s.mp4")), animated)
        with self.assertRaises(ValueError):
            parse("animate layer 4 orbit", song)

    def test_opt_in_voicing(self):
        from lia.score import Note, smooth

        lead = Note(0, 1, 0.1, 0, "lead", 61, "lead", "verse")
        pad = Note(0, 1, 0.1, 0, "pad", 60, "pad", "verse")
        changed = smooth([lead, pad])
        self.assertEqual(changed[0], lead)
        self.assertEqual(abs(changed[1].pitch - pad.pitch), 12)
        self.assertTrue(
            parse("smooth the harmony", parse("/music piano seed 3")).smooth_harmony
        )
