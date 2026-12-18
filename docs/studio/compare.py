"""Prepare blinded review pairs from two independently supplied, matched folders."""

import argparse
import csv
from pathlib import Path
import random
from PIL import Image, ImageOps


def prepare(a, b, out, seed):
    pairs = sorted(p.name for p in a.glob("*.png"))
    if not pairs or pairs != sorted(p.name for p in b.glob("*.png")):
        raise ValueError(
            "Supply the same nonempty set of PNG filenames in each directory."
        )
    rng = random.Random(seed)
    rng.shuffle(pairs)
    sides=[i%2 for i in range(len(pairs))]
    rng.shuffle(sides)
    review = out / "review"
    review.mkdir(parents=True, exist_ok=False)
    with (
        (out / "key.csv").open("w", newline="", encoding="utf8") as key,
        (review / "ratings.csv").open("w", newline="", encoding="utf8") as ratings,
    ):
        answer = csv.writer(key)
        rows = csv.writer(ratings)
        answer.writerow(["id", "file", "A is first folder"])
        rows.writerow(
            [
                "id",
                "prompt",
                "adherence",
                "composition",
                "lighting",
                "geometry",
                "overall",
                "comments",
            ]
        )
        for i, name in enumerate(pairs, 1):
            order = [a,b] if sides[i-1] else [b,a]
            answer.writerow([i, name, order[0] == a])
            rows.writerow(
                [
                    i,
                    (a / name).with_suffix(".txt").read_text(encoding="utf8").strip(),
                    *[""] * 6,
                ]
            )
            for side, directory in zip("AB", order):
                with Image.open(directory / name) as source:
                    img = ImageOps.pad(
                        source.convert("RGB"), (768, 768), color="#1a1b22"
                    )
                    img.info.clear()
                    img.save(review / f"{i:04d}-{side}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "second", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    prepare(args.first, args.second, args.output, args.seed)
