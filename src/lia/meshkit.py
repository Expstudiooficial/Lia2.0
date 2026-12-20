"""Small parametric mesh kernel for Prism. Right handed, +Y up, camera on +Z.

Parts use indexed triangles and area-weighted normals. Profiles are reusable by
the software renderer and glTF writer. No scene scripting or external assets.
"""

import math
from dataclasses import dataclass, replace
from functools import lru_cache

from .brush import rgb


def normalize(v):
    import numpy as np

    return v / np.maximum(1e-10, np.linalg.norm(v, axis=-1, keepdims=True))


def rotate(yaw=0, pitch=0, roll=0):
    import numpy as np

    y, x, z = map(math.radians, (yaw, pitch, roll))
    a, b = math.cos(y), math.sin(y)
    c, d = math.cos(x), math.sin(x)
    e, f = math.cos(z), math.sin(z)
    return (
        np.array([[a, 0, b], [0, 1, 0], [-b, 0, a]], "f")
        @ np.array([[1, 0, 0], [0, c, -d], [0, d, c]], "f")
        @ np.array([[e, -f, 0], [f, e, 0], [0, 0, 1]], "f")
    )


def alignment(vector):
    import numpy as np

    y = normalize(np.array(vector, "f"))
    other = [0, 0, 1] if abs(y[2]) < 0.9 else [1, 0, 0]
    x = normalize(np.cross(y, other))
    return np.stack((x, y, np.cross(x, y)), axis=1).astype("f")


@dataclass
class Part:
    name: str
    vertices: object
    normals: object
    faces: object
    color: tuple
    finish: str = "matte"
    owner: str = ""

    def place(self, scale, matrix, offset, owner=""):
        import numpy as np

        return replace(
            self,
            vertices=(
                (self.vertices * scale) @ matrix.T + np.asarray(offset, "f")
            ).astype("f"),
            normals=self.normals @ matrix.T,
            owner=owner,
        )


def smooth(vertices, faces):
    import numpy as np

    a, b, c = vertices[faces].transpose(1, 0, 2)
    area = np.cross(b - a, c - a)
    normals = np.zeros_like(vertices)
    for ids in faces.T:
        np.add.at(normals, ids, area)
    norms = normalize(normals)
    norms[np.linalg.norm(norms, axis=1) < 0.9] = [0, 1, 0]
    return norms


@lru_cache(maxsize=60)
def grid(rings, steps):
    import numpy as np

    # Link neighboring cross-sections, wrapping around each ring.
    a = np.arange((rings - 1) * steps, dtype="i").reshape(rings - 1, steps)
    c = np.roll(a, -1, axis=1)
    return np.stack((a, a + steps, c, c, a + steps, c + steps), axis=-1).reshape(-1, 3)


@lru_cache(maxsize=64)
def circle(steps, power=1):
    import numpy as np

    angle = np.linspace(0, math.tau, steps, endpoint=False)
    pair = np.stack((np.cos(angle), np.sin(angle)), axis=-1)
    return (
        np.sign(pair)
        * abs(pair.clip(-1, 1)) ** power
        * np.where(abs(pair) < 1e-8, 0, 1)
    ).astype("f")


class Build:
    """Object-space constructor. Caller controls detail with the scene budget."""

    def __init__(self, quality=1):
        self.parts = []
        self.quality = quality

    def add(self, name, rings, c, finish="matte", matrix=None, center=None):
        import numpy as np

        vertices = np.asarray(rings, "f").reshape(-1, 3)
        if matrix is not None:
            vertices = vertices @ matrix.T
        if center is not None:
            vertices += np.array(center, "f")
        faces = grid(len(rings), len(rings[0]))
        normals = smooth(vertices, faces)
        self.parts.append(Part(name, vertices, normals, faces, rgb(c)[:3], finish))

    def lathe(
        self,
        name,
        position,
        profile,
        c,
        finish="matte",
        *,
        stretch=1,
        matrix=None,
        power=1,
        n=24,
    ):
        """Revolve (height, radius) rows, including lips, recessed wells and caps."""
        import numpy as np

        count = max(8, 4 * round(n * self.quality / 4))
        ring = circle(count, power)
        profile = np.asarray(profile, "f")
        rings = np.empty((len(profile), count, 3), "f")
        rings[:, :, 0] = ring[None, :, 0] * profile[:, 1:2]
        rings[:, :, 1] = profile[:, 0:1]
        rings[:, :, 2] = ring[None, :, 1] * profile[:, 1:2] * stretch
        self.add(name, rings, c, finish, matrix, position)

    def oval(
        self, name, position, axes, c, finish="matte", *, matrix=None, power=1, n=24
    ):
        import numpy as np

        a, b, d = axes
        steps = max(6, round(n * self.quality / 2))
        t = np.linspace(-math.pi * 0.4999, math.pi * 0.4999, steps + 1)
        sinus = np.sin(t)
        y = b * np.sign(sinus) * np.abs(sinus) ** power
        radii = a * np.cos(t) ** power
        self.lathe(
            name,
            position,
            np.stack((y, radii), axis=1),
            c,
            finish,
            stretch=d / a,
            matrix=matrix,
            power=power,
            n=n,
        )

    def box(self, name, position, size, c, finish="matte", *, matrix=None, bevel=0.13):
        # Squared circular sections meet several narrowly inset bevel rings.
        x, h, z = [v * 0.5 for v in size]
        d = min(x, h, z) * bevel
        self.lathe(
            name,
            position,
            [
                (-h, 0.00005),
                (-h, x - d),
                (-h + d * 0.27, x - d * 0.27),
                (-h + d, x),
                (h - d, x),
                (h - d * 0.27, x - d * 0.27),
                (h, x - d),
                (h, 0.00005),
            ],
            c,
            finish,
            stretch=z / x,
            power=0.182,
            matrix=matrix,
            n=20,
        )

    def rod(self, name, a, b, radius, c, finish="matte", *, end=None, n=16):
        import numpy as np

        a, b = np.array(a, "f"), np.array(b, "f")
        length = float(np.linalg.norm(b - a))
        if length < 1.0e-6:
            return
        end = radius if end is None else end
        d = min(length * 0.12, radius * 0.14, end * 0.14)
        profile = [
            (0, 0.000045),
            (0, radius * 0.92),
            (d, radius),
            (length - d, max(0.0001, end)),
            (length, 0.92 * end),
            (length, 0.000045),
        ]
        self.lathe(name, a, profile, c, finish, matrix=alignment(b - a), n=n)

    def tube(self, name, path, radii, c, finish="matte", *, n=12):
        """Parallel-transport a radial frame down a curved or tapered spine."""
        import numpy as np

        path = np.asarray(path, "f")
        tangent = normalize(np.gradient(path, axis=0))
        rings = []
        v = alignment(tangent[0])[:, 0]
        ring = circle(max(6, round(n * self.quality)))
        if isinstance(radii, (float, int)):
            radii = [radii] * len(path)
        for t, point, r in zip(tangent, path, radii):
            v = normalize(v - t * (t @ v))
            if np.linalg.norm(v) < 0.8:
                v = alignment(t)[:, 0]
            z = np.cross(v, t)
            rings.append(point + (v * ring[:, 0:1] + z * ring[:, 1:2]) * r)
        self.add(name, rings, c, finish)

    def arc(
        self,
        name,
        center,
        radius,
        tube,
        c,
        finish="matte",
        *,
        start=0,
        stop=360,
        stretch=1,
        matrix=None,
        n=32,
    ):
        import numpy as np

        a = np.linspace(
            math.radians(start), math.radians(stop), max(9, round(n * self.quality))
        )
        path = radius * np.stack((np.cos(a), np.sin(a) * stretch, a * 0), axis=1)
        if matrix is not None:
            path = path @ matrix.T
        self.tube(name, path + np.array(center, "f"), tube, c, finish)


