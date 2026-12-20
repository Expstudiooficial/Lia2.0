"""Constrained scene grammar. Edits return fresh snapshots."""

from dataclasses import replace
import math
import re
from .atlas import Layer, COLORS, SUBJECTS, recipes, layout, stage, paint
from .figures import FIGURES
from .sculpt import SCULPTS

from .sculta import MODELS
from .composition import NAMES as DRAWABLE, SHADES, compose, ENVIRONMENTS

FIGURES = FIGURES + SCULPTS + MODELS

NAMES = "|".join(sorted(DRAWABLE, key=len, reverse=True))
COLOR = "|".join(SHADES)
POSITIONS = {
    "left": (0.24, 0.54),
    "right": (0.76, 0.54),
    "center": (0.5, 0.5),
    "above": (0.5, 0.23),
    "below": (0.5, 0.77),
}
BACK = "mountains|city|forest|ocean|desert"


QHD = {"wide": (2560, 1440), "portrait": (1440, 2560), "square": (2048, 2048)}
MAX_PIXELS = 2048**2


def dimensions(p):
    return (
        p.resolution
        or {"square": (1200, 1200), "portrait": (900, 1600), "wide": (1600, 900)}[
            p.shape
        ]
    )


def edit(q, last, catalog):
    if not last:
        return
    q = re.sub(r"^/image (?:edit |remix )?", "", q).removesuffix(
        " without changing anything else"
    )
    size_request = re.fullmatch(
        r"(?:(?:make|render|export|save|change|set|upgrade)(?: it| the image| the resolution)?(?: in| at| to| as)? )?(2k|qhd|standard)(?: resolution)?",
        q,
    )
    if size_request:
        return replace(
            last, resolution=() if size_request[1] == "standard" else QHD[last.shape]
        )
    m = re.fullmatch(
        r"(?:change|set) (?:the )?lighting to (" + "|".join(catalog["palettes"]) + ")",
        q,
    )
    if m:
        return replace(last, palette=m[1])
    if q in ("extend the scene to 16:9", "extend to 16:9", "extend it to 16:9"):
        return replace(last, shape="wide", resolution=())
    if last.scene == "assembly":
        from .assembly import edit_objects

        revised = edit_objects(last, q)
        if revised:
            return revised
        if q.startswith(
            (
                "add ",
                "replace ",
                "move ",
                "remove ",
                "make the ",
                "hide ",
                "show ",
                "rotate ",
                "delete ",
            )
        ):
            if not re.fullmatch(
                r"(?:rotate|show) (?:it|the character|them) (?:to the |to |face )?(?:left|right|front|wave|waving|idle)",
                q,
            ):
                raise ValueError(
                    "Use /image layers, then try ‘move layer 1 to 25% 80%’ or ‘rotate layer 2 45 degrees’."
                )
    if last.scene == "illustration":
        from .scene_tools import revise

        changed = revise(last, q)
        if changed:
            return changed
        setting = re.fullmatch(
            r"(?:change|replace|set) (?:the )?background (?:to|with) (?:a |an )?([a-z]+)",
            q,
        )
        if setting:
            name = {
                "city": "street",
                "mountains": "hills",
                "ocean": "coast",
                "desert": "dunes",
            }.get(setting[1], setting[1])
            if name in ENVIRONMENTS:
                return replace(last, environment=name)
        fade = re.fullmatch(
            r"(?:set |change )?(?:the )?(.+?) opacity (?:to )?(\d{1,3})%?", q
        )
        if fade:
            matches = [i for i, a in enumerate(last.layers) if a.name == fade[1]]
            if len(matches) != 1 or int(fade[2]) > 100:
                raise ValueError(
                    "Choose a unique layer and an opacity between 0 and 100%."
                )
            layers = list(last.layers)
            layers[matches[0]] = replace(
                layers[matches[0]], opacity=int(fade[2]) * 0.01
            )
            return replace(last, layers=tuple(layers))
    m = re.fullmatch(
        r"(?:change|replace|set) (?:the )?background (?:to|with) (?:a |an )?("
        + BACK
        + ")",
        q,
    )
    if m and last.scene not in FIGURES and last.scene not in catalog["photos"]:
        return replace(last, scene=m[1], recipe="")
    m = re.fullmatch(
        rf"(make|paint|recolor|move|remove|delete|rotate|replace|add|mask|enlarge|shrink|raise|lower) (?:the |a |an )?(?:({COLOR}) )?({NAMES}|it)(?: on the (left|right))?(?: (?:with |to |to the |on the )?(?:a |an )?({NAMES}|{COLOR}|left|right|above|below|center|circle|\d{{1,3}} degrees))?",
        q,
    )
    if not m:
        return
    action, tint, name, side, arg = m.groups()
    allowed = DRAWABLE if last.scene == "illustration" else SUBJECTS
    colors = SHADES if last.scene == "illustration" else COLORS
    if name != "it" and name not in allowed:
        return
    if action == "make" and arg not in colors:
        return
    if last.scene in FIGURES and name in (last.scene, "it") and arg in COLORS:
        return replace(last, color=arg)
    layers = list(last.layers)
    if action == "add" and name != "it":
        if len(layers) >= 20:
            raise ValueError("A scene supports up to 20 layers.")
        from .projects import choose

        candidates = list(POSITIONS.values())
        x, y = (
            POSITIONS[arg]
            if arg in POSITIONS
            else choose(
                candidates,
                lambda pt: sum(
                    max(0, (a.size + 0.36) / 2 - math.dist(pt, (a.x, a.y)))
                    for a in layers
                )
                + 0.03 * math.dist(pt, (0.5, 0.5)),
            )
        )
        layers.append(Layer(name, x, y, 0.36, tint or ""))
    else:
        matches = [i for i, a in enumerate(layers) if a.name == name or name == "it"]
        if not matches:
            raise ValueError(
                f"No editable {name} layer here. I can only edit separate layers."
            )
        if len(matches) > 1 and not side:
            raise ValueError("Which one, left or right?")
        i = (max if side == "right" else min)(matches, key=lambda i: layers[i].x)
        a = layers[i]
        if action in ("remove", "delete"):
            layers.pop(i)
        elif action == "replace" and arg in allowed:
            layers[i] = replace(a, name=arg)
        elif action == "move" and arg in POSITIONS:
            x, y = POSITIONS[arg]
            if last.scene == "illustration" and arg in ("left", "right", "center"):
                y = a.y
            layers[i] = replace(a, x=x, y=y)
        elif action in ("raise", "lower"):
            layers.insert(len(layers) if action == "raise" else 0, layers.pop(i))
        elif action == "rotate" and arg and arg.endswith(" degrees"):
            layers[i] = replace(a, angle=int(arg.split()[0]) % 360)
        elif action == "mask" and arg == "circle":
            layers[i] = replace(a, mask=arg)
        elif action in ("enlarge", "shrink"):
            layers[i] = replace(
                a,
                size=max(
                    0.06, min(1.2, a.size * (1.25 if action == "enlarge" else 0.8))
                ),
            )
        elif arg in colors and action in ("make", "paint", "recolor"):
            layers[i] = replace(a, color=arg)
        else:
            raise ValueError(
                "Try 'move the pine left' with a named layer, or 'recolor the robot blue'."
            )
    return replace(last, layers=tuple(layers))


