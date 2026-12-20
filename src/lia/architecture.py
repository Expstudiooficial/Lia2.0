"""Architectural parts. Facades and ornaments are generated in local coordinates."""

import math
from .brush import mix, alpha


def window(b, warm, trim, ink, cross=True):
    b.rect(-0.046, -0.06, 1.046, 1.07, trim, 0.054)
    b.rect(0.013, 0.01, 0.987, 0.978, ink)
    b.rect(0.076, 0.056, 0.934, 0.937, warm)
    b.poly(
        [(0.076, 0.056), (0.933, 0.056), (0.933, 0.27), (0.076, 0.7)],
        mix(warm, "#fff5c3", 0.26),
    )
    if cross:
        b.line([(0.5, 0), (0.5, 1)], trim, 0.076)
        b.line([(0, 0.51), (1, 0.51)], trim, 0.066)
    b.rect(-0.13, 0.97, 1.13, 1.13, mix(ink, trim, 0.59))
    if warm != ink:
        b.glow(0.5, 0.51, 1.52, 1.37, warm, 0.237)


def masonry(b, r, wall, mat, n=12):
    if mat in ("brick", "stone", "marble"):
        for j in range(n):
            x = -0.048 * (j % 2)
            while x < 0.999:
                u = min(1.0, x + (r.uniform(0.083, 0.24) if mat != "brick" else 0.152))
                b.rect(
                    max(0, x + 0.004),
                    j / n + 0.004,
                    u,
                    (j + 1) / n - 0.006,
                    mix(
                        wall, r.choice(["#201b2b", "#f1ceb2"]), r.uniform(0.016, 0.193)
                    ),
                    0.006,
                )
                x = u
    else:
        for i in range(1, n):
            v = i / n
            b.line([(0, v), (1, v)], mix(wall, "#1b111e", 0.324), 0.009)
            b.line([(0, v + 0.011), (1, v + 0.011)], mix(wall, "#ffe7bb", 0.14), 0.006)
            if r.random() < 0.54:
                x = r.random()
                b.oval(x, v + 0.04, 0.023, 0.009, mix(wall, "#20142c", 0.265))


def home(b, l, r, w, c):
    barn = l.name == "barn"
    wall = c or (
        "#bc4343"
        if barn
        else (
            "#9a593f"
            if l.name == "cabin"
            else r.choice(["#e2b985", "#aca6a5", "#c07765", "#b8b893", "#889dad"])
        )
    )
    if l.material in ("stone", "marble", "brick") and not c:
        wall = "#b86851" if l.material == "brick" else "#ab9f97"
    wall = mix(wall, w.mid, 0.18)
    dark = mix(wall, w.ink, 0.57)
    ink = w.ink
    trim = mix(ink, wall, 0.34)
    beam = mix(w.light, wall, 0.12)
    light = (
        "#ffca67"
        if w.night or "lights" in w.p.features or l.name == "cabin"
        else mix(w.sky, w.light, 0.6)
    )
    roof = mix(w.mid, ink, 0.61)
    front = 0.65 if not barn else 0.694
    top = 0.117
    floor = 0.973
    if not barn:
        b.rect(0.635, 0.05, 0.721, 0.425, dark)
        b.rect(0.635, 0.05, 0.665, 0.361, wall)
        b.rect(0.616, 0.043, 0.735, 0.092, trim)
        for i in range(4):
            b.line(
                [(0.636, 0.106 + i * 0.039), (0.721, 0.106 + i * 0.039)], trim, 0.005
            )
    b.poly([(0.041, 0.47), (0.35, top), (front, 0.47), (front, 1), (0.041, 1)], wall)
    b.poly([(front, 0.47), (0.946, 0.421), (0.946, 0.898), (front, 1)], dark)
    masonry(b.frame(0.041, 0.476, front - 0.041, 0.51), r, wall, l.material, 10)
    if barn:
        for i in range(12):
            x = 0.059 + i * 0.052
            b.line([(x, 0.48), (x, 0.986)], trim, 0.005)
        b.rect(0.196, 0.547, 0.511, 0.99, trim, 0.008, beam, 0.012)
        for x in (0.202, 0.355):
            b.rect(x, 0.568, x + 0.143, 0.982, dark)
            b.line(
                [(x, 0.569), (x + 0.142, 0.982), (x, 0.982), (x + 0.142, 0.569)],
                beam,
                0.014,
            )
        b.line([(0.055, 0.514), (0.677, 0.514)], beam, 0.023)
    else:
        x = 0.282
        b.rect(x, 0.551, x + 0.151, 0.996, trim)
        b.rect(x + 0.014, 0.566, x + 0.135, 0.975, mix(trim, wall, 0.33))
        b.rect(x + 0.038, 0.605, x + 0.115, 0.754, light)
        b.oval(x + 0.121, 0.819, 0.007, 0.012, beam)
        for x in (0.097, 0.475):
            window(b.frame(x, 0.594, 0.116, 0.186), light, trim, ink)
    for i in range(7):
        y = 0.51 + 0.064 * i
        b.line([(front, y), (0.946, y - 0.07)], mix(ink, dark, 0.43), 0.006)
    for x in (0.687, 0.818):
        window(b.frame(x, 0.55 if x < 0.75 else 0.518, 0.086, 0.173), light, trim, ink)
    b.poly(
        [(0.349, top), (0.71, top - 0.041), (0.996, 0.431), (front + 0.037, 0.503)],
        roof,
    )
    for i in range(1, 11):
        x = 0.35 + 0.033 * i
        b.line(
            [(x, top - 0.004 * i), (front + 0.035 + 0.029 * i, 0.502 - 0.0068 * i)],
            mix(roof, w.mid, 0.47),
            0.006,
        )
    b.line([(0.008, 0.5), (0.347, 0.097), (front + 0.043, 0.507)], ink, 0.071)
    b.line(
        [(0.008, 0.47), (0.347, 0.078), (front + 0.043, 0.468)],
        w.snow if w.cold else mix(w.light, roof, 0.45),
        0.026,
    )
    b.line([(front + 0.042, 0.496), (0.984, 0.429)], ink, 0.034)
    if w.cold:
        b.poly(
            [(0.345, 0.08), (0.699, 0.045), (0.996, 0.408), (0.693, 0.472)],
            mix(w.snow, roof, 0.27),
        )
        for i in range(18):
            x = 0.69 + 0.016 * i
            b.oval(x, 0.457 - 0.0038 * i, 0.017, r.uniform(0.008, 0.034), w.snow)
    b.oval(0.35, 0.351, 0.059, 0.079, trim)
    b.oval(0.35, 0.351, 0.042, 0.058, light)
    b.line([(0.35, 0.298), (0.35, 0.412)], trim, 0.009)
    b.line([(0.303, 0.349), (0.397, 0.349)], trim, 0.008)
    b.line([(0.047, floor), (0.661, floor)], trim, 0.024)


