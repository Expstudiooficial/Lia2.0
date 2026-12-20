"""Parametric terrain, interior planes, atmosphere and light for illustrated layers."""

import math
import random

from .brush import Brush, rgb, mix, alpha, gradient, glow


def ridge(rng, dx, amplitude, roughness=0.53, octaves=7):
    """Piecewise fractal ridge with controllable major slopes."""
    import numpy as np

    knots = [rng.uniform(-1, 1) for _ in range(max(4, int(dx)))]
    for _ in range(octaves):
        twice = []
        for a, b in zip(knots, knots[1:]):
            twice.extend([a, (a + b) * 0.5 + rng.uniform(-amplitude, amplitude)])
        knots = twice + [knots[-1]]
        amplitude *= roughness
    return np.array(knots)


def conifer(b, rng, c, snow=False, detail=True):
    """Grow irregular tiers of tapering branches along a leaning trunk."""
    lean = rng.uniform(-0.067, 0.067)
    b.poly(
        [(0.464, 1), (0.48 + lean, 0.12), (0.512 + lean, 0.05), (0.535, 1)],
        mix(c, "#180e27", 0.46),
    )
    height = 13 if detail else 8
    for i in reversed(range(height)):
        y = i / height * 0.795
        x = 0.50 + lean * (1 - y)
        width = (0.082 + 0.47 * y) * rng.uniform(0.8, 1.08)
        shade = mix(c, "#0b182c", 0.27 * i / height)
        for side in (-1, 1):
            w = side * width * rng.uniform(0.85, 1.13)
            h = 0.112 + 0.1 * y
            pts = [(x, y)]
            for j in range(1, 8):
                t = j / 7
                pts.append(
                    (
                        x + w * t**1.31,
                        y
                        + h
                        * (t + 0.10 * math.sin(math.pi * t) + rng.uniform(-0.07, 0.06)),
                    )
                )
                if detail:
                    pts.append((x + w * (t - 0.055), pts[-1][1] + 0.018))
            pts.extend(
                [
                    (x + w * 0.61, y + h * 0.94),
                    (x + w * 0.69, y + h * 1.1),
                    (x + w * 0.24, y + h * 0.84),
                    (x, y + h * 1.12),
                ]
            )
            b.poly(pts, mix(shade, "#b2c7af", 0.058 if side == 1 else 0))
            if snow and detail:
                b.poly(
                    pts[:14] + [(x + w * 0.54, y + h * 0.8), (x, y + 0.055)],
                    mix("#dfe9ff", shade, 0.22 if side > 0 else 0.44),
                )
            if detail:
                for _ in range(5):
                    t = rng.random()
                    b.line(
                        [
                            (x + w * t * 0.79, y + h * t),
                            (x + w * t, y + h * (t + 0.15)),
                        ],
                        mix(shade, "#a3c4b8", rng.random() * 0.25),
                        0.005,
                    )


def grove(b, rng, c, frost=False):
    """Fan branching with clusters of leaves and a translucent canopy rim."""

    def branch(x, y, angle, length, width, n):
        end = (x + math.sin(angle) * length, y - math.cos(angle) * length)
        wood = mix(c, "#251e30", 0.76)
        mid = ((x + end[0]) * 0.5 + rng.uniform(-0.018, 0.018), (y + end[1]) * 0.5)
        b.line([(x, y), mid, end], wood, width, True)
        b.line([(x + width * 0.3, y), mid, end], mix(c, "#f5c480", 0.32), width * 0.14)
        if n > 0:
            branch(
                *end,
                angle + rng.uniform(0.32, 0.89),
                length * rng.uniform(0.53, 0.82),
                width * 0.62,
                n - 1,
            )
            branch(
                *end,
                angle - rng.uniform(0.4, 0.96),
                length * rng.uniform(0.61, 0.8),
                width * 0.7,
                n - 1,
            )
            if n == 3:
                branch(*end, angle + 0.19, length * 0.89, width * 0.75, n - 1)
        else:
            for i in range(7):
                xx = end[0] + rng.uniform(-0.063, 0.06)
                yy = end[1] + rng.uniform(-0.06, 0.02)
                fol = mix(c, "#ecad65", rng.uniform(0.05, 0.4))
                b.oval(xx, yy, rng.uniform(0.048, 0.1), rng.uniform(0.029, 0.061), fol)
                if frost:
                    b.oval(
                        xx, 0.001 + yy - 0.025, 0.069, 0.021, mix("#f7ffff", fol, 0.11)
                    )
                for j in range(5):
                    b.oval(
                        xx + rng.uniform(-0.079, 0.077),
                        yy + rng.uniform(-0.06, 0.05),
                        0.012,
                        0.007,
                        mix(fol, "#ffedb9", rng.uniform(0.12, 0.6)),
                    )

    branch(0.50, 0.99, 0.02, 0.303, 0.069, 4)
    for x in (0.37, 0.42, 0.55, 0.63):
        b.poly(
            [(0.47, 0.89), (0.53, 0.91), (x, 1), (0.47, 0.995)], mix(c, "#231a27", 0.76)
        )


