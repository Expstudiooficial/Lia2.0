"""Editable glTF characters, with optional conversion by local Blender."""

import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from .figures import geometry


def sphere(steps=32):
    vertices = [(0.0, 1.0, 0.0)]
    indices = []
    rings = steps // 2
    for i in range(1, rings):
        t = math.pi * i / rings
        for j in range(steps):
            phi = 2 * math.pi * j / steps
            vertices.append(
                (math.sin(t) * math.cos(phi), math.cos(t), math.sin(t) * math.sin(phi))
            )
    vertices.append((0.0, -1.0, 0.0))
    for j in range(steps):
        a, b = 1 + j, 1 + (j + 1) % steps
        indices.extend((0, b, a))
        for _ in range(rings - 2):
            indices.extend((a, b, a + steps, b, b + steps, a + steps))
            a, b = a + steps, b + steps
        indices.extend((a, b, len(vertices) - 1))
    return vertices, indices


def glb(spec, palette):
    from PIL import ImageColor
    from .sculpt import SCULPTS, mesh, tint

    from .sculta import MODELS, assets

    if spec.scene == "assembly":
        from .assembly import build
        from .meshkit import export

        return export(build(spec, palette))
    if spec.scene in MODELS:
        from .scene_edit import dimensions

        return assets(spec, palette, dimensions(spec))[1]
    if spec.scene in SCULPTS:
        points, normals, faces = mesh(spec)
        chunks = [
            points.astype("<f4").tobytes(),
            normals.astype("<f4").tobytes(),
            faces.astype("<u2").tobytes(),
        ]
        views = []
        access = []
        for i, buf in enumerate(chunks):
            views.append(
                dict(
                    buffer=0,
                    byteOffset=sum(map(len, chunks[:i])),
                    byteLength=len(buf),
                    target=34963 if i == 2 else 34962,
                )
            )
            access.append(
                dict(
                    bufferView=i,
                    componentType=5123 if i == 2 else 5126,
                    count=len(faces) if i == 2 else len(points),
                    type="SCALAR" if i == 2 else "VEC3",
                )
            )
        access[0].update(
            min=points.astype("f").min(0).tolist(),
            max=points.astype("f").max(0).tolist(),
        )
        data = b"".join(chunks)
        rgb = [
            ((v / 255 + 0.055) / 1.055) ** 2.4 if v > 10 else v / 3294.6
            for v in tint(spec, palette)
        ]
        mat = dict(
            baseColorFactor=rgb + [1],
            metallicFactor=0.78 if spec.material == "metal" else 0,
            roughnessFactor=0.48 if spec.material == "matte" else 0.19,
        )
        prim = dict(attributes=dict(POSITION=0, NORMAL=1), indices=2, material=0)
        return pack(
            dict(
                asset=dict(version="2.0"),
                scene=0,
                scenes=[dict(nodes=[0])],
                nodes=[dict(mesh=0, name=spec.scene)],
                meshes=[dict(primitives=[prim])],
                materials=[dict(pbrMetallicRoughness=mat)],
                buffers=[dict(byteLength=len(data))],
                bufferViews=views,
                accessors=access,
            ),
            data,
        )
    yaw, parts = geometry(
        spec, ImageColor.getrgb(palette[2]), ImageColor.getrgb(palette[4])
    )
    vertices, indices = sphere()
    positions = b"".join(struct.pack("<3f", *v) for v in vertices)
    faces = struct.pack(f"<{len(indices)}H", *indices)
    root = {
        "name": "Prism " + spec.scene.title(),
        "children": list(range(1, len(parts) + 1)),
        "rotation": [0, math.sin(yaw / 2), 0, math.cos(yaw / 2)],
    }
    doc = {
        "asset": {"version": "2.0", "generator": "LIA Prism"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [root],
        "meshes": [],
        "materials": [],
        "buffers": [{"byteLength": len(positions) + len(faces)}],
        "bufferViews": [
            {"buffer": 0, "byteLength": len(positions), "target": 34962},
            {
                "buffer": 0,
                "byteOffset": len(positions),
                "byteLength": len(faces),
                "target": 34963,
            },
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "type": "VEC3",
                "count": len(vertices),
                "min": [-1, -1, -1],
                "max": [1, 1, 1],
            },
            {
                "bufferView": 1,
                "componentType": 5123,
                "type": "SCALAR",
                "count": len(indices),
            },
        ],
    }
    materials = {}
    for i, (pos, axes, color, angle, gloss) in enumerate(parts):
        if (color, gloss) not in materials:
            materials[color, gloss] = len(materials)
            rgb = [v / 255 for v in color]
            linear = [
                v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb
            ]
            doc["materials"].append(
                {
                    "name": "Prism #%02x%02x%02x" % color,
                    "pbrMetallicRoughness": {
                        "baseColorFactor": linear + [1],
                        "metallicFactor": 0,
                        "roughnessFactor": 0.68 - 0.6 * gloss,
                    },
                }
            )
        # Unit sphere positions also serve as smooth vertex normals.
        name = f"{spec.scene.title()} part {i+1:02d}"
        doc["meshes"].append(
            {
                "name": name,
                "primitives": [
                    {
                        "attributes": {"POSITION": 0, "NORMAL": 0},
                        "indices": 1,
                        "material": materials[color, gloss],
                    }
                ],
            }
        )
        half = math.radians(angle) / 2
        doc["nodes"].append(
            {
                "name": name,
                "mesh": i,
                "translation": pos,
                "scale": axes,
                "rotation": [0, 0, math.sin(half), math.cos(half)],
            }
        )
    return pack(doc, positions + faces)


