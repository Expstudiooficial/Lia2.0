"""Prism illustrated scene compositor. Render at requested size, with bounded AA."""

from dataclasses import replace
import math
import random

from .brush import Brush, mix, alpha
from .biomes import World, conifer, grove
from .composition import BODIES, SHADES


def motif(b, layer, world, rng):
    from .architecture import skyline, crossing

    name = layer.name
    role = BODIES[name][2]
    tint = SHADES.get(layer.color)
    if role == "building":
        return skyline(b, layer, rng, world, tint)
    if role == "crossing":
        return crossing(b, layer, rng, world, tint)
    if name == "pine":
        return conifer(b, rng, tint or mix(world.ink, "#335b46", 0.53), world.cold)
    if name == "tree":
        return grove(b, rng, tint or mix(world.mid, "#385c4c", 0.62), world.cold)
    if role in ("person", "animal", "machine", "boat", "air") or name == "palm":
        from .figural import draw
    else:
        from .still_life import draw
    return draw(b, layer, rng, world, tint)


def stamp(layer, world, serial):
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    # Extra margin for branches, spires, railings and lights.
    s = world.s
    ratio = BODIES[layer.name][0]
    h = max(3, round(s * layer.size))
    w = max(3, round(h * ratio))
    pad = int(max(w, h) * 0.15) + 2
    k = min(3, max(1, int((4_600_000 / ((w + 2 * pad) * (h + 2 * pad))) ** 0.5)))
    # Bound a manually enlarged bridge before allocating its offscreen buffer.
    if (w + 2 * pad) * (h + 2 * pad) > 6_000_000:
        raise ValueError(
            "This object is too large for the render budget. Shrink the layer or preview at a smaller resolution."
        )
    patch = Image.new("RGBA", ((w + 2 * pad) * k, (h + 2 * pad) * k))
    pen = Brush(patch, pad * k, pad * k, w * k, h * k)
    # A local material edit leaves the arrangement and seed of adjacent items alone.
    rng = random.Random(world.p.seed * 7159 + (layer.variant or serial) * 9571 + sum(map(ord, layer.name)))
    motif(pen, layer, world, rng)
    if k > 1:
        patch = patch.resize((w + 2 * pad, h + 2 * pad), Image.Resampling.LANCZOS)
    if layer.mask == "circle":
        mask = Image.new("L", patch.size)
        ImageDraw.Draw(mask).ellipse((pad, pad, pad + w, pad + h), 255)
        patch.putalpha(ImageChops.multiply(patch.getchannel("A"), mask))
    if layer.opacity < 1:
        patch.putalpha(patch.getchannel("A").point(lambda x: x * layer.opacity))
    if layer.angle:
        patch = patch.rotate(
            -layer.angle, resample=Image.Resampling.BICUBIC, expand=True
        )
    if (
        world.env not in ("table", "room")
        and layer.y < 0.59
        and BODIES[layer.name][2] not in ("air", "wall")
    ):
        a = patch.getchannel("A")
        patch = Image.blend(
            patch, Image.new("RGBA", patch.size, world.sky), min(0.32, 0.68 - layer.y)
        )
        patch.putalpha(a)
    return patch


def render(p, palette, size):
    from PIL import Image, ImageFilter, ImageOps
    from .atlas import paint
    from .brush import glow
    from .composition import BODIES

    w, h = size
    k = 2 if w * h < 1_100_000 and max(w, h) <= 1664 else 1
    world = World(p, (w * k, h * k), palette)
    im = world.backdrop()
    b = Brush(im)
    W, H = im.size
    s = world.s
    for i, layer in enumerate(p.layers):
        if layer.opacity == 0:
            continue
        if layer.name not in BODIES:
            paint(
                im, replace(layer, y=layer.y - 0.5 * layer.size * s / H), palette, False
            )
            continue
        name = layer.name
        ratio, _, role = BODIES[name]
        height = layer.size * s
        width = height * ratio
        x, y = b.point(layer.x, layer.y)
        if role not in ("wall", "air", "crossing"):
            glow(
                im,
                x,
                y,
                width * 0.86,
                world.ink,
                layer.opacity * 0.49,
                max(1, height * 0.088),
            )
            glow(
                im,
                x,
                y,
                width * 0.55,
                world.ink,
                layer.opacity * 0.78,
                max(1, height * 0.053),
            )
        if name == "lighthouse":
            y0 = y - height * 0.798
            sign = 1 if layer.x < 0.5 else -1
            for j in range(10):
                end = x + sign * W * (0.55 - 0.044 * j)
                b.d.polygon(
                    [
                        (x, y0),
                        (end, y0 - H * (0.092 - 0.008 * j)),
                        (end, y0 + H * (0.036 - 0.003 * j)),
                    ],
                    fill=alpha(world.light, 9 * layer.opacity),
                )
            glow(im, x, y0, 0.224 * s, world.light, 0.46 * layer.opacity)
        if name in ("house", "cabin", "barn", "cafe", "castle") and (
            "lights" in p.features or world.night
        ):
            glow(
                im,
                x,
                y - height * 0.23,
                width * 0.83,
                "#ffb457",
                0.28 * layer.opacity,
                height * 0.57,
            )
        patch = stamp(layer, world, i)
        left = round(x - patch.width * 0.5)
        top = round(y - height * 0.5 - patch.height * 0.5)
        if (
            world.waterline
            and layer.y >= world.waterline - 0.034
            and role in ("boat", "building", "tree", "crossing")
        ) or (world.env == "street" and p.weather == "rain" and layer.y > 0.714):
            mirror = ImageOps.flip(patch)
            scale = 0.78 if world.env == "street" else 0.62
            mirror = mirror.resize(
                (patch.width, max(1, round(patch.height * scale))),
                Image.Resampling.BILINEAR,
            )
            mirror = mirror.filter(ImageFilter.GaussianBlur(max(0.7, s * 0.0021)))
            offset = round(y - scale * (patch.height - height) * 0.5)
            if role in ("tree", "building") and world.waterline:
                offset += round(0.037 * H)
            r = random.Random(i + p.seed + 52121)
            step = max(1, int(s * 0.003))
            for j in range(0, min(mirror.height, H - offset), step):
                if offset + j < 0:
                    continue
                a = mirror.crop((0, j, mirror.width, min(mirror.height, j + step)))
                op = (
                    (0.31 if world.cold else 0.47)
                    * (1 - j / mirror.height)
                    * r.uniform(0.56, 1.0)
                )
                a.putalpha(a.getchannel("A").point(lambda z: z * op))
                im.paste(a, (left + int(r.uniform(-0.009, 0.009) * s), offset + j), a)
        im.paste(patch, (left, top), patch)
        if role == "boat":
            for j in range(6):
                b.d.line(
                    (x - width * 0.54, y + j * 2, x + width * 0.48, y + j * 2),
                    fill=alpha(world.light, (66 - 8 * j) * layer.opacity),
                    width=max(1, int(s * 0.001)),
                )
    im = world.finish(im)
    if k > 1:
        im = im.resize(size, Image.Resampling.LANCZOS)
    return im
