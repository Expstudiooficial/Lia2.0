"""Prism landscape plates. Geometry, weather and texture have separate random streams."""

import math
import random


def paint(spec, colors, size):
    from PIL import Image, ImageDraw
    import numpy as np

    w, h = size
    top, sky, light, mid, ink = colors
    rng = random.Random(spec.seed)
    fx = random.Random(spec.seed + 18871)

    def mix(a, b, v):
        return tuple(round(x + (y - x) * v) for x, y in zip(a, b))

    def pt(x, y):
        return (round(w * x), round(h * y))

    im = Image.new("RGB", size)
    pen = ImageDraw.Draw(im)
    for y in range(h):
        pen.line((0, y, w, y), mix(top, sky, min(1, y / h * 1.6)))
    sx = rng.choice((0.27, 0.73)) + rng.uniform(-0.06, 0.06)
    sy = rng.uniform(0.21, 0.36)
    x, y = pt(sx, sy)
    radius = min(size) * rng.uniform(0.084, 0.143)
    alpha = ImageDraw.Draw(im, "RGBA")
    if spec.weather == "aurora":
        for j in range(3):
            for i in range(w):
                z = i / w
                v = (
                    0.19
                    + 0.07 * math.sin(9 * z + j * 0.6)
                    + 0.04 * math.sin(17 * z)
                    + j * 0.045
                )
                for k in range(12):
                    alpha.line(
                        (i, h * (v - k * 0.011), i, h * (v - (k + 1) * 0.011)),
                        (102, 255, 194, 88 - 7 * k),
                    )
    for k in range(24, 0, -1):
        r = radius * (1 + k / 14)
        alpha.ellipse((x - r, y - r, x + r, y + r), (*light, 5))
    pen.ellipse((x - radius, y - radius, x + radius, y + radius), light)
    for _ in range(42):
        a, b = rng.uniform(-0.1, 1), rng.uniform(0.08, 0.51)
        span = rng.uniform(0.025, 0.25)
        alpha.polygon(
            [
                pt(a, b),
                pt(a + span, b - 0.005),
                pt(a + 0.43 * span, b - rng.uniform(0.004, 0.019)),
            ],
            (*light, 36),
        )
    for _ in range(7):
        a, b = rng.uniform(0.31, 0.72), rng.uniform(0.18, 0.42)
        k = rng.uniform(0.003, 0.012)
        pen.line(
            [pt(a - k, b - k), pt(a, b), pt(a + k, b - k * 1.2)], ink, max(1, w // 920)
        )
    if spec.scene == "canyon":
        for j in range(5):
            color = mix(sky, ink, 0.2 + j * 0.157)
            base = 0.49 + j * 0.118
            for side in (-1, 1):

                def edge(a, b):
                    return pt(0.5 + side * (0.5 - a), b)

                far = rng.uniform(0.24, 0.43) - 0.029 * j
                for col in range(3):
                    a = far * col / 3 - 0.01
                    b = far * (col + 1) / 3
                    z = base - rng.uniform(0.12, 0.32)
                    c = rng.uniform(0.014, 0.04)
                    shape = [
                        edge(a - 0.12, base),
                        edge(a, z + 0.065),
                        edge(a + 0.008, z),
                        edge(b - c, z),
                        edge(b - c * 0.65, z + 0.13),
                        edge(b, base - 0.035),
                        edge(b + 0.05, base),
                    ]
                    pen.polygon(shape, color)
                    face = mix(color, light, 0.36 if (sx - 0.5) * side < 0 else 0.13)
                    pen.polygon(
                        [
                            edge(b - c - 0.011, z),
                            *shape[3:],
                            edge(b - c - 0.015, base - 0.045),
                        ],
                        face,
                    )
                    for _ in range(12):
                        line = rng.uniform(z + 0.01, min(base, z + 0.12))
                        pen.line(
                            [edge(a + 0.01, line), edge(b - c, line)],
                            mix(color, sky, 0.15),
                            max(1, h // 750),
                        )
                    pen.polygon(
                        [
                            edge(a - 0.11, base),
                            edge(a, base - 0.09),
                            edge(b, base - 0.056),
                            edge(b + 0.06, base),
                            edge(b + 0.07, 1),
                            edge(a - 0.12, 1),
                        ],
                        color,
                    )
            if j == 0:
                pen.rectangle((0, int(base * h), w, h), mix(mid, sky, 0.38))
                for row in range(int(h * base), h):
                    v = (row / h - base) / (1 - base)
                    center = 0.5 + (0.04 + 0.09 * v) * math.sin(v * 11)
                    width = 0.005 + 0.105 * v * v
                    pen.line(
                        [pt(center - width, row / h), pt(center + width, row / h)],
                        mix(light, mid, 0.26 + v * 0.48),
                    )
                    if row % 3 == 0:
                        pen.line(
                            [
                                pt(center - width, row / h),
                                pt(center - width * 0.65, row / h),
                            ],
                            light,
                        )
    else:
        horizon = 0.57
        for row in range(int(h * horizon), h):
            v = (row / h - horizon) / (1 - horizon)
            pen.line((0, row, w, row), mix(sky, ink, 0.32 + 0.6 * v))
            for _ in range(3):
                a = rng.gauss(sx, 0.023 + 0.11 * v)
                alpha.line(
                    [pt(a, row / h), pt(a + rng.random() * 0.054, row / h)],
                    (*light, rng.randrange(30, 185)),
                )
        for j in range(12):
            cx = rng.uniform(-0.05, 1.05)
            cy = 0.57 + rng.random() * 0.09
            r = rng.uniform(0.05, 0.24)
            pen.polygon(
                [
                    pt(cx - r, cy),
                    pt(cx - r * 0.25, cy - 0.27 * r),
                    pt(cx, cy - 0.52 * r),
                    pt(cx + 0.55 * r, cy - 0.13 * r),
                    pt(cx + r, cy),
                ],
                mix(mid, sky, 0.35),
            )
        side = 1 if sx < 0.5 else -1
        for j in range(3):
            cx = 0.5 + side * (0.31 + 0.055 * j) * (-1) ** j
            cy = 0.66 + 0.147 * j
            r = 0.22 + 0.055 * j
            color = mix(mid, ink, 0.44 + j * 0.26)
            pen.ellipse((*pt(cx - r, cy - 0.043), *pt(cx + r, cy + 0.025)), color)
            for _ in range(28):
                a = cx + rng.uniform(-0.85, 0.85) * r
                b = cy - rng.random() * 0.04
                k = rng.uniform(0.013, 0.05)
                pen.ellipse((*pt(a - k, b - k), *pt(a + k, b + k * 0.42)), color)
            for i in range(3):
                a = cx + rng.uniform(-0.5, 0.5) * r
                height = rng.uniform(0.105, 0.18) * (1 + 0.45 * j)
                bend = rng.uniform(-0.09, 0.09)

                def trunk(u):
                    return pt(a + bend * u * u, cy - height * u)

                pen.line(
                    [trunk(i / 20) for i in range(21)],
                    color,
                    max(1, int(min(size) * 0.006)),
                )
                for m in range(11):
                    angle = m * math.tau / 11
                    dx = 0.54 * height * math.cos(angle)
                    dy = 0.32 * height * math.sin(angle)

                    def leaf(u, f):
                        return pt(
                            a + bend + dx * u,
                            cy
                            - height
                            + dy * u
                            + height * u * u * 0.19
                            + f * height * 0.056 * math.sin(math.pi * u),
                        )

                    pen.polygon(
                        [leaf(t / 18, 1) for t in range(19)]
                        + [leaf(t / 18, -1) for t in range(18, -1, -1)],
                        color,
                    )
        for _ in range(700):
            a, b = rng.random(), rng.uniform(0.61, 1)
            alpha.line([pt(a, b), pt(a + rng.random() * 0.025, b)], (*light, 36))
    if spec.weather in ("snow", "rain"):
        for _ in range(w * h // 630):
            x, y = fx.randrange(w), fx.randrange(h)
            k = fx.randint(1, 3)
            if spec.weather == "rain":
                alpha.line((x, y, x - 2 * k, y + 6 * k), (190, 219, 253, 95))
            else:
                alpha.ellipse((x, y, x + k, y + k), (255, 255, 255, 185))
    grain = np.random.default_rng(spec.seed).normal(128, 3, (h, w)).astype("uint8")
    from PIL import ImageChops

    return ImageChops.add(im, Image.fromarray(grain).convert("RGB"), offset=-128)
