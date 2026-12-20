"""Parametric props, architecture and figures assembled in local 3D space."""

import math
from .brush import mix
from .meshkit import rotate

INK = "#1c253e"
WHITE = "#f4efdf"
BRASS = "#db9953"
LIGHT = "#ffe6a1"


def astronaut(b, p, c, f):
    suit = c or WHITE
    stripe = "#ff6540"
    rubber = "#414c6c"
    b.box("Oxygen pack", (0, 0.48, -0.157), (0.408, 0.407, 0.222), rubber, "metal")
    b.box("Jacket", (0, 0.446, 0), (0.39, 0.396, 0.316), suit, f, bevel=0.38)
    b.oval("Collar", (0, 0.64, 0), (0.217, 0.067, 0.201), rubber, "metal")
    b.oval("Helmet", (0, 0.797, 0), (0.27, 0.247, 0.251), suit, f, power=0.91, n=36)
    b.oval(
        "Gasket",
        (0, 0.798, 0.143),
        (0.234, 0.187, 0.134),
        INK,
        "glossy",
        power=0.78,
        n=32,
    )
    b.oval(
        "Gold visor",
        (0, 0.797, 0.166),
        (0.216, 0.171, 0.128),
        "#915427",
        "metal",
        power=0.84,
        n=36,
    )
    b.oval(
        "Reflective sky",
        (0, 0.849, 0.182),
        (0.197, 0.105, 0.118),
        "#c68b4c",
        "metal",
        power=0.84,
    )
    b.oval(
        "Glint",
        (-0.089, 0.886, 0.29),
        (0.043, 0.012, 0.007),
        "#ffeece",
        "emissive",
        matrix=rotate(0, 0, 17),
        n=12,
    )
    b.box("Flight computer", (0, 0.485, 0.179), (0.232, 0.165, 0.075), rubber, "metal")
    b.box("Display", (0, 0.517, 0.218), (0.181, 0.044, 0.014), "#52ccda", "emissive")
    for j in range(3):
        b.oval(
            "Key",
            ((j - 1) * 0.059, 0.452, 0.222),
            (0.014, 0.014, 0.009),
            [LIGHT, stripe, WHITE][j],
            "glossy",
            n=12,
        )
    for side in (-1, 1):
        x = 0.109 * side
        b.box("Boot", (x, 0.086, 0.041), (0.197, 0.162, 0.277), suit, f, bevel=0.346)
        b.box("Sole", (x, 0.025, 0.048), (0.21, 0.045, 0.292), INK)
        b.rod("Trousers", (x, 0.097, 0), (x, 0.341, 0), 0.092, suit, f, end=0.103)
        for y in (0.142, 0.186, 0.23):
            b.rod(
                "Joint",
                (x, y, 0),
                (x, y + 0.025, 0),
                0.102,
                stripe if y == 0.23 else rubber,
            )
        b.rod(
            "Comms pad",
            (0.244 * side, 0.785, 0),
            (0.29 * side, 0.785, 0),
            0.078,
            rubber,
            "metal",
        )
        a = (0.216 * side, 0.544, 0)
        waving = side == 1 and p.pose == "wave"
        e = (0.397 * side, 0.567, 0.039) if waving else (0.293 * side, 0.413, 0.009)
        hand = (0.421, 0.773, 0.049) if waving else (0.292 * side, 0.296, 0.092)
        b.rod("Sleeve", a, e, 0.086, suit, f)
        b.oval("Shoulder", a, (0.09, 0.09, 0.093), suit, f)
        b.oval("Elbow", e, (0.085, 0.087, 0.089), rubber)
        b.rod("Forearm", e, hand, 0.074, suit, f, end=0.066)
        wrist = tuple(v * 0.27 + t * 0.73 for v, t in zip(e, hand))
        b.rod("Cuff", wrist, hand, 0.077, stripe)
        b.oval("Glove", hand, (0.073, 0.089, 0.073), suit, f)
        b.oval(
            "Thumb",
            (hand[0] - 0.054 * side, hand[1] + 0.026, hand[2] + 0.047),
            (0.036, 0.054, 0.039),
            rubber,
        )