def pack(doc, data):
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    return (
        struct.pack(
            "<4sIII4s", b"glTF", 2, 28 + len(header) + len(data), len(header), b"JSON"
        )
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )


_CONVERT = """
import bpy, sys
source, target = sys.argv[-2:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=source)
assert any(o.type=='MESH' for o in bpy.context.scene.objects)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            area.spaces.active.shading.color_type = 'MATERIAL'
bpy.ops.wm.save_as_mainfile(filepath=target)
"""


def export(spec, palette, path):
    """Always provide portable geometry even when Blender is unavailable."""
    model = path.with_suffix(".glb")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / model.name
        staged.write_bytes(glb(spec, palette))
        staged.replace(model)
        blender = shutil.which("blender")
        if blender:
            project = staged.with_suffix(".blend")
            try:
                subprocess.run(
                    [
                        blender,
                        "--background",
                        "--factory-startup",
                        "--disable-autoexec",
                        "--python-exit-code",
                        "1",
                        "--python-expr",
                        _CONVERT,
                        "--",
                        str(model),
                        str(project),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                    timeout=45,
                )
                project.replace(path.with_suffix(".blend"))
            except (OSError, subprocess.SubprocessError):
                pass
    return model


def audit(model):
    """Run only the offline geometry audit. Never enable the Blender socket."""
    import sys

    exe = Path(sys.executable).with_name("blender-mcp.exe")
    if sys.platform == "win32":
        import ctypes

        path = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetModuleFileNameW(None, path, len(path)):
            exe = Path(path.value).with_name("blender-mcp.exe")
    tool = (
        str(exe)
        if sys.platform == "win32" and exe.is_file()
        else shutil.which("blender-mcp")
    )
    if not tool:
        return ""
    try:
        job = subprocess.run(
            [tool, "audit", str(model), "--json"],
            timeout=12,
            check=True,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        data = json.loads(job.stdout)
        values = [
            int(data[k])
            for k in ("total_vertices", "total_triangles", "material_count")
        ]
        return "\n\nMesh audit · {:,} vertices · {:,} triangles · {} materials".format(
            *values
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        subprocess.SubprocessError,
    ):
        return "\n\nMesh audit unavailable. The exported file is still saved."
