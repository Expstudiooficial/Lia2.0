"""Pitch-synchronous overlap-add on short, locally synthesized Kokoro words."""

from functools import lru_cache


@lru_cache(maxsize=64)
def source(name, word):
    import numpy as np
    from .speech import speak

    x, rate = speak(word + ".", name, 0.82)
    # Trim silence, keeping consonant attacks and releases.
    peak = np.max(np.abs(x))
    if peak < 0.0001:
        raise ValueError("No voiced samples for " + word)
    active = np.flatnonzero(np.abs(x) > peak * 0.03)
    x = x[max(0, active[0] - rate // 50) : active[-1] + rate // 35]
    energy = np.convolve(x * x, np.ones(rate // 25), mode="same")
    center = int(energy.argmax())
    a = x[max(0, center - rate // 24) : center + rate // 24].astype(float)
    if len(a) < rate // 30:
        raise ValueError("Word too short for a sung note.")
    a -= a.mean()
    ac = np.correlate(a, a, "full")[len(a) - 1 :]
    lo, hi = (rate // 390, rate // 115) if name[1] == "f" else (rate // 270, rate // 70)
    candidates = [i for i in range(lo, hi) if ac[i] >= ac[i - 1] and ac[i] > ac[i + 1]]
    period = max(candidates, key=lambda i: ac[i], default=rate // 175)
    # Anchor successive grains to positive waveform peaks instead of arbitrary cuts.
    first = max(period, center - period // 2)
    last = min(len(x) - period, center + period // 2)
    if last <= first:
        raise ValueError("No stable vowel in " + word)
    anchor = first + int(x[first:last].argmax())
    marks = [anchor]
    for direction in (-1, 1):
        m = anchor
        while True:
            expected = m + direction * period
            if expected < period * 1.35 or expected >= len(x) - 1.35 * period:
                break
            lo = int(expected - 0.28 * period)
            hi = int(expected + 0.28 * period)
            m = lo + int(x[lo:hi].argmax())
            marks.append(m)
    return x / peak, rate, period, np.array(sorted(marks)), anchor


def pitched(name, word, t, hz, duration, gesture=None):
    import numpy as np

    x, rate, period, marks, center = source(name, word)
    low = 155 if name[1] == "f" else 90
    while hz < low:
        hz *= 2
    while hz > low * 2.35:
        hz /= 2
    n = max(1, int(rate * duration))
    radius = max(period, int(rate / hz * 1.1))
    window = np.hanning(2 * radius)
    pad = np.pad(x, radius)
    out = np.zeros(n + 2 * radius)
    weights = np.zeros_like(out)
    edge = min(0.28, len(x) * 0.25 / n)
    pos = 0.0
    while pos < n:
        u = pos / n
        target = np.interp(
            u,
            [0, edge, 1 - edge, 1],
            [0, center * 0.76, center + 0.25 * (len(x) - center), len(x)],
        )
        mark = marks[np.abs(marks - target).argmin()]
        i = int(pos)
        out[i : i + 2 * radius] += pad[mark : mark + 2 * radius] * window
        weights[i : i + 2 * radius] += window
        sec = pos / rate
        if gesture is not None:
            pos += rate / (hz * gesture.ratio(sec, duration))
        else:
            pos += rate / (
                hz
                * (
                    1
                    + 0.012 * min(1, sec * 4) * np.sin(2 * np.pi * 5.25 * sec)
                    - 0.025 * np.exp(-28 * sec)
                )
            )
    out = (out / np.maximum(weights, 0.1))[radius : radius + n]
    # Preserve unvoiced consonants at either end.
    k = min(n // 5, len(x) // 6, rate // 20)
    if k:
        v = np.linspace(0, 1, k)
        out[:k] = x[:k] * (1 - v) + out[:k] * v
        out[-k:] = x[-k:] * v + out[-k:] * (1 - v)
    resampled = np.interp(t * rate, np.arange(n), out) * 0.91
    if gesture is not None:
        resampled *= gesture.gain(t, duration)
    return resampled