def rocket(b, c, f):
    enamel = c or "#e74f38"
    accent = mix(enamel, INK, 0.23)
    b.lathe(
        "Aluminum hull",
        (0, 0, 0),
        [
            (0.077, 0.002),
            (0.08, 0.121),
            (0.159, 0.153),
            (0.286, 0.18),
            (0.537, 0.181),
            (0.654, 0.166),
            (0.77, 0.125),
            (0.86, 0.074),
            (0.915, 0.001),
        ],
        WHITE,
        "ceramic",
        n=36,
    )
    b.lathe(
        "Nose cone",
        (0, 0, 0),
        [
            (0.699, 0.001),
            (0.701, 0.158),
            (0.741, 0.146),
            (0.816, 0.12),
            (0.911, 0.075),
            (0.99, 0.019),
            (1, 0.001),
        ],
        enamel,
        f,
        n=36,
    )
    b.lathe(
        "Band",
        (0, 0, 0),
        [(0.162, 0.148), (0.166, 0.16), (0.222, 0.173), (0.229, 0.16)],
        enamel,
        f,
    )
    b.lathe(
        "Nozzle",
        (0, 0, 0),
        [(0.018, 0.123), (0.014, 0.131), (0.116, 0.083), (0.144, 0.003)],
        "#49516a",
        "metal",
    )
    b.rod(
        "Window rim", (0, 0.493, 0.144), (0, 0.493, 0.181), 0.113, accent, "metal", n=28
    )
    b.oval(
        "Porthole", (0, 0.493, 0.179), (0.091, 0.091, 0.022), "#184e78", "glossy", n=28
    )
    for j in range(10):
        theta = math.tau * j / 10
        b.oval(
            "Rivet",
            (0.102 * math.cos(theta), 0.493 + 0.102 * math.sin(theta), 0.181),
            (0.006,) * 3,
            WHITE,
            "metal",
            n=10,
        )
    for side in (-1, 1):
        b.oval(
            "Fin",
            (0.20 * side, 0.183, 0),
            (0.065, 0.204, 0.034),
            enamel,
            f,
            matrix=rotate(0, 0, side * 22),
        )
        b.rod(
            "Fin foot",
            (0.257 * side, 0.089, 0),
            (0.274 * side, 0.008, 0),
            0.035,
            accent,
            "metal",
            end=0.051,
        )
    b.oval(
        "Aft fin",
        (0, 0.182, -0.185),
        (0.039, 0.178, 0.076),
        enamel,
        f,
        matrix=rotate(0, 24, 0),
    )


