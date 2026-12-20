"""Small vector drawing vocabulary shared by Prism's procedural generators."""

import math
from functools import lru_cache


@lru_cache(maxsize=256)
def _hex(s):
    from PIL import ImageColor

    return ImageColor.getrgb(s)


def rgb(c):
    return _hex(c) if isinstance(c, str) else c


def mix(a, b, t=0.5):
    u, v = rgb(a), rgb(b)
    t = min(1.0, max(0.0, t))
    return tuple(round(i + (j - i) * t) for i, j in zip(u[:3], v[:3]))


def alpha(c, v):
    return rgb(c)[:3] + (max(0, min(255, round(v))),)


def bezier(points, n=24):
    """Piecewise cubic Bézier. Initial point followed by control triples."""
    result = [points[0]]
    for i in range(1, len(points), 3):
        (x, y), (a, b), (c, d), (e, f) = points[i - 1 : i + 3]
        for j in range(1, n + 1):
            t = j / n
            u = 1 - t
            result.append(
                (
                    u**3 * x + 3 * t * u * (u * a + t * c) + t**3 * e,
                    u**3 * y + 3 * t * u * (u * b + t * d) + t**3 * f,
                )
            )
    return result


def gradient(size, stops, mode="RGB"):
    """Build only a one-column ramp before broadcasting across the canvas."""
    from PIL import Image

    stops = [(y, rgb(c)) for y, c in stops]
    w, h = size
    ramp = Image.new("RGB", (1, h))
    j = 1
    colors = []
    for i in range(h):
        y = i / max(1, h - 1)
        while j < len(stops) - 1 and y > stops[j][0]:
            j += 1
        a, b = stops[j - 1], stops[j]
        colors.append(mix(a[1], b[1], (y - a[0]) / max(0.00001, b[0] - a[0])))
    ramp.putdata(colors)
    return ramp.resize((w, h), Image.Resampling.NEAREST).convert(mode)


def glow(im, x, y, radius, c, strength=0.5, ry=None):
    """Soft elliptical light with a finite extent. Allocate just the affected tile."""
    from PIL import Image
    import numpy as np

    radius = max(1.0, radius)
    ry = max(1.0, ry or radius)
    x0 = max(0, int(x - radius))
    y0 = max(0, int(y - ry))
    x1 = min(im.width, math.ceil(x + radius))
    y1 = min(im.height, math.ceil(y + ry))
    if x0 >= x1 or y0 >= y1:
        return
    dx = ((np.arange(x0, x1, dtype=np.float32) - x) / radius) ** 2
    dy = ((np.arange(y0, y1, dtype=np.float32) - y) / ry) ** 2
    falloff = np.maximum(0, 1 - (dx[None, :] + dy[:, None]))
    mask = Image.fromarray(np.uint8(falloff**3 * min(255, max(0, 255 * strength))))
    color = rgb(c)[:3]
    if im.mode == "RGBA":
        layer = Image.new("RGBA", mask.size, color)
        layer.putalpha(mask)
        im.alpha_composite(layer, (x0, y0))
    else:
        im.paste(color, (x0, y0, x1, y1), mask)


class Brush:
    """Map a local unit square to any rectangle in the destination."""

    def __init__(self, im, x=0, y=0, w=None, h=None):
        from PIL import ImageDraw

        self.im = im
        self.d = ImageDraw.Draw(im, "RGBA")
        self.x = x
        self.y = y
        self.w = w or im.width
        self.h = h or im.height
        self.unit = min(abs(self.w), abs(self.h))

    def point(self, x, y):
        return round(self.x + self.w * x), round(self.y + self.h * y)

    def frame(self, x, y, w, h):
        return Brush(
            self.im, self.x + x * self.w, self.y + y * self.h, w * self.w, h * self.h
        )

    def pen(self, t):
        return max(1, round(self.unit * t))

    def box(self, x, y, a, b):
        x, y = self.point(x, y)
        a, b = self.point(a, b)
        return min(x, a), min(y, b), max(x, a), max(y, b)

    def rect(self, x, y, a, b, c, r=0, edge=None, t=0.01):
        bounds = self.box(x, y, a, b)
        if r:
            self.d.rounded_rectangle(
                bounds, self.pen(r), fill=c, outline=edge, width=self.pen(t)
            )
        else:
            self.d.rectangle(bounds, fill=c, outline=edge, width=self.pen(t))

    def oval(self, x, y, rx, ry, c, edge=None, t=0.01):
        self.d.ellipse(
            self.box(x - rx, y - ry, x + rx, y + ry),
            fill=c,
            outline=edge,
            width=self.pen(t),
        )

    def poly(self, pts, c):
        self.d.polygon([self.point(*p) for p in pts], fill=c)

    def line(self, pts, c, t=0.008, rounded=False):
        pts = [self.point(*p) for p in pts]
        w = self.pen(t)
        self.d.line(pts, fill=c, width=w, joint="curve")
        if rounded:
            r = w / 2
            for x, y in (pts[0], pts[-1]):
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=c)

    def path(self, pts, c, t=0):
        points = bezier(pts, max(8, min(56, round(self.unit * 0.15))))
        if t:
            self.line(points, c, t, True)
        else:
            self.poly(points, c)

    def glow(self, x, y, rx, ry, c, strength):
        glow(
            self.im, *self.point(x, y), abs(self.w) * rx, c, strength, abs(self.h) * ry
        )

    def arc(self, x, y, rx, ry, a, b, c, t=0.01):
        self.d.arc(
            self.box(x - rx, y - ry, x + rx, y + ry), a, b, fill=c, width=self.pen(t)
        )

    def wheel(self, x, y, rx, ry, n, offset=0):
        return [
            (
                x + rx * math.cos(2 * math.pi * i / n + offset),
                y + ry * math.sin(2 * math.pi * i / n + offset),
            )
            for i in range(n)
        ]
