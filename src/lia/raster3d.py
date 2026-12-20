"""Bounded CPU triangle renderer. Shared geometry with the GLB and Cycles paths.

The rasterizer groups faces by bounding-box size, uses a float depth buffer and
interpolates normals only at visible pixels. Shading is evaluated in strips.
"""

from .brush import gradient, rgb, glow
from .meshkit import rotate, normalize, alignment
import math


def _batches(corners, w, h):
    import numpy as np

    # Bit-length bins keep the sample matrices within a factor of four of each
    # triangle's bounding box while avoiding a Python loop over individual faces.
    start = np.floor(corners[:, :, :2].min(axis=1)).astype("i")
    stop = np.ceil(corners[:, :, :2].max(axis=1)).astype("i")
    start = np.maximum(start, 0)
    stop = np.minimum(stop, (w - 1, h - 1))
    extent = stop - start + 1
    a, b, c = corners.transpose(1, 0, 2)
    u, v = b - a, c - a
    denom = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    active = (np.abs(denom) > 1e-6) & (extent.min(axis=1) > 0)
    types = np.ceil(np.log2(np.maximum(1, extent))).astype("i") @ [1, 32]
    for category in np.unique(types[active]):
        ids = np.flatnonzero(active & (types == category))
        width, height = map(int, extent[ids].max(axis=0))
        batch = max(1, 129024 // (width * height))
        # A single large triangle is split too (e.g. QHD primitive closeups).
        for y0 in range(0, height, max(1, 129024 // width)):
            gy, gx = np.mgrid[y0 : min(height, y0 + max(1, 129024 // width)), :width]
            gx, gy = gx.ravel().astype("i"), gy.ravel().astype("i")
            for i in range(0, len(ids), batch):
                idx = ids[i : i + batch]
                x = start[idx, 0:1] + gx
                y = start[idx, 1:2] + gy
                px = x.astype("f") + 0.5 - a[idx, 0:1]
                py = y.astype("f") + 0.5 - a[idx, 1:2]
                j = (px * v[idx, 1:2] - py * v[idx, 0:1]) / denom[idx, None]
                k = (py * u[idx, 0:1] - px * u[idx, 1:2]) / denom[idx, None]
                rows, cols = np.nonzero(
                    (j >= -1.0e-6)
                    & (k >= -1.0e-6)
                    & (j + k <= 1.000001)
                    & (x < w)
                    & (y < h)
                )
                hits = idx[rows]
                if not hits.size:
                    continue
                depths = (
                    a[hits, 2] + u[hits, 2] * j[rows, cols] + v[hits, 2] * k[rows, cols]
                )
                yield (y[rows, cols] * w + x[rows, cols], depths, hits)


def _raster(points, faces, w, h, visible):
    import numpy as np

    z = np.full(h * w, -np.inf, "f")
    ids = np.full(h * w, -1, "i") if visible else None
    for px, depth, hits in _batches(points[faces], w, h):
        np.maximum.at(z, px, depth)
        if visible:
            nearest = depth == z[px]
            ids[px[nearest]] = hits[nearest]
    return z.reshape(h, w), ids.reshape(h, w) if visible else None


def _material(parts):
    import numpy as np

    vertices = []
    normals = []
    faces = []
    slots = []
    size = 0
    for i, part in enumerate(parts):
        vertices.append(part.vertices)
        normals.append(part.normals)
        faces.append(part.faces + size)
        slots.append(np.full(len(part.faces), i, "i"))
        size += len(part.vertices)
    p, n, f, ids = map(np.concatenate, (vertices, normals, faces, slots))
    colors = np.array([part.color for part in parts], dtype="f") / 255
    metallic = np.array([m.finish in ("metal", "brass") for m in parts], "f")
    gloss = np.array(
        [
            {
                "matte": 0.13,
                "metal": 0.87,
                "glossy": 1.0,
                "ceramic": 0.75,
                "glass": 0.957,
                "brass": 0.764,
            }.get(m.finish, 0.21)
            for m in parts
        ],
        "f",
    )
    emission = np.array([m.finish == "emissive" for m in parts], "f")
    wood = np.array([m.finish in ("wood", "wooden") for m in parts], "f")
    return p, n, f, ids, colors, metallic, gloss, emission, wood


def _shadow(vertices, triangles, light, quality):
    import numpy as np

    view = alignment(np.array(light, "f"))[:, [0, 2, 1]]
    points = vertices @ view
    xz = points[:, :2]
    offset = (xz.min(axis=0) + xz.max(axis=0)) * 0.5
    scale = (quality - 6) / np.ptp(xz, axis=0).max()
    points[:, :2] = (xz - offset) * scale + quality * 0.5
    shadow, _ = _raster(points, triangles, quality, quality, False)

    def sample(xyz, bias=0.017, width=1):
        uv = xyz @ view
        px = np.rint((uv[:, :2] - offset) * scale + quality * 0.5).astype("i")
        x, y = px.T
        occ = np.zeros(len(px), "f")
        for a, b in (
            (0, 0),
            (1, 0),
            (-1, 0),
            (0, 1),
            (0, -1),
            (1, 1),
            (-1, -1),
            (1, -1),
            (-1, 1),
        ):
            u = x + a * width
            v = y + b * width
            take = (u >= 0) & (v >= 0) & (u < quality) & (v < quality)
            occ[take] += uv[take, 2] + bias < shadow[v[take], u[take]]
        return occ / 9

    return sample


def _occlude(depth, yy, xx, scale):
    import numpy as np

    z = depth[yy, xx]
    factor = np.zeros_like(z)
    h, w = depth.shape
    for jump in (0.017, 0.051, 0.137):
        distance = max(1, round(scale * jump))
        for dx, dy in ((-1, 0), (1, 0), (0, 1), (0, -1), (-1, -1), (1, 1)):
            nx = np.clip(xx + distance * dx, 0, w - 1)
            ny = np.clip(yy + distance * dy, 0, h - 1)
            gap = depth[ny, nx] - z
            factor += np.clip(1.0 - np.abs(gap - 0.27) / 0.27, 0, 1) * (
                gap > jump * 0.8
            )
    return np.clip(1 - 0.048 * factor, 0.48, 1)


def _paint(
    im,
    projected,
    xyz,
    normals,
    faces,
    slots,
    colors,
    metallic,
    gloss,
    emission,
    wood,
    depth,
    ids,
    light,
    sample,
    frame,
    sky,
    scale,
):
    import numpy as np
    from PIL import Image

    w, h = im.size
    key = light @ frame.T
    secondary = normalize(np.array([0.78, 0.37, -0.31], "f"))
    half = normalize(key + np.array([0, 0, 1], "f"))
    env = np.array(sky, "f") / 255
    for row in range(0, h, 64):
        box = 0, row, w, min(h, row + 64)
        yy, xx = np.nonzero(ids[row : row + 64] >= 0)
        if not yy.size:
            continue
        jy = yy + row
        hits = ids[jy, xx]
        slot = slots[hits]
        vertices = faces[hits]
        a, b, c = projected[vertices].transpose(1, 0, 2)
        u, v = b - a, c - a
        denom = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        dx = xx.astype("f") + 0.5 - a[:, 0]
        dy = jy.astype("f") + 0.5 - a[:, 1]
        j = (dx * v[:, 1] - dy * v[:, 0]) / denom
        k = (dy * u[:, 0] - dx * u[:, 1]) / denom
        weights = np.stack((1 - j - k, j, k), axis=1)
        n = normalize(np.einsum("ij,ijk->ik", weights, normals[vertices])) @ frame.T
        pos = np.einsum("ij,ijk->ik", weights, xyz[vertices])
        n[n[:, 2] < 0] *= -1
        color = colors[slot]
        g = gloss[slot]
        m = metallic[slot]
        # Wood grain is fixed in world coordinates through camera changes.
        noise = np.sin(
            159 * pos[:, 1] + 8 * np.sin(23 * pos[:, 2]) + 5 * np.cos(12 * pos[:, 0])
        )
        color = color * (1 + 0.092 * wood[slot] * noise)[:, None]
        occlusion = _occlude(depth, jy, xx, scale)
        nl = np.maximum(0, n @ key)
        nh = np.clip(n @ half, 0, 1)
        shadow = 1 - 0.69 * sample(pos, 0.018 + 0.022 * (1 - nl))
        rim = np.maximum(0, n @ secondary)
        nv = np.clip(n[:, 2], 0, 1)
        fresnel = 0.044 + 0.956 * (1.0 - nv) ** 5
        lit = (0.405 + 0.105 * n[:, 1] + 0.65 * shadow * nl) * occlusion
        rgb = color * lit[:, None] * np.array([1.0, 0.959, 0.913], "f")
        highlight = (nh ** (15 + g * 121)) * (0.084 + g * 0.87) * shadow
        rgb += highlight[:, None] * (
            (1 - m * 0.63)[:, None] + m[:, None] * color * 0.71
        )
        rgb += (
            np.array([0.76, 0.856, 1.0], "f")
            * (rim**2 * 0.48 + fresnel * 0.118)[:, None]
        )
        reflect_y = 2 * nv * n[:, 1]
        reflect_x = 2 * nv * n[:, 0]
        lamp = np.exp(-(((reflect_y - 0.35) * 7) ** 2)) * (
            0.37 + 0.63 * np.exp(-(((reflect_x + 0.44) * 4) ** 2))
        )
        edge = np.exp(-(((reflect_x - 0.728) * 14) ** 2)) * np.exp(
            -(((reflect_y + 0.036) * 1.62) ** 2)
        )
        ceiling = np.clip(0.47 + 0.526 * reflect_y, 0.0, 1.1)
        reflect_color = (
            np.array([0.24, 0.235, 0.28], "f") + env * ceiling[:, None]
        ) * (0.28 + ceiling[:, None])
        rgb = (
            rgb * (1 - 0.64 * m[:, None])
            + reflect_color * (0.73 * m[:, None] * color)
            + ((0.32 * lamp + 0.56 * edge) * (g + fresnel))[:, None]
        )
        rgb += color * emission[slot, None] * 0.697
        # Smooth highlight knee instead of clipping bright albedo discontinuously.
        rgb = np.where(
            rgb <= 0.84,
            rgb,
            0.84 + 0.16 * (1 - np.exp(-np.maximum(rgb - 0.84, 0) / 0.17)),
        )
        strip = np.array(im.crop(box))
        strip[yy, xx] = (np.clip(rgb, 0, 1) * 255).astype("uint8")
        im.paste(Image.fromarray(strip), box)


def render(spec, palette, size):
    from PIL import Image, ImageFilter
    import numpy as np
    from .assembly import build

    parts = build(spec, palette)
    xyz, normals, faces, slots, colors, metallic, gloss, emission, wood = _material(
        parts
    )
    k = 2 if size[0] * size[1] <= 430000 else 1
    w, h = size[0] * k, size[1] * k
    # Tilt the camera, keeping every assembly centered and visible.
    frame = rotate(0, {"eye": 12, "low": -7, "high": 36}[spec.camera])
    projected = xyz @ frame.T
    center = (projected.max(axis=0) + projected.min(axis=0)) * 0.5
    scale = 0.807 * min(
        w / max(0.01, np.ptp(projected[:, 0])), h / max(0.01, np.ptp(projected[:, 1]))
    )
    projected[:, 0] = (projected[:, 0] - center[0]) * scale + w * 0.5
    projected[:, 1] = h * 0.48 - (projected[:, 1] - center[1]) * scale
    depth, ids = _raster(projected, faces, w, h, True)
    light = normalize(np.array([-0.57, 0.811, 0.58], "f"))
    sample = _shadow(xyz, faces, light, int(np.clip(min(w, h), 280, 960)))
    top, sky, light_color, mid, ink = map(rgb, palette)
    im = gradient((w, h), [(0, top), (0.64, mid), (0.86, sky), (1, mid)])
    glow(im, w * 0.36, 0.51 * h, w * 0.627, sky, 0.456, h * 0.83)
    # Project actual silhouettes onto a ground plane. Blur only the receiving
    # shadows, then apply high-frequency contact directly below individual feet.
    if spec.camera != "low":
        floor = float(xyz[:, 1].min())
        hgt = (xyz[:, 1:2] - floor) / light[1]
        feet = xyz - light * hgt
        low = ((feet @ frame.T) - center) * np.array([scale, -scale, 1], "f")
        low[:, :2] += np.array([w * 0.5, h * 0.48], "f")
        # A reduced projection is sufficient for diffuse penumbra.
        sub = max(1, round(max(w, h) / 600))
        low[:, :2] /= sub
        ground, _ = _raster(low, faces, max(1, w // sub), max(1, h // sub), False)
        mask = Image.fromarray(np.uint8(np.isfinite(ground) * 145))
        mask = mask.filter(
            ImageFilter.GaussianBlur(max(0.65, 0.022 * min(w, h) / sub))
        ).resize((w, h), Image.Resampling.BILINEAR)
        im.paste(ink, (0, 0, w, h), mask)
        # Each connected part gets its own contact instead of one large
        # ellipse floating between a chair's legs.
        for mesh in parts:
            vs = mesh.vertices
            if vs[:, 1].min() > floor + 0.045:
                continue
            base = vs[vs[:, 1] < floor + 0.055] @ frame.T - center
            mn, mx = base.min(axis=0), base.max(axis=0)
            x, y = ((mn + mx) * 0.5)[:2]
            glow(
                im,
                w * 0.5 + scale * x,
                h * 0.48 - scale * y,
                scale * max(0.047, (mx[0] - mn[0]) * 0.79),
                ink,
                0.82,
                scale * max(0.038, (mx[1] - mn[1]) * 0.8),
            )
    _paint(
        im,
        projected,
        xyz,
        normals,
        faces,
        slots,
        colors,
        metallic,
        gloss,
        emission,
        wood,
        depth,
        ids,
        light,
        sample,
        frame,
        sky,
        scale,
    )
    return im.resize(size, Image.Resampling.LANCZOS) if k > 1 else im
