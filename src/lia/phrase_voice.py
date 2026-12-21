"""Pitch-synchronous resynthesis of connected Kokoro phrases.

The speech engine provides PCM only. Syllable counts and minimum-energy
boundaries approximate word timing, so this is not forced alignment. Harmonic
grains track local pitch. Unvoiced grains retain their source frequency.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
import re


@dataclass(frozen=True)
class Take:
    pcm: object
    rate: int
    edges: tuple
    periods: object
    voiced: object
    marks: object
    step: int


def analyse(samples, rate, words, low, high):
    import numpy as np

    sig = np.asarray(samples, dtype="f")
    amp = float(np.max(abs(sig)))
    active = np.flatnonzero(abs(sig) > amp * 0.022)
    if not active.size:
        raise ValueError("No sound in the synthesized lyric.")
    x = sig[max(0, active[0] - rate // 50) : active[-1] + rate // 32] / amp
    step = rate // 200
    win = step * 9
    if len(x) < win or len(x) < len(words) * step * 6:
        raise ValueError("The synthesized line is too short to align.")
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, win // 2), win)[::step]
    frames = frames - frames.mean(axis=1, keepdims=True)
    lo, hi = int(rate / high), int(rate / low)
    pitch = []
    strength = []
    # Normalized autocorrelation in small batches to bound temporary memory.
    for i in range(0, len(frames), 96):
        f = frames[i : i + 96].astype("d")
        fft = np.fft.rfft(f, n=2 * win)
        ac = np.fft.irfft(fft * fft.conj(), n=2 * win)[:, : hi + 1]
        sq = np.pad(np.cumsum(f * f, axis=1), ((0, 0), (1, 0)))
        lag = np.arange(hi + 1)
        ac /= np.sqrt(np.maximum(1e-8, sq[:, win - lag] * (sq[:, -1:] - sq[:, lag])))
        region = ac[:, lo:hi]
        threshold = np.maximum(0.43, 0.88 * np.max(region, axis=1))
        peaks = (
            (region >= threshold[:, None])
            & (region > ac[:, lo - 1 : hi - 1])
            & (region >= ac[:, lo + 1 : hi + 1])
        )
        peaks = (
            np.where(peaks.any(axis=1), peaks.argmax(axis=1), region.argmax(axis=1))
            + lo
        )
        pitch.extend(peaks)
        strength.extend(ac[np.arange(len(ac)), peaks])
    periods = np.asarray(pitch)
    periods = np.median(
        np.lib.stride_tricks.sliding_window_view(np.pad(periods, 2, mode="edge"), 5),
        axis=1,
    ).astype(int)
    energy = np.sqrt(np.mean(frames**2, axis=1))
    voiced = np.clip((np.asarray(strength) - 0.37) / 0.35, 0, 1) * np.clip(
        energy / 0.035, 0, 1
    )
    # Anchor successive grains to positive waveform peaks one pitch period apart.
    marks = []
    i = 0
    while i < len(x):
        j = min(len(periods) - 1, i // step)
        per = periods[j]
        begin = max(0, i - int(0.25 * per))
        end = min(len(x), i + int(0.25 * per) + 1)
        mark = begin + int(x[begin:end].argmax())
        marks.append(mark)
        i = mark + per
    # Fit monotone boundaries. Do not cut one long open vowel into several
    # words merely because the synthesized tempo varies.
    weights = []
    for word in words:
        vowels = max(1, len(re.findall("[aeiouy]+", word)))
        weight = 0.45 + min(len(word), 10) * 0.145 + vowels * 0.35
        if word in ("a", "an", "the", "of", "to", "in", "and", "for", "by"):
            weight *= 0.68
        weights.append(weight)
    weights[-1] *= 1.18
    nominal = np.cumsum([0] + weights) * len(x) / sum(weights)
    edges = [0]
    for j in range(1, len(words)):
        mid = nominal[j] / step
        radius = min(
            28.0,
            0.48 * min(nominal[j + 1] - nominal[j], nominal[j] - nominal[j - 1]) / step,
        )
        a = max(edges[-1] // step + 2, math.floor(mid - radius))
        b = min(len(energy), math.ceil(mid + radius))
        ix = np.arange(a, b)
        if len(ix):
            costs = (
                np.log(energy[ix] + 0.012) + 0.89 * ((ix - mid) / max(1, radius)) ** 2
            )
            edge = int(ix[costs.argmin()] * step)
        else:
            edge = int(nominal[j])
        edges.append(edge)
    edges.append(len(x))
    return Take(x, rate, tuple(edges), periods, voiced, np.asarray(marks), step)


@lru_cache(maxsize=6)
def recording(singer, words):
    from .speech import speak

    x, rate = speak(" ".join(words) + ".", singer, 0.80)
    return analyse(
        x, rate, words, 90 if singer[1] == "f" else 61, 425 if singer[1] == "f" else 310
    )


@lru_cache(maxsize=512)
def window(radius):
    import numpy as np

    return np.hanning(2 * radius).astype("f")


def perform(take, index, hz, gesture, duration, female):
    import numpy as np

    x, rate, edges = take.pcm, take.rate, take.edges
    a, b = edges[index : index + 2]
    low = 153 if female else 84
    while hz < low:
        hz *= 2
    while hz > 2.42 * low:
        hz /= 2
    n = max(1, round(rate * duration))
    frame = take.step
    # Distribute any time stretch mostly to voiced regions. Preserve initial
    # fricatives, stops, and the final consonant cluster at near-original speed.
    profile = np.arange(a, b, frame)
    if len(profile) < 2:
        return np.zeros(n)
    v = take.voiced[np.minimum(len(take.voiced) - 1, profile // frame)]
    weights = (0.10 + v) ** 1.5
    scale = (n - (b - a)) / weights.sum()
    portions = np.maximum(frame * 0.42, frame + scale * weights)
    time_map = np.cumsum(np.r_[0, portions])
    time_map *= n / time_map[-1]
    source_map = np.r_[profile, b]
    out = np.zeros(n, dtype="f")
    weight = np.zeros_like(out)
    i = 0.0
    while i < n:
        target = int(np.interp(i, time_map, source_map))
        j = min(len(take.periods) - 1, target // frame)
        per = int(take.periods[j])
        sec = i / rate
        pitch = hz * gesture.ratio(sec, duration)
        step = rate / pitch
        if take.voiced[j] > 0.30:
            k = take.marks.searchsorted(target)
            mark = int(
                min(take.marks[max(0, k - 1) : k + 1], key=lambda k: abs(k - target))
            )
            radius = max(per, round(step * 1.08))
        else:
            mark = target
            radius = frame
            step = frame * 0.70
        center = round(i)
        left = max(-radius, -mark, -center)
        right = min(radius, len(x) - mark, n - center)
        if right > left:
            win = window(radius)[radius + left : radius + right]
            out[center + left : center + right] += x[mark + left : mark + right] * win
            weight[center + left : center + right] += win
        i += step
    out /= np.maximum(weight, 0.13)
    # Compensate for softer consonant-heavy notes without amplifying silence.
    amp = np.sqrt(float(np.mean(out**2)))
    out *= min(1.7, 0.175 / max(0.01, amp))
    return out


class Part:
    def __init__(self, song):
        self.words = song.syllables
        self.singer = song.singer
        self.index = -1
        self.groups = {}
        for start in range(0, len(self.words), 12):
            group = self.words[start : start + 12]
            for i in range(len(group)):
                self.groups[start + i] = (group, i)
        self.previous = None

    def sing(self, note, t, gesture):
        import numpy as np

        if not (
            note.pan
            and self.previous
            and note.lyric == self.previous.lyric
            and abs(note.start - self.previous.start) < 0.11
        ):
            self.index = next(
                (
                    (self.index + i) % len(self.words)
                    for i in range(1, len(self.words) + 1)
                    if self.words[(self.index + i) % len(self.words)] == note.lyric
                ),
                0,
            )
            self.previous = note
        words, i = self.groups[self.index]
        take = recording(self.singer, words)
        y = perform(
            take,
            i,
            440 * 2 ** ((note.pitch - 69) / 12),
            gesture,
            note.length,
            self.singer[1] == "f",
        )
        return np.interp(t * take.rate, np.arange(len(y)), y) * gesture.gain(
            t, note.length
        )
