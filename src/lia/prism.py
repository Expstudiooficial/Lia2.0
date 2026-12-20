"""Prism, a seeded scene composer. The bundled catalog is the only input library."""

import hashlib
import io
import json
import math
from functools import lru_cache
import os
from pathlib import Path
import random
import re
import secrets
from dataclasses import dataclass, replace
from .atlas import Layer, recipes
from .scene_edit import interpret, edit as modify, composite

from .figures import FIGURES as CHARACTERS, render_figure
from .sculpt import SCULPTS

from .sculta import MODELS

FIGURES = CHARACTERS + SCULPTS + MODELS + ("assembly",)

ROOT = Path(__file__).parent / "data" / "image_templates"
ARCHIVE = (
    "https://raw.githubusercontent.com/scikit-image/scikit-image/v0.19.3/skimage/data/"
)
HELP = (
    "Try /image 3d orrery, vase, gear, pawn, saturn, observatory or lighthouse. Try /image islands, canyon or pagoda sunset 2k or /image 3d gold metal knot, bloom or coil. Try /image 3d robot waving, bunny, alien or bear. Scenes include mountains, forest, "
    "city, ocean, desert, galaxy and rocket. Use /image web galaxy for a verified "
    "archive download, /image remix night or /image variation to revise a scene."
)


@dataclass(frozen=True)
class Picture:
    scene: str
    palette: str
    shape: str
    seed: int
    weather: str = "clear"
    view: str = "auto"
    pose: str = "idle"
    layers: tuple[Layer, ...] = ()
    recipe: str = ""
    resolution: tuple = ()
    color: str = ""
    material: str = "matte"
    pixel: bool = False
    title: str = ""
    traced: bool = False
    camera: str = "eye"
    environment: str = ""
    features: tuple[str, ...] = ()


def verify(data, entry):
    # Positive generator tags are sufficient to reject, absence is never approval.
    if re.search(
        rb"stable diffusion|midjourney|dall[- ]?e|comfyui|trainedalgorithmicmedia|generativefill|adobe firefly",
        data,
        re.I,
    ):
        raise ValueError("Image rejected. Generator metadata detected.")
    if entry.get("verification_status") != "reviewed":
        raise ValueError("Unreviewed reference.")
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("Image rejected. It does not match the reviewed archive.")
    return data


def source(entry, online):
    if online:
        from urllib.request import build_opener, HTTPRedirectHandler

        class Direct(HTTPRedirectHandler):
            def redirect_request(self, *args):
                return None

        with build_opener(Direct).open(ARCHIVE + entry["file"], timeout=8) as response:
            data = response.read(2_000_001)
    else:
        data = (ROOT / entry["file"]).read_bytes()
    return verify(data, entry)


def cover_for(song):
    """Translate the track brief into an offline scene without sending chat text."""
    if song.backdrop:
        return song.backdrop
    words = set(song.theme.split())
    words.update(
        {"snowy": "snow", "rainy": "rain", "nighttime": "night", "sunrise": "dawn"}.get(
            w, w
        )
        for w in tuple(words)
    )
    catalog = library()
    rng = random.Random(song.seed)
    subjects = [
        *CHARACTERS,
        *SCULPTS,
        "pagoda",
        "jellyfish",
        "islands",
        "canyon",
        *catalog["scenes"],
    ]
    scene = next(
        (
            name
            for name in subjects
            if name in words or words.intersection(catalog["scenes"].get(name, []))
        ),
        None,
    )
    if not scene:
        scene = rng.choice(
            {
                "bossa": ["islands", "ocean"],
                "reggae": ["islands", "forest"],
                "cinematic": ["canyon", "islands"],
                "jazz": ["city", "pagoda"],
                "folk": ["pagoda", "forest"],
                "arcade": ["coil", "knot"],
                "classical": ["bloom", "pagoda"],
                "house": ["city", "ocean"],
                "lofi": ["forest", "city"],
                "trap": ["desert", "city"],
                "ambient": ["mountains", "forest", "ocean"],
                "synthwave": ["city", "mountains"],
                "rock": ["canyon", "mountains", "city"],
                "metal": ["knot", "canyon"],
                "country": ["desert", "mountains"],
                "orchestral": ["forest", "mountains"],
                "electronic": ["coil", "city"],
                "disco": ["city", "ocean"],
                "techno": ["knot", "city"],
                "chamber": ["pagoda", "forest"],
                "acoustic": ["forest", "islands"],
                "waltz": ["pagoda", "city"],
                "dnb": ["knot", "city"],
            }.get(
                song.style,
                ["city", "forest", "mountains", "islands", "canyon", "ocean"],
            )
        )
    palette = next((k for k in catalog["palettes"] if k in words), None)
    palette = palette or (
        "neon"
        if song.bpm >= 120 and song.dark
        else "night" if song.dark else "dawn" if song.bpm < 100 else "sunset"
    )
    weather = "clear"
    if scene not in FIGURES and scene not in catalog["photos"]:
        weather = next((k for k in ("rain", "snow", "aurora") if k in words), "clear")
    if song.theme and song.arranger >= 2:
        from .composition import _objects

        if list(_objects(song.theme)):
            try:
                art = plan(
                    f"/image {song.theme} {palette} wide seed {song.seed}",
                    catalog,
                    None,
                    None,
                )
                if art and art[0].layers:
                    return art[0]
            except ValueError:
                pass
    return Picture(scene, palette, "wide", song.seed, weather)


