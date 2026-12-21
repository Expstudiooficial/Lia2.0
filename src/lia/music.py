"""Pulse: a local, seedable instrumental composition model and MP4 renderer."""

from dataclasses import dataclass, replace
import os
import math
from pathlib import Path
import random
import re
import secrets
import shutil
import subprocess
import tempfile

from .prism import Picture, cover_for
from .singers import MENU, VOICES, select, sing
from .grooves import rhythm
from .score import Note, revise, section, midi, DRUMS, SECTIONS
from .instruments import EDIT, arrange, layers, timbre

from .bands import LEAD, CHANGES, play

from .genres import GENRES, TEMPO, ALIASES as STYLE_NAMES, SILENT_DRUMS

HELP = (
    "Try /music rock 20s 115 bpm seed 42. Choose "
    + ", ".join(GENRES)
    + ". Use 1–300 whole seconds (5m max) and 60–180 BPM. "
    "Add piano, guitar, marimba, choir, strings, flute or bells. "
    "Try /music remix faster, make the drums softer, or /music variation."
)
RATE = 44100
NOTES = {
    name: i
    for i, names in enumerate("c c#/db d d#/eb e f f#/gb g g#/ab a a#/bb b".split())
    for name in names.split("/")
}
KEY = r"([a-g][#b]?) (major|minor)"


@dataclass(frozen=True)
class Song:
    style: str
    seconds: int
    bpm: int
    seed: int
    drums: bool = True
    dark: bool = True
    parts: tuple[str, ...] = ()
    key: str = ""
    backdrop: Picture | None = None
    output: str = "mp4"
    singer: str = ""
    syllables: tuple = ()
    theme: str = ""
    form: tuple = ()
    muted: tuple = ()
    solo: str = ""
    swaps: tuple = ()
    versions: tuple = ()
    notes: tuple = ()
    gains: tuple = ()
    motion: tuple = ()
    smooth_harmony: bool = False
    kit: int = 0
    lift: bool = False
    outro: int = 0
    delay: int = 50
    reverb: int = 50
    compression: int = 50
    treble: int = 50
    arranger: int = 3
    energy: int = 50
    levels: tuple = ()
    harmonies: bool = False
    spans: tuple = ()
    width: int = 100
    swing: int = -1
    edits: tuple = ()
    added: tuple = ()

    def __post_init__(self):
        if (
            type(self.arranger) is not int
            or self.arranger not in (1, 2, 3)
            or (
                self.arranger == 1
                and self.style
                not in (
                    "bossa",
                    "reggae",
                    "cinematic",
                    "jazz",
                    "folk",
                    "arcade",
                    "classical",
                    "synthwave",
                    "lofi",
                    "house",
                    "ambient",
                    "trap",
                )
            )
            or type(self.energy) is not int
            or not 0 <= self.energy <= 100
            or type(self.swing) is not int
            or not -1 <= self.swing <= 100
            or type(self.width) is not int
            or not 0 <= self.width <= 180
            or type(self.harmonies) is not bool
            or len(self.form) > 48
            or (
                self.spans
                and (
                    len(self.spans) != len(self.form)
                    or any(
                        type(x) not in (int, float) or not 0 < x <= 900
                        for x in self.spans
                    )
                )
            )
            or not 0 <= self.outro < self.seconds
            or any(k not in SECTIONS for k in self.form)
            or self.output not in ("mp4", "wav")
            or (self.key and self.key not in NOTES)
            or self.style not in TEMPO
            or not 1 <= self.seconds <= 300
            or not 60 <= self.bpm <= 180
            or not 0 <= self.seed < 2**32
        ):
            raise ValueError(HELP)
        if self.edits or self.added:
            from .piano_roll import validate

            validate(self)


def duration(q, default):
    """Parse a single clock value or whole minutes and seconds."""
    words = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty".split()
    numbers = dict(zip(words, list(range(20)) + [20, 30, 40, 50, 60]))
    q = re.sub(
        r"\b(" + "|".join(words) + r")(?=[ -](?:min|sec))",
        lambda m: str(numbers[m[0]]),
        q,
    )
    if re.search(r"\b(?:hours?|hrs?)\b|[.-]\d|\d+\s*h\b", q):
        raise ValueError(HELP)
    clock = re.findall(r"\b(\d+):(\d\d)\b", q)
    mins = re.findall(r"\b(\d+)[ -]?(?:m|min(?:ute)?s?)(?=\b|\d)", q)
    secs = re.findall(r"(?<!\d)(\d+)[ -]?(?:s|secs?|seconds?)\b", q)
    if (
        ":" in q
        and not clock
        or len(clock) + len(mins) > 1
        or len(secs) > 1
        or (clock and secs)
    ):
        raise ValueError(HELP)
    if clock:
        mins, secs = [clock[0][0]], [clock[0][1]]
    if mins and secs and int(secs[0]) >= 60:
        raise ValueError(HELP)
    if not mins and not secs:
        if re.search(r"\b(?:minutes?|seconds?|mins?|secs?)\b", q):
            raise ValueError(HELP)
        return default
    return 60 * int(mins[0] if mins else 0) + int(secs[0] if secs else 0)


