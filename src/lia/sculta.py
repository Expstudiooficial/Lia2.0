"""Generate bounded Sculta scenes from typed Prism settings, never raw user scripts."""

from pathlib import Path
import math, platform, random, shutil, subprocess, sys, tempfile
from functools import lru_cache

MODELS = ("orrery", "vase", "gear", "lighthouse", "pawn", "saturn", "observatory")


def design(spec, palette):
    from .sculpt import tint

    rng = random.Random(spec.seed)
    rgb = tuple(round((v / 255) ** 2.2, 4) for v in tint(spec, palette))
    colors = {
        "enamel": rgb,
        "brass": (0.87, 0.43, 0.09),
        "ink": (0.025, 0.046, 0.09),
        "ivory": (0.92, 0.84, 0.68),
        "ocean": (0.055, 0.36, 0.48),
    }
    lines = []

    def add(name, shape, finish="enamel", x=0, y=0, z=0):
        metal = (
            0.84
            if finish == "brass" or (finish == "enamel" and spec.material == "metal")
            else 0.05
        )
        rough = 0.21 if finish == "brass" or spec.material == "glossy" else 0.42
        lines.append(
            f'{name} = {shape} | move({x:.5f},{y:.5f},{z:.5f}) | mat("{finish}",color={colors[finish]},metallic={metal},roughness={rough})'
        )

    def ring(name, r, t, z, c="brass"):
        add(name, f"torus({r},{t},segs=64,rings=12)", c, z=z)

    def disk(name, r, h, z, c):
        add(name, f"cyl({r},{h},segs=64)", c, z=z)

    def plinth():
        disk("foot", 1.24, 0.15, -1.62, "ink")
        disk("base", 1.11, 0.12, -1.49, "brass")
        disk("slate", 1.05, 0.08, -1.39, "ink")

    if spec.scene == "orrery":
        plinth()
        add(
            "stand",
            "revolve([(.61,-1.35),(.55,-1.26),(.19,-1.16),(.12,-1.02),(.07,-.84),(.06,.05)],segs=48)",
            "brass",
        )
        add("sun", "sphere(.42,segs=48)")
        for i in range(4):
            r = 0.66 + 0.29 * i
            tilt = rng.randint(12, 65) * (-1) ** i
            a = rng.random() * math.tau
            add(
                f"orbit{i}",
                f"torus({r},.021,segs=80,rings=8) | rot({tilt},0,0)",
                "brass",
            )
            add(
                f"moon{i}",
                f"sphere({.075+.03*i},segs=24)",
                ("ocean", "ivory", "enamel", "brass")[i],
                r * math.cos(a),
                r * math.sin(a) * math.cos(math.radians(tilt)),
                r * math.sin(a) * math.sin(math.radians(tilt)),
            )
    elif spec.scene == "saturn":
        add("planet", "sphere(.84,segs=72)")
        angle = rng.randint(-38, -12)
        for i in range(6):
            r = 1.1 + i * 0.11
            add(
                "band" + str(i),
                f"pipe({r},{r-.083},.03,segs=96) | rot({angle},0,0)",
                ("brass", "ivory", "ink")[i % 3],
            )
        add("moon", "icosphere(.19,subdiv=2)", "ivory", 1.27, 0.1, 0.79)
    elif spec.scene == "gear":
        teeth = rng.randrange(16, 31, 2)
        add("cog", f"gear({teeth},module={2.6/teeth},h=.32,bore=.55)", "enamel")
        add("hub", "pipe(.58,.27,.54,segs=64)", "brass")
        for i in range(8):
            a = math.tau * i / 8
            add(
                "bolt" + str(i),
                "cyl(.105,.1,segs=6)",
                "ink",
                0.89 * math.cos(a),
                0.89 * math.sin(a),
                0.18,
            )
    elif spec.scene == "vase":
        neck = rng.uniform(0.31, 0.53)
        belly = rng.uniform(0.79, 1.19)
        profile = []
        for i in range(41):
            t = i / 40
            r = (
                0.48
                + (neck - 0.48) * t
                + belly * math.sin(math.pi * t) ** 2 * (1 - t) * 1.24
            )
            profile.append((round(r, 4), round(t * 3 - 1.5, 4)))
        shell = profile + [(round(r - 0.065, 4), z) for r, z in reversed(profile[2:])]
        add("porcelain", f"revolve({shell},segs=88)")
        for i in [1, 3, 11, 12, 13, 35, 39]:
            r, z = profile[i]
            ring("inlay" + str(i), r, 0.022, z)
    elif spec.scene == "pawn":
        add(
            "body",
            "revolve([(.91,-1.55),(.97,-1.43),(.91,-1.31),(.76,-1.25),(.72,-1.09),(.52,-.96),(.36,-.58),(.29,.06),(.47,.19),(.5,.32),(.32,.44)],segs=72)",
        )
        ring("collar", 0.47, 0.05, 0.29)
        ring("foot", 0.91, 0.042, -1.31)
        add("head", "sphere(.615,segs=64)", z=0.945)
    else:
        plinth()
        if spec.scene == "lighthouse":
            for i in range(6):
                add(
                    "tier" + str(i),
                    f"cone({.76-i*.065},{.695-i*.065},.35,segs=48)",
                    "ivory" if i % 2 == 0 else "enamel",
                    z=-1.175 + i * 0.35,
                )
            disk("deck", 0.61, 0.12, 0.81, "ink")
            disk("lamp", 0.325, 0.55, 1.145, "brass")
            for i in range(8):
                a = i * math.pi / 4
                add(
                    "pillar" + str(i),
                    "cyl(.028,.56,segs=10)",
                    "ink",
                    0.36 * math.cos(a),
                    0.36 * math.sin(a),
                    1.15,
                )
            add("roof", "cone(.55,.05,.34,segs=32)", "ink", z=1.6)
            add("finial", "sphere(.085)", "brass", z=1.79)
        else:
            disk("wall", 0.98, 1.43, -0.64, "ivory")
            for i in range(8):
                a = i * math.pi / 4
                add(
                    "port" + str(i),
                    f"cyl(.13,.14,segs=24) | rot(0,90,{i*45})",
                    "ink",
                    0.96 * math.cos(a),
                    0.96 * math.sin(a),
                    -0.56,
                )
            add("dome", "sphere(1.02,segs=64)", z=0.16)
            ring("rim", 1.03, 0.07, 0.15)
            add("scope", "cyl(.205,1.24,segs=48) | rot(56,0,0)", "ink", 0, -0.96, 0.81)
            add(
                "rimlens",
                "cyl(.245,.12,segs=48) | rot(56,0,0)",
                "brass",
                0,
                -1.46,
                1.15,
            )
    return ("\n".join(lines) + "\n").encode("ascii")


