"""Parse illustrated objects into a shared world. Units are normalized to the frame.

Every layer uses its ground contact as the anchor. Layout is solved before raster
work. Edits operate on the resulting coordinates, without rerunning the solver.
"""

from dataclasses import replace
import math
import random
import re
from .atlas import COLORS, Layer, SUBJECTS

# Name, visual footprint (width:height), size in short sides, role.
BODIES = {
    "dragon": (1.66, 0.35, "air"),
    "house": (1.25, 0.39, "building"),
    "cabin": (1.49, 0.34, "building"),
    "barn": (1.3, 0.42, "building"),
    "windmill": (0.86, 0.49, "building"),
    "clock tower": (0.42, 0.58, "building"),
    "lighthouse": (0.49, 0.57, "building"),
    "observatory": (1, 0.45, "building"),
    "castle": (1.1, 0.49, "building"),
    "tower": (0.46, 0.46, "building"),
    "building": (0.66, 0.48, "building"),
    "cafe": (1.08, 0.64, "building"),
    "bridge": (3.4, 0.28, "crossing"),
    "pine": (0.54, 0.64, "tree"),
    "tree": (0.89, 0.74, "tree"),
    "palm": (0.89, 0.65, "tree"),
    "sailboat": (0.85, 0.36, "boat"),
    "boat": (1.8, 0.16, "boat"),
    "balloon": (0.72, 0.33, "air"),
    "planet": (1.4, 0.23, "air"),
    "moon": (1, 0.18, "air"),
    "sun": (1, 0.2, "air"),
    "rocket": (0.43, 0.66, "machine"),
    "astronaut": (0.6, 0.39, "person"),
    "bicycle": (1.58, 0.27, "machine"),
    "hiker": (0.47, 0.41, "person"),
    "person": (0.5, 0.38, "person"),
    "bird": (2, 0.05, "air"),
    "fox": (1.35, 0.33, "animal"),
    "dog": (1.1, 0.35, "animal"),
    "cat": (0.85, 0.34, "animal"),
    "deer": (1.02, 0.52, "animal"),
    "wolf": (1.3, 0.37, "animal"),
    "window": (0.87, 0.57, "wall"),
    "painting": (1.36, 0.27, "wall"),
    "armchair": (1.02, 0.48, "furniture"),
    "chair": (0.73, 0.43, "furniture"),
    "sofa": (1.94, 0.39, "furniture"),
    "table": (1.55, 0.29, "furniture"),
    "bookshelf": (0.57, 0.73, "furniture"),
    "plant": (0.63, 0.34, "decor"),
    "lamp": (0.37, 0.57, "decor"),
    "vase": (0.51, 0.27, "decor"),
    "flower": (0.6, 0.32, "decor"),
    "book": (2.99, 0.084, "small"),
    "mug": (1.17, 0.25, "small"),
    "bottle": (0.38, 0.43, "small"),
    "candle": (0.44, 0.27, "small"),
}
ENVIRONMENTS = {
    "lake",
    "meadow",
    "forest",
    "coast",
    "river",
    "street",
    "room",
    "table",
    "lunar",
    "dunes",
    "hills",
}
FEATURES = {
    "frost",
    "woods",
    "alpine",
    "lights",
    "rock",
    "clouds",
    "sunless",
    "town",
    "stars",
    "focus",
    "fog",
    "grass",
    "watercolor",
    "no_people",
    "bouquet",
    "pine_count",
    "sands",
    "sunrise",
}
ALIASES = {
    "dragons?": "dragon",
    "cottages?": "cabin",
    "lodges?": "cabin",
    "chalets?": "cabin",
    "huts?": "cabin",
    "farmhouses?": "house",
    "pine trees?": "pine",
    "evergreens?": "pine",
    "firs?": "pine",
    "fir trees?": "pine",
    "oak trees?": "tree",
    "birches": "tree",
    "maples?": "tree",
    "elms?": "tree",
    "sycamores?": "tree",
    "oaks?": "tree",
    "palm trees?": "palm",
    "hot[ -]air balloons?": "balloon",
    "sailing boats?": "sailboat",
    "sail boats?": "sailboat",
    "ships?": "sailboat",
    "bikes?": "bicycle",
    "coffee shops?": "cafe",
    "cafés?": "cafe",
    "bookcases?": "bookshelf",
    "bookshelves": "bookshelf",
    "couches": "sofa",
    "couch": "sofa",
    "desks?": "table",
    "arm chairs?": "armchair",
    "potted plants?": "plant",
    "cups?": "mug",
    "coffee cups?": "mug",
    "coffee mugs?": "mug",
    "lanterns?": "lamp",
    "candles?": "candle",
    "backpackers?": "hiker",
    "travel+ers?": "hiker",
    "walkers?": "hiker",
    "climbers?": "hiker",
    "woman|man|people|women|men|girl|boy": "person",
    "foxes": "fox",
    "wolves": "wolf",
    "seagulls?": "bird",
    "gulls?": "bird",
    "space ?ships?": "rocket",
    "space shuttles?": "rocket",
    "cosmonauts?": "astronaut",
    "village houses?": "house",
    "sky ?scrapers?": "building",
}
# Longest expressions win, e.g. 'pine tree' is one object.
TERMS = {name + ("s?" if name != "deer" else ""): name for name in BODIES}
TERMS.update(ALIASES)


