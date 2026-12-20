"""Orthographic ray/ellipsoid intersections for original toy characters."""

import math
import random

FIGURES = ("robot", "bunny", "bear", "alien")


def geometry(spec, light, ink):
    """Build the same local parts and camera-facing rotation for PNG and mesh."""
    rng = random.Random(spec.seed)
    hero = spec.scene
    yaw = math.radians(
        {"left": -38, "right": 38, "front": 0}.get(
            spec.view, rng.choice([-24, 22, -12, 16])
        )
    )
    pearl = (246, 238, 216)
    black = (22, 26, 48)
    accent = rng.choice(
        [
            (255, 128, 55),
            (93, 227, 192),
            (244, 99, 142),
            (112, 153, 254),
            (255, 196, 58),
        ]
    )
    coat = {
        "bear": (195, 117, 69),
        "alien": (144, 228, 158),
        "robot": pearl,
        "bunny": pearl,
    }[hero]
    if spec.color:
        from .composition import SHADES as COLORS
        from PIL import ImageColor

        coat = ImageColor.getrgb(COLORS[spec.color])
    parts = []

    def ball(pos, axes, color, angle=0, gloss=0.25):
        if spec.material != "matte" and color is coat:
            gloss = 0.95
        parts.append((pos, axes, tuple(map(int, color)), angle, gloss))

    # Boots, torso, chest badge and articulated arms.
    for side in (-1, 1):
        ball((0.39 * side, -1.62, 0.12), (0.39, 0.42, 0.52), coat)
        ball((0.39 * side, -1.83, 0.21), (0.39, 0.19, 0.52), accent)
    ball((0, -0.94, 0), (0.78, 0.93, 0.58), accent)
    ball((0, -0.92, 0.47), (0.47, 0.53, 0.15), pearl)
    ball((0, -0.83, 0.61), (0.19, 0.19, 0.05), ink)
    ball((0, -0.83, 0.66), (0.105, 0.105, 0.04), light)
    for side in (-1, 1):
        wave = side == 1 and spec.pose == "wave"
        ball(
            (0.87 * side, -0.42 if wave else -0.82, 0),
            (0.26, 0.58, 0.29),
            coat,
            -side * 50 if wave else side * 27,
        )
        ball((1.29 * side, -0.07 if wave else -1.24, 0.04), (0.29, 0.3, 0.3), accent)
        if wave:
            ball((1.12, 0.1, 0.18), (0.12, 0.17, 0.12), accent, 35)
        if hero in ("bunny", "bear"):
            ear = 0.77 if hero == "bunny" else 0.4
            height = 1.77 if hero == "bunny" else 1.35
            ball((side * 0.67, height, 0), (0.36, ear, 0.29), coat, -side * 17)
            ball(
                (side * 0.67, height, 0.18),
                (0.21, ear * 0.77, 0.14),
                (251, 154, 158),
                -side * 17,
            )
        if hero == "robot":
            ball((side * 1.04, 0.63, 0), (0.22, 0.42, 0.4), accent)
        if hero == "alien":
            ball((side * 0.58, 1.54, 0), (0.07, 0.55, 0.07), coat, -side * 25)
            ball((side * 0.8, 1.99, 0), (0.2, 0.2, 0.2), accent)
    if hero == "robot":
        ball((0, 1.62, 0), (0.06, 0.47, 0.06), black)
        ball((0, 2.04, 0), (0.21, 0.21, 0.21), accent)
    ball((0, 0.63, 0), (1.13, 0.97, 0.94), coat)
    if hero == "robot":
        ball((0, 0.63, 0.54), (0.99, 0.74, 0.54), black)
    for side in (-1, 1):
        if hero == "robot":
            ball((side * 0.39, 0.69, 1.02), (0.105, 0.23, 0.059), (94, 248, 255))
        else:
            width = 0.245 if hero == "alien" else 0.13
            ball(
                (side * 0.42, 0.69, 0.863),
                (width, width * 1.24, 0.125),
                black,
                -side * 15,
                0.6,
            )
            ball((side * 0.42 - 0.035, 0.75, 0.98), (0.04, 0.04, 0.025), pearl)
            ball((side * 0.64, 0.43, 0.75), (0.13, 0.069, 0.055), (253, 133, 130))
    if hero in ("bear", "bunny"):
        ball((0, 0.39, 0.87), (0.35, 0.25, 0.17), pearl)
        ball((0, 0.46, 1.03), (0.13, 0.084, 0.06), black)
    else:
        for i in range(-6, 7):
            ball(
                (i * 0.027, 0.34 + 0.0019 * i * i, 1.04 if hero == "robot" else 0.9),
                (0.025, 0.025, 0.025),
                pearl if hero == "robot" else black,
            )
    return yaw, parts


