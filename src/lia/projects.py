"""Portable, bounded creative snapshots and per-chat history."""

import json
from dataclasses import asdict
from pathlib import Path
from .scene_edit import MAX_PIXELS
from .atlas import Layer, COLORS, SUBJECTS, recipes


def pack_spec(spec):
    from .prism import Picture

    return {
        "version": 1,
        "engine": "prism" if isinstance(spec, Picture) else "pulse",
        "settings": asdict(spec),
    }


def save(spec, path):
    data = pack_spec(spec)
    target = Path(path).with_suffix(".json")
    target.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")
    return target


def picture(data):
    from .prism import Picture, library, FIGURES
    from .assembly import MODELED
    from .composition import FEATURES, ENVIRONMENTS, SHADES, NAMES, MATERIALS

    data = dict(data)
    data["features"] = tuple(data.get("features", ()))

    data["layers"] = tuple(Layer(**x) for x in data.get("layers", ()))
    data["resolution"] = tuple(data.get("resolution", ()))
    p = Picture(**data)
    if (
        type(p.traced) != bool
        or (p.scene == "assembly" and not 1 <= len(p.layers) <= 8)
        or (p.scene == "illustration" and p.environment not in ENVIRONMENTS)
        or (p.scene != "illustration" and (p.features or p.environment))
        or len(p.features) > len(FEATURES)
        or any(t not in FEATURES for t in p.features)
        or p.camera not in ("low", "high", "eye")
        or (p.traced and p.scene not in FIGURES)
        or not isinstance(p.title, str)
        or len(p.title) > 60
        or p.scene
        not in (
            *library()["scenes"],
            *FIGURES,
            "pagoda",
            "jellyfish",
            "canyon",
            "islands",
            "canvas",
            "illustration",
        )
        or p.palette not in library()["palettes"]
        or p.shape not in ("square", "portrait", "wide")
        or p.recipe
        and p.recipe not in recipes()
        or len(p.layers) > 20
        or type(p.seed) != int
        or not 0 <= p.seed < 10**10
        or p.color
        and p.color not in SHADES
        or p.weather not in ("rain", "snow", "aurora", "clear")
        or p.view not in ("auto", "front", "left", "right")
        or p.pose not in ("idle", "wave")
    ):
        raise ValueError
    if p.resolution:
        w, h = p.resolution
        if not (
            type(w) == type(h) == int
            and 64 <= min(w, h) <= max(w, h) <= 2560
            and w * h <= MAX_PIXELS
        ):
            raise ValueError
    for a in p.layers:
        if (
            a.name
            not in (
                MODELED
                if p.scene == "assembly"
                else NAMES if p.scene == "illustration" else SUBJECTS
            )
            or a.material not in MATERIALS
            or a.mask not in ("", "circle")
            or type(a.variant) != int
            or not 0 <= a.variant <= 65535
            or not -1 <= a.depth <= 1
            or not 0 <= a.opacity <= 1
            or a.color
            and a.color
            not in (SHADES if p.scene in ("assembly", "illustration") else COLORS)
            or not (
                0 <= a.x <= 1
                and 0 <= a.y <= 1
                and 0.05 <= a.size <= 1.2
                and abs(a.angle) <= 360
            )
        ):
            raise ValueError
    return p


