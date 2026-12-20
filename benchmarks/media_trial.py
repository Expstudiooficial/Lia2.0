"""Render controlled examples. Metrics describe the files, never a taste score."""

from collections import Counter
import csv
from dataclasses import asdict, replace
import hashlib, json, math, platform, resource, sys, time, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from lia.music import parse, score, compose, RATE, TEMPO
from lia.prism import draw, plan, library
from lia.projects import save
from lia.score import midi
from lia.quality import audit

SCENES = [
    "mountains dawn",
    "a wooden cabin beside a frozen lake, surrounded by pine trees, at sunset, with warm light coming through the windows",
    "a stone house on the left and a red barn on the right, with a windmill in the distance at dawn",
    "a reading room with a blue armchair, a window, two plants and a lamp, night",
    "a fox under a tree in snow",
    "a hiker facing the mountains at sunset",
    "a white mug beside two books and a lamp on a desk",
    "an observatory above a forest with northern lights",
    "three sailboats on a lake at dawn",
    "a bridge spanning the river, a castle and a hot air balloon in the sky",
    "a street of houses with a clock tower at night in the rain",
    'a blue bicycle beside a cafe, sunset title "open road"',
    "3d gold metal knot night",
    "3d glossy orange robot waving",
    "an astronaut beside a rocket on the moon",
    "canyon dawn",
    "jellyfish night",
    "a lighthouse on a rocky coast at night",
]


def measured(fn):
    start, cpu = time.perf_counter(), time.process_time()
    result = fn()
    return result, dict(
        seconds=time.perf_counter() - start,
        cpu=time.process_time() - cpu,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def gallery(dest):
    dest.mkdir(exist_ok=True, parents=True)
    sheet = Image.new("RGB", (1152, math.ceil(len(SCENES) / 3) * 252), "#101722")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=14)
    rows = []
    for i, subject in enumerate(SCENES):
        q = f"/image {subject} 1024x576 seed {128+i}"
        name = f"view-{i+1:02}"
        x = i % 3 * 384 + 8
        y = i // 3 * 252 + 8
        pen.text((x, y + 212), f"{i+1:02}  " + subject[:42], fill="white", font=font)
        try:
            p, _ = plan(q, library(), None, None)
            im, timing = measured(lambda: draw(p, library()))
            im.save(dest / (name + ".png"))
            save(p, dest / (name + ".png"))
            sheet.paste(im.resize((368, 207), Image.Resampling.LANCZOS), (x, y))
            pixels = np.array(im.convert("L"), dtype=float)
            rows.append(
                dict(
                    prompt=q,
                    name=name,
                    size=im.size,
                    scene=p.scene,
                    objects=[l.name for l in p.layers],
                    sha256=hashlib.sha256(im.tobytes()).hexdigest(),
                    luma_sd=pixels.std(),
                    **timing,
                )
            )
        except Exception as e:
            pen.text((x + 12, y + 90), "Unsupported", fill="#ffad88", font=font)
            rows.append(dict(prompt=q, error=str(e)))
    sheet.save(dest / "index.jpg", quality=92)
    (dest / "images.json").write_text(json.dumps(rows, indent=2))
    print(
        "image requests",
        len(rows),
        "returned",
        sum("error" not in row for row in rows),
        flush=True,
    )


def track(song, dest, write):
    notes = score(song)
    beats = sorted(
        ((n.start * song.bpm / 60, n) for n in notes if n.track == "lead"),
        key=lambda e: e[0],
    )
    rhythm = [round(b * 4) for b, n in beats]
    intervals = [round(b.pitch - a.pitch) for (_, a), (_, b) in zip(beats, beats[1:])]
    drum_hits = sorted(
        (round(n.start * song.bpm / 60 * 4), n.kind)
        for n in notes
        if n.track == "drums"
    )
    dimensions = dict(
        style=song.style,
        bpm=song.bpm,
        seed=song.seed,
        seconds=song.seconds,
        instruments=dict(Counter(n.kind for n in notes)),
        sections=list(dict.fromkeys(n.section for n in notes)),
        lead_onsets=rhythm,
        melodic_intervals=intervals,
        drum_hits=drum_hits,
    )
    if write:
        mix, timing = measured(lambda: compose(song, notes))
        name = song.style + "-" + str(song.seed)
        filename = dest / (name + ".wav")
        with wave.open(str(filename), "wb") as w:
            w.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
            w.writeframes(mix.tobytes())
        save(song, filename)
        metrics = audit(mix, song.seconds, RATE, notes)
        metrics["rms_dbfs"] = 20 * math.log10(
            np.mean((mix.astype(float) / 32768) ** 2) ** 0.5
        )
        metrics["width"] = float(
            np.std(mix[:, 0].astype(float) - mix[:, 1]) / np.std(mix)
        )
        dimensions.update(metrics=metrics, timing=timing)
    return dimensions


def album(dest):
    dest.mkdir(exist_ok=True, parents=True)
    rows = []
    for style in sorted(TEMPO):
        for seed in [42, 88, 97]:
            song = parse(f"/music {style} 24s d minor seed {seed} wav")
            rows.append(track(song, dest, seed == 42))
    (dest / "scores.json").write_text(json.dumps(rows, indent=1))
    print("arrangements", len(rows), "styles", len(TEMPO), flush=True)


if __name__ == "__main__":
    dst = Path(sys.argv[1])
    if len(sys.argv) == 2 or "gallery" in sys.argv:
        gallery(dst / "gallery")
    if len(sys.argv) == 2 or "album" in sys.argv:
        album(dst / "album")
