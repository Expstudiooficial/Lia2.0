"""Answer from the current score or compare snapshots without re-rendering."""

import re
from dataclasses import fields


def instruments(song):
    from .music import score
    from .score import DRUMS

    try:
        kinds = dict.fromkeys(e.kind for e in score(song) if e.kind not in DRUMS)
    except ValueError:
        return "unavailable"
    return (
        ", ".join(
            {
                "chip": "pulse wave",
                "upright": "upright bass",
                "singer": song.singer or "voice",
            }.get(k, k)
            for k in kinds
        )
        or "percussion only"
    )


def inspect(q, c):
    song = c.get("song")
    pic = c.get("picture")
    if song and re.fullmatch(
        r"(?:what|which) (?:instruments?|sounds?|layers?) (?:are (?:playing|in (?:it|the song|the track))|did you use|can i hear)",
        q,
    ):
        return f"The score uses {instruments(song)}." + (
            " The drum track is on."
            if song.drums and "drums" not in song.muted and song.solo in ("", "drums")
            else ""
        )
    if song and q in (
        "how fast is it",
        "what is the tempo",
        "what's the tempo",
        "how many bpm",
        "how long is the song",
        "what key is the song in",
    ):
        if q == "how fast is it" and c.get("last_intent") != "music":
            return
        import random

        tonic = (
            song.key.capitalize()
            if song.key
            else "C C# D D# E F F# G G# A A# B".split()[
                random.Random(song.seed).randrange(45, 52) % 12
            ]
        )
        key = f"{tonic} {'minor' if song.dark else 'major'}"
        return f"Your {song.style} track runs for {song.seconds} seconds at {song.bpm} BPM in {key}."
    if pic and q in (
        "how do i open it in blender",
        "can i edit it in blender",
        "how do i get the 3d model",
    ):
        from .prism import FIGURES

        if pic.scene in FIGURES:
            return f"Use Save 3D model on the {pic.scene} reply. In Blender, open File → Import → glTF 2.0 and choose the GLB."
        return "That picture is flat. Try /image 3d gold metal knot to get an editable mesh."
    m = re.fullmatch(
        r"what (?:did (?:you|we) change|changed)(?: (?:in|on|about) (?:my |the )?(song|track|image|picture))?",
        q,
    )
    if not m:
        return
    kind = {
        "song": "music",
        "track": "music",
        "image": "image",
        "picture": "image",
    }.get(m[1]) or c.get("last_intent")
    if kind not in ("music", "image"):
        return
    current = song if kind == "music" else pic
    history = c.get(kind + "_undo")
    if not current or not history:
        return "I don't have an earlier version here to compare."
    old = history[-1]
    result = []

    def fmt(v):
        if type(v) is bool:
            return "on" if v else "off"
        if isinstance(v, tuple):
            return ", ".join(map(str, v))[:80] or "none"
        return str(v)[:80] or "unset"

    for field in fields(current):
        a, b = getattr(old, field.name), getattr(current, field.name)
        if a != b:
            name = (
                "BPM" if field.name == "bpm" else field.name.replace("_", " ").title()
            )
            result.append(
                f"{name} changed"
                if field.name in ("layers", "backdrop", "notes", "motion")
                else f"{name} {fmt(a)} → {fmt(b)}"
            )
    return "\n".join(result) or "These two versions match."
