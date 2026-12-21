"""Measure whether a new seed changes rhythm as well as notes.

Equal duration, tempo and key across runs prevent transposition or
tempo alone from counting as different. Scores are not listener ratings.
"""

import json, argparse
import time, statistics
from dataclasses import replace
from pathlib import Path
from lia.music import parse, score
from lia.genres import GENRES

SEEDS = (13, 61, 110, 211, 409, 677, 905, 2027)


def describe(song):
    t = time.perf_counter()
    events = score(song)
    ms = (time.perf_counter() - t) * 1e3

    # Compare ordered attacks at sixteenth resolution, deliberately excluding
    # velocity, phase, pitch, and small expressive delays.
    def attacks(track):
        return [round(e.start * song.bpm / 60 * 4) for e in events if e.track == track]

    melody = [round(e.pitch) for e in events if e.track == "lead"]
    delta = [b - a for a, b in zip(melody, melody[1:])]
    return dict(
        seed=song.seed,
        lead=attacks("lead"),
        bass=attacks("bass"),
        drums=attacks("drums"),
        pitch=melody,
        intervals=delta,
        over_octave=sum(abs(i) > 12 for i in delta),
        repeats=sum(i == 0 for i in delta),
        score_ms=round(ms, 3),
        notes=len(events),
    )


def trial(dest, version):
    data = {}
    for genre in GENRES:
        scores = [
            describe(
                replace(
                    parse(f"/music {genre} in E minor seed {s} 32s 120 bpm"),
                    arranger=version,
                )
            )
            for s in SEEDS
        ]
        counts = {
            key: len({tuple(s[key]) for s in scores})
            for key in ("lead", "bass", "drums", "pitch", "intervals")
        }
        data[genre] = {"distinct": counts, "runs": scores}
    stats = {
        key: sum(row["distinct"][key] for row in data.values())
        for key in ("lead", "bass", "drums", "pitch", "intervals")
    }
    active = [r for row in data.values() for r in row["runs"]]
    report = {
        "arranger": version,
        "genres": len(GENRES),
        "scores": len(active),
        "distinct_within_styles": stats,
        "silent_drum_styles": sum(not r["runs"][0]["drums"] for r in data.values()),
        "median_ms": statistics.median(r["score_ms"] for r in active),
        **{key: sum(s[key] for s in active) for key in ("repeats", "over_octave")},
        "interval_count": sum(len(r["intervals"]) for r in active),
    }
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "rhythms.json").write_text(
        json.dumps({"summary": report, "genres": data}, indent=1)
    )
    print(report)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    p.add_argument("--version", type=int, choices=[2, 3], required=True)
    args = p.parse_args()
    trial(args.dest, args.version)
