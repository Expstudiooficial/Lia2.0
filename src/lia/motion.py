"""Beat-domain layer animation for structured Prism backdrops."""

from dataclasses import replace
from math import cos, pi, sin
from .atlas import paint
from .prism import draw, library

MODES = ("float", "orbit", "pulse", "still")


def transform(a, mode, beat, amplitude):
    if mode == "orbit":
        return replace(
            a,
            x=a.x + amplitude * cos(beat * pi / 4),
            y=a.y + amplitude * sin(beat * pi / 4),
        )
    if mode == "float":
        return replace(
            a,
            y=a.y - amplitude * sin(pi * beat / 2),
            angle=a.angle + 80 * amplitude * sin(pi * beat / 4),
        )
    if mode == "pulse":
        return replace(
            a, size=a.size * (1 + amplitude * (0.5 + 0.5 * cos(2 * pi * beat)) ** 4)
        )
    return a


class Motion:
    def __init__(self, picture, cues):
        if not picture or not picture.layers:
            raise ValueError("Choose a layered picture for animation.")
        self.picture = picture
        self.cues = {}
        if len(cues) > 128:
            raise ValueError("At most 128 motion cues")
        for start, index, mode, strength in cues:
            if (
                type(index) != int
                or not 0 <= index < len(picture.layers)
                or mode not in MODES
                or not 0 <= strength <= 0.25
                or not 0 <= start <= 900
            ):
                raise ValueError("Motion cue outside the timeline")
            self.cues.setdefault(index, []).append((start, mode, strength))
        for values in self.cues.values():
            values.sort()
        self.palette = library()["palettes"][picture.palette]
        self.base = draw(replace(picture, layers=(), resolution=(640, 360)), library())

    def frame(self, beat):
        canvas = self.base.copy()
        for i, layer in enumerate(self.picture.layers):
            for start, mode, strength in reversed(self.cues.get(i, ())):
                if beat >= start:
                    layer = transform(layer, mode, beat - start, strength)
                    break
            paint(canvas, layer, self.palette, self.picture.pixel)
        return canvas