def spire(b, w, c, r, clock=False):
    ink = w.ink
    warm = "#ffd994"
    b.poly([(0.14, 0.37), (0.86, 0.37), (0.91, 1), (0.095, 1)], c)
    b.poly([(0.604, 0.37), (0.86, 0.37), (0.91, 1), (0.61, 1)], mix(c, ink, 0.33))
    b.poly([(0.04, 0.375), (0.5, 0.04), (0.96, 0.375)], ink)
    b.poly([(0.04, 0.373), (0.497, 0.039), (0.451, 0.373)], mix(ink, w.mid, 0.43))
    b.line([(0.5, 0.02), (0.5, 0.08)], ink, 0.022)
    b.oval(0.5, 0.025, 0.039, 0.017, warm)
    b.rect(0.079, 0.363, 0.921, 0.392, mix(c, ink, 0.58))
    if clock:
        b.oval(0.50, 0.518, 0.273, 0.115, warm, ink, 0.033)
        for i in range(12):
            a = i * math.pi / 6.0
            b.line(
                [
                    (0.5 + 0.18 * math.sin(a), 0.518 + 0.078 * math.cos(a)),
                    (0.5 + 0.222 * math.sin(a), 0.518 + 0.095 * math.cos(a)),
                ],
                ink,
                0.014,
            )
        b.line([(0.383, 0.49), (0.5, 0.518), (0.571, 0.458)], ink, 0.024)
        b.glow(0.5, 0.518, 0.63, 0.24, warm, 0.19)
    for i in range(2 if clock else 4):
        for x in (0.217, 0.615):
            window(
                b.frame(x, 0.833 - i * 0.123, 0.124, 0.068),
                warm,
                mix(c, ink, 0.69),
                ink,
                False,
            )