def plan(q, catalog, last, song):
    title = re.search(r'\b(?:title|caption) "([^"]{1,60})"', q)
    if title:
        rest = (q[: title.start()] + q[title.end() :]).strip()
        if last and rest in ("", "set", "add", "change", "/image remix"):
            return replace(last, title=title[1]), False
        result = plan(rest, catalog, last, song)
        if result:
            return replace(result[0], title=title[1]), result[1]
        return None
    if last and q == "remove title":
        return replace(last, title=""), False
    revised = modify(q, last, catalog)
    if revised:
        return revised, False
    cover = re.fullmatch(
        r"(?:make |create |generate )?(?:an? )?(?:album )?cover (?:for )?(?:it|my song|that song|the song|my track|the track)",
        q,
    )
    command = re.match(r"/image(?: |$)", q)
    natural = re.match(
        r"(?:(?:can|could) you )?(?:please )?(?:draw|paint|(?:generate|create|make)(?: me)? (?:an? )?(?:image|picture|illustration|wallpaper|poster)(?: of)?) ",
        q,
    )
    edit = last and re.fullmatch(
        r"(?:make it |change it to )(night|sunset|dawn|emerald|neon|wide|square|portrait)",
        q,
    )
    weather_edit = last and re.fullmatch(
        r"(?:add|make it|change it to) (?:an? )?(aurora|northern lights|rain|snow|clear|rainy|snowy)|(?:clear the sky|remove (?:the )?(?:snow|rain|aurora))",
        q,
    )
    if not natural and re.match(
        r"^(?:make|generate|create)(?: me)? (?:an? )?(?:3d|sculta|cad) (?:\w+ ){0,3}(?:"
        + "|".join(MODELS)
        + r")\b",
        q,
    ):
        natural = re.match(r"^\w+ ", q)
    if not natural and re.match(
        r"^(?:make|generate|create)(?: me)? (?:a |an )?3d (?:character|robot|bunny|bear|alien|rabbit|bloom|coil|knot)\b",
        q,
    ):
        natural = re.match(r"^\w+ ", q)
    figure_edit = (
        last
        and last.scene in FIGURES
        and re.fullmatch(
            r"(?:turn|rotate|make|show) (?:it|him|her|them|the character) (?:to the |to |face )?(left|right|front|wave|waving|idle)",
            q,
        )
    )
    if natural and re.search(
        r"\b(?:code|python|diagram|function|algorithm|graph|program|app|script)\b", q
    ):
        return None
    if not (command or natural or edit or weather_edit or figure_edit or cover):
        return None
    if cover or q in ("/image cover", "/image cover 2k", "/image cover qhd"):
        if not song:
            raise ValueError(
                "Make a song in this chat first, then ask for /image cover."
            )
        return (
            replace(
                cover_for(song),
                shape="square",
                resolution=(2048, 2048) if q.endswith(("2k", "qhd")) else (),
            ),
            False,
        )
    if command:
        q = q[command.end() :]
    elif natural:
        q = q[natural.end() :]
    q = re.sub(
        r"\b(?:without|no|exclude) (?:a |the )?(?:rain|snow|aurora|robot|bunny|bear|alien|city|forest|ocean|desert|mountains)\b",
        "",
        q,
    )
    q = re.sub(r"\b(snowing|snowfall|blizzard)\b", "snow", q)
    q = re.sub(r"\b(raining|downpour|drizzle)\b", "rain", q)
    if re.search(r"\b(midnight|moonlit|nighttime|dusk|after dark)\b", q):
        q += " night"
    if re.search(r"\b(sunrise|morning|daybreak)\b", q):
        q += " dawn"
    if "moody" in q or "gloomy" in q:
        q += " night"
    if "peaceful" in q or "serene" in q:
        q += " dawn"
    if "cyberpunk" in q:
        q += " neon"
    words = set(re.findall(r"\w+", q))
    remix = bool(figure_edit or edit or weather_edit or words & {"remix", "variation"})
    if remix and not last:
        raise ValueError("Create an image in this chat before remixing it.")
    base = last if remix else Picture("", "sunset", "wide", secrets.randbits(32))
    scene = next(
        (
            name
            for name, aliases in catalog["scenes"].items()
            if words.intersection(aliases)
        ),
        base.scene,
    )
    match = re.search(r"\bseed (\d{1,10})\b", q)
    figure = next(
        (
            name
            for name in FIGURES
            if name != "assembly"
            and name in words
            and (name != "bloom" or "3d" in words)
        ),
        None,
    )
    if (
        figure in MODELS
        and not words.intersection({"3d", "sculta", "cad"})
        and not remix
    ):
        figure = None
    if "rabbit" in words:
        figure = "bunny"
    if figure or ("character" in words and not scene):
        scene = figure or random.Random(int(match[1]) if match else base.seed).choice(
            CHARACTERS
        )
    if words & {"pagoda", "sakura"}:
        scene = "pagoda"
    if not q.startswith("template ") and words & {"island", "islands", "archipelago"}:
        scene = "islands"
    if not q.startswith("template ") and words & {"canyon", "mesa", "buttes"}:
        scene = "canyon"
    if "jellyfish" in words:
        scene = "jellyfish"
    if "web" in words and scene not in catalog["photos"]:
        raise ValueError(HELP)
    palette = next((k for k in catalog["palettes"] if k in words), base.palette)
    shape = next((k for k in ("wide", "square", "portrait") if k in words), base.shape)
    if "seed" in words and not match:
        raise ValueError(HELP)
    seed = (
        int(match[1])
        if match
        else secrets.randbits(32) if "variation" in words else base.seed
    )
    weather = base.weather
    if weather_edit and not weather_edit[1]:
        weather = "clear"
    else:
        effects = {
            dict(snowy="snow", rainy="rain").get(w, w)
            for w in words & {"snow", "rain", "snowy", "rainy", "aurora", "clear"}
        }
        if "northern lights" in q:
            effects.add("aurora")
        if len(effects) > 1:
            raise ValueError("Choose one sky effect: aurora, snow, rain or clear.")
        if effects:
            weather = effects.pop()
    if scene in catalog["photos"] and weather != "clear":
        raise ValueError(
            "Sky effects work on illustrated scenes only. Try /image forest night aurora."
        )
    view = next((v for v in ("front", "left", "right") if v in words), base.view)
    pose = (
        "wave"
        if words & {"wave", "waving"}
        else "idle" if "idle" in words else base.pose
    )
    spec = interpret(
        q,
        replace(
            base,
            scene=scene,
            palette=palette,
            shape=shape,
            seed=seed,
            weather=weather,
            view=view,
            pose=pose,
        ),
        catalog,
    )
    if spec.scene == "illustration":
        return spec, False
    if spec.scene == "assembly":
        scene = "assembly"
    if scene in SCULPTS + MODELS:
        from .atlas import COLORS

        spec = replace(
            spec,
            scene=scene,
            layers=(),
            color=next((k for k in COLORS if k in words), base.color),
            material=next(
                (k for k in ("metal", "glossy", "matte") if k in words), base.material
            ),
        )
    if scene in ("canyon", "islands"):
        spec = replace(spec, scene=scene, layers=())
    if scene == "jellyfish":
        if weather != "clear":
            raise ValueError("Choose clear for underwater scenes.")
        spec = replace(spec, scene=scene, layers=())
    if scene == "pagoda":
        spec = replace(spec, scene=scene, layers=())
        if weather == "aurora":
            raise ValueError("Choose rain, snow or clear for the pagoda.")
    if "path traced" in q or "path tracing" in q or "cycles" in words:
        if spec.scene not in FIGURES:
            raise ValueError("Choose a 3D character or sculpture for Cycles.")
        spec = replace(spec, traced=True)
    if "raster" in words:
        spec = replace(spec, traced=False)
    if spec.scene not in FIGURES:
        spec = replace(spec, traced=False)
    if spec.traced or spec.scene == "assembly":
        for camera in ("high", "low", "eye"):
            if camera + " angle" in q:
                spec = replace(spec, camera=camera)
    if not spec.scene:
        raise ValueError(HELP)
    if spec.scene == "canvas" and weather != "clear":
        raise ValueError("Choose a landscape background to add weather.")
    if spec.scene in FIGURES and weather != "clear":
        raise ValueError("Choose a clear studio background for 3D characters.")
    return spec, "web" in words


