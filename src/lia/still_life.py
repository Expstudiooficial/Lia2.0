"""Indoor construction from unit-scale furniture, lighting and still-life parts."""

import math
from .brush import mix, alpha


def frame(b, l, r, w, c):
    outer = c or mix("#754934", w.ink, 0.48)
    b.rect(0, 0, 1, 1, outer, 0.007)
    b.rect(0.014, 0.014, 0.986, 0.984, mix(outer, w.light, 0.41))
    b.rect(0.027, 0.027, 0.973, 0.973, outer)
    for i in range(63):
        y = 0.046 + 0.908 * i / 63
        b.rect(0.046, y, 0.954, y + 0.016, mix(w.top, w.sky, i / 63))
    if w.night:
        for i in range(61):
            b.oval(
                r.uniform(0.063, 0.94), r.uniform(0.069, 0.593), 0.0025, 0.0029, w.light
            )
    b.glow(0.684, 0.28, 0.266, 0.241, w.light, 0.39)
    b.oval(0.684, 0.28, 0.086, 0.073, w.light)
    for i in range(2):
        pts = [
            (0.046 + 0.906 * j / 24, r.uniform(0.36, 0.633) + 0.129 * i)
            for j in range(25)
        ]
        b.poly(
            pts + [(0.952, 0.951), (0.046, 0.951)], mix(w.ink, w.mid, 0.68 - i * 0.36)
        )
    for j in range(18):
        x = 0.069 + 0.05 * j
        y = r.uniform(0.515, 0.797)
        b.poly([(x - 0.024, 0.934), (x, y), (x + 0.025, 0.931)], w.ink)
    b.rect(0.046, 0.861, 0.954, 0.951, w.ink)
    if l.name == "painting":
        return
    if w.p.weather in ("rain", "snow"):
        for i in range(88):
            x = r.uniform(0.071, 0.929)
            y = r.uniform(0.065, 0.914)
            if w.p.weather == "snow":
                b.oval(x, y, 0.005, 0.004, "#f7f4e3")
            else:
                b.line([(x, y), (x - 0.016, y + 0.034)], alpha(w.light, 130), 0.002)
    b.rect(0.483, 0.039, 0.517, 0.964, outer)
    b.rect(0.023, 0.452, 0.972, 0.48, outer)
    b.rect(-0.037, 0.963, 1.05, 1.013, mix(outer, w.light, 0.35), 0.014)
    for side in (-1, 1):
        p = b if side < 0 else b.frame(1, 0, -1, 1)
        p.path(
            [
                (-0.028, -0.033),
                (0.134, -0.027),
                (0.187, -0.01),
                (0.274, -0.028),
                (0.203, 0.262),
                (0.18, 0.528),
                (0.082, 0.622),
                (0.134, 0.752),
                (0.122, 0.864),
                (0.18, 1.055),
                (0.11, 1.012),
                (0.073, 1.037),
                (-0.035, 1.052),
            ],
            mix(w.mid, "#9f4133", 0.39),
        )
        p.path(
            [
                (0.097, -0.02),
                (0.077, 0.255),
                (0.092, 0.382),
                (0.037, 0.624),
                (0.063, 0.754),
                (0.087, 0.934),
                (0.081, 1.031),
            ],
            mix(w.mid, w.light, 0.22),
            0.023,
        )
        p.line([(-0.027, 0.61), (0.088, 0.633)], "#d2a368", 0.029)


