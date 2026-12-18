"""Measure Pulse PCM before encoding and report possible musical issues separately."""

import numpy as np
from itertools import groupby


def audit(samples, seconds, rate, events):
    if samples.shape != (seconds * rate, 2) or samples.dtype != np.dtype("<i2"):
        raise ValueError("Unexpected stereo duration or format")
    peaks = np.array(
        [
            np.max(np.abs(block.astype(np.int32)))
            for block in samples.reshape(seconds, -1)
        ]
    )
    if max(peaks) >= 32767:
        raise ValueError("Clipped mix")
    if not any(peaks):
        raise ValueError("Silent mix")
    if any(not (0 <= e.start < seconds and e.length > 0) for e in events):
        raise ValueError("Note outside timeline")
    # Report long repeated pitches and close clashes. Dissonance can be intentional.
    melody = [round(e.pitch) for e in events if e.track == "lead"]
    same = max((len(list(g)) for _, g in groupby(melody)), default=0)
    active = []
    clashes = 0
    for e in sorted(events, key=lambda e: e.start):
        active = [n for n in active if n.start + n.length > e.start + 0.15]
        if e.track != "drums":
            if e.length > 0.15 and any(
                abs(round(e.pitch) - round(n.pitch)) == 1 for n in active
            ):
                clashes += 1
            active.append(e)
    jump = max(
        int(np.abs(np.diff(block.astype(np.int32), axis=0)).max())
        for block in samples.reshape(seconds, rate, 2)
    )
    return dict(
        sample_frames=len(samples),
        peak=int(peaks.max()),
        silent_seconds=np.flatnonzero(peaks < 8).tolist(),
        max_identical_lead_run=same,
        overlapping_semitones=clashes,
        max_adjacent_step=jump,
    )
