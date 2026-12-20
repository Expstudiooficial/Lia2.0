"""Prism atlas. Each recipe specifies a subject and an independent scene graph."""

from dataclasses import dataclass
from functools import lru_cache
import math
import re

FACES = "cat fox panda lion owl frog dog bunny bear robot alien pig mouse koala tiger bat deer cow monkey elephant sheep wolf seal walrus penguin".split()
NATURE = "pine cactus flower mushroom palm volcano waterfall fir hills island".split()
CITY = (
    "building cabin lighthouse castle temple mill tower church factory bridge".split()
)
OBJECTS = "camera mug bottle watch lamp radio book gift ring headphones phone chair envelope key umbrella".split()
SPACE = "planet comet saucer shuttle moon crystal star potion wand sword crown shield portal helmet beacon".split()
ICONS = "play pause stop plus heart cloud home lock search check".split()
SHAPES = "triangle diamond hexagon octagon spiral wave sun orbit bloom bolt".split()
SCENES = "meadow canyon harbor valley ridge lake shore oasis cliff garden".split()
LAYOUTS = "spotlight reflection triptych closeup eclipse orbitals panorama tunnel split constellation".split()
GROUPS = {
    "character": (
        FACES,
        "crown headphones wand shield sword mug book camera flower umbrella".split(),
    ),
    "nature": (NATURE, [s + "-" + t for s in SCENES for t in ("flock", "meteor")]),
    "architecture": (CITY, [s + "-" + t for s in SCENES for t in ("road", "river")]),
    "pixel": (
        SPACE,
        "platform inventory arcade quest lives versus dungeon loot stage map".split(),
    ),
    "product": (OBJECTS, LAYOUTS),
    "fantasy": (
        SPACE,
        "planet comet saucer shuttle moon crystal star potion portal beacon".split(),
    ),
    "abstract": (
        SHAPES,
        "wheel lattice border mirror cascade fractal diagonal spiral arch cross".split(),
    ),
    "icon": (
        ICONS,
        "tab dock badge toggle tile toolbar pointer flag ribbon dial".split(),
    ),
    "diagram": (
        ICONS,
        "cycle fork sequence hub stack matrix funnel pyramid balance pair".split(),
    ),
    "studio": (NATURE + CITY, LAYOUTS),
}
COLORS = dict(
    red="#ff5547",
    blue="#3987fe",
    green="#50c996",
    gold="#ffc552",
    yellow="#ffe567",
    orange="#ff8b38",
    purple="#ae84ff",
    pink="#ff83ad",
    white="#fff6ec",
    black="#17172d",
    teal="#25cec3",
    silver="#bacee1",
)
SUBJECTS = set(FACES + NATURE + CITY + OBJECTS + SPACE + ICONS + SHAPES)


@dataclass(frozen=True)
class Layer:
    name: str
    x: float = 0.5
    y: float = 0.5
    size: float = 0.5
    color: str = ""
    angle: float = 0
    material: str = "matte"
    mask: str = ""
    opacity: float = 1.0
    variant: int = 0
    depth: float = 0.0


@lru_cache(maxsize=1)
def recipes():
    return {
        f"{family}/{subject}/{layout}": (family, subject, layout)
        for family, (subjects, layouts) in GROUPS.items()
        for subject in subjects
        for layout in layouts
    }