def upholstered(b, l, r, w, c):
    wood = mix(w.wood, w.ink, 0.41)
    color = c or r.choice(["#bc5547", "#448679", "#e79b47", "#648fb3"])
    dark = mix(color, w.ink, 0.41)
    light = mix(color, w.light, 0.3)
    for x in (0.141, 0.84):
        b.poly(
            [(x - 0.057, 0.781), (x + 0.031, 0.803), (x + 0.016, 1), (x - 0.038, 0.99)],
            wood,
        )
    if l.name == "chair":
        for x in (0.124, 0.841):
            b.line([(x, 0.108), (x, 0.667)], wood, 0.067, True)
        b.rect(0.047, 0.031, 0.925, 0.345, color, 0.091)
        b.rect(0.056, 0.539, 0.939, 0.692, color, 0.046)
        b.rect(0.082, 0.666, 0.909, 0.828, wood, 0.02)
        return
    b.rect(0.071, 0.047, 0.916, 0.812, dark, 0.16)
    b.rect(0.093, 0.012, 0.886, 0.672, color, 0.146)
    b.arc(0.494, 0.206, 0.376, 0.174, 198, 337, light, 0.012)
    n = 2 if l.name == "sofa" else 1
    for i in range(n):
        xx = 0.108 + i * 0.785 / n
        b.rect(
            xx,
            0.095,
            xx + 0.76 / n,
            0.649,
            mix(color, w.light, 0.077),
            0.084,
            dark,
            0.006,
        )
        for t in range(3):
            x = xx + 0.76 / n * (0.24 + 0.25 * t)
            b.oval(x, 0.297, 0.012 / n, 0.016, dark)
            b.oval(x, 0.293, 0.007 / n, 0.008, light)
    b.rect(0.11, 0.699, 0.908, 0.889, dark, 0.047)
    b.rect(0.1, 0.555, 0.891, 0.763, color, 0.086)
    b.line([(0.158, 0.714), (0.847, 0.714)], dark, 0.008)
    for x in (0.084, 0.902):
        b.rect(x - 0.08, 0.435, x + 0.086, 0.891, dark, 0.072)
        b.rect(x - 0.085, 0.408, x + 0.085, 0.558, color, 0.059)
        b.arc(x, 0.482, 0.065, 0.051, 181, 335, light, 0.01)
    b.poly([(0.531, 0.374), (0.804, 0.321), (0.822, 0.573), (0.563, 0.619)], "#f7c276")
    b.poly([(0.57, 0.475), (0.658, 0.369), (0.779, 0.451), (0.692, 0.562)], "#bc5b3e")
    b.oval(0.674, 0.463, 0.041, 0.045, "#f8dd98")


def shelves(b, l, r, w, c):
    shade = c or w.wood
    if l.name == "table":
        for x in (0.147, 0.808):
            b.poly(
                [
                    (x - 0.046, 0.179),
                    (x + 0.046, 0.179),
                    (x + 0.024, 1),
                    (x - 0.026, 1),
                ],
                mix(shade, w.ink, 0.37),
            )
        b.rect(0, 0.026, 1, 0.201, shade, 0.022)
        b.rect(0.055, 0.185, 0.939, 0.296, mix(shade, w.ink, 0.25))
        return
    b.rect(0.025, 0.01, 0.975, 1, shade)
    for j in range(5):
        y = 0.044 + j * 0.191
        b.rect(0.073, y, 0.93, y + 0.161, mix(shade, w.ink, 0.67))
        x = 0.099
        while x < 0.85:
            u = x + r.uniform(0.033, 0.092)
            a = r.uniform(0.087, 0.153)
            cover = r.choice(
                ["#a6c2ab", "#c46557", "#e1a947", "#698590", "#d69175", "#344766"]
            )
            b.rect(x, y + 0.16 - a, u, y + 0.16, cover)
            b.line([(x, y + 0.131), (u, y + 0.131)], w.light, 0.005)
            x = u + 0.007


