"""Small ensembles with independent rhythmic grids, voicings and cadences."""

import random

CHANGES = {
    "bossa": ((1, 4, 0, 5, 1, 4, 2, 5), (0, 5, 1, 4, 2, 5, 1, 4)),
    "reggae": ((0, 3, 0, 4, 5, 3, 4, 0), (0, 0, 3, 4, 0, 5, 3, 4)),
    "cinematic": ((0, -2, 3, -1, 0, 2, -2, 4), (0, 4, -2, 3, 0, -1, 3, 4)),
    "folk": ((0, 4, 5, 3, 0, 3, 4, 0), (0, 2, 3, 0, 5, 3, 4, 0)),
    "classical": ((0, 4, 5, 2, 3, 0, 3, 4), (0, 5, 1, 4, 2, 5, 1, 4)),
    "jazz": ((1, 4, 0, 5, 1, 4, 0, 0), (0, 5, 1, 4, 2, 5, 1, 4)),
    "arcade": ((0, -2, 3, 4, 0, -1, -2, 4), (0, 3, 2, -1, 0, 4, 3, -1)),
}
LEAD = {
    "bossa": "flute",
    "reggae": "marimba",
    "cinematic": "bells",
    "folk": "flute",
    "classical": "piano",
    "jazz": "piano",
    "arcade": "chip",
}


