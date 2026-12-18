"""Create fresh paired eval prompts after two versions have been frozen."""

import argparse
from pathlib import Path
import random
import secrets
from lia.prism import draw, plan, library


def prompts(seed):
    rng = random.Random(seed)
    for hero in ("robot", "bunny", "alien", "bear"):
        for direction in ("left", "right"):
            color = rng.choice(
                ("red", "blue", "teal", "silver", "green", "gold", "orange", "pink")
            )
            scene = rng.choice(("forest", "city", "ocean", "desert", "mountains"))
            other = rng.choice(
                ("cabin", "tower", "cactus", "pine", "lighthouse", "palm")
            )
            sky = rng.choice(("night", "emerald", "sunset", "dawn", "neon"))
            yield f"/image {color} {hero} {direction} of a {other} in {scene} {sky} square seed {rng.getrandbits(30)}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    seed = secrets.randbits(48) if args.seed is None else args.seed
    print(seed, flush=True)
    args.out.mkdir(parents=True, exist_ok=False)
    for i, q in enumerate(prompts(seed)):
        (args.out / f"{i}.txt").write_text(q, encoding="utf8")
        p, _ = plan(q, library(), None, None)
        draw(p, library()).save(args.out / f"{i}.png")