def potted(b, l, r, w, c):
    color = c or r.choice(["#d19264", "#e4c185", "#c25f47", "#93a996"])
    if l.name == "vase" and "bouquet" in w.p.features:
        for j in range(9):
            x = 0.48 + 0.494 * math.sin(j * 1.61)
            y = r.uniform(0.037, 0.349)
            b.path(
                [(0.5, 0.584), (0.47, 0.35), (x, y + 0.143), (x, y)], "#689261", 0.019
            )
            color_petals = r.choice(["#ffb797", "#ff775d", "#fff0c4", "#ec675f"])
            for point in b.wheel(x, y, 0.083, 0.045, 7):
                b.oval(*point, 0.076, 0.034, color_petals)
            b.oval(x, y, 0.046, 0.023, "#ffbe40")
        b = b.frame(0, 0.448, 1, 0.552)
    if l.name != "vase":
        for j in range(14):
            angle = (j - 6.5) * 0.177
            length = r.uniform(0.46, 0.698)
            x = 0.5 + math.sin(angle) * length * 0.681
            y = 0.674 - math.cos(angle) * length * 0.919
            leaf = r.choice(["#658062", "#407565", "#8ea66b", "#456d51", "#97bd8b"])
            b.path(
                [(0.498, 0.769), (0.52, 0.589), (x, y + 0.131), (x, y)],
                mix(leaf, w.ink, 0.4),
                0.012,
            )
            b.path(
                [
                    (x, y),
                    (x - 0.126, y + 0.081),
                    (x - 0.014, y + 0.218),
                    (0.482, 0.583),
                    (x + 0.113, y + 0.21),
                    (x + 0.142, y + 0.078),
                    (x, y),
                ],
                leaf,
            )
            b.line([(x, y + 0.035), (0.49, 0.589)], mix(leaf, "#f9da7a", 0.29), 0.005)
            if l.name == "flower" and j % 2 == 0:
                for pt in b.wheel(x, y, 0.055, 0.036, 7):
                    b.oval(*pt, 0.034, 0.023, c or "#ff9363")
                b.oval(x, y, 0.034, 0.021, "#ffee96")
        b.poly([(0.217, 0.679), (0.78, 0.679), (0.681, 0.991), (0.321, 0.991)], color)
        b.rect(0.181, 0.641, 0.815, 0.746, mix(color, w.ink, 0.21), 0.029)
        b.poly(
            [(0.556, 0.745), (0.76, 0.745), (0.68, 0.991), (0.539, 0.991)],
            mix(color, w.ink, 0.28),
        )
    else:
        b.path(
            [
                (0.313, 0.046),
                (0.479, 0.462),
                (0.005, 0.428),
                (0.037, 0.703),
                (0.056, 0.925),
                (0.338, 1),
                (0.48, 0.998),
                (0.841, 0.998),
                (0.971, 0.791),
                (0.941, 0.604),
                (0.883, 0.383),
                (0.566, 0.374),
                (0.674, 0.047),
            ],
            color,
        )
        b.oval(0.492, 0.056, 0.186, 0.033, mix(color, w.ink, 0.59))
        b.path(
            [(0.334, 0.373), (0.213, 0.481), (0.117, 0.72), (0.307, 0.872)],
            mix(color, w.light, 0.67),
            0.038,
        )