def pet(b, p, name, r, c, f):
    coat = (
        c
        or {
            "fox": "#de6826",
            "dog": "#d29559",
            "cat": "#897578",
            "wolf": "#888e9a",
            "deer": "#ac6b44",
        }[name]
    )
    ivory = "#ffefda"
    dark = mix(coat, INK, 0.55)
    is_deer = name == "deer"
    b.oval("Haunches", (0, 0.352, 0), (0.246, 0.309, 0.225), coat, f)
    b.oval("Bib", (0, 0.375, 0.145), (0.168, 0.226, 0.103), ivory)
    for side in (-1, 1):
        x = 0.133 * side
        b.oval("Paw", (x, 0.077, 0.131), (0.101, 0.078, 0.147), dark, f)
        b.oval(
            "Foreleg",
            (x, 0.205, 0.135),
            (0.087, 0.174, 0.098),
            coat,
            f,
            matrix=rotate(0, 0, side * 8),
        )
        b.oval("Hip", (0.194 * side, 0.151, -0.049), (0.102, 0.132, 0.178), coat, f)
    b.oval("Head", (0, 0.655, 0.053), (0.329, 0.259, 0.266), coat, f, n=36)
    for side in (-1, 1):
        rot = rotate(0, 0, -side * 19)
        if name == "dog":
            b.oval(
                "Floppy ear",
                (0.292 * side, 0.687, 0.015),
                (0.11, 0.199, 0.133),
                dark,
                f,
                matrix=rot,
            )
        else:
            b.lathe(
                "Ear",
                (0.194 * side, 0.771, 0.055),
                [
                    (-0.013, 0.002),
                    (0, 0.128),
                    (0.05, 0.134),
                    (0.177, 0.065),
                    (0.249, 0.011),
                    (0.255, 0.001),
                ],
                coat,
                f,
                stretch=0.5,
                matrix=rot,
            )
            b.lathe(
                "Velvet",
                (0.203 * side, 0.81, 0.095),
                [(0.004, 0.003), (0.019, 0.084), (0.179, 0.003)],
                "#f29482",
                stretch=0.39,
                matrix=rot,
            )
        if is_deer:
            b.tube(
                "Antler",
                [
                    (0.102 * side, 0.83, -0.016),
                    (0.169 * side, 1.087, -0.082),
                    (0.278 * side, 1.181, -0.103),
                    (0.32 * side, 1.323, -0.071),
                ],
                [0.034, 0.029, 0.018, 0.002],
                dark,
            )
            b.rod(
                "Tine",
                (0.163 * side, 1.061, -0.076),
                (0.142 * side, 1.246, -0.05),
                0.019,
                dark,
                end=0.002,
            )
        b.oval(
            "Eye", (0.122 * side, 0.677, 0.299), (0.036, 0.049, 0.024), INK, "glossy"
        )
        b.oval(
            "Catchlight",
            (0.122 * side - 0.01, 0.697, 0.32),
            (0.009, 0.012, 0.005),
            WHITE,
            "emissive",
            n=12,
        )
        b.oval(
            "Muzzle",
            (0.069 * side, 0.571, 0.257),
            (0.128, 0.093, 0.094),
            ivory,
            matrix=rotate(0, 0, side * 14),
        )
        if name == "cat":
            for j in range(3):
                b.rod(
                    "Whisker",
                    (0.14 * side, 0.569 - j * 0.022, 0.338),
                    (0.378 * side, 0.62 - j * 0.066, 0.326),
                    0.0042,
                    WHITE,
                    end=0.001,
                )
        elif name == "fox":
            b.oval(
                "Cheek",
                (0.214 * side, 0.569, 0.194),
                (0.123, 0.063, 0.078),
                ivory,
                f,
                matrix=rotate(0, 0, side * 19),
            )
    b.oval("Nose", (0, 0.612, 0.349), (0.056, 0.035, 0.034), INK, "glossy")
    b.arc(
        "Smile",
        (0, 0.568, 0.349),
        0.061,
        0.006,
        INK,
        start=211,
        stop=329,
        stretch=0.51,
        n=10,
    )
    b.rod("Collar", (0, 0.437, 0), (0, 0.483, 0), 0.236, "#1b7484")
    b.oval("Tag", (0, 0.449, 0.246), (0.044, 0.045, 0.013), BRASS, "metal")
    if name != "deer":
        pts = [
            (0.116, 0.178, -0.082),
            (0.293, 0.143, -0.132),
            (0.412, 0.189, -0.106),
            (0.516, 0.268, -0.095),
            (0.55, 0.414, -0.096),
            (0.548, 0.521, -0.112),
            (0.517, 0.628, -0.151),
        ]
        radii = (
            [0.054, 0.069, 0.101, 0.117, 0.127, 0.097, 0.012]
            if name == "fox"
            else [0.039, 0.04, 0.048, 0.047, 0.046, 0.039, 0.013]
        )
        b.tube("Tail", pts[:5], radii[:5], coat, f)
        b.tube("Tail tip", pts[4:], radii[4:], ivory, f)