def layout(key):
    family, s, k = recipes()[key]

    def obj(x=0.5, y=0.5, z=0.54, name=s, a=0):
        return Layer(name, x, y, z, "", a)

    if family == "character":
        if k == "crown":
            return [obj(0.5, 0.55, 0.72), Layer(k, 0.5, 0.18, 0.32, "gold")]
        if k == "headphones":
            return [obj(0.5, 0.5, 0.74), Layer(k, 0.5, 0.39, 0.79, "teal")]
        return [obj(0.5, 0.46, 0.74), Layer(k, 0.69, 0.76, 0.32, "gold")]
    if family in ("nature", "architecture"):
        return [obj(0.5, 0.54, 0.49)]
    if family == "fantasy":
        return [obj(0.73, 0.25, 0.36, k), obj(0.4, 0.6, 0.62)]
    if family == "pixel":
        return {
            "platform": [obj(0.5, 0.53, 0.44)],
            "inventory": [obj(x, 0.5, 0.21) for x in (0.23, 0.5, 0.77)],
            "arcade": [obj(0.5, 0.46, 0.48)],
            "quest": [obj(0.5, 0.62, 0.44), obj(0.5, 0.22, 0.21, "crown")],
            "lives": [obj(0.5, 0.58, 0.52)]
            + [obj(x, 0.15, 0.13, "heart") for x in (0.2, 0.35, 0.5)],
            "versus": [obj(0.24, 0.5, 0.39), obj(0.76, 0.5, 0.39, "alien")],
            "dungeon": [obj(0.5, 0.53, 0.33), obj(0.8, 0.76, 0.15, "key")],
            "loot": [obj(0.5, 0.35, 0.38), obj(0.5, 0.72, 0.36, "gift")],
            "stage": [
                obj(0.5, 0.5, 0.5),
                obj(0.2, 0.25, 0.2, "star"),
                obj(0.8, 0.25, 0.2, "star"),
            ],
            "map": [
                obj(0.22, 0.74, 0.24),
                obj(0.52, 0.46, 0.24, "castle"),
                obj(0.8, 0.2, 0.24, "shield"),
            ],
        }[k]
    if family in ("product", "studio"):
        return {
            "spotlight": [obj(0.5, 0.48, 0.6)],
            "reflection": [obj(0.5, 0.33, 0.53), obj(0.5, 0.82, 0.39, a=180)],
            "triptych": [
                obj(0.2, 0.52, 0.28, a=20),
                obj(0.8, 0.52, 0.28, a=-20),
                obj(0.5, 0.49, 0.42),
            ],
            "closeup": [obj(0.48, 0.52, 1.08, a=-24)],
            "eclipse": [obj(0.55, 0.57, 0.6)],
            "orbitals": [obj()]
            + [
                obj(x, y, 0.19, "diamond")
                for x, y in ((0.22, 0.21), (0.79, 0.34), (0.29, 0.83))
            ],
            "panorama": [obj(0.32, 0.54, 0.51), obj(0.74, 0.46, 0.34, a=-18)],
            "tunnel": [obj(0.5, 0.5, 0.32)],
            "split": [obj(0.26, 0.26, 0.4), obj(0.74, 0.74, 0.4, a=180)],
            "constellation": [obj(0.5, 0.5, 0.42)]
            + [
                obj(x, y, 0.16, "star")
                for x, y in ((0.2, 0.36), (0.7, 0.19), (0.84, 0.72), (0.43, 0.85))
            ],
        }[k]
    if family == "icon":
        return [
            obj(
                *{
                    "tab": (0.25, 0.32, 0.27),
                    "dock": (0.5, 0.73, 0.27),
                    "badge": (0.5, 0.5, 0.48),
                    "toggle": (0.66, 0.5, 0.26),
                    "tile": (0.5, 0.5, 0.6),
                    "toolbar": (0.18, 0.5, 0.2),
                    "pointer": (0.5, 0.37, 0.31),
                    "flag": (0.53, 0.36, 0.32),
                    "ribbon": (0.5, 0.4, 0.39),
                    "dial": (0.5, 0.5, 0.32),
                }[k]
            )
        ]
    if family == "diagram":
        points = {
            "cycle": [(0.5, 0.16), (0.8, 0.65), (0.2, 0.65)],
            "fork": [(0.5, 0.2), (0.22, 0.73), (0.78, 0.73)],
            "sequence": [(0.18, 0.5), (0.5, 0.5), (0.82, 0.5)],
            "hub": [(0.5, 0.5), (0.16, 0.5), (0.84, 0.5), (0.5, 0.16), (0.5, 0.84)],
            "stack": [(0.5, 0.2), (0.5, 0.5), (0.5, 0.8)],
            "matrix": [(0.3, 0.3), (0.7, 0.3), (0.3, 0.7), (0.7, 0.7)],
            "funnel": [(0.15, 0.23), (0.5, 0.23), (0.85, 0.23), (0.5, 0.77)],
            "pyramid": [
                (0.5, 0.2),
                (0.34, 0.48),
                (0.66, 0.48),
                (0.18, 0.76),
                (0.5, 0.76),
                (0.82, 0.76),
            ],
            "balance": [(0.2, 0.34), (0.8, 0.66)],
            "pair": [(0.28, 0.5), (0.72, 0.5)],
        }[k]
        return [obj(x, y, 0.21) for x, y in points]
    if k in ("wheel", "spiral", "arch"):
        result = []
        for i in range(12):
            r = 0.34 if k != "spiral" else 0.053 + 0.032 * i
            a = i * math.pi / (11 if k == "arch" else 6)
            result.append(
                obj(
                    0.5 + r * math.cos(a),
                    (0.69 if k == "arch" else 0.5) - r * math.sin(a),
                    0.18,
                    a=math.degrees(a),
                )
            )
        return result
    if k in ("lattice", "border", "diagonal", "cross"):
        return [
            obj(0.14 + 0.24 * i, 0.14 + 0.24 * j, 0.2)
            for i in range(4)
            for j in range(4)
            if k == "lattice"
            or k == "border"
            and (i in (0, 3) or j in (0, 3))
            or i == j
            or k == "cross"
            and i + j == 3
        ]
    if k == "mirror":
        return [obj(0.5, 0.28, 0.41), obj(0.5, 0.72, 0.41, a=180)]
    if k == "cascade":
        return [
            obj(0.27 + i * 0.14, 0.25 + i * 0.16, 0.41 - i * 0.07) for i in range(4)
        ]
    return [obj(0.5, 0.5, 0.44)] + [
        obj(x, y, 0.24) for x in (0.2, 0.8) for y in (0.2, 0.8)
    ]


