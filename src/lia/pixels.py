"""Non-destructive local photo edits on explicit regions. No input joins the atlas."""

from pathlib import Path
import json
import hashlib
import re
import io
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

    def edit(self, command):
        if command == "undo":
            return replace(self, cursor=max(0, self.cursor - 1))
        if command == "redo":
            return replace(self, cursor=min(len(self.steps), self.cursor + 1))
        if len(command) > 160 or self.cursor >= 64:
            raise ValueError("Edit limit reached")
        return Photo(
            self.digest, self.steps[: self.cursor] + (command,), self.cursor + 1
        )

    def render(self, path):
        data = read(path)
        if hashlib.sha256(data).hexdigest() != self.digest:
            raise ValueError("The original has changed")
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as img:
            if img.width * img.height > 16000000:
                raise ValueError("Maximum photo size is 16 MP")
            im = ImageOps.exif_transpose(img).convert("RGB")
        for cmd in self.steps[: self.cursor]:
            im = apply(im, cmd)
        return im


def read(path):
    with Path(path).open("rb") as f:
        data = f.read(32000001)
    if len(data) > 32000000:
        raise ValueError("Maximum input is 32 MB")
    return data


def apply(im, cmd):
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
        d = json.loads(args.resume.read_text(encoding="utf8"))
        if d["digest"] != photo.digest or not 0 <= d["cursor"] <= len(d["steps"]) <= 64:
            raise ValueError("Invalid project")
        photo = Photo(d["digest"], tuple(d["steps"]), d["cursor"])
    for cmd in args.commands:
        photo = photo.edit(cmd)
    result = photo.render(args.source)
    args.out.mkdir(parents=True, exist_ok=False)
    result.save(args.out / "edited.png")
    (args.out / "edits.json").write_text(
        json.dumps(photo.__dict__, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    main()
