"""Rhythm cells, melodic continuity and diction for the third Pulse arranger.

Keep the genre's backbeat and its strongest accents. Develop a recurring
two-bar question and reply, and leave the last beat free for the other player.
Separate random streams keep edits to one part from moving the other parts.
"""

from __future__ import annotations
from functools import lru_cache
import random
import re


@lru_cache(maxsize=768)
def rhythm(seed, style, section, variation, track, pattern, count, energy):
    """Four variations of one rooted motif. Positions are sixteenths."""
    rng = random.Random(f"{seed}.{style}.{section}.{variation}.{track}")
    dense = energy >= 68 or section in ("chorus", "drop")
    sparse = energy < 32 or section in ("intro", "breakdown", "outro")
    locked = {0}
    if track == "drums":
        if style in {"house", "disco", "techno", "trance", "electronic"}:
            locked.update(range(0, count, 4))
    if track == "bass" and style in {"waltz", "jazz", "blues", "ska"}:
        locked.update(range(0, count, 4))

    def modify(notes, answer=False):
        if not notes:
            return ()
        notes = set(notes)
        candidates = sorted(notes - locked)
        if candidates:
            tick = rng.choice(candidates)
            notes.remove(tick)
            if dense or rng.random() > 0.3:
                delta = rng.choice([-2, -1, 1, 2])
                new = tick + delta
                notes.add(new if 0 < new < count else tick)
        if (dense or not sparse and rng.random() < 0.54) and len(notes) < 10:
            gaps = [
                i
                for i in range(1, count)
                if i not in notes and (i - 1 not in notes or i + 1 not in notes)
            ]
            if gaps:
                notes.add(rng.choice(gaps))
        if answer and track == "lead":
            # A rest or an upbeat pickup in alternate bars.
            notes = {x for x in notes if x < count - 3}
            if rng.random() < 0.58 and not sparse:
                notes.add(count - rng.choice((1, 2, 3)))
        if sparse and len(notes) > 2:
            available = sorted(notes - locked)
            if available:
                notes.remove(rng.choice(available))
        return tuple(sorted(notes or {pattern[0]}))

    a = modify(pattern)
    b = modify(a, True)
    return (a, b, a if section in ("chorus", "drop") else modify(a), modify(b, True))


def rhythm_part(song, bar, track, pattern, count):
    if song.arranger < 3 or not pattern:
        return pattern
    v = dict(song.versions).get(bar.section, 0)
    if track == "drums":
        v += song.kit * 7919
    chunk = rhythm(
        song.seed, song.style, bar.section, v, track, tuple(pattern), count, song.energy
    )
    return chunk[bar.index % 4]


def fit_line(line, previous, center, chord, finish):
    """Choose octave and passing tones by minimizing a bounded path cost."""
    # The state is last pitch and direction. Preserve pitch class on the
    # accented notes and favor contrary motion after a large interval.
    states = {(previous if previous is not None else center, 0): (0, ())}
    for j, wanted in enumerate(line):
        candidates = {p for p in (wanted - 12, wanted, wanted + 12) if 49 <= p <= 85}
        if j and j % 2 or j == len(line) - 1 and finish:
            candidates.update(
                c + octave
                for c in chord
                for octave in (-12, 0, 12, 24)
                if 50 <= c + octave <= 84 and abs(c + octave - wanted) <= 5
            )
        fresh = {}
        for p in sorted(candidates or {wanted}):
            for (prev, last), (cost, path) in states.items():
                step = p - prev
                distance = abs(step)
                deviation = (
                    0 if (p - wanted) % 12 == 0 else 0.7 + abs(p - wanted) * 0.29
                )
                leap = max(0, distance - 5) ** 2 * 0.30
                repeat = (
                    2
                    if len(path) > 1 and p == prev == path[-2]
                    else 0.15 if p == prev else 0
                )
                next_cost = cost + deviation + leap + repeat + 0.016 * (center - p) ** 2
                if abs(last) > 4 and last * step > 0:
                    next_cost += 1.2
                token = (p, step)
                if token not in fresh or fresh[token][0] > next_cost:
                    fresh[token] = next_cost, path + (p,)
        # Sorting short lists gives deterministic ties, including across platforms.
        states = dict(sorted(fresh.items(), key=lambda x: x[1][0])[:5])
    return min(states.values())[1]


def line_ticks(song, bar, words, index, count):
    """Fit the next sung words to a breath group. Hold longer vowel groups."""
    duration = count * 15 / song.bpm
    cadence = bar.end or bar.index % 4 == 3
    target = (
        0.57
        if song.style
        in {"folk", "ambient", "classical", "acoustic", "chamber", "waltz"}
        else 0.45
    )
    if bar.section in ("chorus", "drop"):
        target -= 0.06
    if cadence:
        target += 0.055
    max_words = max(1, min(5, round(duration / target)))
    # Weight English vowel nuclei loosely. No dictionary or word-specific melody.
    tokens = [words[(index + i) % len(words)] for i in range(max_words)]
    weights = [
        1
        + 0.4 * min(3, max(0, len(re.findall(r"[aeiouy]+", word)) - 1))
        + 0.15 * (len(word) > 5)
        for word in tokens
    ]
    while len(weights) > 1 and sum(weights) * target > duration * 1.12:
        weights.pop()
    weights[-1] += 0.42 if cadence else 0.18
    slots = [0]
    for j in range(1, len(weights)):
        target_tick = round(count * sum(weights[:j]) / sum(weights))
        slots.append(min(count - 1, max(slots[-1] + 1, target_tick)))
    return tuple(slots)