def skyline(b, l, r, w, c):
    name = l.name
    ink = w.ink
    light = w.light
    wall = c or mix("#ceb692", w.mid, 0.31)
    trim = mix(wall, ink, 0.73)
    warm = "#ffcf77"
    if name in ("house", "barn", "cabin"):
        return home(b, l, r, w, c)
    if name in ("tower", "clock tower"):
        return spire(b, w, wall, r, name == "clock tower")
    if name == "castle":
        spire(b.frame(0.264, -0.037, 0.4, 0.997), w, wall, r)
        spire(b.frame(0.54, 0.146, 0.267, 0.76), w, mix(wall, ink, 0.25), r)
        b.rect(0.078, 0.643, 0.911, 1, wall)
        masonry(b.frame(0.078, 0.663, 0.833, 0.337), r, wall, "stone", 8)
        for i in range(10):
            x = 0.083 + i * 0.089
            b.rect(x, 0.596, x + 0.044, 0.656, wall)
        for x in (0.005, 0.718):
            spire(b.frame(x, 0.271, 0.279, 0.737), w, mix(wall, ink, 0.19), r)
        b.oval(0.5, 0.893, 0.092, 0.116, ink)
        b.rect(0.408, 0.893, 0.592, 1, ink)
        b.oval(0.5, 0.92, 0.07, 0.092, warm)
        b.rect(0.43, 0.92, 0.57, 1, warm)
        b.line([(0.465, -0.02), (0.465, -0.105)], ink, 0.007)
        b.poly([(0.472, -0.103), (0.614, -0.071), (0.472, -0.047)], "#ed543e")
    elif name == "windmill":
        b.poly([(0.256, 0.383), (0.709, 0.383), (0.82, 1), (0.178, 1)], wall)
        b.poly(
            [(0.607, 0.42), (0.709, 0.389), (0.82, 1), (0.618, 1)], mix(wall, ink, 0.32)
        )
        b.poly([(0.131, 0.435), (0.476, 0.209), (0.851, 0.435)], trim)
        b.rect(0.391, 0.786, 0.577, 0.994, trim, 0.051)
        window(b.frame(0.461, 0.6, 0.098, 0.099), warm, trim, ink)
        for i in range(4):
            a = i * math.pi / 2 + r.uniform(0.445, 0.499)

            def point(x, y):
                return (
                    0.49 + math.cos(a) * x - math.sin(a) * y,
                    0.394 + 0.86 * (math.sin(a) * x + math.cos(a) * y),
                )

            b.line([point(0, 0), point(0.52, 0)], ink, 0.022)
            b.poly(
                [
                    point(0.142, 0.01),
                    point(0.524, 0.01),
                    point(0.524, 0.091),
                    point(0.12, 0.044),
                ],
                mix(light, wall, 0.33),
            )
            for j in range(5):
                b.line(
                    [
                        point(0.21 + 0.062 * j, 0),
                        point(0.21 + 0.062 * j, 0.053 + 0.01 * j),
                    ],
                    trim,
                    0.006,
                )
        b.oval(0.49, 0.394, 0.06, 0.053, trim)
    elif name == "lighthouse":
        b.poly([(0.32, 0.276), (0.67, 0.276), (0.869, 1), (0.116, 1)], c or "#eee2ca")
        for y in (0.402, 0.71):
            z = 0.308 - (y - 0.276) * 0.242
            b.poly(
                [
                    (z, y),
                    (1 - z, y),
                    (1 - z + 0.041, y + 0.141),
                    (z - 0.041, y + 0.141),
                ],
                "#c04345",
            )
        b.poly(
            [(0.523, 0.277), (0.67, 0.276), (0.869, 1), (0.585, 1)],
            mix(c or "#eee2ca", ink, 0.36),
        )
        for y in (0.402, 0.71):
            z = 0.308 - (y - 0.276) * 0.242
            b.poly(
                [
                    (0.525 + (y - 0.277) * 0.086, y),
                    (1 - z, y),
                    (1 - z + 0.041, y + 0.141),
                    (0.525 + (y - 0.136) * 0.086, y + 0.141),
                ],
                mix("#c04345", ink, 0.36),
            )
        b.rect(0.18, 0.27, 0.812, 0.311, ink)
        b.rect(0.325, 0.137, 0.664, 0.274, warm, 0.01, ink, 0.022)
        b.poly([(0.227, 0.145), (0.5, 0.032), (0.76, 0.145)], trim)
        b.line([(0.499, 0.03), (0.499, 0)], ink, 0.014)
        for i in range(7):
            x = 0.177 + i * 0.106
            b.line([(x, 0.23), (x, 0.283)], ink, 0.012)
        b.line([(0.159, 0.233), (0.839, 0.233)], ink, 0.016)
        b.rect(0.38, 0.855, 0.57, 0.99, ink, 0.046)
        for x, y in ((0.462, 0.398), (0.52, 0.582), (0.406, 0.7)):
            b.rect(x, y, x + 0.075, y + 0.047, ink, 0.02)
        b.glow(0.48, 0.204, 0.54, 0.27, "#ffdf89", 0.69)
        b.oval(0.49, 0.198, 0.066, 0.037, "#fffae7")
    elif name == "observatory":
        b.oval(0.5, 0.459, 0.401, 0.38, mix(ink, w.mid, 0.45))
        b.rect(0.086, 0.482, 0.914, 0.99, wall)
        b.rect(0.568, 0.516, 0.911, 0.982, mix(wall, ink, 0.39))
        for i in range(6):
            window(
                b.frame(0.13 + 0.128 * i, 0.652, 0.071, 0.169), warm, trim, ink, False
            )
        b.rect(0.04, 0.492, 0.96, 0.583, trim, 0.02)
        for i in range(9):
            b.line([(0.107 + 0.097 * i, 0.428), (0.107 + 0.097 * i, 0.515)], ink, 0.009)
        b.line([(0.064, 0.446), (0.936, 0.446)], ink, 0.012)
        b.rect(0.08, 0.492, 0.92, 0.557, trim)
        b.poly([(0.616, 0.105), (0.742, 0.151), (0.859, 0.489), (0.682, 0.49)], ink)
        for i in range(4):
            x = 0.142 + i * 0.109
            b.path(
                [(x, 0.463), (x, 0.202), (0.429, 0.091), (0.48, 0.086)],
                mix(w.sky, ink, 0.56),
                0.009,
            )
        b.line([(0.665, 0.341), (0.927, 0.08)], trim, 0.102)
        b.line([(0.666, 0.316), (0.927, 0.059)], mix(light, w.mid, 0.37), 0.023)
        b.line([(0.865, 0.025), (0.983, 0.146)], ink, 0.036)
        b.rect(0.092, 0.436, 0.901, 0.493, mix(wall, ink, 0.62))
    elif name in ("cafe", "building"):
        b.rect(0.036, 0.122, 0.962, 1, wall)
        b.rect(0.724, 0.131, 0.961, 0.996, mix(wall, ink, 0.34))
        b.rect(0.021, 0.116, 0.987, 0.143, trim)
        b.rect(0.099, 0.04, 0.849, 0.126, mix(wall, ink, 0.24))
        masonry(
            b.frame(0.046, 0.146, 0.674, 0.841),
            r,
            wall,
            l.material if l.material != "matte" else "brick",
            22,
        )
        for y in range(2 if name == "cafe" else 4):
            for x in range(4):
                window(
                    b.frame(0.097 + x * 0.22, 0.191 + y * 0.195, 0.134, 0.127),
                    warm if r.random() < 0.76 else ink,
                    trim,
                    ink,
                )
        if name == "cafe":
            b.rect(0.069, 0.631, 0.933, 0.985, trim)
            for i in range(4):
                x = 0.095 + i * 0.215
                b.rect(x, 0.651, x + 0.185, 0.984 if i == 2 else 0.919, warm)
                b.line([(x, 0.722), (x + 0.188, 0.722)], trim, 0.012)
                if i != 2:
                    b.oval(x + 0.081, 0.871, 0.033, 0.015, ink)
                    b.line([(x + 0.081, 0.87), (x + 0.081, 0.916)], ink, 0.019)
                    b.glow(x + 0.091, 0.721, 0.17, 0.19, "#ffb251", 0.45)
            for i in range(12):
                x = 0.035 + i * 0.077
                shade = "#a72c38" if i % 2 else "#fff2cc"
                b.poly(
                    [
                        (0.5 + (x - 0.50) * 0.932, 0.532),
                        (0.5 + (x - 0.422) * 0.932, 0.532),
                        (x + 0.08, 0.649),
                        (x, 0.649),
                    ],
                    shade,
                )
                b.oval(x + 0.04, 0.646, 0.04, 0.027, shade)
            b.rect(0.304, 0.398, 0.692, 0.52, trim, 0.02)
            from PIL import ImageFont

            if b.unit > 30:
                b.d.text(
                    b.point(0.50, 0.461),
                    "CAFÉ",
                    font=ImageFont.load_default(size=max(7, b.pen(0.077))),
                    anchor="mm",
                    fill=light,
                )


