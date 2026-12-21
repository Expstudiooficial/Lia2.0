"""Measure recognizability of isolated melodic speech, with important caveats.

Whisper is a speech recognizer. These word errors describe this pipeline, not
listener intelligibility or aesthetic quality. No external audio is used.
"""

from pathlib import Path
import argparse, json, time
from dataclasses import replace
import numpy as np
from lia.music import parse, score, compose, RATE
from lia.speech import transcribe, wav
from speech_trial import errors, words

BRIEFS = (
    "folk 14s 93 bpm in C major seed 254 singer af_heart sing follow the river home in the moonlight",
    "soul 15s 84 bpm in D minor seed 990 singer bm_george sing we dance by the water till the morning comes",
    "pop 15s 121 bpm in G major seed 312 singer af_nova sing we can fly by the stars",
)


FRESH = (
    "bossa 15s 100 bpm seed 704 singer af_kore sing there is a light across the sea",
    "rock 14s 117 bpm seed 878 singer am_fenrir sing hold my hand and watch the sun go down",
    "chamber 15s 98 bpm seed 37 singer bf_emma sing a new day starts under the trees",
    "jazz 14s 130 bpm seed 101 singer am_echo sing where did all the stars go",
)


def trial(out, briefs=BRIEFS):
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for brief in briefs:
        for version in (2, 3):
            s = replace(
                parse("/music " + brief),
                arranger=version,
                delay=0,
                reverb=0,
                solo="singer",
            )
            ns = score(s)
            start = time.monotonic()
            audio = compose(s, ns).mean(axis=1) / 32768
            stop = time.monotonic()
            begin = max(0, int((ns[0].start - 0.15) * RATE))
            end = min(len(audio), int((ns[-1].start + ns[-1].length + 0.4) * RATE))
            piece = audio[begin:end]
            (out / f"{s.style}-{version}.wav").write_bytes(wav(piece, RATE))
            speech = np.interp(
                np.arange(0, len(piece), RATE / 16000), np.arange(len(piece)), piece
            )
            ref = " ".join(e.lyric for e in ns)
            heard = transcribe(speech)
            row = {
                "style": s.style,
                "arranger": version,
                "reference": ref,
                "heard": heard,
                "words": len(words(ref)),
                "errors": errors(words(ref), words(heard)),
                "synthesis_s": round(stop - start, 4),
            }
            print(row, flush=True)
            records.append(row)
            (out / "trial.json").write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument(
        "--other", action="store_true", help="Try another four voices and songs"
    )
    args = p.parse_args()
    trial(args.out, FRESH if args.other else BRIEFS)
