"""Render before/after/undo evidence using only Prism-generated source pixels."""

from dataclasses import replace
from pathlib import Path
import json, sys, hashlib, time
from PIL import Image, ImageDraw, ImageFont
from lia.prism import draw, plan, library
from lia.pixels import Photo
from lia.projects import save, load
from lia.scene_edit import dimensions
from lia.scene_tools import describe


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(dest):
    dest.mkdir(exist_ok=True, parents=True)
    spec = plan(
        "/image a red cabin on the right, a fox on the left in a snowy meadow dawn 1024x576 seed 331",
        library(),
        None,
        None,
    )[0]
    log = []
    sheet = Image.new("RGB", (1056, 3 * 340), "#101722")
    pen = ImageDraw.Draw(sheet)

    def capture(i, name, im, settings):
        im.save(dest / f"{i:02}.png")
        log.append(
            dict(
                name=name,
                pixels=digest(im.tobytes()),
                size=im.size,
                operations=settings,
            )
        )
        x, y = i % 2 * 528 + 8, i // 2 * 340 + 8
        sheet.paste(im.resize((512, 288), Image.Resampling.LANCZOS), (x, y))
        pen.text(
            (x + 1, y + 295), name, fill="#f3f6f7", font=ImageFont.load_default(size=17)
        )

    for i, (command, title) in enumerate(
        [
            (None, "Original layers"),
            ("make the fox blue", "Recolor one layer"),
            ("add a gold balloon at 43% 39%", "Insert an object"),
        ]
    ):
        if command:
            spec = plan(command, library(), spec, None)[0]
        image = draw(spec, library())
        if i == 0:
            source = image
        if i == 1:
            same_area = (
                source.crop((496, 0, 1024, 576)).tobytes()
                == image.crop((496, 0, 1024, 576)).tobytes()
            )
            assert same_area and source.tobytes() != image.tobytes()
        capture(i, title, image, describe(spec))
        assert load(save(spec, dest / f"{i:02}.png")) == spec
    path = dest / "02.png"
    photo = Photo.open(path)
    for i, (command, title) in enumerate(
        [
            (
                "outside ellipse 83 126 918 545 feather 47 saturation 0.13",
                "Feathered region edit",
            ),
            ('text "A winter walk" at 51% 11% size 42 #fff5ec', "Text overlay"),
            ("undo", "Undo recovers previous pixels"),
        ],
        3,
    ):
        photo = photo.edit(command)
        capture(i, title, photo.render(path), photo.steps[: photo.cursor])
    assert log[-1]["pixels"] == log[-3]["pixels"]
    photo.save(dest / "history.json")
    assert (
        Photo.load(path, dest / "history.json").edit("redo").render(path).tobytes()
        == Image.open(dest / "04.png").tobytes()
    )
    sheet.save(dest / "edits.jpg", quality=94)
    (dest / "replay.json").write_text(
        json.dumps(dict(unchanged_right=same_area, stages=log), indent=2)
    )
    print("Unchanged right side, JSON round-trip, exact undo and redo verified.")
    for shape in ("wide", "portrait", "square"):
        p = plan(
            f"/image a wooden cabin beside a frozen lake, surrounded by pine trees at sunset with warm lights {shape} 2k seed 26",
            library(),
            None,
            None,
        )[0]
        t = time.perf_counter()
        im = draw(p, library())
        elapsed = time.perf_counter() - t
        assert im.size == dimensions(p)
        im.save(dest / f"2k-{shape}.png")
        save(p, dest / f"2k-{shape}.png")
        print(shape, im.size, elapsed, digest(im.tobytes()))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
