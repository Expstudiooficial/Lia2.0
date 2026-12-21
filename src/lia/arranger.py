"""A score-first ensemble. All timing in this module is in quarter notes before performance."""

from dataclasses import dataclass, replace
import math
import random

from .genres import GENRES, spans
from .score import Note, DRUMS, smooth
from .phrasing import rhythm_part, fit_line, line_ticks


@dataclass(frozen=True)
class Bar:
    section: str
    start: float
    beats: float
    index: int
    visit: int
    end: bool
    root: int
    chord: tuple
    motif: tuple
    intensity: float


def octave(p, center):
    return p + 12 * round((center - p) / 12)


def harmony(note, d, mode, prior):
    root = note(d)
    if mode == "power":
        return (octave(root, 47), octave(root, 47) + 7)
    if mode == "dominant":
        pitches = (root, root + 4, root + 7, root + 10)
    elif mode == "quartal":
        pitches = (root, root + 5, root + 10, root + 15)
    else:
        steps = {
            "open": (0, 4, 9),
            "seventh": (0, 2, 4, 6),
            "ninth": (2, 4, 6, 8),
            "suspended": (0, 3, 4),
            "add9": (0, 2, 4, 8),
        }.get(mode, (0, 2, 4))
        pitches = tuple(note(d + j) for j in steps)
    candidates = []
    for i in range(len(pitches)):
        first = pitches[i]
        intervals = sorted({(x - first) % 12 for x in pitches})
        for base in range(46 + (first - 46) % 12, 66, 12):
            chord = tuple(base + x for x in intervals)
            if mode == "open":
                chord = tuple(sorted((chord[0], chord[1] + 12, *chord[2:])))
            candidates.append(chord)
    return min(
        candidates,
        key=lambda c: sum(abs(x - y) for x, y in zip(c, prior))
        + 0.57 * abs(sum(c) / len(c) - 59),
    )