def botanical(b, name, r, c, f):
    green = c or r.choice(["#3c946c", "#8faa41", "#388685"])
    earth = "#944a30"
    if name in ("pine", "tree"):
        b.rod("Trunk", (0, 0, 0), (0, 0.757, 0), 0.074, earth, "wood", end=0.027)
        if name == "pine":
            for j in range(5):
                rad = 0.318 - 0.045 * j
                b.lathe(
                    "Needles",
                    (0, 0.138 + j * 0.137, 0),
                    [
                        (0, 0.001),
                        (0.016, rad * 0.87),
                        (0.034, rad),
                        (0.105, rad * 0.67),
                        (0.31, 0.006),
                    ],
                    mix(green, INK, 0.36 - 0.08 * j),
                    f,
                    n=20,
                )
        else:
            for j in range(11):
                a = j * 2.39
                x = 0.225 * math.cos(a) * r.uniform(0.56, 1.28)
                z = 0.225 * math.sin(a) * r.uniform(0.47, 1.26)
                y = r.uniform(0.494, 0.836)
                b.rod(
                    "Branch",
                    (0, 0.256 + j * 0.024, 0),
                    (x, y, z),
                    0.034,
                    earth,
                    "wood",
                    end=0.014,
                )
                rad = r.uniform(0.113, 0.24)
                b.oval(
                    "Foliage",
                    (x, y, z),
                    (rad, rad * 1.22, rad),
                    mix(green, r.choice([WHITE, INK]), r.uniform(0.03, 0.24)),
                    f,
                    n=16,
                )
            b.oval("Crown", (0, 0.849, 0), (0.214, 0.239, 0.21), green, f)
        return
    if name == "mushroom":
        b.lathe(
            "Stem",
            (0, 0, 0),
            [
                (0, 0.002),
                (0.016, 0.14),
                (0.108, 0.15),
                (0.296, 0.112),
                (0.507, 0.093),
                (0.537, 0.003),
            ],
            WHITE,
        )
        b.lathe(
            "Cap",
            (0, 0.42, 0),
            [
                (0, 0.009),
                (0.081, 0.328),
                (0.134, 0.39),
                (0.202, 0.349),
                (0.333, 0.253),
                (0.456, 0.151),
                (0.498, 0.012),
            ],
            c or "#db4c34",
            f,
            n=32,
        )
        for j in range(11):
            a = math.tau * j / 11
            rad = 0.31 if j % 2 else 0.209
            b.oval(
                "Scale",
                (rad * math.sin(a), 0.679 if j % 2 else 0.794, rad * math.cos(a)),
                (0.044, 0.045, 0.045),
                WHITE,
                n=12,
            )
        return
    b.lathe(
        "Pot",
        (0, 0, 0),
        [
            (0, 0.002),
            (0.01, 0.159),
            (0.245, 0.224),
            (0.249, 0.238),
            (0.289, 0.233),
            (0.295, 0.196),
            (0.24, 0.194),
            (0.24, 0.009),
        ],
        "#c76947",
        "ceramic",
    )
    b.rod("Soil", (0, 0.248, 0), (0, 0.266, 0), 0.197, "#513a39")
    if name == "cactus":
        b.oval("Main stem", (0, 0.573, 0), (0.096, 0.371, 0.095), green, f)
        for j in (-1, 1):
            y = 0.396 + 0.06 * j
            b.tube(
                "Branch",
                [
                    (0, y, 0),
                    (0.18 * j, y, 0),
                    (0.223 * j, y + 0.052, 0),
                    (0.223 * j, y + 0.248, 0),
                    (0.223 * j, y + 0.29, 0),
                ],
                [0.051, 0.053, 0.064, 0.067, 0.002],
                green,
                f,
            )
        for j in range(44):
            y = 0.314 + 0.0135 * j
            a = j * 2.399
            b.oval(
                "Spine",
                (0.093 * math.sin(a), y, 0.093 * math.cos(a)),
                (0.009, 0.019, 0.009),
                "#c9ce87",
                n=8,
            )
        return
    for j in range(15):
        a = j * 137
        tilt = 15 + j * 3.86
        t = math.radians(tilt)
        length = 0.297 - 0.007 * j
        x = math.cos(math.radians(a)) * math.sin(t) * length
        z = -math.sin(math.radians(a)) * math.sin(t) * length
        leaf = mix(
            "#468762" if name == "flower" else green, WHITE, r.uniform(0.026, 0.29)
        )
        b.oval(
            "Leaf",
            (x, 0.316 + math.cos(t) * length, z),
            (0.084, length, 0.039),
            leaf,
            f,
            matrix=rotate(a, 0, -tilt),
            n=18,
        )
    if name == "flower":
        b.rod("Stalk", (0, 0.283, 0), (0, 0.947, 0), 0.015, "#508e61")
        for j in range(10):
            a = math.tau * j / 10
            b.oval(
                "Petal",
                (0.143 * math.cos(a), 0.952 + 0.144 * math.sin(a), 0.014),
                (0.124, 0.064, 0.045),
                c or "#fa8d32",
                f,
                matrix=rotate(0, 0, j * 36),
            )
        b.oval("Pollen", (0, 0.945, 0.042), (0.102, 0.102, 0.056), BRASS)