def parse(text, last=None):
    q = re.sub(r"\s+", " ", text.lower().strip().rstrip(".!?"))
    if last:
        from .song_edit import change

        edited = change(q, last)
        if edited is not None:
            return edited
    # Keep lyrics and visual subjects literal. In particular, "swing 40"
    # is a timing control while "swing" by itself is a genre.
    head, marker, tail = (
        re.split(r"\b(about|sing|lyrics)\b", q, maxsplit=1)
        if re.search(r"\b(?:about|sing|lyrics)\b", q)
        else (q, "", "")
    )
    head = re.sub(
        r"\b(?:" + "|".join(re.escape(k) for k in STYLE_NAMES) + r")\b",
        lambda m: (
            m[0]
            if m[0] == "swing"
            and re.match(
                r" +\d+%?(?= |$)(?! *(?:bpm|sec|minute|mins))", head[m.end() :]
            )
            else STYLE_NAMES[m[0]]
        ),
        head,
    )
    q = head + marker + tail
    if last:
        cue = re.fullmatch(
            r"animate layer (\d+) (float|orbit|pulse|still)(?: from beat (\d+))?", q
        )
        if cue:
            index = int(cue[1]) - 1
            if (
                not last.backdrop
                or not 0 <= index < len(last.backdrop.layers)
                or len(last.motion) >= 128
                or int(cue[3] or 0) >= last.seconds * last.bpm / 60
            ):
                raise ValueError(
                    "Choose a layer in this soundtrack and a beat within its duration."
                )
            return replace(
                last,
                motion=last.motion + ((int(cue[3] or 0), index, cue[2], 0.085),),
                output="mp4",
            )
        if q in ("smooth the harmony", "restore the harmony"):
            return replace(last, smooth_harmony=q.startswith("smooth"))
        changed = revise(q, last)
        if changed:
            return changed
    if last and q in {
        "try another arrangement",
        "give me a different melody",
        "change the rhythm",
        "another version",
    }:
        return replace(last, seed=secrets.randbits(32))
    if q in (
        "/music voices",
        "list voices",
        "list singers",
        "what voices are available",
    ):
        raise ValueError(MENU)
    voice_edit = re.fullmatch(
        r"(?:use|switch to|add) (?:a |the )?(?:(?:male|female) (?:singer|voice)|(?:singer|voice) \w+)|remove (?:the )?singer|sing .+",
        q,
    )
    if last and voice_edit:
        singer, syllables = select(
            q, last.style, last.seed, last.singer, last.syllables
        )
        return replace(last, singer=singer, syllables=syllables)
    export = re.fullmatch(
        r"(?:export|save)(?: it| the song| the track)? (?:as |to )?(?:a )?(wav|mp4)", q
    )
    if last and export:
        return replace(last, output=export[1])
    tempo_edit = re.fullmatch(
        r"(?:set (?:the )?tempo to|make it|change it to) (\d+) bpm", q
    )
    if last and tempo_edit:
        return replace(last, bpm=int(tempo_edit[1]))
    transpose = re.fullmatch(r"(?:transpose|switch|change|move)(?: it)? to " + KEY, q)
    if last and transpose:
        return replace(last, key=transpose[1], dark=transpose[2] == "minor")
    resize = re.fullmatch(
        r"(?:make it|extend it to|shorten it to|change (?:it|the duration) to) ((?:\d+[ -]?(?:minutes?|mins?|m|seconds?|secs?|s)(?: and | )?){1,2}|\d+:\d\d)(?: long)?",
        q,
    )
    if last and resize:
        return replace(last, seconds=duration(resize[1], last.seconds))
    command = re.match(r"^/music(?: |$)", q)
    if command:
        q = q[command.end() :]
        if q in ("", "help"):
            raise ValueError(HELP)
    elif not re.fullmatch(
        r"(?:(?:can|could|would) you )?(?:please )?(?:make|generate|compose|create|produce)"
        r"(?: me)?(?: [\w-]+){0,8} (?:music|track|song|instrumental|beat)"
        r"(?: (?:about |for |at |in |with |please|no |without |\d).*)?",
        q,
    ):
        if not last or not (
            re.fullmatch(EDIT, q)
            or re.fullmatch(
                r"(?:remix it|make it (?:faster|slower|darker|brighter)|remove the drums)",
                q,
            )
        ):
            return None
    vocal_mark = re.search(r"(?:^| )(?:sing|lyrics) ", q)
    if vocal_mark:
        header, vocal, line = (
            q[: vocal_mark.start()],
            vocal_mark[0],
            q[vocal_mark.end() :],
        )
    else:
        header, vocal, line = q, "", ""
    subject = re.search(
        r"\babout ([a-z -]{1,60}?)(?= (?:with (?:a |an )?(?:female |male |kokoro )?(?:piano|guitar|strings|drums|bells|flute|singer|vocals?|voice|marimba|choir)\b|seed\b|singer\b|voice\b|wav\b|mp4\b|\d)|$)",
        header,
    )
    if subject:
        header = header[: subject.start()] + header[subject.end() :]
    header = " ".join(header.split())
    if re.search(
        r"\b(?:words|code|script|playlist|player|app|video game)\b", header
    ) or q.endswith("lyrics"):
        if not command and not re.search(r"\b(lyrics|words)\b", q):
            return None
        raise ValueError(
            "Pulse sings short syllable sequences such as sing la na oh. Full lyrics are unsupported. "
            + HELP
        )
    if not command and re.search(
        r"\b(?:not|never|don't|how to|that plays|that makes)\b", q
    ):
        return None
    q = header
    edit = bool(
        re.fullmatch(EDIT, q)
        or re.match(r"(remix|variation|make it|remove the drums)\b", q)
    )
    if edit and not last:
        raise ValueError("Create a track in this chat first. " + HELP)
    base = last if edit else Song("synthwave", 20, 108, secrets.randbits(32))
    brief = re.split(r"\b(?:about|sing|lyrics)\b", q, 1)[0]
    style_match = re.search(r"\b(" + "|".join(GENRES) + r")\b", brief)
    style = style_match[1] if style_match else None
    if not style and not edit:
        # Use the brief before "about" to avoid confusing subject with style.
        brief = q.partition(" about ")[0]
        cues = {
            "folk": "campfire|unplugged|acoustic",
            "jazz": "lounge|smoky|cocktail",
            "classical": "cinematic|chamber|symphony|waltzing strings",
            "ambient": "dreamy|meditation|sleep|relaxing",
            "arcade": "retro game|pixel|video game",
            "house": "dance|club|workout",
            "lofi": "study|chill|cozy",
        }
        style = next(
            (k for k, v in cues.items() if re.search(rf"\b(?:{v})\b", brief)), None
        )
        if not style and re.fullmatch(
            r"(?:me |a |an |little |short |cool |good |new |random |surprise |song|music|track|beat|instrumental|make |compose |create |generate |produce |wav|mp4|seed \d+|\d+s| )+",
            q,
        ):
            seed_match = re.search(r"\bseed (\d+)\b", q)
            style = random.Random(
                int(seed_match[1]) if seed_match else base.seed
            ).choice(tuple(TEMPO))
    style = style or base.style

    def number(pattern, default):
        match = re.search(pattern, q)
        return int(match[1]) if match else default

    tempo = base.bpm if style == base.style else TEMPO[style]
    tempo += 12 if "faster" in q else -12 if "slower" in q else 0
    drums = base.drums if style == base.style else style not in SILENT_DRUMS
    layer_text = re.sub(
        r"\b(?:male |female )?(?:voice|singer|vocals?|singing)\b", "", q
    )
    parts, drums = layers(layer_text, base.parts, drums)
    key = re.search(r"\b" + KEY + r"\b", q)
    dark = (
        False
        if re.search("bright|happy|uplifting", q)
        else (
            True
            if re.search(r"\b(dark|moody|sad|minor|melancholy)\b", brief)
            else (
                base.dark
                if edit
                else style
                in {
                    "lofi",
                    "synthwave",
                    "rock",
                    "cinematic",
                    "metal",
                    "experimental",
                    "dnb",
                    "ambient",
                    "hiphop",
                    "trap",
                    "techno",
                    "dubstep",
                    "house",
                    "electronic",
                    "trance",
                }
            )
        )
    )
    formats = set(re.findall(r"\b(?:wav|mp4)\b", q))
    if len(formats) > 1:
        raise ValueError("Choose WAV or MP4 for this export.")
    seed = number(
        r"\bseed (\d+)",
        secrets.randbits(32) if q in ("variation", "remix it", "remix") else base.seed,
    )
    singer, syllables = select(
        (q + vocal + line).strip(), style, seed, base.singer, base.syllables
    )
    theme = subject
    form = tuple(re.findall(r"\b(" + "|".join(SECTIONS) + r")\b", brief))
    if form == ("instrumental",):
        form = ()
    energy = number(
        r"\benergy (\d+)",
        (
            79
            if re.search(r"\b(energetic|powerful|intense|aggressive)\b", brief)
            else (
                25
                if re.search(r"\b(calm|soft|gentle|relaxing|quiet)\b", brief)
                else base.energy
            )
        ),
    )
    return replace(
        base,
        style=style,
        seconds=duration(q, base.seconds),
        bpm=number(r"\b(\d+)\s*bpm\b", tempo),
        seed=seed,
        drums=drums,
        dark=key[2] == "minor" if key else dark,
        parts=parts,
        key=key[1] if key else base.key,
        output=next(iter(formats), base.output),
        singer=singer,
        syllables=syllables,
        theme=theme[1] if theme else base.theme,
        form=form or base.form,
        spans=() if form else base.spans,
        energy=energy,
        swing=number(r"\bswing (\d+)%?(?= |$)", base.swing),
        harmonies=base.harmonies
        or bool(re.search(r"\b(?:harmony vocals|harmonies|backing vocals)\b", brief)),
        arranger=base.arranger if style == base.style else max(2, base.arranger),
    )


