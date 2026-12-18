"""Run from the checkout with creative extras. Write fresh artifacts to a new folder."""

import hashlib
from pathlib import Path
import platform
import sys
import time
import wave
import numpy as np
import PIL
from lia.atlas import recipes
from lia.prism import draw, library, plan
from lia.music import render, score
from lia.projects import load

root = Path(__file__).parent
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=False)
print(platform.platform(), platform.python_version(), PIL.__version__, np.__version__)
start = time.perf_counter()
seen = set()
for key in recipes():
    pic = plan(f"/image template {key} night seed 3 96x96", library(), None, None)[0]
    image = draw(pic, library()).convert("L")
    seen.add(hashlib.sha256(image.tobytes()).digest())
print("distinct grayscale previews", len(seen), "seconds", time.perf_counter() - start)
for name in ("harbor", "lofi", "house"):
    project = load(root / (name + ".json"))
    start = time.perf_counter()
    if name == "harbor":
        draw(project, library()).save(out / "harbor.png")
    else:
        path = render(project, out)
    print(name, "seconds", time.perf_counter() - start)
    if name != "harbor":
        print(
            "score events",
            len(score(project)),
            "reload",
            load(path.with_suffix(".json")) == project,
        )
    if name == "house":
        with wave.open(str(path), "rb") as f:
            a = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
            print(
                "frames",
                f.getnframes(),
                "peak",
                abs(a).max(),
                "minimum RMS over one second",
                np.sqrt(
                    np.mean(a.reshape(-1, 88200).astype("float32") ** 2, axis=1)
                ).min(),
            )
