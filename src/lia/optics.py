"""Optional local Cycles renderer. Only the generated GLB enters Blender."""

from pathlib import Path
import tempfile
import subprocess
import shutil
import json

SCRIPT = """
import bpy, sys, json, math
from mathutils import Vector
src,target,w,h,seed,metal,background,angle,samples=json.loads(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=samples
scene.cycles.seed=seed%2147483647
scene.cycles.max_bounces=5
scene.cycles.use_denoising=False
scene.render.resolution_x=w
scene.render.resolution_y=h
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.filepath=target
scene.world=bpy.data.worlds.new("Sky")
scene.world.color=background
for ob in scene.objects:
    if ob.type!='MESH':continue
    for polygon in ob.data.polygons: polygon.use_smooth=True
    if metal:
        for mat in ob.data.materials:
            node=mat.node_tree.nodes.get('Principled BSDF')
            if node and node.inputs['Roughness'].default_value<.25:
                node.inputs['Metallic'].default_value=.78
                node.inputs['Roughness'].default_value=.22
# GLB Y becomes Blender Z. Variable-size groups have different bases.
bpy.context.view_layer.update()
base=min((ob.matrix_world @ v.co).z for ob in scene.objects if ob.type=='MESH' for v in ob.data.vertices)
bpy.ops.mesh.primitive_plane_add(size=200, location=(0,0,base-.0004))
floor=bpy.context.object
mat=bpy.data.materials.new('Satin')
mat.use_nodes=True
surface=mat.node_tree.nodes.get('Principled BSDF')
surface.inputs['Base Color'].default_value=(*background,1)
surface.inputs['Roughness'].default_value=.31
floor.data.materials.append(mat)
def point(ob):
    ob.rotation_euler=(Vector((0,0,.1))-ob.location).to_track_quat('-Z','Y').to_euler()
for xyz,energy,size,tint in [((-4,-5,6),1030,4,(1,.82,.67)),((3,1,4),1250,3,(.45,.75,1)),((4,-4,1),300,5,(.95,.68,.85))]:
    bpy.ops.object.light_add(type='AREA',location=xyz)
    lamp=bpy.context.object
    lamp.data.energy=energy
    lamp.data.size=size
    lamp.data.color=tint
    point(lamp)
bpy.ops.object.camera_add(location=(0,-11,angle))
cam=scene.camera=bpy.context.object
point(cam)
cam.data.lens=60/max(1.0,w/h*.92,h/w*.75)
cam.data.dof.use_dof=True
cam.data.dof.focus_distance=(Vector((0,-.55,.55))-cam.location).length
cam.data.dof.aperture_fstop=1.6
bpy.ops.render.render(write_still=True)
"""


def trace(spec, palette, size, samples=36, cancel=None):
    from PIL import Image, ImageColor
    from .model_export import glb

    exe = shutil.which("blender")
    if not exe:
        raise ValueError(
            "Path tracing requires Blender on PATH. Use /image remix raster for CPU preview."
        )
    bg = [(v / 255) ** 2.2 for v in ImageColor.getrgb(palette[0])]
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "model.glb"
        target = Path(folder) / "frame.png"
        src.write_bytes(glb(spec, palette))
        args = [
            str(src),
            str(target),
            *size,
            spec.seed,
            spec.material == "metal",
            bg,
            {"high": 5, "low": -0.9}.get(spec.camera, 1.3),
            samples,
        ]
        with subprocess.Popen(
            [
                exe,
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "--python-expr",
                SCRIPT,
                "--",
                json.dumps(args),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                for _ in range(600):
                    if cancel and cancel.is_set():
                        raise InterruptedError("Cancelled")
                    try:
                        if proc.wait(0.5):
                            raise ValueError("Blender failed to render this character.")
                        break
                    except subprocess.TimeoutExpired:
                        pass
                else:
                    raise ValueError(
                        "Blender exceeded five minutes. Try a smaller render."
                    )
            finally:
                if proc.poll() is None:
                    proc.kill()
        with Image.open(target) as im:
            return im.convert("RGB")
