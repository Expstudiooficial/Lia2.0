"""Eroded ridge profiles, lit rock faces and broken snow fields.

The same coordinate functions are sampled at the requested resolution. Rows are
shaded in small strips so a QHD poster does not require full floating point buffers.
"""

from .brush import mix, rgb, alpha


def _profile(r, x, roughness, detail, amp=0.1):
    import numpy as np

    y = np.zeros_like(x)
    for i in range(detail):
        step = 2**i
        n = 5 * step + 1
        knots = np.array([r.uniform(-1, 1) for _ in range(n)], dtype="f")
        y += amp * np.interp(x, np.linspace(0, 1, n), knots)
        amp *= roughness
    return y


def shade(b, w, r, level, style):
    from PIL import Image
    import numpy as np

    width, height = w.w, w.h
    x = np.linspace(0, 1, width, dtype="f")
    skyrise = (w.horizon - 0.127) + level * 0.073
    # Glacial spires, broad shoulders, a cirque or a massif at one side.
    anchors = [r.uniform(0.124, 0.92) for _ in range(r.randint(2, 5))]
    if level == 0:
        anchors[0] = 0.31 if w.sun[0] > 0.52 else 0.707
    if style == 2:
        anchors = [r.uniform(0.0, 0.187), r.uniform(0.807, 1.0)]
    if style == 3:
        anchors = [r.uniform(0.09, 0.43)] if level == 0 else anchors
    y = np.full(width, skyrise + 0.056, dtype="f")
    for a in anchors:
        rise = r.uniform(0.111, 0.293) if level == 0 else r.uniform(0.048, 0.192)
        slope = r.uniform(0.79, 1.56) if style == 0 else r.uniform(0.35, 0.91)
        shape = np.abs(x - a) ** (1.33 if style == 1 else 0.94)
        y = np.minimum(y, skyrise - rise + slope * shape)
    rough = _profile(r, x, 0.595, 10, 0.041)
    y += rough
    y = np.clip(y, 0.034, 0.93)
    # Large facets are constrained by the ridge. Smaller tilted channels and
    # strata travel downhill with perspective and independently vary by layer.
    coarse = _profile(r, x, 0.68, 9, 0.86)
    strata = _profile(r, x, 0.75, 9, 0.41)
    dy = np.gradient(y) * width
    win = max(3, min(29, width // 72)) | 1
    slopes = np.convolve(dy, np.ones(win, dtype="f") / win, mode="same")
    light = -1 if w.sun[0] > 0.5 else 1
    snowline = r.uniform(0.031, 0.111) + skyrise - 0.173 - (0.078 if w.cold else 0)
    sky = mix(w.sky, w.light, 0.24 if not w.night else 0.1)
    warm = np.array(mix(w.mid, sky, 0.56 - 0.166 * level), "f")
    cool = np.array(mix(w.ink, w.mid, 0.668 - 0.221 * level), "f")
    if w.night:
        warm = np.array(mix(w.ink, w.sky, 0.605 - 0.124 * level), "f")
    ice = np.array(mix(w.snow, sky, 0.43), "f")
    blue = np.array(mix(w.ink, w.snow, 0.66 - 0.118 * level), "f")
    start = max(0, int(y.min() * height) - 1)
    end = min(height, int(max(y.max() + 0.078, w.horizon + 0.05) * height))
    bottom = mix(w.mid, w.ink, 0.364 + level * 0.188)
    for j in range(start, end, 40):
        ys = np.arange(j, min(end, j + 40), dtype="f")[:, None] / height
        depth = ys - y
        drift = (0.253 + level * 0.077) * depth + 0.022 * coarse * np.sin(depth * 13)
        u = ((x + drift) * width).astype("i") % width
        v = ((x - depth * 0.51) * width).astype("i") % width
        base = coarse[u] * 0.52 + strata[v] * 0.7
        # Angle-dependent albedo and a cool evening shadow on snow.
        lit = (0.52 + (0.45 * slopes[u] + base * 0.41) * light).clip(0, 1)
        striation = (
            0.80
            + 0.108 * np.sin(base * 4.0 + depth * 31)
            + 0.032 * np.cos(base * 39 + depth * 69)
        )
        snow = (
            (snowline - ys + 0.054 * base + 0.009 * strata[u] - 0.038 * abs(slopes[v]))
            * 145
            + 0.3
        ).clip(0, 1)
        if level >= 2:
            snow *= 0.08
        air = ((ys - skyrise + 0.072) * 4.01).clip(0, 0.84)
        colors = []
        for k in range(3):
            rock = (cool[k] + lit * (warm[k] - cool[k])) * striation
            frozen = blue[k] + lit * (ice[k] - blue[k])
            pigment = rock + snow * (frozen - rock)
            colors.append(pigment + air * (bottom[k] - pigment))
        tile = Image.fromarray(np.uint8(np.clip(np.dstack(colors), 0, 255)))
        mask = Image.fromarray(np.uint8(np.clip((depth * height + 0.5) * 255, 0, 255)))
        b.im.paste(tile, (0, j), mask)
    if end < height:
        b.rect(0, end / height, 1, 1, bottom)
    return y


def valleys(b, w, r):
    style = w.p.seed % 4
    for j in range(3):
        trace = shade(b, w, r, j, style)
        if j == 2 and "pine_count" not in w.p.features and style != 0:
            # Tiny near silhouettes give scale without filling every valley.
            for i in range(int(275 * w.w / w.s)):
                x = r.random()
                if abs(x - 0.5) < 0.2 and style == 2:
                    continue
                y = trace[int(x * (len(trace) - 1))] + 0.014
                height = r.uniform(0.017, 0.065) * (0.32 + abs(x - 0.5))
                d = height * 0.164 * w.s / w.w
                b.poly(
                    [(x - d, y), (x, y - height * w.s / w.h), (x + d, y)],
                    mix(w.ink, w.mid, 0.206),
                )