def draw(b, l, r, w, c):
    name = l.name
    ink = w.ink
    if name in ("window", "painting"):
        return frame(b, l, r, w, c)
    if name in ("armchair", "sofa", "chair"):
        return upholstered(b, l, r, w, c)
    if name in ("table", "bookshelf"):
        return shelves(b, l, r, w, c)
    if name in ("plant", "vase", "flower"):
        return potted(b, l, r, w, c)
    if name == "lamp":
        brass = mix("#e6bc6c", w.ink, 0.32)
        b.oval(0.5, 0.968, 0.359, 0.032, ink)
        b.oval(0.5, 0.954, 0.311, 0.024, brass)
        b.rect(0.454, 0.241, 0.546, 0.951, ink, 0.027)
        b.rect(0.47, 0.247, 0.49, 0.934, brass)
        b.oval(0.498, 0.288, 0.183, 0.081, w.light)
        b.line([(0.766, 0.247), (0.766, 0.447)], ink, 0.011)
        b.oval(0.766, 0.451, 0.026, 0.014, brass)
        b.poly(
            [(0.229, 0.019), (0.761, 0.019), (0.994, 0.321), (0.012, 0.321)],
            c or "#ffe5aa",
        )
        for i in range(15):
            b.line(
                [(0.235 + i * 0.037, 0.023), (0.03 + i * 0.069, 0.312)],
                mix(c or "#ffd07d", brass, 0.16),
                0.012,
            )
        b.oval(0.5, 0.315, 0.489, 0.023, "#ffbf6a")
        b.glow(0.5, 0.302, 0.71, 0.263, w.light, 0.65)
    elif name == "book":
        col = c or r.choice(["#973545", "#294567", "#307666", "#cc733c"])
        b.rect(0.02, 0.203, 0.986, 0.994, col, 0.122)
        b.poly(
            [(0.021, 0.263), (0.115, 0.015), (0.995, 0.015), (0.966, 0.245)],
            mix(col, w.light, 0.26),
        )
        b.rect(0.106, 0.333, 0.979, 0.854, "#ecd5ac", 0.025)
        for i in range(5):
            y = 0.412 + i * 0.08
            b.line([(0.119, y), (0.972, y)], "#ac8863", 0.011)
        b.rect(0.083, 0.299, 0.147, 0.925, mix(col, ink, 0.31), 0.019)
        b.poly(
            [
                (0.713, 0.536),
                (0.792, 0.536),
                (0.761, 1.121),
                (0.74, 0.956),
                (0.698, 1.13),
            ],
            "#d74934",
        )
    elif name == "mug":
        glaze = c or "#ebdcc1"
        side = mix(glaze, w.mid, 0.4)
        b.oval(0.77, 0.49, 0.212, 0.242, None, side, 0.084)
        b.oval(0.769, 0.478, 0.189, 0.212, None, glaze, 0.042)
        b.path(
            [
                (0.048, 0.179),
                (0.047, 0.852),
                (0.036, 0.973),
                (0.376, 0.992),
                (0.757, 1.006),
                (0.777, 0.796),
                (0.756, 0.176),
            ],
            glaze,
        )
        b.path(
            [
                (0.511, 0.249),
                (0.639, 0.355),
                (0.651, 0.854),
                (0.404, 0.995),
                (0.754, 0.98),
                (0.761, 0.774),
                (0.756, 0.167),
            ],
            side,
        )
        b.oval(0.398, 0.174, 0.356, 0.137, side, glaze, 0.033)
        b.oval(0.397, 0.197, 0.311, 0.081, "#59372c")
        b.arc(0.393, 0.205, 0.285, 0.059, 184, 339, "#c08c63", 0.015)
        b.line([(0.118, 0.341), (0.128, 0.747)], "#fff3da", 0.025, True)
    elif name == "candle":
        wax = c or "#ffe5be"
        b.rect(0.158, 0.354, 0.812, 0.986, wax, 0.063)
        b.oval(0.484, 0.334, 0.328, 0.073, mix(wax, ink, 0.23))
        b.line([(0.509, 0.207), (0.487, 0.359)], ink, 0.021)
        b.path(
            [
                (0.484, 0.317),
                (0.198, 0.271),
                (0.371, 0.161),
                (0.537, 0.008),
                (0.493, 0.137),
                (0.836, 0.281),
                (0.484, 0.317),
            ],
            "#ffba59",
        )
        b.glow(0.495, 0.227, 0.612, 0.249, w.light, 0.84)
    elif name == "bottle":
        green = c or "#2f836c"
        b.rect(0.337, 0.023, 0.646, 0.487, green, 0.031)
        b.rect(0.301, 0.014, 0.681, 0.09, ink, 0.026)
        b.rect(0.102, 0.316, 0.889, 0.993, green, 0.202)
        b.rect(0.087, 0.568, 0.906, 0.827, w.light, 0.027)
        b.line([(0.226, 0.432), (0.228, 0.894)], mix(green, w.light, 0.47), 0.038, True)
