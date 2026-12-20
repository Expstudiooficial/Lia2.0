"""Inspect a plan and change one object without regenerating the room or landscape."""

from dataclasses import replace
import re
from .atlas import Layer
from .composition import (
    BODIES,
    MATCH,
    LOOKUP,
    SHADES,
    MATERIALS,
    ENVIRONMENTS,
    _collide,
)


def gaps(q, spec):
    """Report unbound noun phrases conservatively. Never claim complete understanding."""
    if spec.scene != "illustration":
        return ()
    skip = (
        set(
            "the this my their two three four five some landscape scene warm cold sunny wide portrait square high angle low morning dark night evening bright dramatic full shot view cartoon painting drawing illustration soft glowing small large tiny old giant tall beautiful big wooden distant snowy rainy frozen rocky ancient modern round wooden little colorful traditional rusty new grassy busy quiet aerial covered large peaceful misty foggy clear sunny autumn winter summer spring".split()
        )
        | set(SHADES)
        | MATERIALS
    )
    envwords = ENVIRONMENTS | set(
        "water hill mountain mountains rocks ridge cliffs cliff forest sky horizon field city beach ocean pond lake bay clouds stars ice valley sunrise sunset light lights building background distance foreground path day photo road house town village room reading desk sand meadow woods sky hills river desert grass ground dawn tabletop shore world archipelago air kitchen snow rain glow".split()
    )
    clean = re.sub(r'\b(?:caption|title) "[^"]+"', "", q.lower())
    clean = MATCH.sub(" mapped ", clean)
    # Include only explicit indefinite noun phrases. The rest of the text may be mood,
    # commands or spatial language and is neither executed nor asserted as a fact.
    unknown = []
    for m in re.finditer(
        r"\b(?:a|an|two|three|four|five|six|seven|eight|nine|ten) +([a-z][a-z -]{0,62})",
        clean,
    ):
        prefix = clean[max(0, m.start() - 12) : m.start()]
        if re.search(r"(?:no|without|exclude) $", prefix):
            continue
        for word in m[1].split():
            if word in skip:
                continue
            if word not in envwords and word != "mapped" and word not in unknown:
                unknown.append(word)
            break
    return tuple(unknown[:6])


def issues(p):
    from .scene_edit import dimensions

    if p.scene != "illustration":
        return ()
    w, h = dimensions(p)
    out = []
    for i, a in enumerate(p.layers):
        if not a.opacity:
            continue
        width = a.size * min(w, h) * BODIES.get(a.name, (1,))[0] / w
        if (
            a.x - width * 0.5 < -0.013
            or a.x + width * 0.5 > 1.013
            or a.y - a.size * min(w, h) / h < -0.016
        ):
            out.append(f"Layer {i+1} ({a.name}) may extend outside the frame.")
        for j, b in enumerate(p.layers[i + 1 :], i + 1):
            if (
                b.opacity < 0.92
                or b.name in ("tree", "pine", "bridge", "balloon")
                or a.name in ("window", "painting")
            ):
                continue
            if _collide(a, b, w / h) > 0.85 and b.size >= a.size:
                out.append(f"Layer {j+1} ({b.name}) may cover layer {i+1} ({a.name}).")
    return tuple(out[:4])


def describe(p, q=""):
    from .scene_edit import dimensions

    w, h = dimensions(p)
    lines = [
        f"{p.environment or p.scene} · {w}×{h} · {p.palette} · {p.weather} · seed {p.seed}"
    ]
    if p.features:
        lines.append("Environment · " + ", ".join(p.features))
    for i, v in enumerate(p.layers, 1):
        name = " ".join(
            s
            for s in (v.color, v.material if v.material != "matte" else "", v.name)
            if s
        )
        lines.append(
            f"{i}. {name} · x {v.x:.0%}, y {v.y:.0%} · size {v.size:.0%} · opacity {v.opacity:.0%}"
        )
    missed = gaps(q, p)
    if missed:
        lines.append(
            "I couldn't map these words to objects — " + ", ".join(missed) + "."
        )
    lines.extend(issues(p))
    if p.layers and p.scene in ("illustration", "assembly"):
        lines.append(
            "Edit after rendering with `move layer 1 to 25% 80%` or `make layer 1 red`."
        )
    return "\n\n".join(lines)


def _index(layers, selector):
    selector = selector.removeprefix("the ")
    m = re.fullmatch(r"(?:layer |#)(\d{1,2})", selector)
    if m:
        if 1 <= int(m[1]) <= len(layers):
            return int(m[1]) - 1
        raise ValueError(f"Choose a layer from 1 to {len(layers)}.")
    m = re.fullmatch(
        r"(?:(leftmost|rightmost|left|right|first|second|third|last) )?(?:(%s) )?(.+)"
        % "|".join(SHADES),
        selector,
    )
    if not m:
        raise ValueError("Choose a named layer.")
    position, color, name = m.groups()
    alias = MATCH.fullmatch(name)
    if alias:
        name = LOOKUP[int(alias.lastgroup[1:])]
    hits = [
        i
        for i, a in enumerate(layers)
        if a.name == name and (not color or a.color == color)
    ]
    hits.sort(key=lambda i: layers[i].x)
    if not hits:
        raise ValueError(
            "No matching object. Use /image layers to see what's editable."
        )
    if position in ("right", "rightmost", "last"):
        return hits[-1]
    if not position and len(hits) > 1:
        raise ValueError(
            "Which one? Select the leftmost or rightmost object, or give the layer number."
        )
    k = {"second": 1, "third": 2}.get(position, 0)
    if k >= len(hits):
        raise ValueError(f"I found only {len(hits)} matching layers.")
    return hits[k]