def export(parts):
    """Emit grouped glTF nodes with independent meshes and PBR materials."""
    from .model_export import pack
    import numpy as np
    from collections import OrderedDict

    doc = dict(
        asset={"version": "2.0", "generator": "LIA Prism • Mesh Kit"},
        scene=0,
        scenes=[{"name": "Prism assembly", "nodes": []}],
        nodes=[],
        meshes=[],
        materials=[],
        buffers=[],
        bufferViews=[],
        accessors=[],
    )
    blob = bytearray()
    groups = OrderedDict()
    materials = {}

    def array(a, indices=False, position=False):
        while len(blob) % 4:
            blob.append(0)
        data = a.astype("<u4" if indices else "<f4", copy=False).tobytes()
        slot = len(doc["accessors"])
        doc["bufferViews"].append(
            dict(
                buffer=0,
                byteOffset=len(blob),
                byteLength=len(data),
                target=34963 if indices else 34962,
            )
        )
        entry = dict(
            bufferView=slot,
            componentType=5125 if indices else 5126,
            count=a.size if indices else len(a),
            type="SCALAR" if indices else "VEC3",
        )
        if position:
            entry.update(min=a.min(axis=0).tolist(), max=a.max(axis=0).tolist())
        doc["accessors"].append(entry)
        blob.extend(data)
        return slot

    for part in parts:
        groups.setdefault(part.owner, []).append(part)
    for name, pieces in groups.items():
        vertices = np.concatenate([m.vertices for m in pieces])
        center = (vertices.min(axis=0) + vertices.max(axis=0)) * 0.5
        node = dict(name=name, translation=center.tolist(), children=[])
        doc["scenes"][0]["nodes"].append(len(doc["nodes"]))
        doc["nodes"].append(node)
        for part in pieces:
            key = part.color, part.finish
            if key not in materials:
                materials[key] = len(doc["materials"])
                linear = [
                    ((v / 255 + 0.055) / 1.055) ** 2.4 if v > 10 else v / 3294.6
                    for v in part.color
                ]
                metal = part.finish in ("metal", "brass")
                roughness = {
                    "metal": 0.22,
                    "brass": 0.3,
                    "glass": 0.11,
                    "glossy": 0.13,
                    "ceramic": 0.19,
                    "wood": 0.53,
                }.get(part.finish, 0.685)
                material = dict(
                    name=f"{part.finish} #{'%02x%02x%02x'%part.color}",
                    pbrMetallicRoughness=dict(
                        baseColorFactor=linear + [1.0],
                        metallicFactor=0.81 if metal else 0.0,
                        roughnessFactor=roughness,
                    ),
                    doubleSided=True,
                )
                if part.finish == "emissive":
                    material["emissiveFactor"] = linear
                doc["materials"].append(material)
            position = array(part.vertices - center, position=True)
            normal = array(part.normals)
            face = array(part.faces, indices=True)
            primitive = dict(
                attributes={"POSITION": position, "NORMAL": normal},
                indices=face,
                material=materials[key],
            )
            node["children"].append(len(doc["nodes"]))
            doc["nodes"].append(dict(name=part.name, mesh=len(doc["meshes"])))
            doc["meshes"].append(dict(name=part.name, primitives=[primitive]))
    doc["buffers"].append(dict(byteLength=len(blob)))
    return pack(doc, bytes(blob))
