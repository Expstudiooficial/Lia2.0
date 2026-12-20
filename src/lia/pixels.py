"""Non-destructive local photo edits on explicit regions. No input joins the atlas."""

from pathlib import Path
import json
import hashlib
import re
import io
import math
from PIL import Image, ImageOps, ImageDraw, ImageFilter, ImageEnhance, ImageColor
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Photo:
    digest: str
    steps: tuple = ()
    cursor: int = 0

    @classmethod
    def open(cls, path):
        return cls(hashlib.sha256(read(path)).hexdigest())

    @classmethod
    def load(cls, source, project):
        with Path(project).open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError("Photo project exceeds 64 KiB.")
        try:
            d = json.loads(raw)
            cursor = d["cursor"]
            steps = d["steps"]
            if (
                not isinstance(steps, list)
                or type(cursor) != int
                or not 0 <= cursor <= len(steps) <= 64
                or any(
                    not isinstance(cmd, str) or not 1 <= len(cmd) <= 320
                    for cmd in steps
                )
            ):
                raise ValueError
            result = cls.open(source)
            if result.digest != d["digest"]:
                raise ValueError
            return cls(result.digest, tuple(steps), cursor)
        except (ValueError, TypeError, KeyError, RecursionError) as exc:
            raise ValueError("Invalid project or changed source photo.") from exc

    def save(self, path):
        # The user chooses the project path. Source paths and pixel data are excluded.
        with Path(path).open("x", encoding="utf-8") as f:
            json.dump(self.__dict__, f, indent=2, ensure_ascii=False)

    def revise(self, index, command=None, *, move=None):
        """Replace, move or remove an edit. Return a new replayable snapshot."""
        if type(index) != int or not 0 <= index < self.cursor:
            raise ValueError("Select an applied edit.")
        if move is not None and (
            type(move) != int or not 0 <= move < self.cursor or command is not None
        ):
            raise ValueError("Invalid destination.")
        steps = list(self.steps[: self.cursor])
        original = steps.pop(index)
        if move is not None:
            steps.insert(move, original)
        elif command is not None:
            if not isinstance(command, str) or not 1 <= len(command) <= 320:
                raise ValueError("Invalid edit.")
            steps.insert(index, command)
        return Photo(self.digest, tuple(steps), len(steps))

    def edit(self, command):
        if command == "undo":
            return replace(self, cursor=max(0, self.cursor - 1))
        if command == "redo":
            return replace(self, cursor=min(len(self.steps), self.cursor + 1))
        if (
            not isinstance(command, str)
            or not 1 <= len(command) <= 320
            or self.cursor >= 64
        ):
            raise ValueError("Edit limit reached")
        return Photo(
            self.digest, self.steps[: self.cursor] + (command,), self.cursor + 1
        )

    def render(self, path, *, cancel=None, progress=None):
        data = read(path)
        if hashlib.sha256(data).hexdigest() != self.digest:
            raise ValueError("The original has changed")
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as img:
            if img.width * img.height > 16000000:
                raise ValueError("Maximum photo size is 16 MP")
            im = ImageOps.exif_transpose(img).convert("RGB")
        for i, cmd in enumerate(self.steps[: self.cursor]):
            if cancel and cancel.is_set():
                raise InterruptedError("Photo render cancelled.")
            im = apply(im, cmd)
            if progress:
                progress(i + 1, self.cursor)
        return im


def read(path):
    with Path(path).open("rb") as f:
        data = f.read(32000001)
    if len(data) > 32000000:
        raise ValueError("Maximum input is 32 MB")
    return data


