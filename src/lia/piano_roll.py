"""Portable Pulse edits, shared by the composer, piano roll and MIDI export.

IDs use the instrument track, section type and ordinal within that pair.
They are assigned before mute, solo, and note movement. Inserted notes have
a separate identity so a new attack cannot shift existing edit targets.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
import io
import wave
import math
from .score import Note, TRACKS, SECTIONS, section
from .instruments import ALIASES

INSTRUMENTS = (*ALIASES, "synth")
ALLOWED = set(TRACKS) - {"drums", "singer"}


@dataclass(frozen=True)
class Entry:
    key: tuple
    note: Note
    original: Note
    changed: bool
    removed: bool


def validate(song):
    if not song.edits and not song.added:
        return
    if (
        song.arranger < 2
        or type(song.edits) != tuple
        or type(song.added) != tuple
        or len(song.edits) + len(song.added) > 384
    ):
        raise ValueError(
            "The piano roll supports up to 384 edits in current arrangements."
        )
    seen = set()
    for track, label, idx, pitch, shift, stretch, volume in song.edits:
        if (
            track not in ALLOWED
            or label not in SECTIONS
            or not all(type(x) == int for x in (idx, pitch, shift, stretch, volume))
            or not 0 <= idx < 100000
            or not 0 <= pitch <= 127
            or not -64 <= shift <= 64
            or not 10 <= stretch <= 400
            or not 0 <= volume <= 200
            or (track, label, idx) in seen
        ):
            raise ValueError("Invalid piano roll adjustment.")
        seen.add((track, label, idx))
    for track, kind, tick, pitch, span, velocity in song.added:
        if (
            track not in ALLOWED
            or kind not in INSTRUMENTS
            or not all(type(x) == int for x in (tick, pitch, span, velocity))
            or not 0 <= tick * 15 < song.seconds * song.bpm
            or not 0 <= pitch <= 127
            or not 1 <= span <= 64
            or not 1 <= velocity <= 127
        ):
            raise ValueError(
                "Inserted note must fall within the score and use MIDI pitch and velocity."
            )


def apply(song, events):
    """Apply changes to the complete, unmoved event stream. Return stable identities."""
    tick = 15 / song.bpm
    changes = {r[:3]: r[3:] for r in song.edits}
    counts = defaultdict(int)
    out = []
    for n in events:
        pair = n.track, n.section
        key = (*pair, counts[pair])
        counts[pair] += 1
        change = changes.pop(key, None)
        edited = n
        if change:
            pitch, shift, stretch, volume = change
            start = n.start + shift * tick
            if not 0 <= start < song.seconds:
                raise ValueError("This move would put a note outside the song.")
            edited = replace(
                n,
                start=start,
                pitch=pitch,
                volume=n.volume * volume / 100,
                length=min(song.seconds - start, n.length * stretch / 100),
            )
        out.append(
            Entry(key, edited, n, bool(change), bool(change and change[-1] == 0))
        )
    if changes:
        raise ValueError(
            "The arrangement no longer contains one of the edited notes. Undo or reset the piano roll before changing the arrangement."
        )
    levels = dict(song.levels)
    gains = {(a, b): c for a, b, c in song.gains}
    for i, (track, kind, start, pitch, span, velocity) in enumerate(song.added):
        label = section(song, start / 4)
        gain = levels.get(track, 100) * gains.get((track, label), 100) / 10000
        n = Note(
            start * tick,
            min(song.seconds - start * tick, span * tick),
            velocity * gain / 360,
            0,
            dict(song.swaps).get(track, kind),
            pitch,
            track,
            label,
        )
        out.append(Entry((track, "new", i), n, n, True, False))
    return sorted(out, key=lambda a: a.note.start)


def entries(song):
    from .arranger import arrange_song

    if song.arranger < 2:
        raise ValueError("The piano roll needs a current arrangement.")
    return arrange_song(song, indexed=True)


def edit(song, key, *, pitch=None, shift=None, stretch=None, volume=None, reset=False):
    """Adjust a generated note, or modify an added note without changing others."""
    if key[0] not in ALLOWED:
        raise ValueError("Choose a pitched instrument.")
    if key[1] == "new":
        extra = list(song.added)
        i = key[-1]
        if not 0 <= i < len(extra) or extra[i][0] != key[0]:
            raise ValueError("Select an existing note.")
        track, kind, tick, p, span, vel = extra[i]
        if reset or volume == 0:
            extra.pop(i)
        else:
            extra[i] = (
                track,
                kind,
                tick if shift is None else tick + shift,
                p if pitch is None else pitch,
                span if stretch is None else max(1, round(span * stretch / 100)),
                vel if volume is None else max(1, min(127, round(vel * volume / 100))),
            )
        return replace(song, added=tuple(extra))
    records = {r[:3]: r[3:] for r in song.edits}
    if reset:
        records.pop(key, None)
    else:
        target = next((x for x in entries(song) if x.key == key), None)
        if not target:
            raise ValueError("Select an existing note.")
        defaults = (round(target.original.pitch), 0, 100, 100)
        fields = tuple(
            x if x is not None else old
            for x, old in zip(
                (pitch, shift, stretch, volume), records.get(key, defaults)
            )
        )
        if fields == defaults:
            records.pop(key, None)
        else:
            records[key] = fields
    revised = replace(song, edits=tuple((*k, *v) for k, v in records.items()))
    if shift is not None:
        entries(revised)
    return revised


def insert(song, track, tick, pitch, span=4, velocity=75, kind="piano"):
    return replace(
        song, added=song.added + ((track, kind, tick, pitch, span, velocity),)
    )


def snippet(song, first, beats, cancel=None, track=None):
    """WAV preview for the selected bars, generated in memory without a project export."""
    from .music import compose, score, RATE

    if not 0 < beats <= 16 or not 0 <= first < song.seconds * song.bpm / 60:
        raise ValueError("Choose a passage inside the song.")
    start = first * 60 / song.bpm
    length = min(song.seconds - start, beats * 60 / song.bpm)
    if length < 0.01:
        raise ValueError("Choose an earlier passage.")
    events = []
    for n in score(song):
        if track and n.track != track:
            continue
        a = max(n.start, start)
        b = min(n.start + n.length, start + length)
        if b - a >= 0.01:
            events.append(replace(n, start=a - start, length=b - a))
    if not events:
        raise ValueError(
            "This passage has no audible notes. Select another bar or unmute the track."
        )
    tmp = replace(
        song, seconds=math.ceil(length), outro=0, spans=(), added=(), edits=()
    )
    raw = compose(tmp, events, cancel=cancel)[: round(length * RATE)]
    import numpy as np

    count = min(750, len(raw) // 2)
    raw[-count:] = (raw[-count:] * np.linspace(1, 0, count)[:, None]).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((2, 2, RATE, len(raw), "NONE", "NONE"))
        w.writeframes(memoryview(raw).cast("B"))
    return out.getvalue()
