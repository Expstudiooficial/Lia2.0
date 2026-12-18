"""Plan bounded edit chains before committing any render or chat state."""

from dataclasses import replace
import re


def sequence(q, ctx):
    from .music import TEMPO, parse
    from .prism import plan, library
    from .atlas import COLORS

    target = re.match(
        r"^(?:for |on |back to )?(?:the |my )?(song|music|track|image|picture|poster)[,:] +",
        q,
    )
    kind = ctx.get("last_intent")
    if target:
        kind = "music" if target[1] in ("song", "music", "track") else "image"
        q = q[target.end() :]
    if kind not in ("music", "image"):
        return
    old = ctx.get("song" if kind == "music" else "picture")
    if not old:
        return
    steps = re.split(
        r"\s*(?:,? and then |,? then |,? and |, |; )", q.removeprefix("please ")
    )
    if len(steps) > 8:
        return
    current = old
    for i, step in enumerate(steps):
        step = step.removeprefix("also ").removesuffix(" please")
        try:
            if kind == "music":
                relative = re.fullmatch(
                    r"(?:make it |go )?(\d{1,3}) bpm (faster|slower)", step
                )
                style = re.fullmatch(
                    r"(?:switch (?:it )?to |make it |turn it into )(?:a )?("
                    + "|".join(TEMPO)
                    + r")(?: track| song)?",
                    step,
                )
                if relative:
                    current = replace(
                        current,
                        bpm=current.bpm
                        + int(relative[1]) * (1 if relative[2] == "faster" else -1),
                    )
                    continue
                if style:
                    current = parse("/music remix " + style[1], current)
                    continue
                if not re.fullmatch(
                    r"(?:make it (?:faster|slower|brighter|darker|\d+ ?(?:s|seconds|bpm))|(?:add|remove|mute|unmute|solo|unsolo|change|swap|replace|transpose|set|export|save|use|regenerate|extend|shorten|boost) .+)",
                    step,
                ):
                    return
                result = parse(step, current)
            else:
                if step in (
                    *library()["palettes"],
                    "2k",
                    "qhd",
                    "standard",
                    "square",
                    "wide",
                    "portrait",
                    "rain",
                    "snow",
                    "clear",
                    *COLORS,
                ):
                    step = "make it " + step
                if not re.match(
                    r"^(render|export|make it|change|move|recolor|rotate|add|remove|turn|set|extend|shrink|enlarge) ",
                    step,
                ):
                    return
                p = plan(step, library(), current, ctx.get("song"))
                result = p[0] if p and not p[1] else None
            if result is None:
                if i:
                    return kind, None, f"I couldn't apply “{step}”. Nothing changed."
                return
            current = result
        except ValueError as exc:
            return kind, None, f"Nothing changed. {exc}"
    if not target and len(steps) == 1 and current == old:
        return
    return kind, current, ""