def revise(p, q, bodies=BODIES):
    from .scene_edit import dimensions

    layers = list(p.layers)
    w, h = dimensions(p)
    color = "|".join(SHADES)
    selector = (
        r"(?:the )?(?:layer \d{1,2}|#\d{1,2}|(?:(?:leftmost|rightmost|left|right|first|second|third|last) )?(?:(?:"
        + color
        + r") )?(?:"
        + "|".join(sorted(bodies, key=len, reverse=True))
        + r"))"
    )
    m = re.fullmatch(
        rf"(move|put|place|shift|add) (?:a |an )?({selector}) (?:to |at )?(?:(?:the )?(left of|right of|above|below|beside|in front of|behind|on top of|on) ({selector})|(\d{{1,3}})%[, ]+?(\d{{1,3}})%)",
        q,
    )
    if m:
        verb, subject, relation, target, x, y = m.groups()
        if verb == "add":
            if len(layers) >= 20:
                raise ValueError("A scene supports up to 20 layers.")
            name = next(
                (
                    k
                    for k in sorted(bodies, key=len, reverse=True)
                    if subject == k or subject.endswith(" " + k)
                ),
                None,
            )
            if not name:
                raise ValueError("Name the object to add.")
            tint = next((v for v in subject.split() if v in SHADES), "")
            i = len(layers)
            layers.append(
                Layer(
                    name,
                    0.5,
                    0.75,
                    bodies[name][1],
                    tint,
                    variant=max([a.variant for a in layers] + [0]) + 1,
                )
            )
        else:
            i = _index(layers, subject)
        a = layers[i]
        if x:
            if max(int(x), int(y)) > 100:
                raise ValueError("Coordinates must be percentages between 0 and 100.")
            a = replace(a, x=int(x) / 100, y=int(y) / 100)
        else:
            idx = _index(layers[:i] if verb == "add" else layers, target)
            if idx == i:
                raise ValueError("Use two different layers.")
            b = layers[idx]
            if relation in ("left of", "right of", "beside"):
                direction = (
                    1
                    if relation == "right of" or (relation == "beside" and b.x <= 0.5)
                    else -1
                )
                gap = (
                    0.024
                    + sum(bodies[z.name][0] * z.size for z in (a, b))
                    * min(w, h)
                    / w
                    * 0.5
                )
                a = replace(a, x=b.x + direction * gap, y=b.y)
            elif relation in ("above", "below", "on", "on top of"):
                y = b.y + (
                    a.size * min(w, h) / h + 0.031
                    if relation == "below"
                    else -b.size * min(w, h) / h - (0.032 if relation == "above" else 0)
                )
                a = replace(a, x=b.x, y=y)
            else:
                front = relation == "in front of"
                a = replace(
                    a,
                    x=b.x + (0.057 if front else -0.057),
                    y=b.y + (0.074 if front else -0.074),
                )
                layers.pop(i)
                i = idx - (i < idx) + int(front)
                layers.insert(i, a)
            if not (0 <= a.x <= 1 and 0 <= a.y <= 1):
                raise ValueError(
                    "There isn't enough room on that side. Move the anchor closer to the center first."
                )
        layers[i] = a
        return replace(p, layers=tuple(layers))
    m = re.fullmatch(
        rf"(make|paint|recolor|set|hide|show|remove|delete|rotate|shrink|enlarge|duplicate|raise|lower) ({selector})(?: (?:to |by )?({color}|\d{{1,3}} degrees|\d{{1,3}}%|smaller|bigger))?",
        q,
    )
    if not m:
        return
    action, name, arg = m.groups()
    # Let 'make a house' reach the scene parser. "Make the house blue" is an edit.
    if action in ("make", "paint", "recolor", "set") and not arg:
        return
    i = _index(layers, name)
    a = layers[i]
    if action in ("remove", "delete"):
        layers.pop(i)
    elif action in ("hide", "show"):
        layers[i] = replace(a, opacity=float(action == "show"))
    elif action in ("raise", "lower"):
        layers.insert(len(layers) if action == "raise" else 0, layers.pop(i))
    elif action == "duplicate":
        if len(layers) >= 20:
            raise ValueError("A scene supports up to 20 layers.")
        layers.append(replace(a, x=a.x + (0.143 if a.x < 0.5 else -0.143)))
    elif action == "rotate" and arg and arg.endswith(" degrees"):
        layers[i] = replace(a, angle=int(arg.split()[0]) % 360)
    elif arg in SHADES and action in ("make", "paint", "set", "recolor"):
        layers[i] = replace(a, color=arg)
    elif action in ("enlarge", "shrink") or arg in ("bigger", "smaller"):
        factor = 1.25 if action == "enlarge" or arg == "bigger" else 0.8
        if arg and arg.endswith("%"):
            factor = 1 + int(arg[:-1]) / 100 * (1 if action == "enlarge" else -1)
        layers[i] = replace(a, size=max(0.05, min(1.2, a.size * factor)))
    elif arg and arg.endswith("%") and action in ("make", "set"):
        if int(arg[:-1]) > 120 or int(arg[:-1]) < 5:
            raise ValueError("Choose a size from 5 to 120%.")
        layers[i] = replace(a, size=int(arg[:-1]) / 100)
    else:
        return
    return replace(p, layers=tuple(layers))
