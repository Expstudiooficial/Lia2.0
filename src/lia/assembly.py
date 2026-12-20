"""Assemble separate, editable 3D bodies from Prism's spatial grammar."""

from dataclasses import replace
import re
import random

from .atlas import Layer
from .composition import BODIES, SHADES, _objects, _place, _compile, TERMS

# Dimensions are relative footprint and apparent height, not rigid world units.
EXTRAS = {
    "sphere": (1.0, 0.51, "object"),
    "cube": (1.0, 0.47, "object"),
    "cylinder": (0.68, 0.56, "object"),
    "cone": (0.79, 0.5, "object"),
    "torus": (1.0, 0.49, "object"),
    "crystal": (0.65, 0.62, "object"),
    "cactus": (0.68, 0.54, "object"),
    "mushroom": (0.84, 0.47, "object"),
    "robot": (0.72, 0.58, "object"),
    "bunny": (0.68, 0.57, "object"),
    "bear": (0.75, 0.53, "object"),
    "alien": (0.67, 0.53, "object"),
}
# The same scene grammar expresses positions, editing, size and color across media.
TYPED = _compile(
    {
        **TERMS,
        **{name + "s?": name for name in EXTRAS},
        "cacti": "cactus",
        "cactuses": "cactus",
    }
)
MODELED = set(
    "astronaut rocket fox dog cat wolf deer cabin house barn castle tower pine tree table lamp mug plant book bottle candle flower chair armchair sofa balloon planet".split()
) | set(EXTRAS)

FINISHES = {
    "wood",
    "wooden",
    "stone",
    "metal",
    "matte",
    "glossy",
    "ceramic",
    "marble",
    "brass",
    "brick",
    "glass",
}


def layout(q, base):
    from .figures import FIGURES
    from .sculta import MODELS
    from .sculpt import SCULPTS

    if not re.search(r"\b3d\b", q) or "template " in q:
        return
    q = re.sub(r"\brabbit(s?)\b", r"bunny\1", q)
    q = re.sub(r"\bball(s?)\b", r"sphere\1", q)
    q = re.sub(r"\bmetallic\b", "metal", q)
    items = list(_objects(q, extended=True))
    if not items:
        return
    names = {a[0] for a in items}
    if (
        len(items) == 1
        and items[0][1] == 1
        and names.issubset(set(FIGURES + MODELS + SCULPTS))
    ):
        return
    unsupported = names - MODELED
    if unsupported:
        raise ValueError(
            "No assembled 3D geometry for "
            + ", ".join(sorted(unsupported))
            + ". Use /image without 3d for a layered illustration."
        )
    if sum(a[1] for a in items) > 8:
        raise ValueError("Choose up to eight 3D subjects per scene.")
    aspect = (
        base.resolution[0] / base.resolution[1]
        if base.resolution
        else {"wide": 16 / 9, "portrait": 9 / 16, "square": 1}[base.shape]
    )
    objects = _place(
        items, "studio", aspect, base.seed, (), bodies={**BODIES, **EXTRAS}
    )
    if len(objects) == 1:
        objects = (replace(objects[0], x=0.5, y=0.835),)
    # Spatial left/right doesn't rotate the whole world. Only an explicit camera does.
    view = next(
        (
            x
            for x in ("front", "left", "right")
            if x + " view" in q or "view from the " + x in q
        ),
        "auto",
    )
    return replace(
        base,
        scene="assembly",
        layers=objects,
        view=view,
        environment="",
        features=(),
        recipe="",
        material="matte",
        color="",
    )


