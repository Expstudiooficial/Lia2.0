"""Compare identical, local synthetic utterances through the actual VAD and ASR.

Generate fixtures once with --prepare, then use a fixed folder for both revisions.
These results do not describe real microphones, all speakers or unseen noise.
"""

from pathlib import Path
import argparse, json, re, time, statistics, wave
import numpy as np
from lia.speech import Detector, transcribe, speak, wav

CASES = (
    ("af_heart", "Could you help me plan a bicycle trip?"),
    ("am_michael", "What is the capital of Germany?"),
    ("bf_emma", "The first meeting starts at noon."),
    ("am_echo", "Let's write a Python function to sort these names."),
    ("af_nova", "No, I meant the blue house by the river."),
    ("bm_george", "What day comes after Thursday?"),
    ("af_bella", "My cat is sleeping on the kitchen table."),
    ("bm_daniel", "Please make the drums a little quieter."),
)
MORE = (
    ("af_jessica", "I need to find a train on Sunday."),
    ("am_fenrir", "How far is the moon from here?"),
    ("bf_isabella", "Actually, let's move lunch to Friday."),
    ("am_liam", "Read the last line to me again."),
    ("af_kore", "Why is one of these numbers negative?"),
    ("bm_lewis", "No thanks. I need a minute to think."),
    ("af_sarah", "Can you add two more examples?"),
    ("am_onyx", "What did I ask about before the recipe?"),
    ("af_aoede", "I'm trying to draw a lighthouse."),
    ("am_eric", "What happens if I change the key?"),
)
RATE = 16000


def words(s):
    return re.findall("[a-z]+", s.lower().replace("'", ""))


def errors(left, right):
    row = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        nextrow = [i]
        for j, b in enumerate(right, 1):
            nextrow.append(min(row[j] + 1, nextrow[-1] + 1, row[j - 1] + int(a != b)))
        row = nextrow
    return row[-1]


def prepare(src):
    src.mkdir(parents=True, exist_ok=True)
    for i, (name, q) in enumerate(CASES):
        x, sr = speak(q, name)
        y = np.interp(np.arange(0, len(x), sr / RATE), np.arange(len(x)), x)
        (src / f"{i:02}.wav").write_bytes(wav(y, RATE))


def run(folder, dest):
    dest.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(744)
    rows = []
    for i, (name, q) in enumerate(CASES):
        with wave.open(str(folder / f"{i:02}.wav")) as f:
            mono = (
                np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype("f")
                / 32768
            )
        rms = float(np.sqrt((mono**2).mean()))
        v = np.pad(mono, (6400, 18000))
        t = np.arange(len(v)) / RATE
        for cond, x in (
            ("clean", v),
            (
                "fan",
                v
                + 0.48 * rms * np.sin(2 * np.pi * 90 * t)
                + 0.21 * rms * rng.normal(size=len(v)),
            ),
            ("noisy", v + 0.4 * rms * rng.normal(size=len(v))),
        ):
            raw = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
            d = Detector()
            positions = []
            segments = []
            elapsed = time.monotonic()
            try:
                for a in range(0, len(raw), 640):
                    event, items = d.feed(raw[a : a + 640])
                    if event:
                        positions.append(a / (2 * RATE))
                    segments.extend(items)
            finally:
                d.close()
            vad_ms = (time.monotonic() - elapsed) * 1000
            elapsed = time.monotonic()
            heard = " ".join(transcribe(s) for s in segments)
            ms = (time.monotonic() - elapsed) * 1000
            rows.append(
                dict(
                    index=i,
                    speaker=name,
                    reference=q,
                    condition=cond,
                    transcript=heard,
                    start=positions,
                    segments=len(segments),
                    errors=errors(words(q), words(heard)),
                    words=len(words(q)),
                    decode_ms=round(ms, 2),
                    vad_ms=round(vad_ms, 3),
                )
            )
            (dest / "speech.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2)
            )
    for cond in ("clean", "fan", "noisy"):
        group = [r for r in rows if r["condition"] == cond]
        print(
            cond,
            "errors",
            sum(x["errors"] for x in group),
            "words",
            sum(x["words"] for x in group),
            "median ASR ms",
            statistics.median(x["decode_ms"] for x in group),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--prepare", action="store_true")
    p.add_argument(
        "--other", action="store_true", help="Use ten different voices and questions"
    )
    args = p.parse_args()
    if args.other:
        CASES = MORE
    if args.prepare:
        prepare(args.source)
    run(args.source, args.dest)
