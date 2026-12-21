"""Expressive control shared by pitched local speech and the formant voices."""

from __future__ import annotations
from dataclasses import dataclass
import math
import random


@dataclass(frozen=True)
class Gesture:
    entry: float  # cents
    release: float
    drift: float
    rate: float  # Hz
    depth: float  # cents
    punctuation: bool

    def ratio(self, at, duration):
        """One short entry glide, stable vowel, delayed vibrato, release."""
        t = at / max(duration, 0.01)
        early = self.entry * math.exp(-at * 30)
        end = self.release * max(0, (t - 0.81) / 0.19) ** 2
        drift = self.drift * math.sin(math.pi * t)
        vibrato = (
            self.depth
            * max(0, min(1, (at - 0.10) / 0.22))
            * math.sin(2 * math.pi * self.rate * at)
        )
        return 2 ** ((early + end + drift + vibrato) / 1200)

    def gain(self, t, duration):
        import numpy as np

        phase = np.clip(t / max(duration, 0.01), 0, 1)
        shape = 0.86 + 0.19 * np.sin(np.pi * phase**0.77)
        if self.punctuation:
            shape *= 1 - 0.27 * np.maximum(0, (phase - 0.60) / 0.4)
        return shape

    def phase(self, t, hz, duration):
        import numpy as np

        if not len(t):
            return t
        # The controls change slowly. Interpolate increments, not absolute
        # phase, so the end of one glide doesn't produce a discontinuity.
        knots = np.linspace(0, duration, max(12, math.ceil(duration * 180)))
        values = [self.ratio(x, duration) for x in knots]
        increments = np.interp(t, knots, values)
        return 2 * np.pi * hz * np.cumsum(increments * np.diff(t, prepend=0))


def vocals(song, events):
    """Match neighbors within each voice, keeping harmonies independent."""
    voices = {}
    for i, n in enumerate(events):
        if n.kind == "singer":
            voices.setdefault((n.track, round(n.pan, 1)), []).append((i, n))
    result = {}
    for voice, notes in voices.items():
        prev = None
        for offset, (idx, n) in enumerate(notes):
            rng = random.Random(f"{song.seed}/{voice}/{offset}/{n.lyric}")
            nxt = notes[offset + 1][1] if offset + 1 < len(notes) else None
            linked = (
                prev
                and 0 <= n.start - prev.start
                and n.start - prev.start - prev.length < 0.095
            )
            cadence = (
                nxt is None
                or nxt.start - n.start - n.length > 0.12
                or nxt.section != n.section
            )
            entry = (
                max(-82, min(82, (prev.pitch - n.pitch) * 14))
                if linked
                else rng.uniform(-57, -18)
            )
            result[idx] = Gesture(
                entry,
                (
                    rng.uniform(-45, -15)
                    if cadence
                    else max(-30, min(30, (nxt.pitch - n.pitch) * 5))
                ),
                rng.uniform(-6, 6),
                rng.uniform(4.5, 5.9),
                rng.uniform(12, 25) if n.length > 0.32 else 7,
                cadence,
            )
            prev = n
    return result


def touch(kind, x, rate):
    """Limit the harshest top octave of broadband percussion at the source."""
    if (
        kind
        not in {
            "rim",
            "hat",
            "shaker",
            "ride",
            "tom",
            "crash",
            "snare",
            "clap",
            "pedal",
        }
        or len(x) < 7
    ):
        return x
    # Short, centered lowpass. Leave the cymbal modes and the transient intact.
    import numpy as np

    filtered = np.convolve(x, [0.055, 0.245, 0.4, 0.245, 0.055], mode="same")
    wet = 0.75 if kind in {"shaker", "hat", "ride", "crash"} else 0.50
    return (1 - wet) * x + wet * filtered
