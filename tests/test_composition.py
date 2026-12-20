"""Regression cases for Prism's scene planning, edits, project I/O and rasterization."""

from dataclasses import replace, asdict
import importlib.util
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from lia.prism import plan, draw, library, image_turn
from lia.projects import save, load, picture
from lia.scene_tools import gaps, issues
from lia.composition import BODIES
from lia.scene_edit import dimensions

MEDIA = importlib.util.find_spec("PIL") and importlib.util.find_spec("numpy")


def new(q, seed=5):
    return plan(f"/image {q} seed {seed}", library(), None, None)[0]


def edit(p, q):
    return plan(q, library(), p, None)[0]


def take(p, name):
    return [l for l in p.layers if l.name == name]


class PlanTests(unittest.TestCase):
    def test_independent_count_color_and_negation(self):
        p = new(
            "two astronauts, one in orange and one in blue, beside a silver rocket on the moon without a cat"
        )
        self.assertEqual(p.environment, "lunar")
        self.assertCountEqual(
            [x.color for x in take(p, "astronaut")], ["orange", "blue"]
        )
        self.assertEqual(take(p, "rocket")[0].color, "silver")
        self.assertEqual(len(p.layers), 3)
        p = new("three red boats and two yellow sailboats on an icy lake at sunrise")
        self.assertEqual((len(take(p, "boat")), len(take(p, "sailboat"))), (3, 2))
        self.assertIn("frost", p.features)
        self.assertEqual(p.palette, "dawn")

    def test_left_right_inversion_and_groups(self):
        for seed in range(13):
            pair = new("building and building", seed)
            self.assertLess(pair.layers[0].x, pair.layers[1].x)
            self.assertEqual(
                edit(pair, "remove the building on the left").layers, (pair.layers[1],)
            )
            p = new("a large dog to the right of a smaller blue bicycle", seed)
            self.assertGreater(take(p, "dog")[0].x, take(p, "bicycle")[0].x)
            p = new("a green barn between two stone towers", seed)
            a, b = sorted(take(p, "tower"), key=lambda l: l.x)
            self.assertLess(a.x, take(p, "barn")[0].x)
            self.assertGreater(b.x, take(p, "barn")[0].x)
            self.assertEqual(a.material, "stone")
            p = new("four fir trees behind a little log cabin in snow", seed)
            self.assertEqual(len(take(p, "pine")), 4)
            self.assertTrue(all(t.y < take(p, "cabin")[0].y for t in take(p, "pine")))

    def test_finish_can_come_before_or_after_color(self):
        for label in (
            "glossy orange robot",
            "orange glossy robot",
            "robot orange glossy",
        ):
            p = new("3d " + label)
            self.assertEqual((p.color, p.material), ("orange", "glossy"))

    def test_support_chain(self):
        for shape in ("portrait", "square", "wide"):
            p = new(
                "a yellow cup on a wooden table under a window in a kitchen " + shape
            )
            a = take(p, "mug")[0]
            t = take(p, "table")[0]
            z = take(p, "window")[0]
            self.assertEqual((a.x, t.x, z.x), (0.5, 0.5, 0.5))
            w, h = dimensions(p)
            self.assertLess(abs(a.y - (t.y - t.size * min(w, h) / h)), 0.015)
            self.assertGreater(t.y, z.y)

    def test_layer_operations_keep_identity(self):
        p = new("two foxes in a forest and a blue house")
        q = edit(p, "move layer 1 to 21% 76%")
        self.assertEqual(q.layers[1:], p.layers[1:])
        self.assertEqual((q.layers[0].x, q.layers[0].y), (0.21, 0.76))
        self.assertEqual(
            edit(p, "make the leftmost fox red").layers.count(take(p, "house")[0]), 1
        )
        self.assertEqual(edit(p, "hide layer 1").layers[0].opacity, 0)
        faded = edit(p, "set the house opacity to 46%")
        self.assertEqual(take(faded, "house")[0].opacity, 0.46)
        self.assertRaises(ValueError, edit, p, "remove the fox")
        self.assertRaises(ValueError, edit, p, "move layer 1 to 19% 103%")
        self.assertRaises(ValueError, edit, p, "make layer 7 red")
        base = new("an armchair in a room")
        added = edit(base, "add a purple lamp to the right of the armchair")
        self.assertEqual(added.layers[0], base.layers[0])
        self.assertGreater(added.layers[1].x, base.layers[0].x)
        self.assertEqual(edit(added, "remove the lamp"), base)

    def test_preview_is_read_only_and_reports_unmapped_subject(self):
        p = new("a green bookcase next to a table")
        with patch("lia.prism.draw", side_effect=AssertionError):
            text, after = image_turn(
                "/image plan a red submarine beside a lighthouse", p, None
            )
            self.assertIn("submarine", text)
            self.assertIn("lighthouse", text)
            self.assertIs(p, after)
            self.assertIn("book", image_turn("/image layers", p, None)[0])
        self.assertEqual(gaps("a grey armchair beside a bookshelf", p), ())

    def test_bounded_project(self):
        p = new(
            "a green cabin on a frozen lake by a windmill at night with rain square 2k"
        )
        self.assertEqual(dimensions(p), (2048, 2048))
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(load(save(p, Path(d) / "lake")), p)
        self.assertRaises(
            ValueError, picture, asdict(replace(p, features=("nonsense",)))
        )
        self.assertRaises(
            ValueError,
            picture,
            asdict(replace(p, layers=(replace(p.layers[0], opacity=1.1),))),
        )
        self.assertRaises(ValueError, new, "500 birds over a village")
        self.assertRaises(ValueError, new, "12 red boats, 12 blue boats")
        self.assertTrue(issues(replace(p, layers=(replace(p.layers[0], x=0.005),))))

    @unittest.skipUnless(MEDIA, "images extra")
    def test_all_object_generators_render_at_both_orientations(self):
        from lia.atlas import Layer

        base = new("a reading room with a blue armchair 192x144")
        for name, (ratio, size, role) in BODIES.items():
            with self.subTest(object=name):
                a = replace(
                    base, layers=(Layer(name, 0.5, 0.78, min(0.62, 0.85 / ratio)),)
                )
                for dim in ((192, 144), (117, 211)):
                    p = replace(a, resolution=dim)
                    out = draw(p, library())
                    self.assertEqual(out.size, dim)
                    self.assertNotEqual(
                        out.tobytes(), draw(replace(p, layers=()), library()).tobytes()
                    )

    @unittest.skipUnless(MEDIA, "images extra")
    def test_local_color_change_and_exact_replay(self):
        p = new("a fox on the left and a large cabin on the right, no snow 512x288")
        q = edit(p, "make the fox blue")
        one, two, three = [draw(v, library()) for v in (p, q, p)]
        self.assertEqual(one.tobytes(), three.tobytes())
        self.assertNotEqual(one.tobytes(), two.tobytes())
        self.assertEqual(
            one.crop((304, 0, 512, 288)).tobytes(),
            two.crop((304, 0, 512, 288)).tobytes(),
        )