def build(p, palette, detail=1.0):
    import numpy as np
    from .meshkit import Build, rotate
    from .solids import construct
    from .scene_edit import dimensions
    from .brush import rgb

    w, h = dimensions(p)
    aspect = w / h
    result = []
    quality = min(
        detail, 1.0 if len(p.layers) <= 2 else 0.75 if len(p.layers) <= 5 else 0.58
    )
    if not 1 <= len(p.layers) <= 8:
        raise ValueError("A 3D scene needs 1–8 objects.")
    for i, layer in enumerate(p.layers):
        if not layer.opacity:
            continue
        if layer.name not in MODELED:
            raise ValueError("No mesh generator for " + layer.name + ".")
        body = Build(quality)
        owner = f"{i+1:02} {layer.name.title()}"
        rng = random.Random(p.seed + layer.variant * 92137)
        tone = SHADES.get(layer.color)
        construct(body, p, layer, rng, tone, tuple(map(rgb, palette)))
        if not body.parts:
            raise ValueError("Empty mesh for " + layer.name)
        points = np.concatenate([part.vertices for part in body.parts])
        mn, mx = points.min(axis=0), points.max(axis=0)
        origin = (mn + mx) * 0.5
        origin[1] = mn[1]
        scale = layer.size / max(0.001, float(mx[1] - mn[1]))
        rot = rotate(layer.angle)

        # Horizontal and vertical contacts come directly from the shared layout.
        # Nearby floor objects rest on one ground plane, distant layers recede.
        # Treat aligned "on" contacts as rigid supports. Depth must agree too.
        def base_for(l, seen=()):
            if l.name in ("planet", "balloon") and len(p.layers) > 1:
                return max(0.47, (0.815 - l.y) * max(1.0, 1 / aspect)), l.depth
            for other in p.layers:
                if (
                    other is l
                    or other in seen
                    or not other.opacity
                    or abs(l.x - other.x) > 0.04
                    or l.y >= other.y
                ):
                    continue
                gap = (other.y - l.y) * max(1.0, 1 / aspect)
                if abs(gap - other.size) <= 0.035:
                    y0, z0 = base_for(other, (*seen, l))
                    return y0 + other.size, z0 + l.depth
            return (
                max(0.0, (0.54 - l.y) * max(1.0, 1 / aspect)),
                (l.y - 0.815) * 0.46 + l.depth,
            )

        y, z = base_for(layer)
        anchor = np.array([(layer.x - 0.5) * max(1.0, aspect), y, z], "f")
        offset = anchor - rot @ (origin * scale)
        for part in body.parts:
            result.append(part.place(scale, rot, offset, owner))
    if not result:
        raise ValueError("Show at least one layer.")
    # Center and fit into a common stage in world units for predictable GLB import.
    vs = np.concatenate([m.vertices for m in result])
    mn, mx = vs.min(axis=0), vs.max(axis=0)
    scale = 3.63 / max(float(max(mx - mn)), 0.01)
    center = (mn + mx) * 0.5
    yaw = {"left": -34, "right": 34, "front": 0}.get(
        p.view, (-16 if p.seed % 2 else 17)
    )
    rot = rotate(yaw)
    return [m.place(scale, rot, -(rot @ center) * scale, m.owner) for m in result]


def edit_objects(last, q):
    from .scene_tools import revise, _index

    if q in ("make it metal", "make it glossy", "make it matte"):
        return replace(
            last, layers=tuple(replace(l, material=q.split()[-1]) for l in last.layers)
        )
    m = re.fullmatch(
        r"(?:push|move|bring) (.+?) (?:to )?(back|forward|backward|closer|further|farther)(?: (\d{1,3})%)?",
        q,
    )
    if m:
        i = _index(last.layers, m[1])
        layer = last.layers[i]
        sign = 1 if m[2] in ("forward", "closer") else -1
        z = min(1.0, max(-1.0, layer.depth + sign * int(m[3] or 12) * 0.01))
        layers = list(last.layers)
        layers[i] = replace(layer, depth=z)
        return replace(last, layers=tuple(layers))
    m = re.fullmatch(r"(?:make|set) (.+?) (metal|glossy|ceramic|wooden|matte)", q)
    if m:
        i = _index(last.layers, m[1])
        layers = list(last.layers)
        layers[i] = replace(layers[i], material=m[2])
        return replace(last, layers=tuple(layers))
    # World-space angles rotate around Y. For 2D the same field is in-plane.
    updated = revise(last, q, {**BODIES, **EXTRAS})
    if updated:
        if not any(l.opacity for l in updated.layers):
            raise ValueError("Keep at least one visible 3D object.")
        if len(updated.layers) > 8 or any(
            l.name not in MODELED for l in updated.layers
        ):
            raise ValueError("Choose up to eight supported 3D objects.")
        return updated
