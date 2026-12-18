"""Layered lake prints with seeded ridgelines, tiered roofs and reflected light."""

import math, random


def paint(spec, palette, size):
    from PIL import Image, ImageDraw, ImageColor, ImageFilter
    import numpy as np

    rng = random.Random(spec.seed)
    w, h = size
    horizon = int(h * 0.69)
    sky, rose, light, plum, ink = map(ImageColor.getrgb, palette)

    def mix(a, b, f):
        return tuple(round(x + (y - x) * f) for x, y in zip(a, b))

    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for y in range(horizon):
        d.line((0, y, w, y), mix(sky, rose, (y / horizon) ** 0.71))
    scale = min(size)
    sunx = w * rng.uniform(0.28, 0.42)
    suny = h * rng.uniform(0.27, 0.42)
    radius = scale * rng.uniform(0.096, 0.15)
    halo = ImageDraw.Draw(im, "RGBA")
    for i in range(1, 70):
        r = radius * (1 + i / 47)
        halo.ellipse((sunx - r, suny - r, sunx + r, suny + r), (*light, 2))
    d.ellipse((sunx - radius, suny - radius, sunx + radius, suny + radius), light)
    for i in range(65):
        x, y = rng.random() * w, rng.uniform(0.13, 0.5) * h
        d.ellipse(
            (x - scale * 0.14, y, x + scale * 0.14, y + rng.randint(1, 5)),
            mix(rose, light, rng.random() * 0.38),
        )
    for j in range(5):
        phase = rng.random() * 6
        line = []
        jitter = 0
        for x in range(w):
            jitter = 0.97 * jitter + rng.uniform(-1.5, 1.5)
            y = (
                h
                * (
                    0.435
                    + j * 0.054
                    + 0.053 * math.sin(phase + 6 * x / w)
                    + 0.014 * math.cos(19 * x / w + phase)
                )
                + jitter
            )
            line.append((x, y))
        color = mix(rose, ink, 0.19 + j * 0.16)
        d.polygon([(0, horizon), *line, (w, horizon)], color)
        for x, y in line[::4]:
            depth = rng.random() * j * scale * 0.008
            d.polygon([(x - 4, y + 4), (x, y - depth), (x + 4, y + 4)], color)
    x = w * 0.705
    unit = scale * 0.125
    for j in range(5):
        y = horizon - j * unit * 0.56
        a = unit * (1 - j * 0.115)
        d.rectangle((x - a * 0.5, y - unit * 0.48, x + a * 0.5, y), ink)
        for n in range(-4, 5):
            if rng.random() < 0.78:
                d.rectangle(
                    (
                        x + a * n * 0.1 - a * 0.03,
                        y - unit * 0.34,
                        x + a * n * 0.1 + a * 0.03,
                        y - unit * 0.17,
                    ),
                    mix(rose, light, rng.random()),
                )
        y -= unit * 0.44
        roof = [
            (
                x + a * t / 40,
                y - unit * (0.31 * (1 - abs(t / 40)) ** 3 + 0.14 * (t / 40) ** 8),
            )
            for t in range(-40, 41)
        ]
        d.polygon(
            [*roof, (x + a * 0.77, y + unit * 0.07), (x - a * 0.77, y + unit * 0.07)],
            ink,
        )
        d.line(roof, plum, width=2)
    d.line((x, y - unit * 0.8, x, y), ink, width=3)
    for i in range(6):
        r = 2 + i * 0.6
        cy = y - unit * (0.74 - 0.055 * i)
        d.ellipse((x - r, cy - r, x + r, cy + r), ink)
    for i in range(480):
        x1 = rng.gauss(x, w * 0.08)
        y = horizon - abs(rng.gauss(0, scale * 0.019))
        d.ellipse((x1 - 13, y - 8, x1 + 13, y + 30), ink)
    for i in range(9):
        x1 = sunx + scale * rng.uniform(-0.24, 0.18)
        y = suny + scale * rng.uniform(-0.19, 0.06)
        r = rng.uniform(3, 10)
        d.line([(x1 - r, y - r * 0.4), (x1, y), (x1 + r, y - r * 0.65)], ink, 2)
    reflected = im.filter(ImageFilter.GaussianBlur(2))
    for y in range(horizon, h):
        f = (y - horizon) / (h - horizon)
        j = horizon - 1 - int(f * h * 0.49)
        offset = int(rng.gauss(0, 1 + f * 10))
        im.paste(reflected.crop((0, j, w, j + 1)), (offset, y))
        if rng.random() < 0.6:
            x1 = rng.gauss(sunx, radius * 0.55)
            d.line((x1, y, x1 + rng.random() * radius, y), light, 1)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle((0, horizon, w, h), (*plum, 78))

    def branch(x, y, angle, length, level):
        x2 = x + math.cos(angle) * length
        y2 = y + math.sin(angle) * length
        d.line((x, y, x2, y2), ink, max(1, int(level**2 * 0.65)))
        if level <= 2:
            for _ in range(30):
                cx, cy = rng.gauss(x2, 14), rng.gauss(y2, 10)
                r = rng.uniform(1, 5)
                d.ellipse(
                    (cx - r, cy - r, cx + r, cy + r),
                    rng.choice([plum, rose, rose, light]),
                )
        if level:
            for turn in (-0.58, 0.44):
                branch(
                    x2,
                    y2,
                    angle + turn + rng.uniform(-0.33, 0.33),
                    length * rng.uniform(0.58, 0.85),
                    level - 1,
                )

    branch(-10, h * 0.85, -1.23, scale * 0.235, 7)
    branch(w + 10, h * 0.035, 2.77, scale * 0.16, 6)
    if spec.weather in ("rain", "snow"):
        for i in range(2000):
            x1, y1 = rng.randrange(w), rng.randrange(h)
            d.line(
                (
                    (x1, y1, x1 - 4, y1 + 17)
                    if spec.weather == "rain"
                    else (x1, y1, x1 + 1, y1 + 1)
                ),
                (*light, rng.randint(50, 175)),
                2,
            )
    grain = np.random.default_rng(spec.seed).normal(0, 3.8, (h, w, 1)).astype("i2")
    im = Image.fromarray(np.clip(np.asarray(im) + grain, 0, 255).astype("uint8"))
    return im.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if spec.seed % 2 else im