def interpret(q, base, catalog):
    if "web" in q.split():
        return base
    key = ""
    if q.startswith("template "):
        key = q.split()[1]
        if key not in recipes():
            raise ValueError("Unknown template. Try /image templates nature")
    clean = re.sub(
        r"\b(?:no|without|exclude) (?:a |the )?(?:" + NAMES + r"|rain|snow|aurora)\b",
        "",
        q,
    )
    matches = list(
        re.finditer(rf"\b(?:({COLOR}) )?(?:(metal|glossy|matte) )?({NAMES})\b", clean)
    )
    resolution = re.search(r"\b(\d{2,5})x(\d{2,5})\b", q)
    if resolution:
        size = tuple(map(int, resolution.groups()))
        if min(size) < 64 or max(size) > 2560 or size[0] * size[1] > MAX_PIXELS:
            raise ValueError("Choose 64–2560 pixels per side, up to 4,194,304 pixels.")
        base = replace(base, resolution=size)
    for ratio, shape in (("16:9", "wide"), ("1:1", "square"), ("9:16", "portrait")):
        if ratio in q:
            base = replace(base, shape=shape, resolution=())
    if re.search(r"\b(?:2k|qhd)\b", q):
        if resolution:
            raise ValueError("Choose either 2K or explicit pixel dimensions.")
        base = replace(base, resolution=QHD[base.shape])
    elif not resolution and base.resolution in QHD.values():
        base = replace(base, resolution=QHD[base.shape])
    if not key and "3d" in q.split() and base.scene != "assembly":
        from .assembly import layout as assemble

        result = assemble(q, base)
        if result:
            return result
    if not key and base.scene in ("assembly", "illustration"):
        return base
    if not key and ("remix" in q or "variation" in q):
        return base
    if not key:
        arranged = compose(q, base)
        if arranged:
            return arranged
    background = re.search(r"\b(" + BACK + r")\b", clean)
    if (
        not key
        and len(matches) == 1
        and matches[0][3] in FIGURES
        and base.scene == matches[0][3]
        and not background
        and "2d" not in q
    ):
        m = matches[0]
        # Color and finish are independent modifiers in either order.
        tokens = clean.split()
        color = next((token for token in tokens if token in SHADES), base.color)
        finish = next(
            (token for token in tokens if token in ("metal", "glossy", "matte")),
            base.material,
        )
        return replace(base, color=color, material=finish)
    if base.scene in ("rocket", "galaxy") and not key:
        return base
    if any(m[3] not in SUBJECTS for m in matches):
        raise ValueError("Choose a supported illustrated object or a 3D subject.")
    if not key and not matches:
        return base
    if len(matches) > 20:
        raise ValueError("Choose up to 20 layers.")
    if key:
        layers = layout(key)
    else:
        layers = []
        for i, m in enumerate(matches):
            x, y = (i + 1) / (len(matches) + 1), 0.54
            if len(matches) == 2:
                x = 0.28 + 0.44 * i
                if "right of" in clean:
                    x = 1 - x
                if "above" in clean or "below" in clean:
                    x, y = 0.5, (x if "above" in clean else 1 - x)
            elif len(matches) == 1:
                if "left" in clean:
                    x = 0.25
                if "right" in clean:
                    x = 0.75
            else:
                cols = math.ceil(math.sqrt(len(matches)))
                x, y = (i % cols + 0.5) / cols, (i // cols + 0.5) / math.ceil(
                    len(matches) / cols
                )
            layers.append(
                Layer(
                    m[3],
                    x,
                    y,
                    (
                        0.58
                        if len(matches) == 1
                        else 0.43 if len(matches) == 2 else 0.85 / cols
                    ),
                    m[1] or "",
                    material=m[2] or "matte",
                )
            )
    return replace(
        base,
        scene=background[1] if background and not key else "canvas",
        layers=tuple(layers),
        recipe=key,
        pixel=key.startswith("pixel/") or "pixel" in q,
    )


def composite(p, catalog, draw, online):
    from PIL import Image, ImageFilter

    size = dimensions(p)
    palette = catalog["palettes"][p.palette]
    if p.scene == "canvas":
        if p.pixel:
            im = stage(p.recipe, size, palette)
        else:
            im = stage(p.recipe, tuple(v * 2 for v in size), palette).resize(
                size, Image.Resampling.LANCZOS
            )
    else:
        im = draw(replace(p, layers=()), catalog, online)
        if p.layers and p.scene not in FIGURES:
            im = im.filter(ImageFilter.GaussianBlur(2))
    if p.scene == "canvas" and not p.pixel:
        import numpy as np

        noise = (
            np.random.default_rng(p.seed)
            .normal(0, 1.6, (im.height, im.width))
            .astype("int16")
        )
        im = Image.fromarray(
            np.clip(np.asarray(im) + noise[:, :, None], 0, 255).astype("uint8")
        )
    for a in p.layers:
        paint(im, a, palette, p.pixel)
    return im