def load(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError
        data = json.loads(raw)
        return unpack_spec(data)
    except (TypeError, KeyError, AttributeError, ValueError, RecursionError) as e:
        raise ValueError("Invalid LIA project or unsupported version.") from e


def unpack_spec(data):
    """Use one validator for project files, undo and bounded chat state."""
    from .music import Song, VOICES
    from .instruments import ALIASES
    from .score import TRACKS, SECTIONS
    from .singers import WORDS, SYLLABLES, SPEAKERS
    import re

    try:
        if data["version"] != 1:
            raise ValueError
        d = dict(data["settings"])
        if data["engine"] == "prism":
            return picture(d)
        if data["engine"] != "pulse":
            raise ValueError
        if d.get("backdrop"):
            d["backdrop"] = picture(d["backdrop"])
        for k in ("parts", "syllables", "form", "muted", "spans"):
            d[k] = tuple(d.get(k, ()))
        for k in (
            "swaps",
            "versions",
            "notes",
            "gains",
            "motion",
            "levels",
            "edits",
            "added",
        ):
            d[k] = tuple(tuple(x) for x in d.get(k, ()))
        d.setdefault("arranger", 1)
        s = Song(**d)
        if (
            s.singer
            and s.singer not in (*VOICES, *SPEAKERS)
            or type(s.theme) is not str
            or len(s.theme) > 180
            or any(
                type(v) is not bool for v in (s.dark, s.drums, s.smooth_harmony, s.lift)
            )
            or len(s.parts) > 7
            or any(p not in ALIASES for p in s.parts)
            or len(s.syllables) > 32
            or (
                any(
                    not isinstance(x, str)
                    or len(x) > 24
                    or not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", x)
                    for x in s.syllables
                )
                if s.singer in SPEAKERS
                else any(x not in WORDS and x not in SYLLABLES for x in s.syllables)
            )
            or any(type(x) != int for x in (s.seconds, s.bpm, s.seed, s.kit, s.outro))
            or any(
                type(x) != int or not 0 <= x <= 100
                for x in (s.treble, s.reverb, s.delay, s.compression)
            )
            or any(a not in TRACKS or b not in (*ALIASES, "synth") for a, b in s.swaps)
            or any(a not in SECTIONS or type(b) != int for a, b in s.versions)
            or len(s.motion) > 128
            or any(
                not s.backdrop
                or type(i) != int
                or not 0 <= i < len(s.backdrop.layers)
                or mode not in ("pulse", "float", "orbit", "still")
                or not 0 <= t <= 900
                or not 0 <= amount <= 0.25
                for t, i, mode, amount in s.motion
            )
            or any(
                t not in TRACKS or type(v) is not int or not 0 <= v <= 200
                for t, v in s.levels
            )
            or len(s.levels) > len(TRACKS)
            or any(t not in TRACKS for t in s.muted)
            or s.solo
            and s.solo not in TRACKS
            or len(s.gains) > 100
            or any(
                a not in TRACKS
                or b not in SECTIONS
                or type(v) != int
                or not 0 <= v <= 200
                for a, b, v in s.gains
            )
            or len(s.notes) > 512
            or any(
                type(i) != int or type(v) != int or not 0 <= v <= 127
                for i, v in s.notes
            )
        ):
            raise ValueError
        return s
    except (TypeError, KeyError, AttributeError, ValueError, RecursionError) as e:
        raise ValueError("Invalid LIA project or unsupported version.") from e


def remember(ctx, kind, before, after):
    if after is None or before == after:
        return
    if before is not None:
        ctx[kind + "_undo"] = (ctx.get(kind + "_undo", []) + [before])[-16:]
    ctx[kind + "_redo"] = []


def history(ctx, kind, action, cancel=None):
    from .prism import image_turn
    from .music import music_turn

    field = "picture" if kind == "image" else "song"
    stack = ctx.get(kind + "_" + action)
    if not stack:
        return "Nothing to " + action + "."
    spec = stack[-1]
    result = (
        image_turn("", None, None, snapshot=spec, cancel=cancel)
        if kind == "image"
        else music_turn("", None, snapshot=spec, cancel=cancel)
    )
    text, new = result
    if new:
        stack.pop()
        other = "redo" if action == "undo" else "undo"
        ctx.setdefault(kind + "_" + other, []).append(ctx[field])
        ctx[field] = new
    return text


def choose(candidates, penalty):
    """Stable minimization of explicit constraint costs, never a beauty estimate."""
    return min(candidates, key=penalty)


def main():
    import argparse
    from .prism import Picture, image_turn
    from .music import music_turn

    parser = argparse.ArgumentParser(description="Reopen and render a LIA project")
    parser.add_argument("project", type=Path)
    parser.add_argument("edit", nargs="?")
    args = parser.parse_args()
    p = load(args.project)
    if isinstance(p, Picture):
        result = (
            image_turn(args.edit, p, None)
            if args.edit
            else image_turn("", None, None, snapshot=p)
        )
    else:
        result = (
            music_turn(args.edit, p) if args.edit else music_turn("", None, snapshot=p)
        )
    if not result:
        parser.error("Unsupported edit")
    print(result[0])
    if result[1] is None or result[1] is p and args.edit:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