# Vector paths on a 100-unit artboard. Each command selects a primitive and ink.
# p polygon, e ellipse, r rounded rectangle, l stroke, b quadratic Bezier.
PATHS = {
    "pine": "r1 45 68 55 96 p0 50 4 88 78 12 78 p2 50 4 67 38 33 38",
    "fir": "r1 45 70 55 96 p0 50 24 92 85 8 85 p2 50 5 80 57 20 57 p0 50 2 70 36 30 36",
    "cactus": "r0 41 5 59 95 r0 11 31 26 63 r0 12 54 54 68 r0 73 18 89 52 r0 48 42 89 56 l2 48 16 48 78",
    "flower": "l0 50 47 50 96 e0 50 65 82 83 e2 33 4 67 43 e2 7 28 46 61 e2 54 28 93 61 e2 30 44 70 73 e1 36 28 64 54",
    "mushroom": "r2 32 37 68 94 e0 6 8 94 68 r0 6 42 94 63 e2 21 29 36 44 e2 55 19 76 40",
    "palm": "p1 35 96 48 31 57 31 51 96 p0 50 33 11 23 1 43 34 31 8 61 48 43 61 73 66 44 97 55 77 30 99 24 68 13 49 26 32 3",
    "volcano": "p0 1 90 38 37 63 37 99 90 p2 38 37 63 37 78 61 51 49 33 71 e1 44 14 61 31 e1 21 2 52 21",
    "waterfall": "r1 3 12 97 81 p0 23 13 72 13 80 90 16 90 l2 36 19 29 77 l2 53 24 55 67 e2 9 73 91 93",
    "hills": "p0 0 89 35 13 90 89 p2 23 39 35 13 55 41 36 32 p1 33 90 68 31 100 90",
    "island": "e2 59 7 91 39 e0 1 62 99 87 l1 43 70 56 33 b0 24 41 51 8 78 48 b0 31 19 64 10 69 36",
    "building": "r0 17 4 83 96 r1 38 73 62 96 "
    + " ".join(f"r2 {x} {y} {x+10} {y+10}" for x in (26, 45, 64) for y in (16, 35, 54)),
    "cabin": "r0 14 43 86 91 r1 28 58 48 91 r2 58 56 75 73 r1 66 14 76 42 p2 2 48 50 7 98 48",
    "lighthouse": "p2 23 93 39 28 61 28 77 93 p0 33 48 67 48 72 67 28 67 r1 33 12 67 34 r2 40 16 60 29 p0 26 12 50 1 74 12",
    "castle": "r0 5 33 95 92 r2 36 10 64 71 p1 29 22 50 2 71 22 r1 39 59 61 96 r2 6 19 18 42 r2 82 19 94 42",
    "temple": "p2 2 32 50 5 98 32 r2 3 81 97 93 r0 14 36 25 78 r0 44 36 55 78 r0 74 36 85 78",
    "mill": "p0 24 96 42 28 58 28 76 96 l2 15 8 85 75 l2 15 75 85 8 e1 42 34 58 50",
    "tower": "p0 8 96 42 36 58 36 92 96 65 96 50 64 35 96 r2 24 26 76 42 l2 50 3 50 26",
    "church": "r0 14 53 94 92 r2 14 33 43 92 p1 8 36 28 4 49 36 e1 21 43 36 58 p2 40 55 67 32 99 55",
    "factory": "r1 12 5 27 81 p0 5 94 5 56 35 31 35 56 65 31 65 56 95 31 95 94 r2 17 69 83 79",
    "bridge": "l0 1 72 99 72 l2 21 14 21 94 l2 79 14 79 94 b0 21 16 50 99 79 16 l0 1 62 21 16 l0 79 16 99 62",
    "camera": "r0 6 26 94 83 r0 32 14 68 34 e1 28 33 72 77 e2 38 43 62 67 r2 76 33 86 41",
    "mug": "e0 48 34 96 78 e1 58 43 87 69 r0 9 25 73 91 e2 9 18 73 33 e1 17 21 65 30",
    "bottle": "r0 21 29 79 95 r0 37 9 63 39 r1 34 2 66 14 r2 21 48 79 77 e1 40 53 60 73",
    "watch": "r0 31 2 69 98 e2 14 14 86 86 e1 21 21 79 79 l0 50 29 50 50 68 60",
    "lamp": "r1 19 86 81 93 l0 50 35 50 88 e2 34 30 66 62 p0 9 50 29 7 71 7 91 50",
    "radio": "l2 19 40 71 4 r0 6 29 94 89 e1 12 37 55 80 r2 61 41 88 48 e2 63 55 82 74",
    "book": "p0 4 12 50 24 96 12 96 81 50 94 4 81 l1 50 24 50 94 l2 15 31 40 38 l2 60 40 85 33",
    "gift": "r0 12 36 88 91 r2 5 25 95 44 e2 22 5 48 29 e2 52 5 78 29 r1 44 25 56 91",
    "ring": "e0 16 23 84 94 e1 25 32 75 85 p2 27 15 39 3 61 3 73 15 50 42",
    "headphones": "b0 11 65 10 -36 84 36 l0 84 36 89 65 r2 4 44 29 88 r2 71 44 96 88",
    "phone": "r0 23 3 77 97 r1 29 14 71 80 e2 45 84 55 94",
    "chair": "r0 17 4 83 60 r2 9 55 91 69 l0 22 67 17 96 l0 78 67 83 96",
    "envelope": "r0 4 18 96 82 l2 6 21 50 56 94 21",
    "key": "e0 7 5 61 59 e1 18 16 50 48 l0 52 50 92 90 94 73 77 74",
    "umbrella": "b2 32 80 50 109 50 69 l2 50 69 50 7 p0 2 48 14 26 36 14 64 14 86 26 98 48",
    "planet": "e0 14 14 86 86 b2 7 70 33 84 96 29 l2 6 69 13 56",
    "comet": "p2 5 56 98 3 51 94 e0 4 41 58 95 e1 18 56 41 79",
    "saucer": "e2 25 14 75 71 e0 1 39 99 77 e1 16 50 29 63 e1 44 50 57 63 e1 71 50 84 63",
    "shuttle": "p0 7 86 32 46 50 3 68 46 93 86 61 73 50 97 39 73 e2 39 38 61 60",
    "moon": "e0 6 6 94 94 e1 31 1 96 75",
    "crystal": "p0 50 1 91 35 50 99 9 35 p2 50 1 64 35 50 99 36 35",
    "star": "p0 50 2 63 35 99 37 71 59 81 96 50 75 19 96 29 59 1 37 37 35",
    "potion": "r2 35 6 65 62 e2 13 24 87 98 e0 21 32 79 90 r1 29 2 71 14 e2 33 44 46 57",
    "wand": "l0 11 91 71 31 p2 72 1 82 20 99 27 81 36 71 57 61 36 41 26 61 19",
    "sword": "p2 15 7 42 17 80 70 66 82 17 36 l0 51 91 91 51 l0 71 71 92 92",
    "crown": "p0 3 22 30 47 50 8 70 47 97 22 84 82 16 82 e2 42 49 58 65",
    "shield": "p0 6 18 50 3 94 18 88 67 50 98 12 67 p2 50 14 82 26 77 61 50 85",
    "portal": "e0 14 2 86 98 e1 23 11 77 89 e2 33 21 67 79 e1 38 30 62 70",
    "helmet": "e0 4 3 96 95 r1 12 21 88 69 b2 24 45 25 26 55 30 r2 32 78 68 90",
    "beacon": "p2 48 44 4 24 4 64 p2 52 44 96 24 96 64 p0 19 96 50 28 81 96 e0 36 21 64 49",
    "play": "p0 21 5 94 50 21 95",
    "pause": "r0 16 9 41 91 r0 59 9 84 91",
    "stop": "r0 10 10 90 90",
    "plus": "r0 39 5 61 95 r0 5 39 95 61",
    "heart": "e0 3 10 54 61 e0 46 10 97 61 p0 5 46 95 46 50 94",
    "cloud": "e0 2 34 48 80 e0 24 12 81 72 e0 60 42 98 80 r0 19 48 80 80",
    "home": "p0 1 44 50 2 99 44 85 44 85 91 61 91 61 64 39 64 39 91 15 91 15 44",
    "lock": "e0 22 4 78 70 e1 33 16 67 59 r0 11 39 89 95 e1 42 55 58 71",
    "search": "e0 3 3 74 74 e1 14 14 63 63 l0 61 61 95 95",
    "check": "l0 5 49 38 82 95 15",
    "triangle": "p0 50 4 96 90 4 90",
    "diamond": "p0 50 1 99 50 50 99 1 50",
    "hexagon": "p0 25 6 75 6 99 50 75 94 25 94 1 50",
    "octagon": "p0 30 1 70 1 99 30 99 70 70 99 30 99 1 70 1 30",
    "spiral": "l0 50 50 50 36 65 36 65 65 20 65 20 20 81 20 81 83 5 83",
    "wave": "b0 4 50 26 -20 50 50 b0 50 50 74 120 96 50",
    "sun": "e0 4 4 96 96 e2 22 22 78 78",
    "orbit": "e0 5 24 95 76 e1 14 33 86 67 e2 57 18 79 40",
    "bloom": "e0 30 1 70 99 e2 1 30 99 70 e0 35 35 65 65",
    "bolt": "p0 49 2 85 2 57 43 83 43 25 99 42 56 14 56",
}


