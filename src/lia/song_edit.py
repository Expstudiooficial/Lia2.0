"""Structured Pulse edits. Section insertions retain existing section lengths."""

import re
from dataclasses import replace
from .genres import GENRES, spans
from .score import TRACKS, SECTIONS


def change(q, s):
    q = (
        q.removeprefix("/music remix ")
        .removeprefix("please ")
        .removeprefix("keep the melody but ")
    )
    q = re.sub(r"\b(?:this|the|my) (?:song|music|track)\b", "it", q)
    if q in {"reset notes", "reset piano roll", "clear note edits"}:
        return replace(s, notes=(), edits=(), added=())
    if m := re.fullmatch(
        r"(?:add|insert) (?:a )?(lead|bass|pad|piano|guitar) note (\d+) (?:at|on) beat (\d+)(?: for (\d+) beats?)?",
        q,
    ):
        from .piano_roll import insert

        return insert(
            s,
            m[1],
            (int(m[3]) - 1) * 4,
            int(m[2]),
            int(m[4] or "1") * 4,
            kind=m[1] if m[1] in ("piano", "guitar") else "piano",
        )
    if q in (
        "make it more energetic",
        "more energy",
        "make it punchier",
        "make it calmer",
        "make it less energetic",
        "make it more intense",
    ):
        return replace(
            s,
            arranger=max(2, s.arranger),
            energy=max(
                0, min(100, s.energy + (-25 if "less" in q or "calmer" in q else 25))
            ),
        )
    if q in (
        "add harmonies",
        "add backing vocals",
        "remove harmonies",
        "remove backing vocals",
    ):
        if not s.singer:
            raise ValueError("Choose a singer before adding harmonies.")
        return replace(s, arranger=max(2, s.arranger), harmonies=q.startswith("add"))
    if q in ("extend the ending", "extend the outro", "make the ending longer"):
        return replace(s, seconds=s.seconds + 8, outro=s.outro + 8)
    m = re.fullmatch(
        r"(increase|decrease|raise|lower|speed up|slow down) (?:the )?(?:tempo|bpm|it) by (\w+)(?: bpm)?",
        q,
    )
    if m:
        words = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
        if m[2] not in words and not m[2].isdecimal():
            raise ValueError("Specify the tempo change in BPM.")
        delta = int(m[2]) if m[2].isdecimal() else words.index(m[2])
        return replace(
            s,
            bpm=s.bpm
            + (-delta if m[1] in ("decrease", "lower", "slow down") else delta),
        )
    m = re.fullmatch(
        r"(?:set )?(?:the )?(swing|energy|width|stereo width)(?: to)? (\d{1,3})%?", q
    )
    if m:
        return replace(s, arranger=max(2, s.arranger), **{m[1].split()[-1]: int(m[2])})
    m = re.fullmatch(
        r"(?:set |make |turn )?(?:the )?("
        + "|".join(TRACKS)
        + r"|vocals)(?: volume)?(?: to)? (softer|louder|quieter|up|down|\d{1,3}%)",
        q,
    )
    if m:
        track = "singer" if m[1] == "vocals" else m[1]
        levels = dict(s.levels)
        value = (
            int(m[2][:-1])
            if m[2].endswith("%")
            else max(
                0,
                min(
                    200,
                    levels.get(track, 100) + (20 if m[2] in ("up", "louder") else -20),
                ),
            )
        )
        if value > 200:
            raise ValueError("Use 0–200 percent.")
        levels[track] = value
        return replace(s, arranger=max(2, s.arranger), levels=tuple(levels.items()))
    m = re.fullmatch(
        r"(?:add|insert) (?:an? )?(\w+) (after|before) (?:the )?(?:(first|second|third|last) )?(\w+)",
        q,
    )
    if m and m[1] in SECTIONS and m[4] in SECTIONS:
        blocks = list(spans(s))
        found = [i for i, (name, _, _) in enumerate(blocks) if name == m[4]]
        try:
            i = found[{None: 0, "first": 0, "second": 1, "third": 2, "last": -1}[m[3]]]
        except IndexError:
            raise ValueError("This arrangement has no matching section.") from None
        length = next(
            (b - a for name, a, b in blocks if name == m[1]), GENRES[s.style].meter * 4
        )
        seconds = max(1, round(length * 60 / s.bpm))
        blocks.insert(i + (m[2] == "after"), (m[1], 0, seconds * s.bpm / 60))
        return replace(
            s,
            arranger=max(2, s.arranger),
            outro=0,
            seconds=s.seconds + seconds,
            form=tuple(a for a, _, _ in blocks),
            spans=tuple(b - a for _, a, b in blocks),
        )