def dwelling(b, name, r, c, f):
    wall = c or (
        "#b94939" if name == "barn" else "#a16b4b" if name == "cabin" else "#ead5ae"
    )
    trim = mix(INK, wall, 0.46)
    if name in ("castle", "tower"):
        masonry = c or "#aca29e"
        for x, z, h in (
            [(0, 0, 1.24)]
            if name == "tower"
            else [
                (-0.37, 0.266, 0.83),
                (0.37, 0.266, 0.83),
                (-0.32, -0.27, 0.99),
                (0.32, -0.266, 0.99),
                (0, -0.077, 1.27),
            ]
        ):
            b.rod(
                "Keep", (x, 0, z), (x, h * 0.724, z), 0.149, masonry, "stone", end=0.133
            )
            b.rod(
                "Parapet",
                (x, h * 0.664, z),
                (x, h * 0.739, z),
                0.168,
                mix(masonry, INK, 0.23),
                "stone",
            )
            b.rod(
                "Spire",
                (x, h * 0.736, z),
                (x, h, z),
                0.212,
                "#405174",
                "metal",
                end=0.009,
                n=20,
            )
            b.box(
                "Slit",
                (x, h * 0.521, z + 0.132),
                (0.055, 0.108, 0.023),
                LIGHT,
                "emissive",
            )
        if name == "castle":
            b.box(
                "Curtain wall", (0, 0.207, 0.22), (0.64, 0.414, 0.216), masonry, "stone"
            )
            b.box("Gate", (0, 0.127, 0.346), (0.175, 0.255, 0.04), trim, "wood")
            for j in range(5):
                b.box(
                    "Battlement",
                    ((j - 2) * 0.097, 0.44, 0.227),
                    (0.061, 0.083, 0.162),
                    masonry,
                    "stone",
                )
        return
    b.box("Shell", (0, 0.26, 0), (0.86, 0.52, 0.76), wall, f)
    for i in range(9):
        x = 0.431 - 0.047 * i
        b.box("Gable", (0, 0.514 + i * 0.039, 0), (x * 2, 0.056, 0.754), wall, f)
    for side in (-1, 1):
        b.box(
            "Sloping roof",
            (side * 0.255, 0.704, 0),
            (0.701, 0.068, 0.92),
            INK,
            "wood",
            matrix=rotate(0, 0, -side * 39),
        )
        for j in range(8):
            b.box(
                "Tile seam",
                (side * 0.254, 0.746, -0.421 + j * 0.121),
                (0.685, 0.021, 0.014),
                mix(INK, wall, 0.29),
                "metal",
                matrix=rotate(0, 0, -side * 39),
            )
        for j in range(6):
            b.box(
                "Siding",
                (side * 0.438, 0.046 + j * 0.078, 0),
                (0.032, 0.068, 0.765),
                mix(wall, trim, r.random() * 0.23),
                "wood",
            )
        for y in (0.22, 0.287):
            for x in (0.238, 0.314):
                b.box(
                    "Window frame",
                    (side * x, y, 0.39),
                    (0.083, 0.084, 0.024),
                    trim,
                    "wood",
                )
                b.box(
                    "Lit glass",
                    (side * x, y, 0.405),
                    (0.061, 0.059, 0.011),
                    LIGHT,
                    "emissive",
                )
    b.box("Door", (0, 0.188, 0.397), (0.191, 0.35, 0.052), trim, "wood")
    b.oval("Knob", (0.065, 0.194, 0.434), (0.017,) * 3, BRASS, "metal", n=12)
    b.rod("Window", (0, 0.601, 0.341), (0, 0.601, 0.404), 0.071, trim, "metal")
    b.rod("Attic light", (0, 0.601, 0.401), (0, 0.601, 0.408), 0.053, LIGHT, "emissive")
    b.box("Chimney", (0.252, 0.787, -0.205), (0.124, 0.316, 0.159), trim, "brick")
    b.box("Flue", (0.252, 0.955, -0.205), (0.15, 0.049, 0.186), INK)
    b.box("Step", (0, 0.026, 0.467), (0.312, 0.052, 0.129), trim, "stone")


