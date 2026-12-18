"""Parametric sculpture. Sweep one continuous tube around a closed space curve."""

import math, random

SCULPTS = ("knot", "bloom", "coil")


def curve(spec):
    import numpy as np

    rng = random.Random(spec.seed)
    t = np.linspace(0, math.tau, 480, endpoint=False)
    turns, lobes, radius, width = {
        "knot": (2, rng.choice((3, 5)), 0.56, 0.225),
        "bloom": (1, rng.randint(5, 9), 0.67, 0.155),
        "coil": (1, rng.randint(11, 17), 0.38, 0.115),
    }[spec.scene]
    phase = rng.random() * math.tau
    a = t * turns
    b = t * lobes + phase
    r = 1.2 + radius * np.cos(b)
    x, y, z = r * np.cos(a), r * np.sin(a), radius * np.sin(b)
    angle = {"left": -0.75, "right": 0.75, "front": 0}.get(
        spec.view, rng.uniform(-0.48, 0.48)
    )
    c, s = math.cos(angle), math.sin(angle)
    return np.stack((x * c - z * s, y, z * c + x * s), axis=1), width


def mesh(spec):
    import numpy as np

    p, r = curve(spec)

    def unit(v):
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    tangent = unit(np.roll(p, -1, 0) - np.roll(p, 1, 0))
    u = unit(np.cross(tangent, [0, 0, 1]))
    v = np.cross(tangent, u)
    a = np.linspace(0, math.tau, 32, endpoint=False)[None, :, None]
    normals = u[:, None] * np.cos(a) + v[:, None] * np.sin(a)
    points = p[:, None] + normals * r
    i = np.arange(len(p) * 32).reshape(-1, 32)
    j = np.roll(i, -1, 1)
    k, l = np.roll(i, -1, 0), np.roll(j, -1, 0)
    faces = np.stack((i, j, k, j, l, k), axis=-1)
    return points.reshape(-1, 3), normals.reshape(-1, 3), faces.ravel()


def tint(spec, palette):
    from PIL import ImageColor
    from .atlas import COLORS

    return ImageColor.getrgb(COLORS.get(spec.color, palette[2]))


def preview(spec, palette, size):
    import numpy as np
    from PIL import Image, ImageColor

    w, h = size
    p, r = curve(spec)
    scale = min(w, h) * 0.22
    depth = np.full((h, w), -np.inf, dtype="f")
    normal = np.zeros((h, w, 3), dtype="f")
    # Closest point on each projected capsule, including depth slope.
    for a, b in zip(p, np.roll(p, -1, 0)):
        x, y, z = a * [scale, -scale, scale] + [w / 2, h / 2, 0]
        dx, dy, dz = (b - a) * [scale, -scale, scale]
        pad = math.ceil(r * scale + max(abs(dx), abs(dy)) + 1)
        region = np.s_[
            max(0, int(y) - pad) : min(h, int(y) + pad + 1),
            max(0, int(x) - pad) : min(w, int(x) + pad + 1),
        ]
        Y, X = np.ogrid[region]
        X, Y = X - x, Y - y
        d = dx * dx + dy * dy
        t = (X * dx + Y * dy) / d
        q = (r * scale) ** 2 - (X * dy - Y * dx) ** 2 / d
        t = np.clip(t + dz * np.sqrt(np.maximum(0, q) / (d * (d + dz * dz))), 0, 1)
        nx, ny = X - dx * t, Y - dy * t
        zz = (r * scale) ** 2 - nx * nx - ny * ny
        nz = np.sqrt(np.maximum(0, zz))
        test = z + t * dz + nz
        take = (zz >= 0) & (test > depth[region])
        depth[region][take] = test[take]
        for i, k in enumerate((nx, -ny, nz)):
            normal[region][:, :, i][take] = k[take] / (r * scale)
    top, sky, light, mid, ink = [
        np.array(ImageColor.getrgb(k), dtype="f") for k in palette
    ]
    y, x = np.ogrid[:h, :w]
    glow = np.exp(
        -((x - w * 0.54) ** 2 + (y - h * 0.53) ** 2) / (scale * scale * 4)
    ).astype("f")
    out = ink + glow[:, :, None] * (mid - ink) * 0.86
    mask = np.isfinite(depth)
    x, y, z = normal[mask].T
    key = np.maximum(0, -0.55 * x + 0.74 * y + 0.38 * z)
    shine = np.maximum(0, -0.36 * x + 0.48 * y + 0.8 * z)
    edge = np.maximum(0, 0.84 * x - 0.49 * y + 0.21 * z)
    metal = spec.material == "metal"
    rgb = np.array(tint(spec, palette)) * (0.22 + 0.67 * key + 0.15 * z)[:, None]
    rgb += sky * (0.74 * edge**4 + 0.52 * (1 - z) ** 3)[:, None]
    rgb += 255 * (0.8 * shine ** (75 if metal else 24))[:, None]
    if metal:
        rgb *= (1 - 0.55 * np.exp(-(((y + 0.24) * 7) ** 2)))[:, None]
    out[mask] = rgb
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8"))