def binding(path):
    import ctypes as c

    lib = c.CDLL(str(path))
    u, p, n = c.c_uint32, c.c_char_p, c.c_size_t
    for name, args, ret in [
        ("session_new", [], u),
        ("session_free", [u], None),
        ("session_eval", [u, p, n, u, u], u),
        ("session_export_scene_png_view", [u, p, n, u], u),
        ("session_export_scene", [u], u),
        ("result_ptr", [], c.c_void_p),
        ("result_is_err", [], u),
    ]:
        f = getattr(lib, "sculta_" + name)
        f.argtypes = args
        f.restype = ret
    return lib


def native(lib, src, view, size):
    import ctypes as c

    sid = lib.sculta_session_new()

    def read(length):
        if not 0 < length < 64 * 1024 * 1024:
            raise ValueError("Invalid Sculta result length.")
        result = c.string_at(lib.sculta_result_ptr(), length)
        if lib.sculta_result_is_err():
            raise ValueError(
                "Sculta rejected the design. " + result[:180].decode(errors="replace")
            )
        return result

    try:
        read(lib.sculta_session_eval(sid, src, len(src), 0, 1))
        png = read(lib.sculta_session_export_scene_png_view(sid, view, len(view), size))
        return png, read(lib.sculta_session_export_scene(sid))
    finally:
        lib.sculta_session_free(sid)


@lru_cache(maxsize=1)
def bundled():
    import struct

    arch = platform.machine().lower()
    target = (
        "windows"
        if sys.platform == "win32"
        else (
            "armv7"
            if struct.calcsize("P") == 4
            else "arm64" if arch in ("arm64", "aarch64", "arm64-v8a") else "x86_64"
        )
    )
    path = Path(__file__).parent / "data" / ("sculta-" + target + ".bin")
    return binding(path) if path.is_file() else None


@lru_cache(maxsize=2)
def run(src, view, size):
    lib = bundled()
    if lib:
        return native(lib, src, view.encode(), size)
    exe = shutil.which("sculta")
    if not exe:
        raise ValueError(
            "Install Sculta 0.4.7 on PATH for these 3D models or try /image 3d knot."
        )
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run(
                [
                    exe,
                    "eval",
                    "--no-fs",
                    "--strict",
                    "--scene",
                    "--out",
                    "a.glb",
                    "--render",
                    "a.png",
                    "--size",
                    str(size),
                    "--view",
                    view,
                    "-",
                ],
                input=src,
                cwd=tmp,
                capture_output=True,
                timeout=30,
                check=True,
            )
            return (Path(tmp) / "a.png").read_bytes(), (
                Path(tmp) / "a.glb"
            ).read_bytes()
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("Sculta could not build this scene.") from exc


def assets(spec, palette, size):
    view = {"auto": "iso", "front": "front", "left": "left", "right": "right"}[
        spec.view
    ]
    return run(design(spec, palette), view, min(size))


def preview(spec, palette, size):
    import io
    from PIL import Image

    png, _ = assets(spec, palette, size)
    with Image.open(io.BytesIO(png)) as source:
        im = source.convert("RGB")
    out = Image.new("RGB", size, im.getpixel((0, 0)))
    out.paste(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
    return out
