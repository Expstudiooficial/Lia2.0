from dataclasses import replace, asdict
import importlib.util
import json
import struct
import unittest

from lia.prism import plan, draw, library
from lia.projects import picture
from lia.assembly import build, MODELED
from lia.model_export import glb


def make(q):
    return plan("/image 3d " + q + " seed 42 320x240", library(), None, None)[0]


@unittest.skipUnless(
    importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL"),
    "images extra",
)
class AssemblyTests(unittest.TestCase):
    def test_registered_meshes(self):
        import numpy as np

        for subject in sorted(MODELED):
            with self.subTest(subject=subject):
                p = make(subject)
                if p.scene == subject:
                    self.assertIn(subject, ("robot", "bear", "alien", "bunny"))
                    continue
                self.assertEqual(len(p.layers), 1)
                self.assertEqual(p, picture(asdict(p)))
                for m in build(p, library()["palettes"][p.palette]):
                    self.assertTrue(np.isfinite(m.vertices).all())
                    self.assertTrue(
                        np.allclose(
                            np.linalg.norm(m.normals, axis=1), 1.0, atol=0.00005
                        )
                    )
                    self.assertTrue(
                        0 <= m.faces.min() and m.faces.max() < len(m.vertices)
                    )

    def test_stacked_contact(self):
        import numpy as np

        for q in [
            "mug on a table",
            "silver sphere on a gold metal cube",
            "blue cube atop a cylinder",
        ]:
            p = make(q)
            parts = build(p, library()["palettes"][p.palette])

            def points(i):
                return np.concatenate(
                    [m.vertices for m in parts if m.owner.startswith(i)]
                )

            self.assertAlmostEqual(
                float(points("01")[:, 1].min()),
                float(points("02")[:, 1].max()),
                places=5,
            )

    def test_editable_glb_tree(self):
        p = make("two orange foxes near a pine")
        data = glb(p, library()["palettes"][p.palette])
        self.assertEqual(struct.unpack_from("<4sII", data), (b"glTF", 2, len(data)))
        doc = json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])
        self.assertEqual(len(doc["scenes"][0]["nodes"]), 3)
        owners = [doc["nodes"][i] for i in doc["scenes"][0]["nodes"]]
        self.assertTrue(all(o["children"] for o in owners))
        for a in doc["bufferViews"]:
            self.assertEqual(a["byteOffset"] % 4, 0)
        self.assertRaises(ValueError, make, "nine astronauts")

    def test_replay_and_camera(self):
        p = make("white astronaut waving beside a red rocket")
        p2 = plan("move the astronaut forward 21%", library(), p, None)[0]
        self.assertEqual(
            next(l.depth for l in p2.layers if l.name == "astronaut"), 0.21
        )
        a = draw(p, library())
        self.assertEqual(a.size, (320, 240))
        self.assertEqual(a.tobytes(), draw(picture(asdict(p)), library()).tobytes())
        self.assertNotEqual(
            a.tobytes(), draw(replace(p, camera="high"), library()).tobytes()
        )
        self.assertNotEqual(a.tobytes(), draw(p2, library()).tobytes())