def _compile(terms):
    keys = sorted(terms, key=len, reverse=True)
    pattern = re.compile(
        r"\b(?:" + "|".join(f"(?P<t{i}>{s})" for i, s in enumerate(keys)) + r")\b"
    )
    return pattern, [terms[s] for s in keys]


MATCH, LOOKUP = _compile(TERMS)
COUNTS = "zero one two three four five six seven eight nine ten eleven twelve".split()
ADJ = re.compile(
    r"\b("
    + "|".join(COLORS)
    + r"|brown|grey|gray|navy|cream|turquoise|glossy|metal|matte|wooden|wood|stone|brick|glass|brass|marble|ceramic|tiny|little|small|big|large|tall|huge|distant|faraway|young|snowy|old|rustic|warm|glowing|"
    + "|".join(COUNTS)
    + r"|\d{1,4})\b"
)
SHADES = {
    "brown": "#8a4c35",
    "grey": "#858f9b",
    "gray": "#858f9b",
    "navy": "#17325a",
    "cream": "#ffe6c1",
    "turquoise": "#48d7c1",
    **COLORS,
}
MATERIALS = {
    "wooden",
    "wood",
    "stone",
    "brick",
    "glass",
    "brass",
    "marble",
    "ceramic",
    "matte",
    "metal",
    "glossy",
}
NAMES = set(BODIES) | SUBJECTS