def props(b, name, r, c, f):
    base = c or "#438792"
    if name == "mug":
        b.lathe(
            "Cup",
            (0, 0, 0),
            [
                (0, 0.001),
                (0, 0.22),
                (0.026, 0.272),
                (0.069, 0.292),
                (0.592, 0.325),
                (0.609, 0.309),
                (0.607, 0.291),
                (0.083, 0.249),
                (0.069, 0.002),
            ],
            c or "#ffe6b4",
            "ceramic" if f == "matte" else f,
            n=36,
        )
        b.rod("Coffee", (0, 0.546, 0), (0, 0.552, 0), 0.288, "#48302a", "glossy", n=36)
        b.arc(
            "Handle",
            (0.294, 0.316, 0),
            0.159,
            0.041,
            c or "#ffe6b4",
            "ceramic",
            start=-92,
            stop=97,
            stretch=1.18,
        )
    elif name == "bottle":
        b.lathe(
            "Bottle",
            (0, 0, 0),
            [
                (0, 0.001),
                (0.016, 0.161),
                (0.066, 0.177),
                (0.51, 0.179),
                (0.616, 0.166),
                (0.697, 0.074),
                (0.756, 0.065),
                (0.979, 0.065),
                (0.999, 0.039),
                (0.901, 0.038),
            ],
            base,
            "glossy",
            n=36,
        )
        b.rod("Cork", (0, 0.951, 0), (0, 1.031, 0), 0.061, BRASS, "wood")
        b.rod("Label", (0, 0.208, 0), (0, 0.453, 0), 0.181, WHITE)
    elif name == "lamp":
        b.rod("Foot", (0, 0.016, 0), (0, 0.076, 0), 0.206, INK, "metal", end=0.165)
        b.rod("Stand", (0, 0.071, 0), (0, 0.786, 0), 0.027, BRASS, "metal")
        b.oval("Bulb", (0, 0.705, 0), (0.104, 0.145, 0.109), LIGHT, "emissive")
        b.lathe(
            "Shade",
            (0, 0.65, 0),
            [(0, 0.293), (0.022, 0.304), (0.33, 0.178), (0.329, 0.159), (0.027, 0.283)],
            c or "#f0ac60",
            f,
            n=28,
        )
    elif name == "candle":
        b.rod("Wax", (0, 0.01, 0), (0, 0.622, 0), 0.151, c or WHITE, "ceramic")
        b.rod("Wick", (0, 0.621, 0), (0, 0.746, 0), 0.009, INK)
        b.lathe(
            "Flame",
            (0, 0.657, 0),
            [(0, 0.002), (0.064, 0.061), (0.156, 0.028), (0.261, 0.002)],
            "#ffb84d",
            "emissive",
        )
    elif name == "book":
        b.box("Pages", (0, 0.093, 0), (0.669, 0.133, 0.441), WHITE)
        for y in (0.018, 0.169):
            b.box("Cover", (0, y, 0), (0.715, 0.031, 0.491), base, f)
        b.box("Spine", (-0.337, 0.092, 0), (0.041, 0.177, 0.493), base, f)
        b.box("Bookmark", (0.194, 0.105, 0.245), (0.057, 0.009, 0.166), "#fb614c")
    elif name == "table":
        b.box("Table top", (0, 0.563, 0), (1.134, 0.096, 0.691), c or "#ac7551", "wood")
        for x in (-0.467, 0.467):
            for z in (-0.261, 0.261):
                b.rod(
                    "Table leg", (x, 0, z), (x, 0.544, z), 0.041, INK, "metal", end=0.05
                )
    elif name in ("chair", "armchair", "sofa"):
        wide = 1.19 if name == "sofa" else 0.63
        b.box("Seat", (0, 0.301, 0), (wide, 0.207, 0.621), base, f, bevel=0.47)
        b.box(
            "Back",
            (0, 0.586, -0.235),
            (wide, 0.612, 0.208),
            base,
            f,
            bevel=0.44,
            matrix=rotate(-1, -9, 0),
        )
        for side in (-1, 1):
            x = (wide - 0.133) * 0.5 * side
            if name != "chair":
                b.box(
                    "Armrest",
                    (x, 0.446, 0.016),
                    (0.139, 0.26, 0.56),
                    mix(base, INK, 0.19),
                    f,
                    bevel=0.41,
                )
            for z in (-0.209, 0.209):
                b.rod(
                    "Leg",
                    (x, 0.012, z),
                    (x * 0.914, 0.274, z * 0.932),
                    0.031,
                    BRASS,
                    "wood",
                    end=0.046,
                )
    elif name == "planet":
        b.oval("Planet", (0, 0.5, 0), (0.422, 0.422, 0.422), c or "#dc8957", f, n=40)
        rot = rotate(0, 65, 21)
        for i in range(6):
            b.arc(
                "Orbital ring",
                (0, 0.5, 0),
                0.568 + i * 0.027,
                0.012,
                mix(LIGHT, base, i * 0.15),
                "metal",
                matrix=rot,
                n=64,
            )
    elif name == "balloon":
        b.lathe(
            "Envelope",
            (0, 0, 0),
            [
                (0.211, 0.045),
                (0.302, 0.112),
                (0.525, 0.278),
                (0.691, 0.324),
                (0.829, 0.286),
                (0.941, 0.196),
                (0.981, 0.128),
                (1, 0.007),
            ],
            c or "#f75839",
            f,
            n=36,
        )
        for j in range(9):
            a = math.tau * j / 9
            b.tube(
                "Gore",
                [
                    (rad * math.cos(a), y, rad * math.sin(a))
                    for y, rad in [
                        (0.211, 0.045),
                        (0.302, 0.112),
                        (0.525, 0.278),
                        (0.691, 0.324),
                        (0.829, 0.286),
                        (0.941, 0.196),
                        (0.981, 0.128),
                        (1, 0.007),
                    ]
                ],
                0.008,
                LIGHT,
            )
        b.box("Basket", (0, 0.064, 0), (0.14, 0.129, 0.143), BRASS, "wood")
        for i in (-1, 1):
            b.rod("Cable", (0.054 * i, 0.074, 0), (0.043 * i, 0.248, 0), 0.006, INK)