def play(song, voice, bar, d, beat, motif, label):
    rng = random.Random(song.seed + bar * 797)

    def hit(t, dur, gain, kind, n=0, pan=0, track=None):
        voice((bar + t) * beat, dur * beat, gain, pan, kind, d + n, track)

    def melody(times):
        for i, t in enumerate(times):
            offset = motif[(i + bar // 8) % 8] if i else (4 if bar % 8 else 0)
            span = (times[i + 1] if i + 1 < len(times) else 4) - t
            hit(
                t,
                span * 0.94,
                0.11 if song.singer or song.parts else 0.265,
                LEAD[song.style],
                7 + offset,
                0.12,
                "lead",
            )

    full = label not in ("intro", "outro")
    if song.style == "bossa":
        # Alternating root and fifth with a two-bar syncopated guitar pattern.
        for t, n in ((0, -7), (1.5, -3), (2, -3), (3.5, -7)):
            hit(t, 0.87 if t % 1 == 0 else 0.39, 0.32, "upright", n, -0.05, "bass")
        pattern = (0, 1.5, 2.5) if bar % 8 == 0 else (0.5, 1.5, 3)
        for t in pattern:
            for i, n in enumerate((2, 6, 8)):
                hit(t + 0.022 * i, 0.89, 0.16, "guitar", n, -0.31, "pad")
        if full:
            melody(
                rng.choice(
                    ((0.5, 1, 1.75, 2.5, 3.5), (0, 1.5, 2.25, 3), (0.5, 2, 2.5, 3.25))
                )
            )
        if song.drums:
            for t in (0, 2):
                hit(t, 0.35, 0.22, "kick")
            for t in pattern:
                hit(t, 0.12, 0.09, "snare", pan=-0.15)
            for i in range(8):
                hit(i / 2, 0.09, 0.06 if i % 2 else 0.1, "hat", pan=0.36)
    elif song.style == "reggae":
        for t, n, span in (
            (0, -7, 1.2),
            (1.5, -5, 0.4),
            (2, -3, 0.8),
            (3.25, -5, 0.62),
        ):
            hit(t, span, 0.37, "bass", n, 0, "bass")
        for t in (0.5, 1.5, 2.5, 3.5):
            for i, n in enumerate((0, 2, 4)):
                hit(t + 0.014 * i, 0.19, 0.2, "guitar", n, -0.32, "pad")
                if label == "chorus":
                    hit(t + 0.22, 0.13, 0.09, "piano", n + 7, 0.36, "counter")
        if full:
            melody((0, 0.75, 1.5, 3) if bar % 8 else (0.25, 1.25, 2.5))
        if song.drums:
            hit(2, 0.55, 0.52, "kick")
            hit(2.02, 0.18, 0.28, "snare")
            for i in range(8):
                hit(i / 2, 0.13, 0.14 if i % 2 else 0.055, "hat", pan=0.3)
    elif song.style == "cinematic":
        for i, n in enumerate((-7, 0, 4, 9)):
            hit(
                i * 0.06,
                4.14 - i * 0.06,
                0.15 if i else 0.25,
                "strings",
                n,
                -0.35 + 0.2 * i,
                "pad" if i else "bass",
            )
        if full:
            pattern = (0, 4, 7, 9, 7, 4, 2, 4) if bar % 8 else (0, 2, 4, 7, 11, 9, 7, 4)
            for i, n in enumerate(pattern):
                hit(i / 2, 1.33, 0.14, "piano", n, -0.28, "counter")
            if label == "chorus":
                hit(0, 3.99, 0.16, "choir", 7, 0.35, "counter")
                hit(2, 1.95, 0.13, "choir", 11, 0.35, "counter")
        melody((0, 2, 3.5) if full else (0, 2.5))
        if song.drums and full:
            for t in ((0, 1.5, 3, 3.5) if label == "chorus" else (0,)):
                hit(t, 0.65, 0.49, "kick")
    elif song.style == "jazz":
        walk = rng.choice(((0, 2, 4, 5), (0, 4, 2, 1), (0, 2, 3, 4)))
        for i, n in enumerate(walk):
            hit(i, 0.91, 0.36, "upright", n - 7, -0.06, "bass")
        for t in rng.choice(((2 / 3, 2.0), (0, 1 + 2 / 3, 3 + 2 / 3), (1, 2 + 2 / 3))):
            for n in (2, 6, 8):
                hit(t, 0.57, 0.122, "piano", n, -0.29, "pad")
        melody(
            rng.choice(
                (
                    (0, 2 / 3, 1, 2 + 2 / 3, 3),
                    (2 / 3, 1, 1 + 2 / 3, 2, 3 + 2 / 3),
                    (0, 1 + 2 / 3, 2, 3),
                )
            )
        )
        if song.drums:
            for t in (0, 1, 1 + 2 / 3, 2, 3, 3 + 2 / 3):
                hit(t, 0.32, 0.16 if t % 1 == 0 else 0.09, "hat", pan=0.32)
            for t in (1, 3):
                hit(t, 0.26, 0.115, "snare")
            hit(0, 0.35, 0.21, "kick")
    elif song.style == "folk":
        pattern = rng.choice(
            ((0, 4, 7, 9, 7, 4), (0, 7, 4, 9, 4, 7), (0, 2, 4, 7, 9, 7))
        )
        for i in range(12):
            n = pattern[i % 6] if i != 6 else -3
            hit(
                i / 3,
                1.45,
                0.32 if i % 6 == 0 else 0.18,
                "guitar",
                n,
                (-0.23, 0.17)[i % 2],
                "bass" if i % 6 == 0 else "pad",
            )
        if full or bar % 8:
            melody((0, 1, 5 / 3, 2, 10 / 3) if bar % 8 else (0, 4 / 3, 2))
        if song.drums:
            for t in (0, 2):
                hit(t, 0.45, 0.2, "kick")
            for t in (1, 3):
                hit(t, 0.22, 0.11, "hat")
    elif song.style == "classical":
        for i, n in enumerate(
            (0, 4, 7, 9, 11, 9, 7, 4) if bar % 8 else (0, 7, 4, 9, 7, 4, 2, 4)
        ):
            hit(i / 2, 1.65, 0.21, "piano", n - 7, -0.26, "bass")
        for n in (0, 4, 9):
            hit(0, 4, 0.125, "strings", n, 0.25, "pad")
        melody((0, 0.75, 1, 2, 3, 3.5) if bar % 8 else (0, 1.5, 2, 3))
        if song.drums:
            hit(0, 0.55, 0.24, "kick")
    else:
        for i in range(16):
            hit(
                i / 4, 0.2, 0.11, "chip", (0, 2, 4, 7)[(i + bar // 4) % 4], -0.34, "pad"
            )
            if i % 4 in (0, 3):
                hit(
                    i / 4,
                    0.43 if i % 4 == 0 else 0.2,
                    0.28,
                    "bass",
                    -7 if i % 4 == 0 else 0,
                )
        melody(
            rng.choice(
                ((0, 0.5, 0.75, 1.5, 2, 2.5, 3.25), (0, 0.75, 1, 1.75, 2.5, 3, 3.5))
            )
        )
        if song.drums:
            for t in (0, 1.5, 2):
                hit(t, 0.51, 0.5, "kick")
            for t in (1, 3):
                hit(t, 0.4, 0.32, "snare")
    if song.drums and song.kit:
        hit((song.kit * 3 % 16) / 4, 0.2, 0.17, "hat")
