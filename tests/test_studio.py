import importlib.util
import hashlib
import json
import tempfile
import threading
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from lia import LiaEngine
from lia.atlas import recipes, layout
from lia.prism import plan, library, draw
from lia.music import parse, score, compose
from lia.score import midi
from lia.projects import save, load

MEDIA = all(importlib.util.find_spec(m) for m in ("PIL", "numpy"))


def scene(q, last=None):
    return plan(q, library(), last, None)[0]


class Studio(unittest.TestCase):
    def test_graph(self):
        e = LiaEngine(defer_packs=True)
        a, b = [e.memory.create_conversation(k) for k in ("A", "B")]
        for prompt, expected in [
            ("Zoe has 18 marbles", "18"),
            ("Tim has 4 fewer marbles than Zoe", "14"),
            ("Kai has 8 more marbles than Tim", "22"),
            ("How many marbles do Zoe and Kai have together?", "40"),
            ("why?", "-4 +8"),
            ("Kai has 25 marbles", "conflict"),
            ("Tim gave Zoe 3 marbles", "11"),
            ("and Kai?", "22"),
            ("actually Zoe has 20 marbles", "20"),
        ]:
            self.assertIn(expected, e.respond(prompt, conversation_id=a).text)
        self.assertNotIn(
            "22 marbles",
            e.respond("How many marbles does Kai have?", conversation_id=b).text,
        )
        e.close()

    def test_catalog(self):
        keys = recipes()
        self.assertEqual(len(keys), 1600)
        self.assertEqual(
            Counter(k.split("/")[0] for k in keys),
            dict(
                character=250,
                nature=200,
                architecture=200,
                pixel=150,
                product=150,
                fantasy=150,
                abstract=100,
                icon=100,
                diagram=100,
                studio=200,
            ),
        )
        for key in keys:
            self.assertTrue(layout(key))

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_every_preview(self):
        start = time.perf_counter()
        seen = {}
        for key in recipes():
            pic = scene(f"/image template {key} night seed 3 96x96")
            self.assertEqual(pic.recipe, key)
            image = draw(pic, library()).convert("L")
            self.assertEqual(image.size, (96, 96))
            self.assertGreater(len(set(image.tobytes())), 3)
            digest = hashlib.sha256(image.tobytes()).digest()
            self.assertNotIn(digest, seen, (key, seen.get(digest)))
            seen[digest] = key
        self.assertLess(time.perf_counter() - start, 120)

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_selective_edit(self):
        base = scene(
            "/image blue robot left of a gold building in forest without rain 320x180 seed 7"
        )
        red = scene("make the robot red without changing anything else", base)
        self.assertEqual(red.layers[1], base.layers[1])
        self.assertEqual(red.weather, "clear")
        a, b, c = [draw(p, library()) for p in (base, red, base)]
        self.assertEqual(a.tobytes(), c.tobytes())
        self.assertNotEqual(a.tobytes(), b.tobytes())
        self.assertEqual(
            a.crop((160, 0, 320, 180)).tobytes(), b.crop((160, 0, 320, 180)).tobytes()
        )
        self.assertEqual(
            scene("change the lighting to sunset", base).layers, base.layers
        )
        self.assertEqual(scene("extend the scene to 16:9", base).shape, "wide")
        two = scene("/image building and building")
        with self.assertRaises(ValueError):
            scene("remove the building", two)
        self.assertEqual(
            scene("remove the building on the left", two).layers, (two.layers[1],)
        )
        self.assertEqual(
            scene("replace the robot with a fox", base).layers[0].name, "fox"
        )

    def test_project(self):
        from dataclasses import replace

        p = scene("/image template character/cat/camera seed 23")
        song = replace(parse("/music lofi piano 120s seed 5"), backdrop=p)
        with tempfile.TemporaryDirectory() as tmp:
            for x in (song, p):
                file = save(x, Path(tmp) / "studio.png")
                self.assertEqual(load(file), x)
            data = json.loads(file.read_text())
            data["settings"]["layers"][0]["size"] = 1e12
            file.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load(file)

    def test_score(self):
        song = parse("/music house 3m piano 127 bpm seed 130")
        notes = score(song)
        self.assertEqual(
            set(n.section for n in notes),
            set("intro verse chorus bridge outro".split()),
        )
        self.assertTrue(all(0 <= e.start < 180 and e.length > 0 for e in notes))
        edited = score(parse("keep the melody but replace the drums", song))
        lead = lambda events: [n for n in events if n.track == "lead"]
        self.assertTrue(lead(notes))
        self.assertEqual(lead(notes), lead(edited))
        self.assertNotEqual(notes, edited)
        other = score(parse("regenerate the bridge", song))
        self.assertEqual(
            [x for x in notes if x.section != "bridge"],
            [x for x in other if x.section != "bridge"],
        )
        self.assertNotEqual(notes, other)
        self.assertTrue(midi(song, notes).startswith(b"MThd"))
        self.assertEqual(parse("add a 30-second outro", song).seconds, 210)
        self.assertEqual(score(parse("set note 0 to 66", song))[0].pitch, 66)
        self.assertEqual(
            set(x.kind for x in score(parse("solo piano", song))), {"piano"}
        )

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_audio(self):
        song = parse("/music lofi piano 4s seed 17")
        a = compose(song)
        self.assertEqual(a.shape, (176400, 2))
        self.assertEqual(abs(a).max(), 22000)
        self.assertEqual(a.tobytes(), compose(song).tobytes())
        for edit in (
            "change the piano to a synthesizer",
            "mute piano",
            "delay 0",
            "treble 95",
        ):
            self.assertNotEqual(a.tobytes(), compose(parse(edit, song)).tobytes())
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            compose(song, cancel=cancel)

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_history(self):
        e = LiaEngine(defer_packs=True)
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", LIA_IMAGE_DIR=tmp),
        ):
            for q in ("/image blue cat seed 3 96x96", "make the cat red", "undo"):
                self.assertIn("Open PNG", e.respond(q).text)
            self.assertIn("blue cat", e.respond("what did we make?").text)
            e.respond("redo")
            self.assertIn("red cat", e.respond("what did we make?").text)
        e.close()

    @unittest.skipUnless(MEDIA, "creative extras")
    def test_poster_preview(self):
        from lia.prism import progressive

        base = scene(
            '/image template diagram/cloud/cycle title "cloud network" square seed 2'
        )
        preview = progressive(base)
        self.assertEqual(next(preview).size, (400, 400))
        self.assertEqual(next(preview).size, (1200, 1200))
        self.assertFalse(scene("remove title", base).title)

    def test_automation(self):
        song = parse("/music lofi piano 45s verse chorus seed 32")
        boosted = parse("set piano in the chorus to 150%", song)
        for a, b in zip(score(song), score(boosted)):
            self.assertEqual(
                b.volume,
                a.volume * (1.5 if a.track == "piano" and a.section == "chorus" else 1),
            )
