"""Pulse score and standard MIDI file export. Times are in seconds."""

from dataclasses import dataclass, replace
import re
import struct
from .instruments import ALIASES

DRUMS = {
    "kick": 36,
    "hat": 42,
    "snare": 38,
    "clap": 39,
    "ride": 51,
    "rim": 37,
    "shaker": 70,
    "crash": 49,
    "tom": 45,
    "pedal": 44,
}
PROGRAM = {
    "lead": 81,
    "pad": 89,
    "bass": 33,
    "singer": 53,
    "piano": 0,
    "guitar": 25,
    "strings": 48,
    "choir": 52,
    "bells": 14,
    "marimba": 12,
    "flute": 73,
    "synth": 80,
}
TRACKS = tuple(PROGRAM) + ("drums", "counter")
PROGRAM.update(
    chip=80,
    upright=32,
    drive=30,
    clean=27,
    steel=26,
    brass=61,
    organ=17,
    reed=66,
    rhodes=4,
    glass=10,
    fm=87,
    saw=82,
    cello=42,
    slap=36,
    sub=38,
    reese=39,
    electricbass=34,
)
SECTIONS = (
    "intro",
    "verse",
    "chorus",
    "bridge",
    "outro",
    "breakdown",
    "instrumental",
    "drop",
)


@dataclass(frozen=True)
class Note:
    start: float
    length: float
    volume: float
    pan: float
    kind: str
    pitch: float
    track: str
    section: str
    lyric: str = ""


def section(song, bar):
    if song.arranger >= 2:
        from .genres import region

        return region(song, bar)
    seconds = bar * 60 / song.bpm
    if song.outro and seconds >= song.seconds - song.outro:
        return "outro"
    duration = song.seconds - song.outro
    if song.form:
        return song.form[
            min(len(song.form) - 1, int(seconds * len(song.form) / duration))
        ]
    if duration * song.bpm < 60 * 28:
        return "verse"
    progress = seconds / duration
    if bar < 8:
        return "intro"
    if progress > 0.91:
        return "outro"
    if 0.61 <= progress < 0.74:
        return "bridge"
    if 0.27 <= progress < 0.43 or progress >= 0.74:
        return "chorus"
    return "verse"


def revise(q, song):
    q = q.removeprefix("/music remix ").removeprefix("keep the melody but ")
    m = re.fullmatch(
        r"(mute|solo|unmute|unsolo) (?:the )?(" + "|".join(TRACKS) + ")", q
    )
    if m:
        if m[1].endswith("solo"):
            return replace(song, solo=m[2] if m[1] == "solo" else "")
        muted = set(song.muted)
        if m[1] == "mute":
            muted.add(m[2])
        else:
            muted.discard(m[2])
        return replace(song, muted=tuple(sorted(muted)))
    if q in ("replace the drums", "replace drums", "regenerate the drums"):
        return replace(song, drums=True, kit=song.kit + 1)
    if q in (
        "make the chorus more emotional",
        "enhance the chorus",
        "boost the chorus",
    ):
        return replace(song, lift=True)
    m = re.fullmatch(
        r"regenerate (?:the )?(intro|verse|chorus|bridge|outro|instrumental|breakdown|drop)",
        q,
    )
    if m:
        versions = dict(song.versions)
        versions[m[1]] = versions.get(m[1], 0) + 1
        return replace(song, versions=tuple(versions.items()))
    m = re.fullmatch(r"add (?:a |an )?(\d+)[ -](?:second|seconds) outro", q)
    if m and int(m[1]) > 0:
        return replace(
            song, seconds=song.seconds + int(m[1]), outro=song.outro + int(m[1])
        )
    m = re.fullmatch(
        r"(?:replace|change|swap) (?:the )?(\w+) (?:to|with|for) (?:a |the )?(\w+)", q
    )
    if m and m[1] in TRACKS:
        new = {"synthesizer": "synth"}.get(m[2], m[2])
        if new not in (*ALIASES, "synth") or m[1] == "drums":
            raise ValueError(
                "Choose piano, guitar, synth, marimba, bells, flute, strings or choir."
            )
        return replace(song, swaps=tuple({**dict(song.swaps), m[1]: new}.items()))
    m = re.fullmatch(
        r"(?:set )?(delay|reverb|compression|treble) (?:to )?(\d{1,3})%?", q
    )
    if m:
        if int(m[2]) > 100:
            raise ValueError("Use 0–100 percent.")
        return replace(song, **{m[1]: int(m[2])})
    m = re.fullmatch(
        r"(?:set )?("
        + "|".join(TRACKS)
        + ") (?:in (?:the )?)?("
        + "|".join(SECTIONS)
        + r") (?:to )?(\d{1,3})%",
        q,
    )
    if m:
        if int(m[3]) > 200:
            raise ValueError("Use 0–200 percent.")
        gains = [g for g in song.gains if g[:2] != (m[1], m[2])]
        return replace(song, gains=tuple(gains + [(m[1], m[2], int(m[3]))]))
    if q == "reset mix":
        return replace(
            song,
            gains=(),
            levels=(),
            width=100,
            solo="",
            muted=(),
            swaps=(),
            delay=50,
            reverb=50,
            compression=50,
            treble=50,
        )
    m = re.fullmatch(r"set note (\d+) to (\d+)", q)
    if m:
        if not 0 <= int(m[2]) <= 127:
            raise ValueError("MIDI pitch must be 0–127.")
        return replace(
            song, notes=tuple({**dict(song.notes), int(m[1]): int(m[2])}.items())
        )