def _basic(im, cmd):
    w, h = im.size
    if cmd == "mirror":
        return ImageOps.mirror(im)
    if cmd == "rotate right":
        return im.transpose(Image.Transpose.ROTATE_270)
    if cmd == "rotate left":
        return im.transpose(Image.Transpose.ROTATE_90)
    if cmd == "extend to 16:9":
        factor = max((w + 15) // 16, (h + 8) // 9)
        size = (16 * factor, 9 * factor)
        if size[0] * size[1] > 16000000:
            raise ValueError("Expanded photo exceeds 16 MP")
        canvas = ImageOps.fit(im, size).filter(ImageFilter.GaussianBlur(24))
        canvas.paste(im, ((size[0] - w) // 2, (size[1] - h) // 2))
        return canvas
    match = re.fullmatch(
        r"(crop|blur|grayscale|brightness|contrast|saturation|tint|clone)(?: (rect|ellipse) (\d+) (\d+) (\d+) (\d+))?(?: (.+))?",
        cmd,
    )
    if not match:
        raise ValueError("Select an explicit pixel operation and region")
    op, shape, *args = match.groups()
    arg = args.pop()
    x, y, a, b = map(int, args) if shape else (0, 0, w, h)
    if not 0 <= x < a <= w or not 0 <= y < b <= h:
        raise ValueError("Region outside image")
    box = x, y, a, b
    layer = im.crop(box)
    if op == "crop":
        if shape != "rect" or arg:
            raise ValueError("Use crop rect x y right bottom")
        return layer
    if op == "grayscale":
        layer = ImageOps.grayscale(layer).convert("RGB")
    elif op == "tint":
        layer = Image.blend(
            layer, Image.new("RGB", layer.size, ImageColor.getrgb(arg or "blue")), 0.4
        )
    elif op == "clone":
        srcx, srcy = map(int, (arg or "").split())
        if not (0 <= srcx <= w - layer.width and 0 <= srcy <= h - layer.height):
            raise ValueError("Invalid clone source")
        layer = im.crop((srcx, srcy, srcx + layer.width, srcy + layer.height))
    else:
        amount = float(arg or "1")
        if not 0 <= amount <= (60 if op == "blur" else 4):
            raise ValueError("Amount outside range")
        if op == "blur":
            layer = layer.filter(ImageFilter.GaussianBlur(amount))
        else:
            layer = {
                "brightness": ImageEnhance.Brightness,
                "contrast": ImageEnhance.Contrast,
                "saturation": ImageEnhance.Color,
            }[op](layer).enhance(amount)
    mask = None
    if shape == "ellipse":
        mask = Image.new("L", layer.size)
        ImageDraw.Draw(mask).ellipse((0, 0, layer.width - 1, layer.height - 1), 255)
    result = im.copy()
    result.paste(layer, box, mask)
    return result


def _selection(size, shape, coords, feather):
    w, h = size
    nums = [int(x) for x in re.findall(r"\d+", coords)]
    if not nums or len(nums) % 2 or len(nums) > 36:
        raise ValueError("Choose up to 18 points.")
    pts = list(zip(nums[::2], nums[1::2]))
    if any(not (0 <= x <= w and 0 <= y <= h) for x, y in pts):
        raise ValueError("Selection outside the image.")
    mask = Image.new("L", size)
    pen = ImageDraw.Draw(mask)
    if shape == "polygon":
        if len(pts) < 3:
            raise ValueError("A polygon needs three or more points.")
        pen.polygon(pts, 255)
    else:
        if len(pts) != 2 or not (nums[0] < nums[2] and nums[1] < nums[3]):
            raise ValueError("Use left top right bottom.")
        (
            pen.rectangle((nums[0], nums[1], nums[2] - 1, nums[3] - 1), 255)
            if shape == "rect"
            else pen.ellipse((nums[0], nums[1], nums[2] - 1, nums[3] - 1), 255)
        )
    if not 0 <= feather <= 64:
        raise ValueError("Feather must be 0–64 px.")
    if feather:
        mask = mask.filter(ImageFilter.GaussianBlur(feather))
    return mask


def _fill(size, value):
    if re.fullmatch(r"#[a-fA-F0-9]{6}|[a-zA-Z]{2,18}", value):
        return Image.new("RGB", size, ImageColor.getrgb(value))
    m = re.fullmatch(r"scene (.{1,120})", value)
    if m:
        from .prism import plan, draw, library

        if not re.search(r"\bseed \d+\b", value):
            raise ValueError("Choose a seed so the background can be replayed.")
        if re.search(
            r"\b(web|path trac\w*|cycles|sculta|3d|cad|template|rocket|galaxy|space)\b",
            value,
        ):
            raise ValueError("Choose a local illustrated background.")
        w, h = size
        k = min(1.0, 2560 / max(w, h), math.sqrt((2048**2) / (w * h)))
        scene, online = plan("/image " + m[1], library(), None, None)
        if (
            online
            or scene.traced
            or scene.scene
            not in (
                "illustration",
                "ocean",
                "forest",
                "desert",
                "city",
                "mountains",
                "pagoda",
                "islands",
                "canyon",
                "jellyfish",
            )
        ):
            raise ValueError("Choose a procedural background.")
        picture = replace(scene, resolution=(max(64, int(w * k)), max(64, int(h * k))))
        return ImageOps.fit(draw(picture, library()), size, Image.Resampling.LANCZOS)
    raise ValueError("Use a named color, #RRGGBB or scene mountains dawn seed 4.")


def _key(im, key, tolerance, fill):
    """Euclidean chroma distance. Soften the boundary over 12 RGB units."""
    import numpy as np

    if not 0 <= tolerance <= 220:
        raise ValueError("Choose a tolerance between 0 and 220.")
    target = np.array(ImageColor.getrgb(key), dtype=np.float32)
    result = im.copy()
    for y in range(0, im.height, 72):
        box = 0, y, im.width, min(im.height, y + 72)
        d = np.asarray(im.crop(box), np.float32) - target
        mask = np.clip((tolerance + 12 - np.sqrt((d * d).sum(axis=2))) / 12, 0, 1)
        result.paste(fill.crop(box), box, Image.fromarray(np.uint8(mask * 255)))
    return result


def _insert(im, m):
    from .illustration import stamp
    from .biomes import World
    from .prism import Picture, library
    from .composition import BODIES, SHADES
    from .atlas import Layer

    desc, x, y, height, opacity, angle, seed = m.groups()
    color = ""
    if desc.split()[0] in SHADES:
        color, _, desc = desc.partition(" ")
    if desc not in BODIES:
        raise ValueError("Unknown procedural object.")
    x, y, height, opacity, angle = map(
        int, (x, y, height, opacity or "100", angle or "0")
    )
    if max(x, y, opacity) > 100 or not 1 <= height <= 100 or abs(angle) > 360:
        raise ValueError(
            "Choose a position and opacity up to 100%, 1–100% height and a rotation up to 360°."
        )
    world = World(
        Picture("illustration", "dawn", "wide", int(seed or "0"), environment="meadow"),
        im.size,
        library()["palettes"]["dawn"],
    )
    layer = Layer(
        desc, x / 100, y / 100, height / 100, color, angle, opacity=opacity / 100
    )
    sprite = stamp(layer, world, 0)
    left = round(layer.x * im.width - sprite.width * 0.5)
    top = round(layer.y * im.height - (layer.size * world.s + sprite.height) * 0.5)
    result = im.copy()
    result.paste(sprite, (left, top), sprite)
    return result


def apply(im, cmd):
    """Apply one declarative operation. No script evaluation or path resolution."""
    if not isinstance(cmd, str) or len(cmd) > 320:
        raise ValueError("Invalid instruction.")
    w, h = im.size
    if cmd == "flip":
        return ImageOps.flip(im)
    m = re.fullmatch(r"resize (\d{1,5})[x× ](\d{1,5})(?: (fit|stretch|contain))?", cmd)
    if m:
        size = int(m[1]), int(m[2])
        if min(size) < 1 or max(size) > 8192 or size[0] * size[1] > 16_000_000:
            raise ValueError("Resize up to 8192 per side and 16 MP.")
        if m[3] == "stretch":
            return im.resize(size, Image.Resampling.LANCZOS)
        if m[3] == "fit":
            return ImageOps.fit(im, size, Image.Resampling.LANCZOS)
        k = min(size[0] / w, size[1] / h)
        return im.resize(
            (max(1, round(w * k)), max(1, round(h * k))), Image.Resampling.LANCZOS
        )
    m = re.fullmatch(
        r"rotate (-?\d{1,3}(?:\.\d{1,2})?)(?: degrees)?(?: (expand|crop))?(?: (#[\da-fA-F]{6}))?",
        cmd,
    )
    if m:
        degrees = float(m[1])
        if abs(degrees) > 360:
            raise ValueError("Choose a rotation between -360 and 360.")
        a = math.radians(degrees)
        c, s = abs(math.cos(a)), abs(math.sin(a))
        if (
            m[2] != "crop"
            and (math.ceil(w * c + h * s) + 2) * (math.ceil(h * c + w * s) + 2)
            > 16_000_000
        ):
            raise ValueError("Rotated photo exceeds 16 MP.")
        return im.rotate(
            -degrees,
            Image.Resampling.BICUBIC,
            expand=m[2] != "crop",
            fillcolor=m[3] or "#171822",
        )
    m = re.fullmatch(
        r"(?:(outside|inside) )?(rect|ellipse|polygon) ([\d, ]+?)(?: feather (\d{1,3}))? (?:then |: )?((?:blur|brightness|grayscale|contrast|saturation|tint|fill|sharpen|exposure|temperature)\b.*)",
        cmd,
    )
    if m:
        mask = _selection(im.size, m[2], m[3], int(m[4] or 0))
        if m[1] == "outside":
            mask = ImageOps.invert(mask)
        return Image.composite(_color(im, m[5]), im, mask)
    m = re.fullmatch(
        r"(?:key|replace background) (#[\da-fA-F]{6}) (?:tolerance )?(\d{1,3}) (?:to |with )?(.+)",
        cmd,
    )
    if m:
        return _key(im, m[1], int(m[2]), _fill(im.size, m[3]))
    m = re.fullmatch(
        r"insert ([a-z ]{2,48}) at (\d{1,3})% (\d{1,3})% size (\d{1,3})%(?: opacity (\d{1,3})%)?(?: angle (-?\d{1,3}))?(?: seed (\d{1,10}))?",
        cmd,
    )
    if m:
        return _insert(im, m)
    m = re.fullmatch(
        r'text "([^"\r\n]{1,140})" at (\d{1,3})% (\d{1,3})% size (\d{1,3})(?: (#[\da-fA-F]{6}))?(?: (center|left|right))?',
        cmd,
    )
    if m:
        from PIL import ImageFont

        x, y, size = map(int, m.group(2, 3, 4))
        if max(x, y) > 100 or not 6 <= size <= 320:
            raise ValueError("Choose a percentage position and 6–320 px text.")
        font = ImageFont.load_default(size=size)
        result = im.copy()
        anchor = {"center": "mm", "left": "lm", "right": "rm"}[m[6] or "center"]
        d = ImageDraw.Draw(result)
        d.text(
            (w * x / 100, h * y / 100),
            m[1],
            fill=m[5] or "#ffffff",
            font=font,
            anchor=anchor,
            stroke_width=max(1, size // 44),
            stroke_fill="#1f2027",
        )
        return result
    return _color(im, cmd)


def _color(im, cmd):
    if cmd.startswith("fill "):
        return _fill(im.size, cmd[5:])
    m = re.fullmatch(r"(exposure|temperature|sharpen) (-?\d{1,3}(?:\.\d{1,3})?)", cmd)
    if not m:
        return _basic(im, cmd)
    amount = float(m[2])
    if m[1] == "temperature":
        if abs(amount) > 100:
            raise ValueError("Temperature ranges from -100 to 100.")
        return im.point(
            [
                max(0, min(255, round(i + factor * amount * 0.51)))
                for factor in (1, 0, -1)
                for i in range(256)
            ]
        )
    if m[1] == "exposure":
        if abs(amount) > 4:
            raise ValueError("Exposure ranges from -4 to 4 stops.")
        return im.point(
            [
                min(255, round(255 * ((i / 255) ** 2.2 * 2**amount) ** (1 / 2.2)))
                for i in range(256)
            ]
            * 3
        )
    if not 0 <= amount <= 4:
        raise ValueError("Choose sharpness from 0 to 4.")
    return ImageEnhance.Sharpness(im).enhance(amount)


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("commands", nargs="*")
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    photo = Photo.open(args.source)
    if args.resume:
        photo = Photo.load(args.source, args.resume)
    for cmd in args.commands:
        photo = photo.edit(cmd)
    result = photo.render(args.source)
    args.out.mkdir(parents=True, exist_ok=False)
    result.save(args.out / "edited.png")
    photo.save(args.out / "edits.json")


if __name__ == "__main__":
    main()