def plan(song):
    from .music import NOTES

    g = GENRES[song.style]
    rng = random.Random(song.seed)
    key = 48 + ((NOTES[song.key] + 5) % 12 - 5 if song.key else rng.randrange(-4, 7))
    scale = (0, 2, 3, 5, 7, 8, 10) if song.dark else (0, 2, 4, 5, 7, 9, 11)

    def note(i):
        return key + 12 * (i // 7) + scale[i % 7]

    main = rng.choice(g.changes)
    hook = [rng.choice([0, 2, 4])]
    for k in range(11):
        step = rng.choice((-2, -1, -1, 0, 1, 1, 2, 3))
        hook.append(max(-2, min(6, hook[-1] + step)))
    hook[-1] = 0
    visits = {}
    for name, start, end in spans(song):
        visit = visits.get(name, 0)
        visits[name] = visit + 1
        version = dict(song.versions).get(name, 0)
        rng = random.Random(f"{song.seed}/{name}/{version}")
        prog = main if name in ("verse", "intro", "outro") else rng.choice(g.changes)
        prior = (51, 56, 60, 65)
        tail = None
        h = hook.copy()
        if version:
            rng.shuffle(h)
        if name in ("bridge", "breakdown"):
            h = [2 - v for v in reversed(h)]
        if name in ("chorus", "drop"):
            h = h[:5] + h[:3] + [4, 2, 1, 0]
        if name == "instrumental":
            h = h[4:] + h[:4]
        n = math.ceil((end - start) / g.meter - 1e-8)
        for i in range(n):
            pos = start + i * g.meter
            d = prog[i % len(prog)]
            if name == "outro" and i == n - 1:
                d = 0
            elif name == "bridge":
                d = (d + 3) % 7
            chord = harmony(note, d, g.voicing, prior)
            prior = chord
            gain = {
                "intro": 0.67,
                "outro": 0.74,
                "drop": 1.12,
                "chorus": 1.08,
                "breakdown": 0.58,
                "bridge": 0.81,
            }.get(name, 0.9)
            gain *= (
                0.87
                + 0.22 * math.sin(math.pi * (i + 1) / (n + 1))
                + 0.06 * min(visit, 2)
            )
            line = []
            for j in range(12):
                step = h[(j + i % 4 * 3) % len(h)]
                if i % 4 == 3:
                    step = 2 - step
                if visit and j % 4 == 3:
                    step += rng.choice((-1, 1))
                p = note(d + step + 7)
                if song.style == "blues":
                    p = key + 12 + (0, 3, 5, 6, 7, 10)[step % 6]
                if j == 0 or (i == n - 1 and j > 2):
                    p = min((octave(c, p) for c in chord), key=lambda c: abs(c - p))
                center = 70 if name in ("drop", "chorus", "instrumental") else 65
                if song.lift and name == "chorus":
                    center += 5
                line.append(
                    octave(p, center if not line else 0.48 * line[-1] + 0.52 * center)
                )
            if song.arranger >= 3:
                line = fit_line(line, tail, center, chord, i == n - 1)
                # The motif may contain more pitches than the performed line.
                tail = line[min(len(g.phrase) - 1, len(line) - 1)]
            yield Bar(
                name,
                pos,
                min(end - pos, g.meter),
                i,
                visit,
                i == n - 1,
                note(d),
                chord,
                tuple(line),
                gain,
            )


def arrange_song(s, *, indexed=False):
    g = GENRES[s.style]
    unit = 60 / s.bpm
    feel = g.feel if s.swing < 0 else s.swing / 600
    version = dict(s.versions)
    gains = {(a, b): v / 100 for a, b, v in s.gains}
    swaps = dict(s.swaps)
    levels = dict(s.levels)
    lyrics = s.syllables or random.Random(s.seed + 42).choice(
        [("la", "la", "oh", "na"), ("oo", "ah", "eh"), ("da", "mi", "lo", "hey")]
    )
    events = []
    sung = 0
    bars = list(plan(s))
    for ix, b in enumerate(bars):
        name = b.section
        count = g.meter * 4
        clip = b.beats * 4
        seed = f"{s.seed}:{name}:{b.index}:{b.visit}:{version.get(name,0)}"
        streams = {}
        chorus = name in ("chorus", "drop")
        thin = name in ("intro", "breakdown", "outro")
        full = chorus or name == "instrumental" or s.energy >= 70
        cadence = b.end and name == "outro"

        def hit(track, kind, step, dur, pitch, vol, pan=0, delay=0, lyric=""):
            if step >= clip - 1e-6:
                return
            if track not in streams:
                streams[track] = random.Random(
                    seed + track + (str(s.kit) if track == "drums" else "")
                )
            player = streams[track]
            offset = feel if step % 4 == 2 else feel * 0.3 if step % 2 == 1 else 0
            human = 0.004 if kind in DRUMS else 0.012
            start = max(
                b.start * unit,
                (b.start + step / 4 + offset) * unit
                + delay
                + player.triangular(-human, human, 0),
            )
            duration = min(
                dur * unit / 4 * player.uniform(0.96, 1.04), s.seconds - start
            )
            if duration < 0.006:
                return
            volume = (
                vol
                * b.intensity
                * player.uniform(0.88, 1.07)
                * (0.88 + 0.0024 * s.energy)
            )
            volume *= levels.get(track, 100) / 100
            volume *= gains.get((track, name), 1)
            sound = swaps.get(track, swaps.get(kind, kind))
            events.append(
                Note(start, duration, volume, pan, sound, pitch, track, name, lyric)
            )

        # Chord player uses different fret/picking velocities and stroke direction.
        chord = b.chord
        pattern = (
            (0,)
            if cadence
            else (
                rhythm_part(s, b, "chords", g.chords, count)
                if g.gesture in ("strum", "pick", "comp", "gate", "chop")
                else g.chords
            )
        )
        for j, k in enumerate(pattern):
            if thin and j % 2 and g.gesture != "pick":
                continue
            if s.energy < 35 and j % 2:
                continue
            span = (pattern[j + 1] if j + 1 < len(pattern) else count) - k
            tones = chord
            length = span * 0.94
            stroke = 0.009
            if cadence:
                length = clip
            elif g.gesture in ("pick", "alberti", "scatter"):
                idx = (
                    (0, -1, 1, -1)
                    if g.gesture == "alberti"
                    else (0, 1, 2, 1, -1, 0, -1, 1)
                )[j % (4 if g.gesture == "alberti" else 8)]
                tones = [chord[idx % len(chord)]]
                length = min(6, span * 1.7)
            elif g.gesture in ("chop", "gate", "chug"):
                length = min(1.13, 0.77 * span)
            elif g.gesture in ("legato", "swell", "space"):
                length = span * 1.16
            elif g.gesture == "comp":
                length = min(3, span * 0.7)
            elif g.gesture == "tremolo":
                tones = chord[j % 2 :: 2]
            elif g.gesture == "strum":
                stroke = 0.017
            elif g.gesture == "boom":
                tones = chord[1:]
            if j % 2:
                tones = tones[::-1]
            for a, c in enumerate(tones):
                hit(
                    "pad",
                    g.comp,
                    k,
                    length,
                    c,
                    0.16 / math.sqrt(len(tones)) * (1 if k % 4 == 0 else 0.86),
                    -0.25 + 0.07 * a,
                    stroke * a,
                )
        # Bass players anticipate the following harmony and walk into it.
        if not thin or b.index % 2 == 0:
            low = (0,) if cadence or thin else rhythm_part(s, b, "bass", g.low, count)
            for j, k in enumerate(low):
                bass = octave(b.root, 40)
                if song_walk := s.style in ("jazz", "ska", "blues", "waltz"):
                    bass = octave(chord[j % len(chord)], 43) if j else bass
                    if j and j == len(low) - 1 and not b.end:
                        bass = octave(bars[ix + 1].root, 41) - 1
                elif j and s.style in ("folk", "country", "bossa"):
                    bass += 7
                elif j and (j + b.index) % 3 == 0:
                    bass += 12 if g.bass in ("slap", "sub") else 7
                span = (low[j + 1] if j + 1 < len(low) else count) - k
                hit(
                    "bass",
                    g.bass,
                    k,
                    span * (0.96 if song_walk or thin else 0.84),
                    bass,
                    0.276,
                )
        # Perform the hook, leave some space, and answer it with another section.
        lead = rhythm_part(s, b, "lead", g.phrase, count)
        if s.energy > 68 and not thin:
            lead = tuple(sorted(set(lead) | {1, count - 3}))
        if cadence:
            lead = (0,)
        if not thin or b.index % 2 or cadence or len(bars) <= 2:
            for j, k in enumerate(lead):
                if (thin or s.energy < 32) and j % 2:
                    continue
                if b.index % 4 == 3 and k >= count - 5 and not full:
                    continue
                span = (lead[j + 1] if j + 1 < len(lead) else count) - k
                if cadence:
                    span = clip
                hit(
                    "lead",
                    g.lead,
                    k,
                    max(1.15, span * 0.96),
                    b.motif[j % len(b.motif)],
                    (0.105 if s.singer else 0.205) * (0.8 if s.parts else 1),
                    0.12,
                )
        if (b.index % 2 and (full or b.index % 4 == 3)) or (s.lift and chorus):
            for j, k in enumerate((count - 6, count - 4, count - 2)):
                hit(
                    "counter",
                    {
                        "drive": "clean",
                        "strings": "flute",
                        "reed": "brass",
                        "flute": "strings",
                        "chip": "chip",
                        "saw": "fm",
                    }.get(g.lead, "bells"),
                    k,
                    2.4,
                    octave(chord[-1 - j % len(chord)], 73),
                    0.10,
                    0.4,
                )
        for j, part in enumerate(s.parts):
            pan = (-1) ** j * (0.32 + 0.045 * j)
            is_pad = part in ("strings", "choir")
            keys = (
                (0,)
                if is_pad or cadence
                else (
                    (0, 3, 6, 8, 11, 14)
                    if part in ("piano", "guitar", "marimba")
                    else (0, 6, 10)
                )
            )
            for a, k in enumerate(keys):
                if k >= count:
                    continue
                tones = chord if is_pad else (chord[(a + j) % len(chord)],)
                for c in tones:
                    hit(
                        part,
                        part,
                        k,
                        count if is_pad else 3.8,
                        octave(c, 71 if part in ("flute", "bells") else 62),
                        0.19 / math.sqrt(len(tones) * len(s.parts)),
                        pan,
                    )
        if s.singer and (
            not thin or len(bars) <= 3 or ix == len(bars) - 1 and not sung
        ):
            line = (
                (0, 4, 7) if g.meter == 3 else ((0, 3, 6, 10) if chorus else (0, 6, 10))
            )
            if s.arranger >= 3:
                line = line_ticks(s, b, lyrics, sung, count)
            for j, k in enumerate(line):
                if k >= clip:
                    break
                if s.arranger < 3 and b.index % 4 == 3 and j == len(line) - 1:
                    break
                span = (line[j + 1] if j + 1 < len(line) else count) - k
                lyric = lyrics[sung % len(lyrics)]
                p = b.motif[j]
                vol = 0.36 * (1 - 0.12 * (j == len(line) - 1))
                sustain = 0.93
                if s.arranger >= 3:
                    end = j == len(line) - 1
                    breath = end and (b.end or b.index % 2 == 1)
                    sustain = 0.77 if breath else 0.89 if end else 0.97
                    vol *= 0.84 + 0.23 * math.sin(math.pi * (j + 0.5) / len(line))
                    if k % 4 == 0:
                        vol *= 1.08
                    if breath and len(line) > 1:
                        p = min((octave(c, p) for c in chord), key=lambda c: abs(c - p))
                hit("singer", "singer", k, span * sustain, p, vol, 0, 0, lyric)
                if s.harmonies and (chorus or b.index % 2 or len(bars) <= 2):
                    harmony_note = min(
                        (octave(c, p + 4) for c in chord), key=lambda c: abs(c - p - 4)
                    )
                    hit(
                        "singer",
                        "singer",
                        k,
                        span * (sustain * 0.94 if s.arranger >= 3 else 0.89),
                        harmony_note,
                        0.13,
                        0.34,
                        0.022,
                        lyric,
                    )
                sung += 1
        if s.drums and not cadence:
            kit = s.kit
            if thin and b.index % 2 == 0 and len(bars) > 2:
                if not b.end:
                    continue
            kick = sorted(
                set(rhythm_part(s, b, "drums", g.kick, count))
                | ({(kit * 3 + 1) % count} if kit else set())
                | ({count - 2} if s.energy >= 75 else set())
            )
            for k in kick:
                if (not thin and s.energy > 30) or k % 4 == 0:
                    hit("drums", "kick", k, 2.6, 36, 0.57 if k % 4 == 0 else 0.47)
            back = (
                "rim"
                if s.style in ("bossa", "jazz", "reggae", "lofi")
                else (
                    "clap"
                    if s.style in ("pop", "hiphop", "house", "disco", "trap") or kit % 2
                    else "snare"
                )
            )
            if (
                s.arranger >= 3
                and not thin
                and b.index % 2
                and g.snare
                and s.style not in {"house", "techno", "electronic", "trance"}
            ):
                # A quiet drag leading into a backbeat.
                hit("drums", back, max(0, g.snare[-1] - 1.5), 0.72, 38, 0.079, -0.15)
            for k in g.snare:
                if not thin:
                    hit("drums", back, k, 1.8, 38, 0.36, -0.09, 0.009)
            cym = (
                "ride"
                if s.style in ("jazz", "blues", "rock") and (full or s.style == "jazz")
                else "shaker" if s.style in ("afrobeat", "bossa", "reggae") else "hat"
            )
            for j, k in enumerate(g.cymbal):
                if (thin or s.energy < 35) and j % 2:
                    continue
                hit(
                    "drums",
                    cym,
                    k,
                    2 if cym == "ride" else 1,
                    42,
                    0.18 if j % 2 == 0 else 0.117,
                    0.34,
                )
                if s.style == "trap" and k > 11:
                    hit("drums", "hat", k + 0.5, 0.43, 42, 0.103, -0.2)
            if b.end and (ix + 1 < len(bars) or full):
                for a in range(4):
                    hit(
                        "drums",
                        "tom" if a > 1 else back,
                        count - 4 + a,
                        1.52,
                        45,
                        0.18 + a * 0.048,
                        -0.4 + 0.22 * a,
                    )
            if full and b.index == 0:
                hit("drums", "crash", 0, 6, 49, 0.24, -0.24)
    if s.lift and not any(e.section == "chorus" for e in events):
        raise ValueError("No chorus here. Try a longer song or specify verse chorus.")
    events.sort(key=lambda e: e.start)
    if s.arranger >= 3:
        # Motifs may drop notes for breathing. Check the surviving phrase for
        # register breaks again before applying the listener's note edits.
        prev = None
        for idx, n in enumerate(events):
            if n.track != "lead":
                continue
            if prev is not None and abs(n.pitch - prev) > 12:
                target = min(
                    (
                        n.pitch + 12 * k
                        for k in range(-2, 3)
                        if 49 <= n.pitch + 12 * k <= 85
                    ),
                    key=lambda p: abs(p - prev),
                )
                n = events[idx] = replace(n, pitch=target)
            prev = n.pitch
    if s.smooth_harmony:
        events = smooth(events)
    edits = dict(s.notes)
    if any(i < 0 or i >= len(events) for i in edits):
        raise ValueError("Note index outside this score.")
    if edits:
        events = [
            replace(e, pitch=edits[i]) if i in edits else e
            for i, e in enumerate(events)
        ]
    if indexed or s.edits or s.added:
        from .piano_roll import apply

        editable = apply(s, events)
        if indexed:
            return editable
        events = [x.note for x in editable]
    result = [
        e
        for e in events
        if (not s.solo or s.solo == e.track) and e.track not in s.muted and e.volume > 0
    ]
    if not result:
        raise ValueError("No audible notes remain. Try reset mix.")
    return result
