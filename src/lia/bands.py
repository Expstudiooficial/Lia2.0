"""Small ensembles with independent rhythmic grids, voicings and cadences."""

import random

CHANGES = {
    "folk": ((0, 4, 5, 3, 0, 3, 4, 0), (0, 2, 3, 0, 5, 3, 4, 0)),
    "classical": ((0, 4, 5, 2, 3, 0, 3, 4), (0, 5, 1, 4, 2, 5, 1, 4)),
    "jazz": ((1, 4, 0, 5, 1, 4, 0, 0), (0, 5, 1, 4, 2, 5, 1, 4)),
    "arcade": ((0, -2, 3, 4, 0, -1, -2, 4), (0, 3, 2, -1, 0, 4, 3, -1)),
}
LEAD = {"folk": "flute", "classical": "piano", "jazz": "piano", "arcade": "chip"}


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
    if song.style == "jazz":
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