def crossing(b, l, r, w, c):
    stone = c or mix(w.mid, w.ink, 0.57)
    edge = mix(stone, w.light, 0.37)
    count = 3 if b.w > 1.8 * b.h else 2
    for i in range(count):
        x = i / count
        u = 1 / count
        pts = [(x, 0.178), (x + u, 0.178), (x + u, 1), (x + u * 0.927, 1)]
        for j in range(37):
            a = j / 36 * math.pi
            pts.append((x + u * (0.5 + 0.424 * math.cos(a)), 1 - 0.593 * math.sin(a)))
        b.poly(pts + [(x, 1)], stone)
        b.arc(x + u * 0.5, 1, u * 0.427, 0.629, 180, 360, edge, 0.035)
        for j in range(13):
            a = math.pi * j / 12
            b.line(
                [
                    (x + u * (0.5 + 0.444 * math.cos(a)), 1 - 0.63 * math.sin(a)),
                    (x + u * (0.5 + 0.477 * math.cos(a)), 1 - 0.72 * math.sin(a)),
                ],
                edge,
                0.012,
            )
    b.rect(0, 0.153, 1, 0.231, edge)
    b.line([(0, 0.041), (1, 0.041)], stone, 0.027)
    for i in range(31):
        x = i / 30
        b.line([(x, 0.031), (x, 0.171)], stone, 0.021)