class World:
    def __init__(self, p, size, palette):
        self.p = p
        self.w, self.h = size
        self.s = min(size)
        self.top, self.sky, self.light, self.mid, self.ink = map(rgb, palette)
        self.night = p.palette in ("night", "neon")
        self.cold = "frost" in p.features or p.weather == "snow"
        self.env = p.environment
        self.rng = random.Random(p.seed + 803)
        self.sun = (self.rng.choice([0.212, 0.747]), self.rng.uniform(0.165, 0.348))
        # Compose the key light in the less occupied half.
        if p.layers and min(abs(l.x - self.sun[0]) for l in p.layers) < 0.145:
            self.sun = (1 - self.sun[0], self.sun[1])
        self.horizon = 0.573 + {"high": -0.106, "low": 0.096, "eye": 0}[p.camera]
        self.waterline = None
        self.wood = mix("#ad6240", self.mid, 0.28)
        self.snow = mix("#eef4fa", self.sky, 0.22)

    def backdrop(self):
        from PIL import Image, ImageFilter
        import numpy as np

        w, h = self.w, self.h
        sky = self.sky
        ink = self.ink
        env = self.env
        r = self.rng
        if env == "lunar":
            im = gradient(
                (w, h),
                [(0, "#030a22"), (0.52, mix(self.top, "#0a1f46", 0.73)), (1, self.mid)],
            )
        else:
            im = gradient(
                (w, h),
                [
                    (0, self.top),
                    (0.26, mix(self.mid, sky, 0.53)),
                    (0.53, sky),
                    (0.62, mix(sky, self.light, 0.59)),
                    (1, self.mid),
                ],
            )
        b = Brush(im)
        if env in ("room", "table"):
            self.interior(b)
            return im
        if (
            env == "lunar"
            or self.night
            or "stars" in self.p.features
            or self.p.weather == "aurora"
        ):
            for i in range(round(500 * w * h / self.s**2)):
                x, y = r.random(), r.random() * 0.72
                rad = self.s * (r.random() ** 5 * 0.0023 + 0.00026)
                b.oval(x, y, rad / w, rad / h, alpha(self.light, r.randint(32, 221)))
                if i % 24 == 0:
                    b.glow(
                        x, y, 0.012 * self.s / w, 0.012 * self.s / h, "#e8ddff", 0.46
                    )
        if self.p.weather == "aurora":
            # Multiple luminous, folded ribbons. Process in narrow strips.
            for k, tint in enumerate(("#7bffd8", "#7e93ff", "#63edc9")):
                xs = np.linspace(0, 1, w, dtype=np.float32)
                curve = (
                    0.216
                    + 0.064 * k
                    + 0.093 * np.sin(xs * 5 + k * 0.46)
                    + 0.026 * np.cos(17 * xs + 1.5 * k)
                )
                strength = (
                    0.50
                    + 0.32 * np.sin(10 * xs + k)
                    + 0.14 * np.sin(300 * xs)
                    + 0.08 * np.cos(444 * xs)
                )
                for j in range(0, int(h * 0.65), 64):
                    yy = np.arange(j, min(h, j + 64), dtype=np.float32)[:, None] / h
                    gap = curve[None, :] - yy
                    mask = np.exp(-np.abs(gap) * np.where(gap > 0, 12, 95)) * strength
                    mask *= np.clip((0.46 - yy) * 14, 0, 1)
                    im.paste(
                        rgb(tint),
                        (0, j, w, j + len(yy)),
                        Image.fromarray(np.uint8(np.clip(mask * 198, 0, 255))),
                    )
        r = random.Random(self.p.seed + 18741)
        x, y = self.sun
        if env != "lunar" and "sunless" not in self.p.features:
            rad = self.s * (0.049 if self.night else 0.069)
            b.glow(
                x, y, rad * 6 / w, rad * 6 / h, self.light, 0.31 if self.night else 0.47
            )
            b.glow(x, y, rad * 1.6 / w, rad * 1.6 / h, self.light, 0.68)
            b.oval(x, y, rad / w, rad / h, self.light)
            if self.night:
                for i in range(21):
                    a = r.random() * 6.28
                    t = r.random() * 0.80
                    u, v = t * math.cos(a), t * math.sin(a)
                    rr = rad * r.uniform(0.02, 0.16)
                    b.oval(
                        x + rad * u / w,
                        y + rad * v / h,
                        rr / w,
                        rr / h,
                        alpha(self.mid, 22),
                    )
        if env == "lunar":
            self.moonscape(b)
            return im
        if self.p.weather != "aurora":
            for i in range(31 if "clouds" in self.p.features else 14):
                x = r.random()
                y = r.uniform(0.07, 0.46)
                length = r.uniform(0.024, 0.225)
                tint = mix(sky, self.light, r.uniform(0.22, 0.9))
                for j in range(r.randint(3, 8)):
                    dy = r.uniform(-0.013, 0.013)
                    b.oval(
                        x + r.uniform(-length / 2, length / 2),
                        y + dy,
                        r.uniform(0.04, 0.56) * length,
                        r.uniform(0.001, 0.009),
                        alpha(tint, r.randint(10, 33)),
                    )
        if env == "street":
            self.city(b)
        else:
            self.terrain(b)
        if "focus" in self.p.features:
            im = im.filter(ImageFilter.GaussianBlur(self.s * 0.005))
        return im

    def terrain(self, b):
        import numpy as np

        r = random.Random(self.p.seed + 86026)
        w = self.w
        h = self.h
        s = self.s
        env = self.env
        alpine = (
            "alpine" in self.p.features
            or env == "hills"
            or (env == "lake" and (self.cold or self.p.seed % 3 == 0))
        )
        peaks = r.choice([3, 5, 8, 11]) if alpine else r.choice([4, 6, 9])
        tree_line = "pine_count" not in self.p.features and (
            env in ("forest", "hills")
            or (env == "lake" and (self.cold or self.p.seed % 2))
            or "woods" in self.p.features
        )
        relief = r.uniform(0.118, 0.229) if alpine else r.uniform(0.027, 0.089)
        coast = env == "coast"
        horizon = self.horizon
        if alpine:
            from .peaks import valleys

            valleys(b, self, r)
        else:
            for j in range(3):
                y = horizon - 0.174 + 0.075 * j + (0.108 if coast else 0)
                hills = ridge(r, peaks + j * 2, 0.12, octaves=5)
                amp = relief * (0.35 if coast else 1)
                if env == "dunes":
                    amp = 0.056
                    hills = (
                        np.sin(np.linspace(0, 7 + j * 2, len(hills)) + j * 1.7) * 0.78
                        + 0.22 * hills
                    )
                yy = y + amp * hills
                n = len(yy) - 1
                color = mix(self.sky, self.ink, 0.31 + 0.19 * j)
                if env == "dunes":
                    color = mix(self.sky, self.mid, 0.27 + j * 0.23)
                if self.cold:
                    color = mix(color, "#9ab6dc", 0.25)
                b.poly([(i / n, v) for i, v in enumerate(yy)] + [(1, 1), (0, 1)], color)
                if j > 0 and tree_line:
                    for i in range(int(380 * w / s)):
                        x = r.random()
                        z = yy[int(x * n)] + 0.013
                        a = r.uniform(0.011, 0.07) * (0.63 if j == 1 else 1.0)
                        b.poly(
                            [
                                (x - a * 0.148 * s / w, z),
                                (x, z - a * s / h),
                                (x + a * 0.148 * s / w, z),
                            ],
                            mix(color, self.ink, 0.086),
                        )
        if "fog" in self.p.features or env == "forest":
            b.glow(0.52, horizon - 0.056, 1.13, 0.14, self.sky, 0.51)
        if env in ("lake", "coast", "river"):
            self.waterline = horizon + 0.054
            self.water(b)
        else:
            ground = self.snow if self.cold else mix(self.mid, "#436355", 0.59)
            if env == "dunes":
                ground = mix("#e6a668", self.mid, 0.4)
            if env == "hills":
                ground = mix(ground, self.ink, 0.55)
            start = (
                0.52
                if any(a.name == "observatory" for a in self.p.layers)
                else horizon + 0.025
            )
            for j in range(4):
                base = start + j * 0.112
                ys = ridge(r, 7, 0.16, octaves=5) * 0.043 + base
                if j == 0:
                    ys = ys - 0.025
                c = mix(ground, self.ink, 0.063 + j * 0.162)
                b.poly(
                    [(i / (len(ys) - 1), v) for i, v in enumerate(ys)]
                    + [(1, 1), (0, 1)],
                    c,
                )
            for i in range(1900):
                x = r.random()
                y = r.uniform(start + 0.063, 1)
                length = r.uniform(0.0005, 0.015) * (y - 0.31)
                c = mix(self.light, ground, r.random() * 0.6 + 0.32)
                b.line(
                    [(x, y), (x + length * 0.48, y - length)],
                    alpha(c, r.randrange(17, 81)),
                    0.0016,
                )
        if tree_line and env != "hills":
            for i in range(68):
                x = r.random()
                y = (self.waterline or horizon + 0.078) - r.random() * 0.058
                a = r.uniform(0.053, 0.21) * (0.76 + abs(0.5 - x))
                c = mix(self.ink, self.mid, r.uniform(0.12, 0.43))
                conifer(
                    b.frame(
                        x - a * 0.21 * s / w, y - a * s / h, a * 0.42 * s / w, a * s / h
                    ),
                    r,
                    c,
                    self.cold,
                    False,
                )
        if env == "forest":
            for a in self.p.layers:
                if a.y > 0.663 or a.name not in (
                    "observatory",
                    "house",
                    "castle",
                    "tower",
                    "cabin",
                ):
                    continue
                rad = 0.94 * a.size * s / w
                pts = [
                    (a.x - rad * 1.6, a.y + 0.197),
                    (a.x - rad * 0.86, a.y + 0.027),
                    (a.x - rad * 0.49, a.y - 0.014),
                    (a.x + rad * 0.48, a.y - 0.028),
                    (a.x + rad * 0.97, a.y + 0.05),
                    (a.x + rad * 1.34, a.y + 0.211),
                ]
                b.poly(pts, mix(self.ink, self.mid, 0.43))
                for i in range(41):
                    x = a.x + r.uniform(-1.43, 1.43) * rad
                    z = a.y + r.uniform(0.134, 0.266)
                    t = min(0.162, r.uniform(0.055, 0.185))
                    conifer(
                        b.frame(
                            x - t * 0.25 * s / w,
                            z - t * s / h,
                            t * 0.53 * s / w,
                            t * s / h,
                        ),
                        r,
                        mix(self.ink, self.mid, r.uniform(0.02, 0.47)),
                        self.cold,
                        False,
                    )
        if self.waterline:
            for a in self.p.layers:
                if a.name in (
                    "boat",
                    "sailboat",
                    "bridge",
                    "balloon",
                    "moon",
                    "sun",
                    "planet",
                    "bird",
                ):
                    continue
                if a.y < self.waterline - 0.074:
                    continue
                width = a.size * 0.81 * s / w + 0.031
                self.bank(b, a.x, a.y, width)
        if env == "hills":
            for a in self.p.layers:
                if a.name not in ("hiker", "person"):
                    continue
                x = a.x
                y = a.y
                b.poly(
                    [
                        (0, y + 0.092),
                        (x - 0.127, y + 0.026),
                        (x - 0.027, y - 0.008),
                        (x + 0.093, y - 0.011),
                        (x + 0.138, y + 0.077),
                        (x + 0.11, y + 0.21),
                        (0, 1),
                    ],
                    mix(self.ink, self.mid, 0.13),
                )
                b.line(
                    [
                        (0, y + 0.095),
                        (x - 0.13, y + 0.031),
                        (x - 0.04, y - 0.004),
                        (x + 0.091, y - 0.011),
                    ],
                    mix(self.light, self.mid, 0.52),
                    0.009,
                )

    def water(self, b):
        import numpy as np
        from PIL import Image

        w, h = self.w, self.h
        r = self.rng
        j = max(1, int(h * self.waterline))
        sy = h - j
        # Vertical reflections with a wave field. Sample only rows above shore.
        waves = np.random.default_rng(self.p.seed + 29)
        source = np.asarray(b.im)
        base = gradient(
            (w, sy),
            [
                (0, mix(self.sky, self.light, 0.22)),
                (0.53, mix(self.mid, self.ink, 0.29)),
                (1, self.ink),
            ],
        )
        if self.cold:
            base = gradient(
                (w, sy),
                [
                    (0, mix(self.snow, self.sky, 0.3)),
                    (1, mix(self.snow, self.mid, 0.63)),
                ],
            )
        for y in range(0, sy, 48):
            ys = np.arange(y, min(sy, y + 48))[:, None]
            depth = ys / max(sy, 1)
            xs = np.arange(w)[None, :]
            offset = waves.normal(
                0, (0.0023 + 0.008 * depth) * self.s, size=(len(ys), 1)
            )
            rows = (
                (
                    j
                    - 1
                    - ys * 0.76
                    + offset
                    + np.sin(xs * (18 / w) + ys * 0.48) * depth * 0.014 * h
                )
                .astype("int32")
                .clip(0, j - 1)
            )
            strip = Image.fromarray(source[rows, xs])
            piece = base.crop((0, y, w, y + len(ys)))
            b.im.paste(
                Image.blend(piece, strip, 0.25 if self.cold else 0.59), (0, j + y)
            )
        for i in range(2050):
            x = r.random()
            y = r.random()
            z = self.waterline + (1 - self.waterline) * y
            width = r.uniform(0.001, 0.02) * (0.51 + y)
            c = self.light if abs(x - self.sun[0]) < 0.034 + 0.093 * y else self.sky
            b.line(
                [(x, z), (x + width, z)],
                alpha(c, r.randint(16, 123 if c == self.light else 64)),
                r.uniform(0.0007, 0.0024),
            )
        if self.cold:
            for i in range(14):
                x = r.random()
                y = r.uniform(0.692, 0.962)
                points = [(x, y)]
                for _ in range(5):
                    points.append(
                        (
                            points[-1][0] + r.uniform(-0.072, 0.043),
                            points[-1][1] + r.uniform(-0.01, 0.028),
                        )
                    )
                b.line(points, alpha(self.light, 99), 0.0014)
        if self.env == "river":
            for k in (0, 1):
                b.poly(
                    [
                        (k, self.waterline - 0.008),
                        (0.5 + (k - 0.5) * 0.32, self.waterline - 0.008),
                        (0.5 + (k - 0.5) * 0.53, 0.766),
                        (k, 1.07),
                    ],
                    mix(self.mid, self.ink, 0.41),
                )

    def bank(self, b, x, y, width):
        r = self.rng
        if "rock" in self.p.features:
            side = 0 if x < 0.5 else 1
            base = mix(self.mid, self.ink, 0.71)
            b.poly(
                [
                    (side, y - 0.108),
                    (x, y - 0.051),
                    (x + (-1 if side else 1) * width * 0.59, y + 0.02),
                    (x + 0.016, y + 0.178),
                    (side, y + 0.23),
                ],
                base,
            )
            for i in range(22):
                dx = (side - x) * r.random()
                a = y - 0.014 + r.uniform(-0.041, 0.051)
                b.poly(
                    [
                        (x + dx, a),
                        (x + dx + 0.046, a + 0.046),
                        (x + dx + 0.033, a + 0.16),
                    ],
                    mix(base, self.mid, r.random() * 0.48),
                )
        color = self.snow if self.cold else mix(self.mid, self.ink, 0.59)
        dark = mix(self.ink, color, 0.22)
        pts = [
            (x - width, y + 0.037),
            (x - width * 0.71, y - 0.018),
            (x - width * 0.13, y - 0.062),
            (x + width * 0.57, y - 0.045),
            (x + width, y + 0.039),
        ]
        b.poly(pts, dark)
        b.poly(
            [(x - width * 0.89, y + 0.016), *pts[1:4], (x + width * 0.87, y + 0.014)],
            color,
        )
        for i in range(36):
            u = x + width * r.uniform(-0.94, 0.97)
            v = y + r.uniform(0.003, 0.051)
            size = r.uniform(0.004, 0.029)
            rock = mix(self.mid, dark, r.random())
            b.poly(
                [
                    (u - size, v),
                    (u - size * 0.34, v - size * 0.8),
                    (u + size * 0.81, v - size * 0.73),
                    (u + size, v),
                    (u, v + size * 0.19),
                ],
                rock,
            )
            b.line(
                [(u - size * 0.33, v - size * 0.8), (u + size * 0.78, v - size * 0.73)],
                self.snow if self.cold else mix(rock, self.light, 0.32),
                0.0025,
            )

    def interior(self, b):
        r = self.rng
        wall = mix("#24606a" if self.night else "#9a5855", self.ink, 0.49)
        b.rect(0, 0, 1, 1, wall)
        for i in range(25):
            x = i / 24
            b.line([(x, 0), (x, 0.74)], alpha(self.light, 14), 0.002)
            b.line([(x + 0.002, 0), (x + 0.002, 0.74)], alpha(self.ink, 58), 0.003)
        horizon = 0.703
        b.rect(0, 0.587, 1, 0.696, mix(wall, self.ink, 0.34))
        for y in (0.057, 0.584, 0.592, 0.687, 0.697):
            b.line([(0, y), (1, y)], mix(wall, self.light, 0.21), 0.004)
        if self.env == "table":
            horizon = 0.625
            b.glow(0.52, 0.46, 0.66, 0.72, self.sky, 0.28)
        b.rect(0, horizon, 1, 1, mix(self.wood, self.ink, 0.27))
        for i in range(-10, 11):
            x = 0.48 + i * 0.137
            dest = 0.48 + i * 0.313
            b.line([(x, horizon), (dest, 1)], alpha(self.ink, 116), 0.003)
            b.line(
                [(x + 0.002, horizon), (dest + 0.005, 1)], alpha(self.sky, 61), 0.002
            )
        for j in range(670):
            x = r.random()
            y = r.uniform(horizon, 1)
            t = r.uniform(0.013, 0.079)
            b.line(
                [(x, y), (x + t * (x - 0.48), y + 0.21 * t)],
                alpha(self.light, r.randint(5, 30)),
                0.0016,
            )
        for a in self.p.layers:
            if a.name == "window":
                b.glow(a.x, a.y - 0.22, 0.39, 0.56, self.sky, 0.31)
                b.poly(
                    [
                        (a.x - 0.14, horizon),
                        (a.x + 0.13, horizon),
                        (a.x + 0.41, 1),
                        (a.x - 0.072, 1),
                    ],
                    alpha(self.sky, 35),
                )
            if a.name in ("candle", "lamp"):
                y = a.y - a.size * self.s / self.h * 0.78
                b.glow(
                    a.x,
                    y,
                    0.54 * self.s / self.w,
                    0.65 * self.s / self.h,
                    "#ffbe63",
                    0.58,
                )
                b.glow(
                    a.x,
                    a.y,
                    0.43 * self.s / self.w,
                    0.18 * self.s / self.h,
                    "#ffae43",
                    0.53,
                )
        if self.env == "room":
            b.oval(
                0.49,
                0.885,
                0.414,
                0.088,
                mix("#db6b4c", self.ink, 0.32),
                mix(self.light, self.mid, 0.54),
                0.005,
            )
            b.oval(
                0.49, 0.885, 0.371, 0.073, None, mix(self.light, self.mid, 0.67), 0.003
            )
            for i in range(22):
                x = 0.15 + 0.032 * i
                b.poly(
                    [(x - 0.009, 0.883), (x, 0.864), (x + 0.009, 0.883), (x, 0.9)],
                    alpha(self.light, 88),
                )

    def city(self, b):
        r = self.rng
        for j in range(3):
            x = -0.04
            while x < 1:
                width = r.uniform(0.035, 0.128)
                y = r.uniform(0.2, 0.48) + j * 0.086
                color = mix(self.sky, self.ink, 0.56 + j * 0.17)
                b.rect(x, y, x + width, 0.827, color)
                b.rect(x + 0.16 * width, y - 0.017, x + width * 0.91, y + 0.009, color)
                if r.random() < 0.54:
                    b.line(
                        [
                            (x + 0.59 * width, y),
                            (x + 0.59 * width, y - r.uniform(0.02, 0.117)),
                        ],
                        color,
                        0.0026,
                    )
                for k in range(4):
                    for row in range(10):
                        if r.random() < 0.52:
                            u = x + (0.097 + k * 0.221) * width
                            v = y + 0.026 + 0.033 * row
                            b.rect(
                                u,
                                v,
                                u + width * 0.112,
                                v + 0.011,
                                alpha(self.light, r.randint(44, 168)),
                            )
                x += width * r.uniform(0.75, 1.02)
        b.rect(0, 0.76, 1, 1, mix(self.ink, self.mid, 0.24))
        for j in range(12):
            x = j / 11
            b.line(
                [(x, 0.76), (0.52 + (x - 0.52) * 2.1, 1)], alpha(self.sky, 62), 0.0014
            )
        for y in (0.769, 0.788, 0.818, 0.864, 0.927):
            b.line([(0, y), (1, y)], alpha(self.sky, 80), 0.0024)
        for i in range(455):
            x = r.random()
            y = r.uniform(0.76, 1)
            c = self.light if i % 4 == 0 else self.sky
            b.line(
                [(x, y), (x + r.uniform(0.001, 0.068), y)],
                alpha(c, r.randint(5, 69)),
                0.0014,
            )
        b.path(
            [(-0.03, 0.057), (0.23, 0.24), (0.64, 0.13), (1.05, 0.05)], self.ink, 0.0042
        )
        for x, y in (
            (0.09, 0.107),
            (0.238, 0.138),
            (0.374, 0.145),
            (0.525, 0.13),
            (0.67, 0.115),
            (0.82, 0.09),
            (0.962, 0.066),
        ):
            b.line([(x, y - 0.005), (x, y + 0.025)], self.ink, 0.0035)
            b.glow(x, y + 0.027, 0.045, 0.08, self.light, 0.46)
            b.oval(x, y + 0.025, 0.0039, 0.0085, self.light)

    def moonscape(self, b):
        r = self.rng
        x, y = self.sun
        if not any(a.name == "planet" for a in self.p.layers):
            rad = 0.107
            b.glow(
                x, y, 0.23 * self.s / self.w, 0.23 * self.s / self.h, "#4fb8ff", 0.52
            )
            b.oval(
                x,
                y,
                rad * self.s / self.w,
                rad * self.s / self.h,
                "#4d96e4",
                "#b5f7fc",
                0.004,
            )
            for j in range(42):
                a = r.uniform(-0.86, 0.86)
                dx = math.sqrt(0.91 - a * a)
                u = r.uniform(-0.67, 0.67) * dx
                b.oval(
                    x + u * rad * self.s / self.w,
                    y + a * rad * self.s / self.h,
                    r.uniform(0.055, 0.32) * dx * rad * self.s / self.w,
                    0.006 * self.s / self.h,
                    alpha("#d7fff1", r.randint(66, 201)),
                )
            b.oval(
                x + 0.045 * self.s / self.w,
                y + 0.038 * self.s / self.h,
                rad * 0.94 * self.s / self.w,
                rad * 0.94 * self.s / self.h,
                alpha(self.ink, 168),
            )
        for j in range(3):
            pts = ridge(r, 9, 0.29, octaves=6) * 0.057 + 0.49 + j * 0.074
            c = mix("#aaa6ac", self.mid, 0.72 - j * 0.21)
            b.poly(
                [(i / (len(pts) - 1), v) for i, v in enumerate(pts)] + [(1, 1), (0, 1)],
                c,
            )
        for i in range(380):
            y = r.uniform(0.644, 1)
            x = r.random()
            rad = (y - 0.55) * r.random() ** 3 * 0.114 + 0.002
            b.oval(x, y, rad, rad * 0.27, alpha(self.ink, 82))
            b.arc(x, y, rad, rad * 0.27, 0, 167, alpha(self.light, 164), 0.002)

    def finish(self, im):
        from PIL import Image, ImageFilter
        import numpy as np

        b = Brush(im)
        w, h = self.w, self.h
        s = self.s
        r = random.Random(95571 + self.p.seed)
        if (
            "pine_count" not in self.p.features
            and (self.env == "forest" or "woods" in self.p.features)
            and not any(
                l.name in ("pine", "tree") and l.x < 0.19 for l in self.p.layers
            )
        ):
            if self.waterline:
                for x in (0, 1):
                    b.oval(x, 1.081, 0.19, 0.167, self.snow if self.cold else self.ink)
                    b.oval(
                        x,
                        1.069,
                        0.113,
                        0.163,
                        (
                            mix(self.ink, self.snow, 0.66)
                            if self.cold
                            else mix(self.ink, self.mid, 0.19)
                        ),
                    )
            for x in (-0.023, 0.019, 0.976, 1.034):
                a = r.uniform(0.38, 0.86)
                conifer(
                    b.frame(
                        x - a * 0.21 * s / w,
                        0.961 - a * s / h,
                        a * 0.42 * s / w,
                        a * s / h,
                    ),
                    r,
                    mix(self.ink, "#16444c", 0.24),
                    self.cold,
                )
        if self.env in ("forest", "hills", "meadow"):
            color = mix(self.ink, self.mid, 0.17)
            for j in range(1020):
                x = r.random()
                y = 1 - r.random() * (0.034 + 0.142 * abs(x - 0.5))
                length = r.uniform(0.006, 0.096) * (0.64 + abs(x - 0.5))
                c = mix(color, self.sky, r.random() * 0.29)
                b.poly(
                    [
                        (x - 0.003, y + 0.033),
                        (x + r.uniform(-0.023, 0.016), y - length),
                        (x + 0.003, y + 0.043),
                    ],
                    c,
                )
                if self.cold or (j % 12 == 0 and self.env == "meadow"):
                    b.oval(
                        x,
                        y - length * 0.91,
                        0.003,
                        0.004,
                        self.snow if self.cold else self.light,
                    )
        if self.p.weather in ("rain", "snow") and self.env not in (
            "table",
            "room",
            "lunar",
        ):
            for i in range(int(711 * w * h / (s * s))):
                x = r.random()
                y = r.random()
                tint = alpha("#ecf7ff", r.randint(40, 203))
                if self.p.weather == "snow":
                    rad = s * (0.00053 + 0.0036 * r.random() ** 3)
                    b.oval(x, y, rad / w, rad / h, tint)
                else:
                    t = r.uniform(0.004, 0.033)
                    b.line(
                        [(x, y), (x - t * 0.24 * s / w, y + t * s / h)], tint, 0.00091
                    )
        if "watercolor" in self.p.features:
            im = im.filter(ImageFilter.SMOOTH_MORE)
        # Reproducible fine grain, lens shading. Limit live scratch space on mobile.
        gen = np.random.default_rng(self.p.seed + 18741)
        edge = (np.linspace(-1, 1, w, dtype=np.float32) ** 2)[None, :]
        for j in range(0, h, 64):
            box = 0, j, w, min(h, j + 64)
            arr = np.array(im.crop(box), np.float32)
            ys = (np.arange(j, box[3], dtype=np.float32) * 2 / h - 1) ** 2
            arr *= 1 - 0.096 * (ys[:, None] + edge)[:, :, None]
            grain = gen.standard_normal(arr.shape[:2], dtype=np.float32)
            arr += grain[:, :, None] * (
                5.7 if "watercolor" in self.p.features else 2.26
            )
            im.paste(Image.fromarray(arr.clip(0, 255).astype("uint8")), box)
        return im