def _objects(q, extended=False):
    match, lookup, bodies = MATCH, LOOKUP, BODIES
    if extended:
        from .assembly import EXTRAS, TYPED

        match, lookup = TYPED
        bodies = {**BODIES, **EXTRAS}
    q = re.sub(r"\b(?:seed +\d+|\d+\s*(?:x|:|×)\s*\d+|2k|qhd)\b", "", q)
    last = 0
    tokens = list(match.finditer(q))
    for i, m in enumerate(tokens):
        pre = q[last : m.start()]
        post = q[m.end() : tokens[i + 1].start() if i + 1 < len(tokens) else None]
        last = m.end()
        label = lookup[int(m.lastgroup[1:])]
        # Plural windows on a building and pine forests are scene attributes.
        if (
            label == "flower"
            and i
            and lookup[int(tokens[i - 1].lastgroup[1:])] == "vase"
            and re.fullmatch(r" (?:filled )?(?:of|with)(?: \w+)* ", pre)
            or label == "window"
            and re.search(r"through |coming |lit |glowing |with .*light", pre)
            or label == "pine"
            and (
                re.search(r"surrounded|among|amid|forest|woods", pre)
                or post.startswith(" forest")
            )
            or label == "moon"
            and re.search(r"(?:on|to|of|from) (?:the )?$", pre)
            and ("astronaut" in q or "rocket" in q)
        ):
            continue
        lead = re.split(
            r"[,.;]|\b(?:with|and|beside|near|above|behind|below|under|to|of|on|at|from|in)\b",
            pre,
        )[-1]
        if re.search(r"\b(?:no|without|exclude|zero)\b", lead):
            continue
        words = ADJ.findall(lead)
        if re.search(r"one (?:dressed |clad )?in ", lead):
            words = []  # in a trailing color list, "one" describes a previous subject
        color = next((x for x in reversed(words) if x in SHADES), "")
        material = next((x for x in words if x in MATERIALS), "matte")
        count = next(
            (
                int(x) if x.isdigit() else COUNTS.index(x)
                for x in words
                if x.isdigit() or x in COUNTS
            ),
            None,
        )
        if count is None:
            count = (
                3
                if m[0].endswith("s")
                and m[0] not in ("glass", "cosmos", "cactus", "torus")
                or m[0] in ("people", "men", "women")
                else 1
            )
        if not 1 <= count <= 20:
            raise ValueError("Choose 1–20 objects per layer group.")
        width, s, role = bodies[label]
        size = s * (
            0.6
            if {"tiny", "little", "small"} & set(words)
            else 1.24 if {"big", "large", "tall", "huge"} & set(words) else 1
        )
        local = re.split(r",|\band\b|\bwith\b", post)[0]
        distant = bool(
            {"faraway", "distant"} & set(words)
            or re.search(
                r"\b(?:background|in the distance|far away|far behind)\b", local
            )
        )
        side = re.search(
            r"\b(?:on (?:the )?|at (?:the )?|far )?(left|right|cent(?:er|re))\b(?! of)",
            local,
        )
        if not side:
            side = re.search(
                r"\b(left|right|cent(?:er|re)) (?!of )(?:(?:side|a|an|the|\w+) ){0,4}$",
                re.split(r"\band\b|,", pre)[-1],
            )
        relation = re.search(
            r"\b(left of|right of|beside|next to|alongside|near|above|over|under|beneath|underneath|below|behind|in front of|on top of|atop|between|leaning against|circling)\b",
            post,
        )
        if (
            not relation
            and re.fullmatch(
                r" (?:resting |sitting |standing )?on (?:top of )?(?:the |a |an )?(?:[a-z]+ )*",
                post,
            )
            and not re.search(r"\b(?:left|right|side|and|near|beside|at|with)\b", post)
            and role in ("small", "decor", "animal", "object", "person", "machine")
        ):
            relation = re.search("on", post)
        variants = re.findall(
            r"\bone (?:dressed |clad )?in (" + "|".join(SHADES) + r")\b", post
        )
        if variants and count > 1:
            color = tuple(variants[:count]) + (color,) * max(0, count - len(variants))
        yield label, count, color, material, width, size, role, distant, (
            side[1] if side else ""
        ), (
            relation[0]
            if relation
            and not re.search(
                r"(?:the |a |an )?(?:river|sky|lake|sea|forest|ocean|mountains?|moon|land|clouds|water|room|ridge|field|street|cliff|desert|meadow|hills)\b",
                post[relation.end() :],
            )
            else ""
        )


def _setting(q, names):
    if re.search(r"\b(lunar|moon|space|mars|orbit)\b", q) and names & {
        "astronaut",
        "rocket",
        "planet",
    }:
        return "lunar"
    if re.search(
        r"\b(room|library|indoor|inside|interior|bedroom|apartment|studio|lounge|kitchen)\b",
        q,
    ) or names & {"bookshelf", "armchair", "sofa", "window", "painting"}:
        return "room"
    if re.search(
        r"\b(street|town|city|village|avenue|sidewalk|plaza)\b", q
    ) or names & {"cafe", "clock tower"}:
        return "street"
    if re.search(r"\b(river|stream|canal|creek)\b", q) or "bridge" in names:
        return "river"
    if (
        re.search(
            r"\b(beach|sea|seaside|ocean|shore|coast|coastline|harbou?r|bay|island)\b",
            q,
        )
        or "lighthouse" in names
    ):
        return "coast"
    if re.search(r"\b(lake|lakefront|lakeside|pond|reservoir|water)\b", q) or names & {
        "sailboat",
        "boat",
    }:
        return "lake"
    if re.search(r"\b(desert|dunes|sand)\b", q):
        return "dunes"
    if re.search(r"\b(forest|woodland|woods|grove|trees|pines)\b", q):
        return "forest"
    if re.search(r"\b(mountains?|ridge|cliff|valley|hills|summit|peaks|alps)\b", q):
        return "hills"
    if names == {"table"}:
        return "room"
    if names <= {
        "table",
        "mug",
        "book",
        "lamp",
        "bottle",
        "plant",
        "vase",
        "flower",
        "candle",
        "cat",
    }:
        return "table"
    return "meadow"