def draw(spec, catalog, online=False):
    from PIL import Image, ImageDraw, ImageColor, ImageOps

    if spec.title:
        from PIL import ImageFont

        from .scene_edit import dimensions

        w, h = dimensions(spec)
        # Reserve a strip before layout rather than covering feet or wheels.
        end = round(0.872 * h)
        content = draw(replace(spec, title="", resolution=(w, end)), catalog, online)
        poster = Image.new("RGB", (w, h), "#0d1122")
        poster.paste(content, (0, 0))
        d = ImageDraw.Draw(poster, "RGBA")
        title = spec.title
        font = ImageFont.load_default(
            size=max(6, round(min(h * 0.066, w * 1.35 / len(title))))
        )
        d.rectangle((0, end, w, h), (10, 13, 35, 255))
        d.text((w * 0.5, h * 0.936), title, font=font, anchor="mm", fill="#fff2cb")
        return poster
    if (
        spec.traced
        and spec.scene in FIGURES
        and (not spec.layers or spec.scene == "assembly")
    ):
        from .scene_edit import dimensions
        from .optics import trace

        return trace(spec, catalog["palettes"][spec.palette], dimensions(spec))
    if spec.scene == "assembly":
        from .raster3d import render
        from .scene_edit import dimensions

        return render(spec, catalog["palettes"][spec.palette], dimensions(spec))
    if spec.scene == "mountains" and not spec.layers:
        from .illustration import render
        from .scene_edit import dimensions

        # Preserve the exported scene name and edits of pre-existing mountain projects.
        view = replace(
            spec,
            environment=("hills", "lake", "lake", "hills")[spec.seed % 4],
            features=("alpine",),
        )
        return render(view, catalog["palettes"][spec.palette], dimensions(spec))
    if spec.scene == "illustration":
        from .illustration import render
        from .scene_edit import dimensions

        return render(spec, catalog["palettes"][spec.palette], dimensions(spec))
    if spec.layers or spec.scene == "canvas":
        return composite(spec, catalog, draw, online)
    rng = random.Random(spec.seed)
    from .scene_edit import dimensions

    w, h = dimensions(spec)
    top, sky, light, mid, ink = map(
        ImageColor.getrgb, catalog["palettes"][spec.palette]
    )
    if spec.scene in MODELS:
        from .sculta import preview

        return preview(spec, catalog["palettes"][spec.palette], (w, h))
    if spec.scene in SCULPTS:
        from .sculpt import preview

        return preview(spec, catalog["palettes"][spec.palette], (w, h))
    if spec.scene in ("canyon", "islands"):
        from .horizons import paint

        return paint(spec, (top, sky, light, mid, ink), (w, h))
    if spec.scene == "jellyfish":
        from .medusa import paint

        return paint(spec, catalog["palettes"][spec.palette], (w, h))
    if spec.scene == "pagoda":
        from .inklake import paint

        return paint(spec, catalog["palettes"][spec.palette], (w, h))
    if spec.scene in FIGURES:
        return render_figure(spec, (w, h), (top, sky, light, mid, ink))

    def blend(a, b, t):
        return tuple(round(x + (y - x) * t) for x, y in zip(a, b))

    im = Image.new("RGB", (w, h))
    pen = ImageDraw.Draw(im)
    layout = random.Random(spec.seed ^ 911)
    horizon = int(h * layout.uniform(0.58, 0.8))
    for y in range(h):
        pen.line((0, y, w, y), blend(top, sky, min(1, y / horizon)))
    cx, cy = int(w * layout.uniform(0.18, 0.82)), int(h * layout.uniform(0.16, 0.42))
    radius = int(min(w, h) * layout.uniform(0.055, 0.185))
    for i in range(160):
        x, y = rng.randrange(w), rng.randrange(horizon)
        pen.point((x, y), light)
        if i % 15 == 0:
            pen.line((x - 3, y, x + 3, y), light)
            pen.line((x, y - 3, x, y + 3), light)
    entry = catalog["photos"].get(spec.scene)
    if entry:
        photo = Image.open(io.BytesIO(source(entry, online)))
        side = int(min(w, h) * 0.76)
        left = (w - side) // 2
        y = (h - side) // 2
        pen.rectangle((0, 0, w, h), ink)
        origin = rng.random() * math.tau
        for i in range(9):
            r = side * (0.54 + i * 0.035)
            pen.ellipse(
                (w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r),
                outline=blend(mid, ink, i / 10),
                width=2,
            )
        for i in range(100):
            angle = origin + i * math.tau / 100
            x = w / 2 + math.cos(angle) * side * 0.66
            dot_y = h / 2 + math.sin(angle) * side * 0.66
            if rng.random() < 0.28:
                pen.ellipse((x - 3, dot_y - 3, x + 3, dot_y + 3), light)
        pen.rectangle((left - 6, y - 6, left + side + 6, y + side + 6), light)
        im.paste(ImageOps.fit(photo, (side, side)), (left, y))
        for i in range(38):
            x = left + i * side / 38
            pen.line(
                (x, y + side + 16, x, y + side + (33 if i % 4 == 0 else 24)),
                sky,
                width=3,
            )
        return im
    # Independent randomness keeps the landscape fixed through weather changes.
    fx = random.Random(spec.seed ^ 0xA832)
    if spec.weather == "aurora":
        from PIL import ImageFilter

        veil = Image.new("RGBA", im.size)
        brush = ImageDraw.Draw(veil)
        for band in range(2):
            phase = fx.random() * math.tau
            for x in range(w):
                u = x / w
                base = int(
                    h
                    * (
                        0.23
                        + 0.085 * band
                        + 0.07 * math.sin(7 * u + phase)
                        + 0.018 * math.sin(17 * u)
                    )
                )
                strength = (0.6 + 0.4 * math.sin(11 * u + phase)) * fx.uniform(0.55, 1)
                for j in range(32):
                    y = base - j * h * 0.006
                    rgb = blend((92, 255, 194), (152, 93, 252), j / 31)
                    brush.line(
                        (x, y, x, y - h * 0.006),
                        rgb + (int(215 * strength * (1 - j / 32) ** 2),),
                    )
        veil = veil.filter(ImageFilter.GaussianBlur(3))
        im.paste(veil, mask=veil.getchannel("A"))
    pen.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), light)
    for j in range(4):
        color = blend(mid, ink, j / 3)
        phase = rng.random() * 6
        if spec.scene == "city":
            x = -10
            while x < w:
                width = rng.randint(32, 90)
                y = horizon - int(h * rng.uniform(0.08, 0.38) * (1 - j * 0.2))
                pen.rectangle((x, y, x + width, horizon), color)
                if rng.random() < 0.25:
                    pen.line((x + 15, y, x + 15, y - 42), color, width=3)
                for a in range(x + 6, x + width - 6, 10):
                    for b in range(y + 10, horizon, 15):
                        if rng.random() < 0.26:
                            pen.rectangle(
                                (a, b, a + 3, b + 6), blend(color, light, 0.7)
                            )
                x += width + 4
            continue
        points = []
        rough = 0
        for x in range(-4, w + 5, 4):
            rough = 0.96 * rough + rng.uniform(-5, 5)
            level = (
                horizon / h
                - 0.24
                + 0.067 * j
                + 0.056 * math.sin(phase + x / w * 6)
                + 0.02 * math.sin(phase + x / w * 11)
            )
            if spec.scene == "ocean":
                level = (
                    horizon / h
                    - 0.11
                    + 0.034 * j
                    + 0.012 * math.sin(phase + x / w * 14)
                )
            y = int(level * h + (rough if spec.scene in ("mountains", "forest") else 0))
            points.append((x, y))
        pen.polygon(points + [(w, h), (0, h)], color)
        if spec.scene == "forest":
            for x, y in points[::3]:
                height = rng.randint(17, 45) * (1 + j * 0.6)
                for k in range(3):
                    a = y - height + k * height * 0.22
                    b = (k + 2) * height * 0.045
                    pen.polygon(
                        [
                            (x, a),
                            (x - b, a + 0.56 * height),
                            (x + b, a + 0.56 * height),
                        ],
                        color,
                    )
    if spec.scene != "desert":
        # Broken reflections sample a mirrored scanline with increasing displacement.
        pixels = im.load()
        for y in range(horizon, h):
            depth = (y - horizon) / (h - horizon)
            sy = horizon - 1 - (y - horizon)
            pen.line((0, y, w, y), blend(mid, ink, depth))
            for x in range(0, w, 12):
                dx = int(rng.gauss(0, 3 + depth * 18))
                color = pixels[max(0, min(w - 1, x + dx)), sy]
                if (
                    abs(x - cx) < rng.random() * radius * (1.2 - depth)
                    and rng.random() < 0.21
                ):
                    color = light
                pen.line(
                    (x, y, x + rng.randint(6, 23), y),
                    blend(color, ink, 0.18 + 0.44 * depth),
                )
    if spec.weather in ("rain", "snow"):
        overlay = ImageDraw.Draw(im, "RGBA")
        for _ in range(w * h // 750):
            x, y = fx.randrange(w), fx.randrange(h)
            size = fx.choice((1, 1, 1, 2, 3))
            if spec.weather == "snow":
                overlay.ellipse(
                    (x, y, x + 2 * size, y + 2 * size), (245, 250, 255, 50 + 55 * size)
                )
            else:
                overlay.line(
                    (x, y, x - 3 * size, y + 10 * size),
                    (175, 215, 255, 30 + 20 * size),
                    1,
                )
    return im


@lru_cache(maxsize=1)
def library():
    return json.loads((ROOT / "catalog.json").read_text(encoding="utf8"))


def soundtrack(spec):
    style = {
        **{name: "classical" for name in MODELS},
        "jellyfish": "ambient",
        "islands": "bossa",
        "canyon": "cinematic",
        "bloom": "classical",
        "coil": "arcade",
        "knot": "jazz",
        "pagoda": "folk",
        "canvas": "lofi",
        "assembly": "cinematic",
        "illustration": {
            "room": "jazz",
            "table": "lofi",
            "lunar": "ambient",
            "street": "house",
        }.get(spec.environment, "cinematic"),
        "robot": "house",
        "bunny": "lofi",
        "alien": "synthwave",
        "bear": "ambient",
        "city": "house",
        "forest": "lofi",
        "mountains": "synthwave",
        "desert": "trap",
        "ocean": "ambient",
        "galaxy": "ambient",
        "rocket": "synthwave",
    }[spec.scene]
    parts = {
        "city": "marimba",
        "forest": "piano guitar",
        "ocean": "flute strings",
        "galaxy": "choir bells",
    }.get(spec.scene, "strings marimba")
    key = "d minor" if spec.palette in ("night", "neon") else "g major"
    if spec.weather == "snow":
        parts += " bells"
    elif spec.weather == "rain":
        parts += " piano"
    elif spec.weather == "aurora":
        parts += " choir"
    return f"/music {style} {parts} {key} 20s seed {spec.seed}"


def image_turn(text, last, song, *, snapshot=None, cancel=None):
    q = " ".join(text.lower().strip(" .!?").split())
    if q.startswith("/image templates"):
        words = q.split()[2:]
        keys = [key for key in recipes() if all(w in key for w in words)]
        return (
            f"{len(keys)} matches. Try /image template followed by a key.\n"
            + "\n".join(keys[:25]),
            last,
        )
    try:
        catalog = library()
        if q in (
            "/image layers",
            "/image inspect",
            "show the image layers",
            "list the layers",
        ):
            from .scene_tools import describe

            return (describe(last) if last else "Create an image first."), last
        if q.startswith("/image plan "):
            from .scene_tools import describe

            preflight = plan("/image " + q[12:], catalog, last, song)
            if not preflight:
                return HELP, last
            return describe(preflight[0], q), last
        request = (snapshot, False) if snapshot else plan(q, catalog, last, song)
        if not request:
            return None
        spec, online = request
        original_title = re.search(r'\b(?:title|caption) "([^"]{1,60})"', text, re.I)
        if spec.title and original_title:
            spec = replace(spec, title=original_title[1])
        if (
            cancel
            and spec.traced
            and (not spec.layers or spec.scene == "assembly")
            and not spec.title
        ):
            from .optics import trace
            from .scene_edit import dimensions

            im = trace(
                spec, catalog["palettes"][spec.palette], dimensions(spec), cancel=cancel
            )
        else:
            im = draw(spec, catalog, online)
        if cancel and cancel.is_set():
            return "Render cancelled.", last
        folder = (
            Path(os.getenv("LIA_IMAGE_DIR") or Path.home() / "Pictures" / "LIA")
            .expanduser()
            .resolve()
        )
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"Prism-{spec.scene}-{spec.seed}-{secrets.token_hex(4)}.png"
        from PIL.PngImagePlugin import PngInfo

        info = PngInfo()
        info.add_text("Software", "LIA Prism procedural render")
        credit = catalog["photos"].get(spec.scene, {}).get("credit", "")
        info.add_text("Source", credit)
        im.save(path, pnginfo=info)
        from .projects import save

        project_path = save(spec, path)
        if spec.scene in FIGURES:
            from .model_export import export, audit

            try:
                model = export(spec, catalog["palettes"][spec.palette], path)
                credit = f"[Save 3D model (GLB)]({model.as_uri()})"
                project = path.with_suffix(".blend")
                if project.is_file():
                    credit += f" · [Save Blender project]({project.as_uri()})"
                else:
                    credit += "\n\nIn Blender, choose File → Import → glTF 2.0."
                credit += audit(model)
            except OSError:
                credit = "The PNG was saved, but writing the 3D model failed."
        if spec.scene == "illustration":
            from .scene_tools import issues, gaps

            missing = gaps(q, spec)
            credit = f"{spec.environment} · {len(spec.layers)} editable layers · /image layers"
            if missing:
                credit += (
                    "\n\nI couldn't map these words to objects — "
                    + ", ".join(missing)
                    + "."
                )
            notes = issues(spec)
            if notes:
                credit += "\n\n" + " ".join(notes)
        return (
            f"Prism · {spec.recipe or spec.scene} · {spec.palette} · {spec.shape} · {im.width}×{im.height} · {spec.weather} · seed {spec.seed}\n\n"
            f"[Open PNG]({path.as_uri()})\n\n{path}\n\n[Project]({project_path.as_uri()}){(' · '+credit) if credit else ''}"
        ), spec
    except ImportError:
        return (
            "Prism requires Pillow and 3D scenes need NumPy. Install the images extra for LIA.",
            last,
        )
    except ValueError as exc:
        return str(exc), last
    except InterruptedError:
        return "Render cancelled.", last
    except OSError:
        return (
            "Prism couldn't read the verified source or save the PNG. Try an offline scene.",
            last,
        )


def progressive(spec, cancel=None):
    """Emit a small proof followed by the full render, unless cancelled."""
    from .scene_edit import dimensions

    w, h = dimensions(spec)
    if max(w, h) > 400:
        scale = 400 / max(w, h)
        yield draw(
            replace(spec, resolution=(round(w * scale), round(h * scale))), library()
        )
    if not cancel or not cancel.is_set():
        yield draw(spec, library())