def vlq(value):
    out = [value & 127]
    while value > 127:
        value >>= 7
        out.append(128 | (value & 127))
    return bytes(reversed(out))


def midi(song, events):
    def chunk(tag, data):
        return tag + struct.pack(">I", len(data)) + data

    tempo = round(60000000 / song.bpm)
    from .genres import GENRES

    meter = GENRES[song.style].meter if song.arranger >= 2 else 4
    tracks = [
        chunk(
            b"MTrk",
            b"\x00\xff\x51\x03"
            + tempo.to_bytes(3, "big")
            + bytes((0, 255, 88, 4, meter, 2, 24, 8))
            + vlq(round(song.seconds * 480 * song.bpm / 60))
            + b"\xff\x2f\x00",
        )
    ]
    for j, name in enumerate(TRACKS):
        notes = [e for e in events if e.track == name]
        if not notes:
            continue
        ch = 9 if name == "drums" else j + (j >= 9)
        data = bytearray([0, 255, 3, len(name)]) + name.encode()
        if ch != 9:
            data.extend([0, 192 + ch, PROGRAM[notes[0].kind]])
        timed = []
        for e in notes:
            start = round(e.start * 480 * song.bpm / 60)
            end = max(
                start + 1,
                round(min(song.seconds, e.start + e.length) * 480 * song.bpm / 60),
            )
            pitch = DRUMS.get(e.kind, round(e.pitch))
            timed.extend(
                [
                    (start, 144 + ch, pitch, min(127, max(1, round(e.volume * 360)))),
                    (end, 128 + ch, pitch, 0),
                ]
            )
        last = 0
        for tick, *message in sorted(timed):
            data += vlq(tick - last) + bytes(message)
            last = tick
        tracks.append(chunk(b"MTrk", data + b"\x00\xff\x2f\x00"))
    return chunk(b"MThd", struct.pack(">HHH", 1, len(tracks), 480)) + b"".join(tracks)


def smooth(events):
    """Opt-in accompaniment revoicing. Protect lead, bass, drums and singer."""
    from .projects import choose

    result = list(events)
    active = []
    protected = {"lead", "singer", "bass", "drums"}
    melody = sorted(
        [n for n in events if n.track in protected - {"drums"}], key=lambda n: n.start
    )
    cursor = 0
    for i, n in sorted(enumerate(events), key=lambda x: x[1].start):
        if n.track in protected:
            continue
        while cursor < len(melody) and melody[cursor].start < n.start + n.length:
            active.append(melody[cursor])
            cursor += 1
        active = [e for e in active if e.start + e.length > n.start + 0.08]
        overlapping = [e for e in active if e.start < n.start + n.length - 0.08]

        def collision(pitch):
            return sum(abs(round(pitch) - round(e.pitch)) == 1 for e in overlapping)

        candidates = [
            n.pitch + offset for offset in (0, -12, 12) if 30 <= n.pitch + offset <= 96
        ]
        if candidates:
            pitch = choose(
                candidates, lambda value: (collision(value), abs(value - n.pitch))
            )
            result[i] = replace(n, pitch=pitch)
        active.append(result[i])
    return result
