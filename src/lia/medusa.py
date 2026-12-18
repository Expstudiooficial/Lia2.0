"""Bioluminescent underwater illustration via additive light and flowing splines."""

import math, random


def paint(spec, palette, size):
    from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageChops
    import numpy as np

    rng = random.Random(spec.seed)
    w, h = size
    s = min(w, h)

    def tint(code):
        return np.array(ImageColor.getrgb(code),dtype="f")

    glow = {
        "night": "#4cf3ff",
        "emerald": "#55ffc9",
        "neon": "#fd65ba",
        "dawn": "#ad98ff",
        "sunset": "#ff8b67",
    }[spec.palette]
    color = tint(glow)
    y, x = np.ogrid[:h, :w]
    q = x.astype("f") / w + y.astype("f") / h * 0.32
    caustic = np.maximum(
        0, (np.cos(q * 23) + np.sin(q * 42) + np.sin(q * 73) + np.cos(q * 11)) * 0.25
    )
    haze = (1 - y / h) ** 2
    field = (0.045 + 0.15 * haze + 0.09 * caustic * haze).astype("f")
    sky = np.array([0, 5, 21],dtype="f") + field[:, :, None] * tint("#2490ee")
    base = Image.fromarray(sky.astype("uint8"))
    del sky,field,caustic,q
    d = ImageDraw.Draw(base)
    for i in range(w * h // 750):
        cx, cy = rng.randrange(w), rng.randrange(h)
        r = rng.choices([0.4, 0.9, 1.4, 2.1], [12, 7, 3, 1])[0]
        d.ellipse(
            (cx - r, cy - r, cx + r, cy + r),
            tuple(int(a) for a in color * rng.uniform(0.09, 0.62)),
        )

    rng=random.Random(spec.seed ^ 2048)
    def jelly(cx, cy, r, angle, dim):
        nonlocal base
        line = Image.new("RGB", size)
        pen = ImageDraw.Draw(line)
        local=random.Random(rng.getrandbits(64))
        phase = local.random() * 6

        def col(a, white=0):
            return tuple(
                np.minimum(255, dim * a * (color * (1 - white) + 255 * white)).astype(
                    int
                )
            )

        def point(u, v):
            return (
                cx + r * (u * math.cos(angle) - v * math.sin(angle)),
                cy + r * (u * math.sin(angle) + v * math.cos(angle)),
            )

        # Painted translucent bell, ribbing converges at the dome.
        for i in range(160):
            v = i / 160
            radius = math.sqrt(1 - (1 - v) ** 2)
            pen.line(
                (point(-radius, v - 0.79), point(radius, v - 0.79)),
                col(0.17 + 0.37 * (1 - v) ** 3),
                max(1, int(r / 120)),
            )
        for j in range(56):
            a = math.tau * j / 56
            path = []
            for k in range(61):
                b = k / 60 * math.pi / 2
                path.append(
                    point(
                        math.sin(b) * math.cos(a + 0.13 * math.cos(b * 2)),
                        0.21 - math.cos(b) + 0.16 * math.sin(a) * math.sin(b),
                    )
                )
            pen.line(
                path,
                col(0.85 if j % 7 == 0 else 0.31, 0.19),
                max(1, int(r / 90) if j % 7 == 0 else 1),
            )
        for j in range(42):
            x0 = local.uniform(-0.88, 0.88)
            length = local.uniform(1.25, 4.1)
            freq = local.uniform(3.2, 6)
            a = local.uniform(0, 6)
            pts = []
            for k in range(111):
                v = length * k / 110
                u = (
                    x0 * (1 - 0.12 * v)
                    + 0.19 * math.sin(phase + 2.35 * v)
                    + 0.11 * math.sin(freq * v + a)
                    + 0.02 * v * v
                )
                pts.append(point(u, v + 0.17))
            pen.line(pts, col(local.uniform(0.14, 0.64)), 1)
        for j in range(5):
            phi = phase + j * 1.6
            for k in range(200):
                v = k / 85
                u = (
                    (j - 2) * 0.22
                    + 0.16 * math.sin(phase + 2.35 * v)
                    + 0.09 * math.sin(phi + v * 6)
                )
                radius = 0.125 * (1 - k / 210)
                a = phi + v * 17
                pen.line(
                    (
                        point(u, v),
                        point(u + radius * math.cos(a), v + radius * math.sin(a)),
                    ),
                    col(0.54 + 0.36 * math.sin(a), 0.28),
                    max(1, int(r / 80)),
                )
        for j in range(9):
            pts = []
            for k in range(361):
                a = k * math.pi / 180
                pts.append(
                    point(
                        math.cos(a),
                        0.21
                        + 0.15 * math.sin(a)
                        + 0.045 * math.cos(14 * a)
                        - j * 0.012,
                    )
                )
            pen.line(pts, col(0.99 - j * 0.07, 0.3), max(1, int(r / 110)))
        for i in range(int(r * 5)):
            a = local.random() * math.tau
            f = local.random() ** 0.5
            cx1, cy1 = point(
                f * math.cos(a),
                0.21 + 0.15 * math.sin(a) * f - 0.98 * math.sqrt(1 - f * f),
            )
            size1 = local.random() * r / 75
            pen.ellipse(
                (cx1 - size1, cy1 - size1, cx1 + size1, cy1 + size1), col(0.86, 0.64)
            )
        for blur in (0.26, 0.05, 0.009):
            base = ImageChops.add(
                base, line.filter(ImageFilter.GaussianBlur(max(1, r * blur)))
            )
        base = ImageChops.add(base, line)

    mirror = rng.choice((-1, 1))
    for j in range(5):
        jelly(
            w * rng.random(),
            h * rng.uniform(0.14, 0.84),
            s * rng.uniform(0.025, 0.069),
            rng.uniform(-0.5, 0.5),
            rng.uniform(0.2, 0.48),
        )
    jelly(w * (0.5 + 0.26 * mirror), h * 0.51, s * 0.108, 0.32 * mirror, 0.72)
    jelly(
        w * (0.5 - 0.11 * mirror),
        h * 0.295,
        s * rng.uniform(0.188, 0.237),
        -0.38 * mirror,
        0.98,
    )
    return base