def _collide(a, b, aspect, bodies=BODIES):
    def box(v):
        height = v.size * min(1, aspect)
        width = bodies.get(v.name, (0.9,))[0] * height / aspect
        return (v.x - width * 0.5, v.y - height, v.x + width * 0.5, v.y)

    l, t, r, d = box(a)
    x, y, u, v = box(b)
    area = min((r - l) * (d - t), (u - x) * (v - y))
    return (
        max(0, min(r, u) - max(l, x))
        * max(0, min(d, v) - max(t, y))
        / max(0.00001, area)
    )


def _place(items, environment, aspect, seed, tags, bodies=BODIES):
    """Minimize clipping and overlap, leaving contact between related objects."""
    layers = []
    groups = []
    roles = []
    links = []
    rng = random.Random(seed + 1771)
    for label, count, color, material, width, s, role, far, side, relation in items:
        if environment == "table" and label == "table":
            continue  # The support plane is the entire desktop.
        if len(layers) + count > 20:
            raise ValueError("An illustrated scene supports up to 20 editable layers.")
        group = []
        for j in range(count):
            height = s * (0.52 if far else 1)
            if label == "vase" and "bouquet" in tags:
                height *= 1.87
            if role in ("small", "decor") and environment == "table":
                height *= 1.24
            if count > 1 and label not in ("book", "window"):
                height *= rng.uniform(0.72, 1.04)
            if label == "bridge":
                height = min(0.28, 0.92 * max(1, aspect) / width)
            height = max(0.055, min(height, 0.88 * max(1, aspect) / width))
            group.append(len(layers))
            shade = color[j] if isinstance(color, tuple) else color
            if label == "vase" and any(i[0] == "flower" for i in items):
                height *= 0.85
            layers.append(
                Layer(
                    label,
                    0.5,
                    0.5,
                    height,
                    shade,
                    material=material,
                    variant=len(layers) + 1,
                )
            )
            roles.append((role, far, side))
        groups.append(group)
        links.append(relation)
    # Independent depth bands reserve air, walls and the foreground.
    bands = {}
    for i, (role, far, side) in enumerate(roles):
        band = (
            "far"
            if far
            else (
                "sky"
                if role == "air"
                else (
                    "wall"
                    if role == "wall"
                    else (
                        "span"
                        if role == "crossing"
                        else "water" if role == "boat" else "ground"
                    )
                )
            )
        )
        bands.setdefault(band, []).append(i)
    for band, indexes in bands.items():
        fixed = {
            "ground": 0.815,
            "water": 0.826,
            "far": 0.572,
            "sky": 0.35,
            "wall": 0.647,
            "span": 0.816,
        }[band]
        if environment in ("lake", "coast", "river") and band == "ground":
            fixed = 0.671
        if environment == "street" and band == "ground":
            fixed = 0.845
        if environment in ("room", "table") and band == "ground":
            fixed = 0.883
        if environment == "hills" and band == "ground":
            fixed = 0.868
        total = len(indexes)
        spread = min(0.786, 0.236 + 0.134 * total)
        if environment == "room":
            spread = min(0.759, 0.35 + 0.122 * total)
        if environment == "table":
            spread = min(0.712, 0.28 + 0.112 * total)
        for k, i in enumerate(indexes):
            a = layers[i]
            role, far, side = roles[i]
            x = 0.5 if total == 1 else 0.5 + spread * (k / (total - 1) - 0.5)
            if total == 1 and not side:
                x = (
                    0.38
                    if band == "sky"
                    else rng.choice([0.355, 0.5, 0.645]) if band != "span" else 0.5
                )
            if side:
                peers = [idx for idx in indexes if roles[idx][2] == side]
                x = {"left": 0.234, "right": 0.766}.get(side, 0.5)
                if len(peers) > 1:
                    x += (peers.index(i) / (len(peers) - 1) - 0.5) * 0.291
            y = fixed
            if band == "sky":
                y = rng.uniform(0.25, 0.48)
            elif band == "water":
                y = 0.692 + (0.223 * (k + 0.5) / total)
            elif environment in ("lake", "coast", "river") and band == "ground":
                if environment == "river":
                    y = 0.594
                if x == 0.5:
                    x = 0.264
            elif (
                band == "ground"
                and total > 1
                and len({layers[j].name for j in indexes}) > 1
            ):
                y += rng.uniform(-0.041, 0.035)
            if environment == "street" and role == "building":
                y = 0.773
            if environment == "street" and a.name == "bicycle":
                y = 0.917
            if environment == "table" and a.name == "lamp":
                a = replace(a, size=0.617)
            if environment == "forest" and a.name == "observatory":
                y = 0.553
            if total > 2 and a.name not in ("book", "tree", "lamp", "pine"):
                a = replace(
                    a,
                    size=max(
                        0.06,
                        min(a.size, 1.12 * max(1, aspect) / total / bodies[a.name][0]),
                    ),
                )
            # A contact shadow may cross the frame, the body should fit.
            margin = min(
                0.468, 0.024 + 0.5 * bodies[a.name][0] * a.size / max(1, aspect)
            )
            x = min(1 - margin, max(margin, x))
            y = min(0.97, max(y, 0.026 + a.size * min(1, aspect)))
            layers[i] = replace(a, x=x, y=y)
    # Resolve chains from their support outwards. A mug on a table under
    # a window inherits the table's *final* position. Groups move as groups.
    retained = set()
    units = min(1.0, aspect)

    def height(a):
        return a.size * units

    def width(a):
        return a.size * bodies[a.name][0] / max(1.0, aspect)

    def set_group(ids, center, ground=None, scale=1.0, spread=None):
        members = [layers[i] for i in ids]
        spacing = (
            (
                spread
                if spread is not None
                else min(0.72, sum(width(a) for a in members))
            )
            if len(ids) > 1
            else 0
        )
        for j, (idx, obj) in enumerate(zip(ids, members)):
            x = center + spacing * (j / max(len(ids) - 1, 1) - 0.5)
            # A stack has a shared x, its individual y coordinates are assigned last.
            if obj.name == "book":
                x = center
            obj = replace(obj, size=max(0.05, min(1.2, obj.size * scale)))
            bound = min(0.485, 0.508 * width(obj) + 0.014)
            y = obj.y if ground is None else ground
            layers[idx] = replace(
                obj,
                x=max(bound, min(1 - bound, x)),
                y=min(0.978, max(y, height(obj) + 0.018)),
            )
            retained.add(idx)

    for g in reversed(range(len(groups) - 1)):
        rel = links[g]
        if not rel:
            continue
        group, other = groups[g : g + 2]
        aidx, bidx = group[0], other[0]
        a, b = layers[aidx], layers[bidx]
        if rel == "between":
            if g + 2 < len(groups):
                left, right = other, groups[g + 2]
            elif len(other) >= 2:
                left, right = other[: len(other) // 2], other[len(other) // 2 :]
            else:
                continue
            set_group(left, 0.176, spread=0.185)
            set_group(group, 0.5, spread=0.182)
            set_group(right, 0.824, spread=0.18)
        elif rel in (
            "left of",
            "right of",
            "beside",
            "alongside",
            "next to",
            "near",
            "leaning against",
        ):
            sign = 1 if rel == "right of" else -1
            if roles[aidx][2] and rel not in ("left of", "right of"):
                continue
            if bodies[a.name][2] == "crossing" or bodies[b.name][2] == "crossing":
                continue
            if rel == "leaning against":
                set_group(group, b.x + width(b) * 0.36, min(0.93, b.y + 0.137))
            elif len(groups) == 2 and len(group) == len(other) == 1:
                margin = 0.133 if rel == "near" else 0.085
                gap = min(0.59, (width(a) + width(b)) / 2 + margin)
                if roles[bidx][2]:
                    set_group(group, b.x + gap * sign)
                else:
                    center = 0.5 + sign * (width(b) - width(a)) * 0.19
                    set_group(group, center + gap * 0.5 * sign)
                    set_group(other, center - gap * 0.5 * sign)
            elif rel in ("right of", "left of") and (a.x - b.x) * sign < 0.025:
                if bidx in retained:
                    set_group(group, b.x + sign * ((width(a) + width(b)) * 0.5 + 0.047))
                else:
                    set_group(group, b.x)
                    set_group(other, a.x)
        elif rel in (
            "above",
            "over",
            "under",
            "beneath",
            "underneath",
            "below",
            "on",
            "on top of",
            "atop",
            "circling",
        ):
            upper, lower = (
                (other, group)
                if rel in ("under", "beneath", "underneath", "below")
                else (group, other)
            )
            up, lo = layers[upper[0]], layers[lower[0]]
            if up.name in ("tree", "pine", "palm"):
                set_group(upper, 0.425, 0.789)
                set_group(lower, 0.57, 0.895)
            elif up.name in ("window", "painting"):
                set_group(upper, 0.5, 0.591, 0.847)
                set_group(lower, 0.5, 0.91)
            elif rel == "circling":
                set_group(upper, 0.613, 0.369)
                set_group(lower, 0.382, 0.827)
            else:
                scale = min(1.0, 0.79 / (height(up) + height(lo)))
                contact = rel in ("on", "on top of", "atop")
                ground = lo.y if lower[0] in retained else 0.893
                set_group(lower, lo.x if lower[0] in retained else 0.5, ground, scale)
                support = layers[lower[0]]
                target = (
                    ground
                    - height(support)
                    + (0.025 * height(support) if contact else -0.055)
                )
                if contact and support.name in ("armchair", "chair", "sofa"):
                    target = ground - height(support) * 0.39
                set_group(
                    upper, support.x, target, scale, min(0.45, width(support) * 0.683)
                )
        else:
            front, back = (other, group) if rel == "behind" else (group, other)
            set_group(front, 0.55, 0.898, spread=0.49)
            set_group(back, 0.43 if len(back) == 1 else 0.5, 0.695, 0.82, 0.757)
    for group in groups:
        if layers[group[0]].name == "book" and len(group) > 1:
            a = layers[group[0]]
            center = sum(layers[i].x for i in group) / len(group)
            for j, i in enumerate(group):
                h = min(a.size, max(0.05, (a.y - 0.034) / len(group) / units))
                layers[i] = replace(
                    layers[i],
                    size=h,
                    x=center + 0.008 * (j % 2),
                    y=max(0.039, a.y - h * j * units * 0.93),
                )
                retained.add(i)
    # Seeded candidate search keeps unrelated objects out of each other's way.
    for i, a in enumerate(layers):
        if i in retained or roles[i][2] or a.name == "bridge":
            continue

        def penalty(v):
            return (
                sum(
                    _collide(v, b, aspect, bodies)
                    for j, b in enumerate(layers)
                    if j != i and b.name != "bridge"
                )
                + 0.97 * abs(v.x - a.x)
                + 1.4 * abs(v.y - a.y)
            )

        if penalty(a) < 0.14:
            continue
        mx = min(0.46, 0.51 * bodies[a.name][0] * a.size / max(1, aspect))
        candidates = [a]
        for j in range(34):
            candidates.append(
                replace(
                    a,
                    x=rng.uniform(mx, 1 - mx),
                    y=min(
                        0.95,
                        max(
                            a.size * min(1, aspect) + 0.016,
                            a.y + rng.uniform(-0.074, 0.074),
                        ),
                    ),
                )
            )
        layers[i] = min(candidates, key=penalty)
    # Keep order for equal depths. Later "raise" and "lower" are authoritative.
    return tuple(
        sorted(
            layers,
            key=lambda a: (
                0
                if bodies[a.name][2] == "wall"
                else 1 if bodies[a.name][2] == "air" else a.y + 1
            ),
        )
    )


def compose(q, base):
    if any(
        w in q.split()
        for w in (
            "pixel",
            "icon",
            "3d",
            "sculta",
            "cad",
            "template",
            "diagram",
            "web",
            "cycles",
            "logo",
            "sticker",
        )
    ):
        return
    if base.scene == "illustration":
        return base
    items = list(_objects(q))
    names = {a[0] for a in items}
    if not items:
        return
    if (
        names == {"rocket"}
        and len(items) == 1
        and items[0][1] == 1
        and not (
            items[0][2]
            or re.search(
                r"\b(illustration|drawn|moon|space|sketch|lunar|planet|launchpad|mountains?|lake|desert)\b",
                q,
            )
        )
    ):
        return
    contextual = bool(
        re.search(
            r"\b(?:in|beside|near|on|under|behind|at|above|with|over|through|room|tabletop|scene|street|wooden|snow|rain|aerial|illustrated|landscape|sketch|watercolor|painting|realistic|sunny|moonlit|distant|frozen|rocky)\b",
            q,
        )
    )
    if (
        names <= SUBJECTS
        and not contextual
        and len(items) == 1
        and items[0][1] == 1
        and not (
            names
            & {
                "lighthouse",
                "cabin",
                "castle",
                "bridge",
                "fox",
                "dog",
                "cat",
                "deer",
                "wolf",
            }
        )
    ):
        return
    # Keep legacy atlas compositions that include other explicitly named icons.
    rest = MATCH.sub(" ", q)
    if set(re.findall(r"\w+", rest)) & (
        SUBJECTS - set(BODIES) - {"home", "cloud", "hills", "wave", "star", "island"}
    ):
        return
    # Resolve relative references against the preceding explicitly named object.
    found = list(MATCH.finditer(q))
    for i, token in enumerate(found):
        if not i or i >= len(items):
            continue
        side = re.match(r" (?:to |on |at )?its (left|right)\b", q[token.end() :])
        if side and items[i - 1][0] == LOOKUP[int(found[i - 1].lastgroup[1:])]:
            items[i] = (*items[i][:-2], side[1], "")
            if items[i - 1][-1] == "":
                items[i - 1] = (*items[i - 1][:-2], "center", "")
    env = _setting(q, names)
    tags = set()
    if re.search(r"\bvase (?:filled )?(?:with|of)(?: \w+)* flowers?\b", q):
        tags.add("bouquet")
    if any(a[0] == "pine" and a[1] > 1 for a in items):
        tags.add("pine_count")
    if "sunrise" in q:
        tags.add("sunrise")
    for tag, pattern in (
        ("frost", "frozen|ice|icy|winter|snowy|snow"),
        ("woods", "forest|trees|pines|woodland|grove|surrounded"),
        ("alpine", "mountains?|peaks|alpine|ridge|alps"),
        ("lights", "light|lit|lights|glow|glowing|warm"),
        ("rock", "rocky|rocks|cliff"),
        ("clouds", "cloudy|clouds|stormy"),
        ("town", "town|village|city|houses"),
        ("stars", "stars|starry"),
        ("focus", "bokeh|focus|tilt shift"),
        ("fog", "foggy|fog|misty|mist"),
        ("watercolor", "watercolour|watercolor"),
        ("grass", "grass|flowers|meadow"),
    ):
        if re.search(r"\b(?:" + pattern + r")\b", q):
            tags.add(tag)
    if re.search(r"\b(?:without|no|exclude) (?:the )?(?:moon|sun)\b", q) or names & {
        "moon",
        "sun",
    }:
        tags.add("sunless")
    if env == "lunar" or base.weather == "aurora":
        if not re.search(r"\b(?:sunset|night|dawn|neon|emerald)\b", q):
            base = replace(base, palette="night")
    if "daylight" in q or "midday" in q or "sunny" in q or "daytime" in q:
        base = replace(base, palette="emerald")
    if "high angle" in q or "aerial" in q:
        base = replace(base, camera="high")
    elif "low angle" in q:
        base = replace(base, camera="low")
    aspect = (
        base.resolution[0] / base.resolution[1]
        if base.resolution
        else {"wide": 16 / 9, "portrait": 9 / 16, "square": 1}[base.shape]
    )
    return replace(
        base,
        scene="illustration",
        environment=env,
        features=tuple(sorted(tags)),
        layers=_place(items, env, aspect, base.seed, tags),
    )