def score(song):
    """Plan phrasing and performance before allocating PCM."""
    if song.arranger >= 2:
        from .arranger import arrange_song

        return arrange_song(song)
    events = []
    rng = random.Random(song.seed)
    beat = 60 / song.bpm

    scale = (0, 2, 3, 5, 7, 8, 10) if song.dark else (0, 2, 4, 5, 7, 9, 11)
    root = rng.randrange(45, 52)
    if song.key:
        root = 42 + (NOTES[song.key] - 42) % 12
    progression = rng.choice(
        {
            "lofi": [(1, 4, 0, 5), (3, 2, 1, 0), (0, 2, 5, 1)],
            "house": [(0, 0, 3, 4), (5, 3, 0, 4), (0, 4, 5, 3)],
            "ambient": [(0, 0, 3, 3), (0, 2, 0, 5), (0, 0, -2, -2)],
            "trap": [(0, 0, -1, 0), (0, -2, 0, -1), (0, 0, 0, 3)],
        }.get(song.style, [(0, -2, 2, -1), (0, 3, -2, 4), (0, -1, -2, -1)])
    )
    if song.style in CHANGES:
        progression = rng.choice(CHANGES[song.style])
    from .projects import choose

    def candidate():
        notes = [rng.choice([0, 2, 4])]
        for _ in range(7):
            notes.append(max(-2, min(7, notes[-1] + rng.choice([-2, -1, 1, 2, 3]))))
        return notes

    motif = choose(
        [candidate() for _ in range(6)],
        lambda notes: abs(len(set(notes)) - 5)
        + sum(a == b for a, b in zip(notes, notes[1:]))
        + abs(notes[-1] - notes[0]) * 0.25,
    )
    palette = random.Random(song.seed ^ 711)
    lead_kind = LEAD.get(song.style) or palette.choice(
        {
            "lofi": ("piano", "marimba", "guitar"),
            "house": ("lead", "marimba", "bells"),
            "synthwave": ("lead", "bells", "piano"),
            "trap": ("bells", "lead", "flute"),
            "ambient": ("flute", "bells", "choir"),
        }[song.style]
    )
    swing = palette.uniform(0.025, 0.12) if song.style == "lofi" else 0
    syllables = song.syllables or palette.choice(
        [("la", "la", "oh", "na"), ("oo", "ah", "eh"), ("da", "mi", "lo", "hey")]
    )
    sung = 0
    mellow = song.style in ("ambient", "lofi")

    # Keep performance randomness independent of the harmony and drum noise.
    gains = {(a, b): value / 100 for a, b, value in song.gains}
    players = {}
    intensity = 1.0

    def voice(start, length, volume, pan, kind, degree=0, track=None):
        track = track or ("drums" if kind in DRUMS else kind)
        if track not in players:
            players[track] = random.Random(str(bar_seed) + track)
        player = players[track]
        human = kind in song.parts
        spread = 0.009 if human else 0.003
        start = max(0, start + player.triangular(-spread, spread, 0))
        volume *= player.uniform(0.85, 1.08) * intensity
        if human:
            length *= player.uniform(0.93, 1.05)
        if start >= song.seconds:
            return
        pitch = root + 12 * (degree // 7) + scale[degree % 7]
        if human:
            pitch += player.uniform(-0.035, 0.035)
        kind = dict(song.swaps).get(track, kind)
        volume *= gains.get((track, label), 1)
        if volume == 0:
            return
        events.append(
            Note(
                start,
                length,
                volume,
                pan,
                kind,
                pitch,
                track,
                label,
                syllables[sung % len(syllables)] if kind == "singer" else "",
            )
        )

    beats = song.seconds / beat
    end = max(1, int(beats) - 2)
    label = "verse"
    for bar in range(0, end, 4):
        # Eight-bar phrases with contrasting bridges and a quieter final cadence.
        phrase, pos = divmod(bar // 4, 8)
        label = section(song, bar)
        intro, outro, bridge = label == "intro", label == "outro", label == "bridge"
        chorus = label == "chorus"
        version = dict(song.versions).get(label, 0)
        players.clear()
        # Each bar restarts its own performance stream so other tracks cannot move its notes.
        bar_seed = song.seed + bar * 193
        intensity = (0.72 if intro or outro else 0.89 if bridge else 1) * (
            0.93 + 0.02 * pos
        )
        harmony = (3, 0, -2, 4) if bridge else progression
        d = harmony[pos % 4]
        if pos == 7:
            d = 4 if phrase % 2 else -1
        if chorus and song.style not in CHANGES:
            intensity *= 1.13 if song.lift else 1.06
            d = (0, 4, -2, 3)[pos % 4]
            voice(
                (bar + 1) * beat, beat * 1.85, 0.13, -0.37, "strings", d + 9, "counter"
            )
            voice(
                (bar + 3) * beat, beat * 0.88, 0.12, 0.37, "strings", d + 7, "counter"
            )
            if song.lift:
                voice(bar * beat, beat * 3.9, 0.18, 0.1, "choir", d + 11, "counter")
        parts = song.parts
        if intro or outro:
            parts = parts[:1]
        elif bridge and len(parts) > 1:
            parts = parts[1:]
        phrase_motif = motif.copy()
        if phrase % 2:
            phrase_motif.reverse()
        if pos >= 4:
            phrase_motif[3] = 2 if pos < 7 else 0
        if version:
            variation = random.Random(song.seed + version * 179 + bar)
            phrase_motif = [variation.choice((0, 2, 4, 5, 7)) for _ in phrase_motif]
        if song.style in CHANGES:
            d = (3, 1, 5, 4)[pos % 4] if bridge else progression[pos]
            if chorus:
                intensity *= 1.24 if song.lift else 1.09
                phrase_motif = [n + 2 for n in phrase_motif]
            play(song, voice, bar, d, beat, phrase_motif, label)
            arrange(parts, voice, bar, d, beat, end, phrase_motif)
            if song.singer:
                for t in (0, 1.5, 2.5):
                    voice(
                        (bar + t) * beat,
                        beat * 0.93,
                        0.36,
                        0,
                        "singer",
                        d + 7 + phrase_motif[sung % 8],
                    )
                    sung += 1
            continue
        arrange(parts, voice, bar, d, beat, end, phrase_motif)
        # Different backing gestures leave space for the lead.
        starts, span, sound, voicing = {
            "house": ((0.5, 1.5, 2.5, 3.5), 0.36, "synth", (0, 2, 4)),
            "lofi": ((0, 2.65), 1.82, "piano", (0, 4, 6, 9)),
            "trap": ((0, 3.5), 0.64, "bells", (0, 4)),
            "ambient": ((0,), 5.8, "strings", (0, 4, 8)),
            "synthwave": ((0,), 4.6, "pad", (0, 2, 4, 6)),
        }[song.style]
        for offset in starts:
            for j, n in enumerate(voicing):
                voice(
                    (bar + offset) * beat,
                    beat * span,
                    0.045 if song.parts else 0.12,
                    (j - 1.5) * 0.33,
                    sound,
                    d + n,
                    "pad",
                )
        kick, snare, hat, bass, lead = rhythm(song.style, song.seed, bar // 4)
        if song.kit:
            kick, snare, hat, _, _ = rhythm(
                song.style, song.seed + song.kit * 73, bar // 4
            )
            hat = tuple(sorted(set(hat) | {(song.kit * 3) % 16}))
        if bar + 4 < end and section(song, bar + 4) != label:
            snare = (*snare, 14, 15)
        for k in range(16):
            b = bar + k / 4
            if b >= end:
                break
            t = beat * (b + (swing if k % 4 == 2 else 0))
            if not intro and k in bass:
                voice(
                    t,
                    beat * (1.6 if len(bass) <= 2 else 0.58),
                    0.26,
                    0,
                    "bass",
                    d - 7 + (4 if k == 14 else 0),
                )
            if k in lead:
                j = lead.index(k)
                note = phrase_motif[(j + bar // 4) % 8] if j else 0
                length = ((lead[j + 1] if j + 1 < len(lead) else 16) - k) * beat / 4
                voice(
                    t,
                    length * 1.35,
                    0.065 if song.parts or song.singer else 0.23,
                    0.21 * (-1) ** j,
                    lead_kind,
                    d + 7 + note,
                    "lead",
                )
            if song.singer and k in ((0, 6, 10) if bar % 8 == 0 else (0, 4, 8, 14)):
                voice(
                    t,
                    beat
                    * (
                        {
                            0: 1.42 if bar % 8 == 0 else 0.96,
                            4: 0.95,
                            6: 0.98,
                            8: 1.4,
                            10: 1.42,
                            14: 0.48,
                        }[k]
                    ),
                    0.43,
                    0,
                    "singer",
                    d + 7 + phrase_motif[sung % 8],
                )
                sung += 1
            if song.drums and not (intro or outro or (bridge and pos < 2)):
                if k in kick:
                    voice(t, 0.4, 0.65, 0, "kick")
                if k in snare:
                    voice(t, 0.23, 0.39, -0.07, "snare")
                if k in hat:
                    voice(t, 0.12, 0.17 if k % 4 == 2 else 0.09, 0.35, "hat")
                if song.style == "trap" and k >= 12:
                    voice(t + beat / 8, 0.08, 0.12, -0.35, "hat")
    label = section(song, end)
    for d in (() if end >= beats else (-7, 0, 2, 4, 7)):
        voice(
            end * beat,
            song.seconds - end * beat,
            0.2,
            d / 20,
            LEAD.get(song.style, "pad"),
            d,
            "pad",
        )
    if song.smooth_harmony:
        from .score import smooth

        events = smooth(events)
    edits = dict(song.notes)
    if any(i < 0 or i >= len(events) for i in edits):
        raise ValueError("Note index outside this score.")
    result = [
        replace(e, pitch=edits[i]) if i in edits else e
        for i, e in enumerate(events)
        if (not song.solo or song.solo == e.track) and e.track not in song.muted
    ]
    if song.lift and not any(e.section == "chorus" for e in events):
        raise ValueError("No chorus here. Try a longer song or specify verse chorus.")
    if not result:
        raise ValueError("No audible notes remain. Try reset mix.")
    return result


def compose(song, events=None, cancel=None):
    import numpy as np

    if events is None:
        events = score(song)
    from .orchestra import KINDS, voice

    from .performance import vocals, touch

    events = list(events)
    directions = vocals(song, events) if song.arranger >= 3 else {}
    phrased = None
    if directions and len(song.syllables) > 1 and "_" in song.singer:
        from .phrase_voice import Part

        phrased = Part(song)
    noise = np.random.default_rng(song.seed)
    beat = 60 / song.bpm
    n = RATE * song.seconds
    mix = np.zeros((n, 2), dtype=np.float32)
    mellow = song.style in ("ambient", "lofi")
    for index, e in enumerate(events):
        if cancel and cancel.is_set():
            raise InterruptedError("Cancelled")
        length, volume, pan, kind, pitch = e.length, e.volume, e.pan, e.kind, e.pitch
        i = int(e.start * RATE)
        t = np.arange(min(n - i, int(length * RATE))) / RATE
        if not len(t):
            continue
        if song.arranger >= 3 and (kind in KINDS or kind in DRUMS):
            # An unrelated mute must never reseed another player's transients.
            noise = np.random.default_rng([song.seed, i, sum(map(ord, kind))])
        p = 2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t
        if kind in KINDS:
            x = voice(kind, t, p, 440 * 2 ** ((pitch - 69) / 12), noise, length)
        elif kind == "singer" and phrased is not None:
            x = phrased.sing(e, t, directions[index])
        elif kind == "singer":
            x = sing(
                song.singer,
                e.lyric,
                t,
                440 * 2 ** ((pitch - 69) / 12),
                length,
                directions.get(index),
            )
        elif kind in (
            "strings",
            "piano",
            "guitar",
            "marimba",
            "bells",
            "flute",
            "choir",
        ):
            x = timbre(kind, t, p, 440 * 2 ** ((pitch - 69) / 12), length)
        elif kind == "chip":
            x = (
                sum(
                    np.sin(h * p) / h
                    for h in (1, 3, 5, 7, 9)
                    if h * 440 * 2 ** ((pitch - 69) / 12) < 20000
                )
                * 0.86
            )
        elif kind == "upright":
            x = (
                np.sin(p + 0.21 * np.sin(p) * np.exp(-14 * t))
                + 0.45 * np.sin(2 * p) * np.exp(-3 * t)
                + 0.18 * np.sin(3 * p) * np.exp(-9 * t)
            ) * np.exp(-2.2 * t)
        elif kind == "synth":
            x = np.sin(p + 2.6 * np.exp(-4 * t) * np.sin(p * 0.5)) * np.exp(-1.4 * t)
        elif kind == "kick":
            x = np.sin(2 * np.pi * (49 * t + 1.65 * (1 - np.exp(-65 * t)))) * np.exp(
                -10 * t
            )
        elif kind in ("hat", "snare"):
            z = noise.standard_normal(len(t) + 1)
            x = (
                np.diff(z) * 0.25 * np.exp(-t * 48)
                if kind == "hat"
                else (z[1:] * 0.36 + 0.45 * np.sin(2 * np.pi * 188 * t))
                * np.exp(-18 * t)
            )
        elif kind == "bass":
            x = np.tanh(
                1.35 * np.sin(p)
                + 0.38 * np.sin(2 * p) * np.exp(-5 * t)
                + 0.18 * np.sin(3 * p) * np.exp(-9 * t)
            ) * np.exp(-t * 1.4)
        elif kind == "pad":
            x = (
                0.55 * np.sin(p)
                + 0.38 * np.sin(p * 1.004 + 0.17 * np.sin(5 * t))
                + 0.15 * np.sin(2 * p)
            ) * np.sin(np.pi * t / length) ** 0.7
        else:
            x = np.sin(
                p + (0.65 if mellow else 1.7) * np.sin(2 * p) * np.exp(-9 * t)
            ) * np.exp(-3.7 * t)
        if song.arranger >= 3 and kind in DRUMS:
            x = touch(kind, x, RATE)
        x *= volume * np.minimum(1, t * 350) * np.clip((length - t) * 45, 0, 1)
        mix[i : i + len(t), 0] += x * (1 - pan)
        mix[i : i + len(t), 1] += x * (1 + pan)

    # Early stereo room reflections, then quieter tempo-synced repeats.
    for delay, gain in (
        (0.019 / beat, 0.11),
        (0.037 / beat, 0.075),
        (0.061 / beat, 0.045),
        (0.75, 0.13),
        (1.5, 0.06),
    ):
        if song.arranger >= 2:
            gain *= (
                GENRES[song.style].room / 50
                if delay < 0.75
                else 0.33 + GENRES[song.style].room / 100
            )
        gain *= (song.delay if delay >= 0.75 else song.reverb) / 50
        offset = int(delay * beat * RATE)
        for stop in range(n, offset, -RATE):
            start = max(offset, stop - RATE)
            mix[start:stop] += gain * mix[start - offset : stop - offset, ::-1]
    fade = min(n // 3, RATE // 2)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    if song.treble != 50:
        for i in range(n, 1, -RATE):
            j = max(1, i - RATE)
            mix[j:i] += (song.treble - 50) / 100 * (mix[j:i] - mix[j - 1 : i - 1])
    if song.arranger >= 2:
        from .orchestra import master

        master(mix, song, RATE)
    else:
        mix *= 0.65 + 0.012 * song.compression
        np.tanh(mix, out=mix)
    if not np.isfinite(mix).all() or np.max(mix) < 1e-6:
        raise ValueError("Silent or invalid mix.")
    mix *= 22000 / max(0.01, float(mix.max()), -float(mix.min()))
    return mix.astype("<i2")


def frames(song, samples, poster=None):
    """Sunset, layered ridges and a spectrum driven by the actual mix."""
    import numpy as np

    y, x = np.ogrid[:360, :640]
    r = np.hypot(x - 320, y - 158)
    sky = np.array([9, 7, 32]) + np.exp(-r[:, :, None] / 165) * [190, 36, 101]
    rng = np.random.default_rng(song.seed)
    sky[rng.integers(0, 200, 300), rng.integers(0, 640, 300)] += 90
    foreground = np.zeros_like(sky)
    for i in range(4):
        ridge = np.interp(x, np.arange(0, 661, 20), rng.normal(0, 10, 34))
        mask = y > 235 + i * 20 - abs(x - 320) * 0.25 + ridge
        foreground[mask] = [66 - 17 * i, 16 - 3 * i, 95 - 21 * i]
    sky = sky.astype("uint8")
    mask = foreground[:, :, 0] > 0
    sky[mask] = foreground[mask]
    glow = 0
    bars = np.zeros(48)
    colors = np.linspace([255, 213, 122], [255, 46, 127], 360)
    if song.backdrop:
        from PIL import Image, ImageOps
        from .prism import draw, library

        if poster is None:
            poster = draw(song.backdrop, library())
        sky = np.array(
            ImageOps.fit(poster, (640, 360), method=Image.Resampling.LANCZOS)
        )
        sky[240:] = (sky[240:] * np.linspace(1, 0.32, 120)[:, None, None]).astype(
            "uint8"
        )
    if song.motion:
        from .motion import Motion

        animator = Motion(song.backdrop, song.motion)
    for frame in range(song.seconds * 24):
        start = frame * RATE // 24
        chunk = samples[start : start + 2048].mean(axis=1) / 32768
        fft = abs(np.fft.rfft(chunk * np.hanning(len(chunk)), 2048))
        bars = np.maximum(
            0.84 * bars, np.log1p(fft[np.geomspace(2, 450, 48).astype(int)]) * 9
        )
        glow = max(glow * 0.81, min(1, fft[2:5].max() / 115))
        image = sky.copy()
        if song.backdrop:
            phase = frame / 24 / 60 * song.bpm
            if song.motion:
                image = np.array(animator.frame(phase))
            chorus = section(song, phase) in ("chorus", "drop")
            zoom = round((8 if chorus else 4) * (1 - math.cos(phase * math.pi / 8)))
            if zoom:
                image = np.asarray(
                    Image.fromarray(image[zoom:-zoom, 2 * zoom : -2 * zoom]).resize(
                        (640, 360)
                    )
                ).copy()
            image[:3, : int(640 * (1 - phase % 1))] = [255, 214, 124]
        if not song.backdrop:
            sun = (r < 90 + 6 * glow) & (
                (y < 160) | ((y + frame // 3) % 10 > (y - 160) / 16)
            )
            yy, xx = np.where(sun & ~mask)
            image[yy, xx] = colors[yy]
        for j, h in enumerate(bars):
            col = 178 + 6 * j
            image[306 - int(h) : 308, col : col + 4] = [95 + 3 * j, 230 - 2 * j, 255]
        image[328:330, 176:464] = [63, 43, 92]
        image[328:330, 176 : 176 + round(288 * (frame + 1) / (24 * song.seconds))] = [
            245,
            196,
            144,
        ]
        yield image.tobytes()


def render(song, directory, cancel=None):
    events = score(song)
    audio = compose(song, events, cancel)
    folder = Path(directory).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    name = f"Pulse-{song.style}-{song.seed}-{secrets.token_hex(4)}.{song.output}"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        target = Path(tmp) / name
        from .prism import draw, library
        from .projects import save

        from .quality import audit
        import json

        report = audit(audio, song.seconds, RATE, events)
        project = save(song, target)
        metadata = json.loads(project.read_text(encoding="utf8"))
        metadata["analysis"] = report
        project.write_text(json.dumps(metadata, indent=2), encoding="utf8")
        sequence = target.with_suffix(".mid")
        sequence.write_bytes(midi(song, events))
        if not song.backdrop:
            song = replace(song, backdrop=cover_for(song))
        poster = draw(song.backdrop, library())
        cover = target.with_suffix(".png")
        from PIL.PngImagePlugin import PngInfo

        metadata = PngInfo()
        metadata.add_text(
            "Source", library()["photos"].get(song.backdrop.scene, {}).get("credit", "")
        )
        poster.save(cover, pnginfo=metadata)
        if song.output == "wav":
            import wave

            with wave.open(str(target), "wb") as stream:
                stream.setparams((2, 2, RATE, len(audio), "NONE", "not compressed"))
                stream.writeframes(memoryview(audio).cast("B"))
            for f in (project, sequence, cover):
                f.replace(folder / f.name)
            return target.replace(folder / name)
        encoder = shutil.which("ffmpeg")
        if not encoder:
            from imageio_ffmpeg import get_ffmpeg_exe

            encoder = get_ffmpeg_exe()
        pcm = Path(tmp) / "song.pcm"
        audio.tofile(pcm)
        args = [
            encoder,
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "640x360",
            "-r",
            "24",
            "-i",
            "-",
            "-f",
            "s16le",
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-i",
            str(pcm),
            "-i",
            str(cover),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map",
            "2:v",
            "-c:v:1",
            "copy",
            "-disposition:v:1",
            "attached_pic",
            "-c:v:0",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(target),
        ]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
            try:
                for data in frames(song, audio, poster):
                    if cancel and cancel.is_set():
                        raise InterruptedError("Cancelled")
                    proc.stdin.write(data)
                proc.stdin.close()
                if proc.wait(timeout=30):
                    raise RuntimeError("MP4 encoding failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
        for f in (project, sequence, cover):
            f.replace(folder / f.name)
        return target.replace(folder / name)


def music_turn(message, previous, *, backdrop=None, snapshot=None, cancel=None):
    song = None
    try:
        song = snapshot or parse(message, previous)
        if song is None:
            return None
        if backdrop is not None:
            song = replace(song, backdrop=backdrop)
        if os.getenv("LIA_WAV_ONLY") == "1" and song.motion:
            raise ValueError("Animated video requires desktop FFmpeg.")
        if os.getenv("LIA_WAV_ONLY") == "1":
            song = replace(song, output="wav")
        folder = os.getenv("LIA_MUSIC_DIR") or Path.home() / "Music" / "LIA"
        path = render(song, folder, cancel) if cancel else render(song, folder)
    except InterruptedError:
        return "Render cancelled.", previous
    except ValueError as exc:
        return str(exc), previous
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError):
        if song and song.output == "wav":
            return (
                "Pulse couldn't export WAV. Check NumPy and the Music folder.",
                previous,
            )
        return (
            "Pulse couldn't export the MP4. Check for NumPy, FFmpeg with H.264 and AAC "
            "or imageio-ffmpeg, and a writable Music folder."
        ), previous
    tonality = (
        f" · {song.key.capitalize()} {'minor' if song.dark else 'major'}"
        if song.key
        else ""
    )
    thumbnail = path.with_suffix(".png")
    link = f" · [Cover PNG]({thumbnail.as_uri()})" if thumbnail.exists() else ""
    if path.with_suffix(".mid").exists():
        link += f" · [MIDI]({path.with_suffix('.mid').as_uri()}) · [Project]({path.with_suffix('.json').as_uri()})"
    from .studio_recall import instruments

    vocals = f" · Singer {song.singer.capitalize()}" if song.singer else ""
    return (
        f"Pulse · {song.style} · {song.seconds}s · {song.bpm} BPM{tonality}{vocals} · seed {song.seed}\n"
        f"Layers: {instruments(song)} · {'drums' if song.drums else 'no drums'}\n\n"
        f"[Open {song.output.upper()}]({path.as_uri()}){link}\n\n{path}\n\nTry /music remix faster or /music variation."
    ), song