def face(name):
    parts = []
    if name == "lion":
        parts.append("e2 2 6 98 99")
    if name == "sheep":
        for x in range(10, 80, 15):
            parts.append(f"e2 {x} 12 {x+26} 46")
    if name == "robot":
        parts.append("l2 50 31 50 9 e0 43 2 57 16")
    for x in (20, 80):
        if name in ("cat", "fox", "wolf", "bat", "tiger", "pig"):
            height = {"cat": 8, "fox": 1, "wolf": 4, "bat": 12, "tiger": 18, "pig": 20}[
                name
            ]
            parts.append(f"p0 {x-16} 48 {x} {height} {x+16} 48")
        elif name in ("koala", "bear", "mouse", "panda", "monkey", "elephant", "frog"):
            r = dict(
                koala=18, bear=13, mouse=20, panda=16, monkey=15, elephant=20, frog=12
            )[name]
            y = dict(elephant=52, monkey=54, frog=27).get(name, 31)
            parts.append(
                f"e1 {x-r} {y-r} {x+r} {y+r} e2 {x-r+5} {y-r+5} {x+r-5} {y+r-5}"
            )
        elif name == "bunny":
            parts.append(f"e0 {x-5} 0 {x+14} 58")
        elif name == "dog":
            parts.append(f"r1 {x-14} 23 {x+13} 82")
        elif name == "alien":
            parts.append(f"l0 {x} 11 50 49 e2 {x-7} 4 {x+7} 18")
        elif name in ("cow", "deer"):
            parts.append(f"l2 {x} 4 {x} 24 50 55")
    parts.append(
        "r0 8 24 92 90 r1 16 35 84 70" if name == "robot" else "e0 10 21 90 95"
    )
    parts.append(
        dict(
            tiger="p1 37 25 43 43 48 22 52 43 61 24",
            fox="p2 10 53 50 70 90 53 50 94",
            wolf="p1 22 32 50 63 78 32",
            penguin="e2 22 31 78 90",
            bat="p2 37 72 43 85 48 72 56 85 63 72",
            cow="e1 17 34 47 67",
            deer="l2 12 13 29 20 l2 88 13 71 20",
            seal="l1 5 64 34 71 l1 95 64 66 71",
            walrus="p2 34 70 35 99 46 70 65 99 66 70",
        ).get(name, "")
    )
    for x in (33, 67):
        if name in ("owl", "panda", "alien"):
            parts.append(f"e1 {x-16} 34 {x+16} 68")
        parts.append(f"e2 {x-9} 43 {x+9} 61 e1 {x-5} 47 {x+5} 58 e2 {x-4} 48 {x} 52")
    parts.append(
        {
            "pig": "e2 32 60 68 84 e1 39 68 46 77 e1 54 68 61 77",
            "elephant": "r2 42 57 58 99",
            "owl": "p2 41 61 59 61 50 78",
            "koala": "e1 42 51 58 76",
            "robot": "l2 39 79 61 79",
            "frog": "b1 25 65 49 90 75 65",
            "cow": "e2 25 60 75 85",
            "penguin": "p1 38 62 62 62 50 75",
            "alien": "e1 43 69 57 77",
        }.get(name, "p1 42 65 58 65 50 74 b1 42 76 50 83 58 76")
    )
    return " ".join(parts)