def render_figure(spec, size, palette):
    import numpy as np
    from PIL import Image

    w, h = size
    top, sky, light, mid, ink = [np.array(c, dtype=float) for c in palette]
    scale = min(w / 4.6, h / 5.6)
    y, x = np.ogrid[:h, :w]
    x = (x - w / 2) / scale
    y = (h * 0.5 - y) / scale
    radius = np.hypot(x + 0.35, y + 0.5)
    glow = np.exp(-(radius**2) / 9)
    shadow = np.exp(-(((x - 0.12) / 1.15) ** 2) - ((y + 2.01) / 0.19) ** 2)
    rgb = np.empty((h, w, 3), dtype=np.uint8)
    for i in range(3):
        rgb[:, :, i] = (top[i] + (sky[i] - top[i]) * glow) * (1 - 0.66 * shadow)
    depth = np.full((h, w), -10.0, dtype=np.float32)
    yaw, parts = geometry(spec, light, ink)
    c, s = math.cos(yaw), math.sin(yaw)
    rotation = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])

    def ball(pos, axes, color, angle=0, gloss=0.25):
        # Solve the quadratic in camera Z and keep only the closest visible surface.
        a = math.radians(angle)
        ca, sa = math.cos(a), math.sin(a)
        R = rotation @ np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]])
        m = R @ np.diag([1 / r**2 for r in axes]) @ R.T
        cx, cy, cz = rotation @ pos
        extent = max(axes)
        l = max(0, int(w / 2 + (cx - extent) * scale) - 1)
        r = min(w, int(w / 2 + (cx + extent) * scale) + 2)
        u = max(0, int(h / 2 - (cy + extent) * scale) - 1)
        b = min(h, int(h / 2 - (cy - extent) * scale) + 2)
        X, Y = x[:, l:r] - cx, y[u:b] - cy
        B = m[0, 2] * X + m[1, 2] * Y
        D = B * B - m[2, 2] * (
            m[0, 0] * X * X + 2 * m[0, 1] * X * Y + m[1, 1] * Y * Y - 1
        )
        Z = (np.sqrt(np.maximum(0, D)) - B) / m[2, 2]
        buf = depth[u:b, l:r]
        mask = (D >= 0) & (Z + cz > buf)
        ii, jj = np.nonzero(mask)
        if not len(ii):
            return
        buf[mask] = Z[mask] + cz
        normals = m @ np.stack((X[0, jj], Y[ii, 0], Z[mask]))
        nx, ny, nz = normals / np.linalg.norm(normals, axis=0)
        diffuse = np.maximum(0, -0.52 * nx + 0.72 * ny + 0.46 * nz)
        shine = gloss * np.maximum(0, -0.32 * nx + 0.43 * ny + 0.843 * nz) ** 38
        rim = 0.42 * (1 - nz) ** 2
        for i in range(3):
            values = (
                color[i] * (0.52 + 0.5 * diffuse + 0.09 * ny)
                + 255 * shine
                + rim * sky[i]
            )
            rgb[u:b, l:r, i][mask] = values.clip(0, 255)

    for part in parts:
        ball(*part)
    # Screen-space contact shading from nearer neighbors, ignoring the backdrop.
    occlusion = np.zeros_like(depth)
    for step in (3, 10, 18):
        for axis in (0, 1):
            for sign in (-1, 1):
                delta = np.roll(depth, sign * step, axis) - depth
                occlusion += np.where((delta > 0.04) & (delta < 1.6), np.exp(-delta), 0)
    rgb[depth > -10] = (
        rgb[depth > -10] * (1 - 0.036 * occlusion[depth > -10, None])
    ).astype("uint8")
    return Image.fromarray(rgb)