def construct(b, p, l, r, c, palette):
    name = l.name
    f = l.material
    if name in ("robot", "bunny", "alien", "bear"):
        from .figures import geometry
        from dataclasses import replace

        yaw, parts = geometry(
            replace(p, scene=name, color=l.color, material=f, view="front"),
            palette[2],
            palette[4],
        )
        for pos, axes, color, angle, g in parts:
            b.oval(
                name,
                pos,
                axes,
                color,
                f if g > 0.7 else "glossy" if g > 0.5 else "matte",
                matrix=rotate(0, 0, angle),
                n=16 if max(axes) < 0.2 else 24,
            )
    elif name == "astronaut":
        astronaut(b, p, c, f)
    elif name == "rocket":
        rocket(b, c, f)
    elif name in ("fox", "cat", "dog", "wolf", "deer"):
        pet(b, p, name, r, c, f)
    elif name in ("tree", "pine", "cactus", "plant", "flower", "mushroom"):
        botanical(b, name, r, c, f)
    elif name in ("cabin", "house", "barn", "tower", "castle"):
        dwelling(b, name, r, c, f)
    elif name == "sphere":
        b.oval("Sphere", (0, 0.5, 0), (0.5,) * 3, c or "#ec6847", f, n=40)
    elif name == "cube":
        b.box("Cube", (0, 0.5, 0), (1,) * 3, c or "#52b7b7", f)
    elif name == "torus":
        b.arc("Ring", (0, 0.5, 0), 0.39, 0.11, c or BRASS, f, n=60)
    elif name in ("cylinder", "cone"):
        b.rod(
            "Body",
            (0, 0, 0),
            (0, 1, 0),
            0.41,
            c or "#7d70cd",
            f,
            end=0.001 if name == "cone" else 0.41,
            n=32,
        )
    elif name == "crystal":
        b.lathe(
            "Prism",
            (0, 0, 0),
            [(0, 0.001), (0.156, 0.267), (0.666, 0.286), (1, 0.002)],
            c or "#7adde9",
            "glossy",
            n=8,
        )
    else:
        props(b, name, r, c, f)