@lru_cache(maxsize=256)
def paths(name):
    raw = face(name) if name in FACES else PATHS[name]
    result = []
    for op, c, coords in re.findall(r"([perlb])([012]) ((?:-?\d+\s*)+)", raw):
        v = list(map(int, coords.split()))
        if op == "b":
            x, y, a, b, u, w = v
            v = [
                z
                for i in range(33)
                for t in (i / 32,)
                for z in (
                    (1 - t) ** 2 * x + 2 * t * (1 - t) * a + t * t * u,
                    (1 - t) ** 2 * y + 2 * t * (1 - t) * b + t * t * w,
                )
            ]
            op = "l"
        result.append((op, int(c), v))
    return result


def paint(canvas, layer, palette, pixel):
    from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageOps

    w, h = canvas.size
    size = round(min(w, h) * layer.size)
    n = 32 if pixel else size * 2
    stamp = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(stamp)
    colors = (COLORS.get(layer.color, palette[1]), "#13192f", "#fff0bf")
    for op, c, v in paths(layer.name):
        coords = [round(x * n / 100) for x in v]
        options = {
            "r": dict(radius=n // 10),
            "l": dict(width=max(1, n // 19), joint="curve"),
        }.get(op, {})
        {"p": d.polygon, "r": d.rounded_rectangle, "l": d.line, "e": d.ellipse}[op](
            coords, fill=colors[c], **options
        )
    if layer.mask:
        mask = Image.new("L", stamp.size)
        ImageDraw.Draw(mask).ellipse((0, 0, n - 1, n - 1), 255)
        stamp.putalpha(ImageChops.multiply(mask, stamp.getchannel("A")))
    if layer.material != "matte":
        light = Image.new("L", (1, n))
        light.putdata(
            [
                int(
                    118
                    + 82 * math.cos(y / n * (16 if layer.material == "metal" else 4))
                )
                for y in range(n)
            ]
        )
        stamp = Image.merge(
            "RGBA",
            (
                *ImageChops.overlay(
                    stamp.convert("RGB"), light.resize(stamp.size).convert("RGB")
                ).split(),
                stamp.getchannel("A"),
            ),
        )
    if layer.angle:
        stamp = stamp.rotate(
            layer.angle,
            expand=True,
            resample=Image.Resampling.NEAREST if pixel else Image.Resampling.BICUBIC,
        )
    stamp = stamp.resize(
        (round(size * stamp.width / n), round(size * stamp.height / n)),
        Image.Resampling.NEAREST if pixel else Image.Resampling.LANCZOS,
    )
    x, y = round(layer.x * w - stamp.width / 2), round(layer.y * h - stamp.height / 2)
    if not pixel:
        shadow = (
            stamp.getchannel("A")
            .filter(ImageFilter.GaussianBlur(size * 0.026))
            .point(lambda v: v * 0.38)
        )
        canvas.paste(
            "#060b24",
            (x, y + size // 23, x + stamp.width, y + size // 23 + stamp.height),
            shadow,
        )
    canvas.paste(stamp, (x, y), stamp)


def stage(key, size, palette):
    from PIL import Image, ImageDraw, ImageOps

    f, s, k = recipes()[key] if key else ("", "", "")
    top, sky, light, mid, ink = palette
    w, h = size
    im = ImageOps.colorize(Image.linear_gradient("L"), top, mid).resize(size)
    d = ImageDraw.Draw(im, "RGBA")

    def box(x, y, a, b):
        return (x * w, y * h, a * w, b * h)

    def line(points, c, width=0.012):
        d.line([(x * w, y * h) for x, y in points], c, max(1, round(width * w)))

    if f in ("nature", "architecture"):
        landscape, effect = k.split("-")
        d.ellipse(box(0.63, 0.08, 0.91, 0.36), light)
        for i in range(3):
            pts = [
                (x / 60, 0.4 + 0.14 * i + 0.09 * math.sin(x * 0.13 + i))
                for x in range(61)
            ]
            d.polygon(
                [(x * w, y * h) for x, y in pts + [(1, 1), (0, 1)]], (sky, mid, ink)[i]
            )
        if landscape in ("canyon", "cliff", "valley", "ridge"):
            v = {"canyon": 0.21, "cliff": 0.43, "valley": 0.04, "ridge": 0.33}[
                landscape
            ]
            d.polygon(
                [
                    (0, h * v),
                    (0.23 * w, h * (0.12 + v)),
                    (0.36 * w, h * 0.81),
                    (w, h * (1 - v)),
                    (w, h),
                    (0, h),
                ],
                ink,
            )
        if landscape in ("harbor", "lake", "shore", "oasis"):
            v = {"harbor": 0.65, "lake": 0.75, "shore": 0.84, "oasis": 0.93}[landscape]
            d.ellipse(box(-0.4, v, 1.4, 1.45), sky)
            for i in range(7):
                line(
                    [(0.11 + i * 0.09, v + 0.04), (0.16 + i * 0.09, v + 0.04)],
                    light,
                    0.006,
                )
        if landscape in ("garden", "meadow"):
            for i in range(22):
                x = i / 21
                y = 0.78 + 0.12 * math.sin(i * 15)
                line([(x, y), (x + 0.02, 1)], sky)
                if landscape == "garden":
                    d.ellipse(box(x - 0.03, y - 0.03, x + 0.03, y + 0.03), light)
        if effect in ("road", "river"):
            for i in range(42):
                t = i / 41
                x = 0.5 + 0.09 * math.sin(t * 7)
                line(
                    [(x - 0.14 * t, 0.72 + 0.28 * t), (x + 0.14 * t, 0.72 + 0.28 * t)],
                    sky if effect == "river" else light,
                    0.014,
                )
        if effect == "meteor":
            line([(0.32, 0.04), (0.08, 0.27)], light)
        if effect == "flock":
            for x, y in ((0.1, 0.2), (0.28, 0.11), (0.34, 0.24)):
                line([(x - 0.05, y), (x, y + 0.03), (x + 0.05, y)], light)
    elif f == "icon":
        shapes = {
            "tab": (0, 0.15, 0.51, 0.49),
            "dock": (0.04, 0.55, 0.96, 0.91),
            "badge": (0.13, 0.13, 0.87, 0.87),
            "toggle": (0.13, 0.31, 0.87, 0.69),
            "tile": (0.09, 0.09, 0.91, 0.91),
            "toolbar": (0.04, 0.34, 0.96, 0.66),
            "pointer": (0.21, 0.08, 0.79, 0.66),
            "flag": (0.13, 0.12, 0.92, 0.6),
            "ribbon": (0.21, 0.11, 0.79, 0.69),
            "dial": (0.16, 0.16, 0.84, 0.84),
        }
        if k == "flag":
            line([(0.13, 0.12), (0.13, 0.95)], light, 0.04)
        if k == "pointer":
            d.polygon(
                [(w * 0.26, h * 0.5), (w * 0.74, h * 0.5), (w * 0.5, h * 0.94)], ink
            )
        if k == "ribbon":
            d.polygon(
                [
                    (w * 0.28, h * 0.4),
                    (w * 0.72, h * 0.4),
                    (w * 0.72, h * 0.96),
                    (w * 0.5, h * 0.81),
                    (w * 0.28, h * 0.96),
                ],
                light,
            )
        d.rounded_rectangle(
            box(*shapes[k]),
            int(w * (0.32 if k in ("badge", "dial", "toggle") else 0.07)),
            ink,
            light,
            max(1, w // 100),
        )
        if k == "dial":
            d.arc(box(0.09, 0.09, 0.91, 0.91), 135, 340, sky, max(1, w // 24))
    elif f == "diagram":
        nodes = [(a.x, a.y) for a in layout(key)]
        edges = {
            "cycle": [(0, 1), (1, 2), (2, 0)],
            "fork": [(0, 1), (0, 2)],
            "hub": [(0, i) for i in range(1, 5)],
            "funnel": [(i, 3) for i in range(3)],
            "matrix": [(0, 1), (2, 3), (0, 2), (1, 3)],
            "pyramid": [(0, 1), (0, 2), (1, 3), (1, 4), (2, 4), (2, 5)],
        }
        for a, b in edges.get(k, zip(range(len(nodes) - 1), range(1, len(nodes)))):
            line([nodes[a], nodes[b]], light)
        for x, y in nodes:
            d.ellipse(
                box(x - 0.13, y - 0.13, x + 0.13, y + 0.13),
                ink,
                light,
                max(1, w // 120),
            )
    elif f == "pixel":
        if k == "platform":
            d.rectangle(box(0.18, 0.76, 0.82, 0.86), light)
        if k in ("arcade", "dungeon", "inventory"):
            d.rectangle(box(0.04, 0.07, 0.96, 0.93), ink, light, max(1, w // 28))
        if k == "map":
            line([(0.22, 0.74), (0.52, 0.46), (0.8, 0.2)], light)
        for i in range(15):
            d.rectangle(box(i / 15, 0.91, i / 15 + 0.04, 0.96), sky)
    else:
        if k == "spotlight":
            d.polygon([(0.4 * w, 0), (0.6 * w, 0), (w, h), (0, h)], (255, 244, 198, 45))
        if k == "split":
            d.polygon([(w, 0), (w, h), (0, h)], ink)
        if k == "reflection":
            line([(0, 0.61), (1, 0.61)], light)
        if k == "eclipse":
            d.ellipse(box(0.11, 0.07, 0.84, 0.8), light)
            d.ellipse(box(0.17, 0.09, 0.86, 0.78), ink)
        for i in range(8 if k == "tunnel" else 2):
            a = 0.035 + i * (0.052 if k == "tunnel" else 0.095)
            d.ellipse(
                box(a, a, 1 - a, 1 - a),
                outline=(255, 248, 203, 62),
                width=max(1, w // 340),
            )
    return im
