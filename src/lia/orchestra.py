"""Small, offline DSP voices and stereo mix stage for Pulse."""

KINDS = set(
    "drive clean steel brass organ reed rhodes glass fm saw cello slap sub reese electricbass clap ride rim shaker crash tom pedal".split()
)


def voice(kind, t, p, hz, noise, duration):
    import numpy as np

    sin = np.sin
    decay = lambda k: np.exp(-k * t)
    if kind in {"shaker", "clap", "tom", "rim", "ride", "crash", "pedal"}:
        z = noise.standard_normal(len(t) + 1)
        high = np.diff(z)
        if kind == "clap":
            return (
                0.34
                * (z[1:] + 0.23 * z[:-1])
                * (
                    decay(16)
                    + sum(
                        0.72 * np.exp(-(((t - a) * 260) ** 2))
                        for a in (0.013, 0.025, 0.037)
                    )
                )
            )
        if kind == "rim":
            return (sin(3460 * t) + 0.47 * sin(10380 * t) + 0.25 * high) * decay(44)
        if kind == "tom":
            return sin(728 * t + 6 * (1 - decay(15))) * decay(10) + 0.14 * high * decay(
                70
            )
        if kind == "shaker":
            return 0.25 * high * (1 - decay(200)) * decay(22)
        ring = sum(sin(f * t) for f in (23120, 26280, 29112, 37654, 50571))
        return (0.075 * ring + 0.15 * high) * decay(5 if kind == "crash" else 10)
    if kind in ("sub", "reese", "electricbass", "slap"):
        phase = p + 0.09 * (1 - decay(120))
        if kind == "sub":
            return 0.95 * sin(phase + 0.25 * sin(phase) * decay(9)) * decay(0.76)
        if kind == "reese":
            x = (
                0.48 * sin(0.992 * p)
                + 0.5 * sin(1.007 * p)
                + 0.16 * sin(2 * p)
                + 0.16 * sin(3.017 * p)
            )
            return np.tanh(1.7 * x) * (0.76 + 0.18 * sin(27 * t))
        x = (
            0.84 * sin(p)
            + 0.37 * sin(2.002 * p) * decay(3)
            + 0.19 * sin(3 * p) * decay(6)
        )
        if kind == "slap":
            x += 0.43 * sin(5 * p) * decay(12) + 0.26 * noise.standard_normal(
                len(t)
            ) * decay(111)
        return x * decay(1.8)
    vibrato = np.sin(32 * t) * (1 - decay(5)) * hz * 0.00088
    if kind in ("drive", "steel", "clean"):
        v = p + vibrato - (0.016 if kind == "steel" else 0.003) * hz * (1 - decay(20))
        x = (
            sin(v)
            + 0.49 * sin(2.002 * v) * decay(4)
            + 0.24 * sin(3 * v) * decay(6)
            - 0.16 * sin(5.01 * v) * decay(7)
        )
        x += 0.19 * sin(0.996 * v) + 0.095 * noise.standard_normal(len(t)) * decay(105)
        if kind == "drive":
            x = np.tanh(2.7 * x * decay(2.9))
            return 0.44 * x + 0.17 * np.roll(x, 1) + 0.09 * np.roll(x, 3)
        return x * decay(1.73 if kind == "steel" else 3.2) * 0.74
    if kind == "organ":
        return (
            0.71 * sin(p) + 0.3 * sin(p / 2) + 0.32 * sin(p * 2) + 0.2 * sin(3 * p)
        ) * (0.85 + 0.14 * sin(37 * t))
    if kind == "rhodes":
        return (
            sin(p + 1.23 * sin(2.002 * p) * decay(10) + 0.28 * sin(3.99 * p) * decay(2))
            * decay(1.87)
            * (0.86 + 0.14 * sin(t * 24))
        )
    if kind == "glass":
        return (
            0.77 * sin(p)
            + 0.33 * sin(p * 2.761) * decay(3)
            + 0.16 * sin(p * 5.389) * decay(4)
        ) * decay(2)
    if kind == "fm":
        return sin(p + 2.42 * sin(2.005 * p + 0.36 * sin(3 * p)) * decay(6)) * decay(
            1.5
        )
    v = p + vibrato
    if kind == "saw":
        return (
            0.6
            * sum(
                (sin(v * i) + 0.6 * sin(v * i * 1.005)) / i
                for i in range(1, 11)
                if i * hz < 19800
            )
            * decay(1.2)
        )
    attack = 10 if kind == "cello" else 24
    x = 0.0
    for i in range(1, 11):
        if i * hz > 19500:
            break
        amp = i ** (-1.25 if kind == "cello" else -0.93)
        if kind == "reed" and i % 2 == 0:
            amp *= 0.28
        if kind == "brass":
            amp *= 1 + 0.63 * np.exp(-(((i * hz - 1080) / 550) ** 2))
        x += amp * sin(i * v) * (1 - decay(attack / (1 + 0.08 * i)))
    return 0.82 * x + 0.018 * noise.standard_normal(len(t)) * (1 - decay(30)) * decay(3)


def master(mix, song, rate):
    """Linked stereo block envelope with interpolation, headroom and no look-ahead copies."""
    import numpy as np

    block = rate // 100
    blocks = mix.reshape((-1, block, 2))
    peak = np.maximum(blocks.max(axis=(1, 2)), -blocks.min(axis=(1, 2)))
    rms = np.sqrt(np.einsum("ijk,ijk->i", blocks, blocks) / (2 * block))
    env = []
    level = 0
    for x in rms:
        level += (float(x) - level) * (0.56 if x > level else 0.052)
        env.append(level)
    gain = (0.19 / np.maximum(env, 0.19)) ** (song.compression * 0.008)
    gain = np.minimum(gain, 0.83 / np.maximum(peak, 0.01))
    gain = np.minimum(gain, np.r_[gain[1:], gain[-1]])
    for start in range(0, len(mix), rate):
        section = mix[start : start + rate]
        if song.width != 100:
            mid = section.mean(axis=1, keepdims=True)
            section[:] = mid + (section - mid) * (song.width / 100)
        section *= np.interp(
            np.arange(start, start + len(section)) / block, np.arange(len(gain)), gain
        )[:, None]
        np.tanh(section * 1.36, out=section)
