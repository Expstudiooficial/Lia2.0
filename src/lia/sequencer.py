"""Desktop interchange for Pulse. Optional mido and FluidSynth are lazy imports."""

from collections import defaultdict, deque
from dataclasses import replace
from pathlib import Path
import math
import wave
from .music import Song, RATE, score, compose
from .score import DRUMS, PROGRAM, TRACKS, Note, midi, section


def read_midi(path):
    """Preserve note timing through tempo changes, resolving overlapping keys FIFO."""
    import mido

    if Path(path).stat().st_size > 2_000_000:
        raise ValueError("MIDI exceeds 2 MB")
    file = mido.MidiFile(path)
    if file.type == 2 or file.ticks_per_beat <= 0:
        raise ValueError("Use MIDI format 0 or 1 with a beat timebase")
    program = [0] * 16
    active = defaultdict(deque)
    played = []
    now = 0.0
    bpm = 120
    named = {}
    for tr in file.tracks:
        if tr.name in TRACKS:
            for msg in tr:
                if msg.type == "note_on":
                    named[msg.channel] = tr.name
    for msg in file:
        now += msg.time
        if now > 300.01:
            raise ValueError("Pulse supports five minutes")
        if msg.type == "set_tempo" and msg.tempo <= 0:
            raise ValueError("Invalid tempo")
        if msg.type == "set_tempo" and now == 0:
            bpm = round(mido.tempo2bpm(msg.tempo))
        if msg.type == "program_change":
            program[msg.channel] = msg.program
        if msg.type not in ("note_on", "note_off"):
            continue
        queue = active[msg.channel, msg.note]
        if msg.type == "note_on" and msg.velocity:
            queue.append((now, msg.velocity, program[msg.channel]))
        elif queue:
            start, velocity, patch = queue.popleft()
            if now <= start:
                continue
            if msg.channel == 9:
                kind = {35: "kick", 40: "snare",**{v:k for k,v in DRUMS.items()}}.get(
                    msg.note, "hat"
                )
                track = "drums"
            else:
                kind = next((k for k, v in PROGRAM.items() if v == patch), "piano")
                if kind == "singer":
                    kind = "choir"
                track = named.get(msg.channel, kind if kind in TRACKS else "lead")
                if track == "drums":
                    track = kind
            played.append(
                Note(
                    start,
                    now - start,
                    velocity / 360,
                    0,
                    kind,
                    msg.note,
                    track,
                    "verse",
                )
            )
            if len(played) > 12000:
                raise ValueError("Over 12,000 notes")
    if not played or any(active.values()):
        raise ValueError("Empty MIDI or unmatched notes")
    if sum(e.length for e in played) > 6000:
        raise ValueError("Excessive polyphony")
    seconds = max(1, min(300, math.ceil(now - 0.001)))
    song = Song("synthwave", seconds, min(180, max(60, bpm)), 0, output="wav")
    notes = [
        replace(n, section=section(song, int(n.start * bpm / 240) * 4))
        for n in played
        if n.start < seconds
    ]
    return song, sorted(notes, key=lambda e: e.start)


def edit(events, track=None, *, shift=0, offset=0, gain=1.0, kind=None, remove=False):
    """Apply a non-destructive edit to one track or the entire score."""
    if track is not None and not any(e.track == track for e in events):
        raise ValueError("Unknown track")
    if kind is not None and kind not in set(PROGRAM) - {"singer"}:
        raise ValueError("Choose a pitched instrument")
    if not 0 <= gain <= 4 or not math.isfinite(offset):
        raise ValueError("Invalid gain or offset")
    result = []
    for n in events:
        if track and n.track != track:
            result.append(n)
            continue
        if remove or gain == 0:
            continue
        pitch = n.pitch + (shift if n.kind not in DRUMS else 0)
        if not 0 <= pitch <= 127 or n.start + offset < 0:
            raise ValueError("Event outside MIDI range")
        result.append(
            replace(
                n,
                pitch=pitch,
                start=n.start + offset,
                volume=n.volume * gain,
                kind=kind if kind and n.kind not in DRUMS else n.kind,
            )
        )
    if not result:
        raise ValueError("No notes left")
    return result


def soundfont(song, events, bank):
    """Stereo offline sample playback, using only an explicitly chosen local bank."""
    import fluidsynth
    import numpy as np

    synth = fluidsynth.Synth(samplerate=float(RATE), gain=0.43)
    try:
        sf = synth.sfload(str(Path(bank).resolve()))
        if sf < 0:
            raise ValueError("Cannot load this soundfont")
        final = song.seconds * RATE
        actions = []
        for j, track in enumerate(TRACKS):
            notes = [e for e in events if e.track == track]
            if not notes:
                continue
            channel = 9 if track == "drums" else j + (j >= 9)
            program = 0 if channel == 9 else PROGRAM[notes[0].kind]
            if (
                synth.program_select(channel, sf, 128 if channel == 9 else 0, program)
                < 0
            ):
                raise ValueError("Missing preset in bank")
            for n in notes:
                key = DRUMS.get(n.kind, round(n.pitch))
                actions.extend(
                    [
                        (
                            round(n.start * RATE),
                            1,
                            channel,
                            key,
                            min(127, max(1, round(n.volume * 360))),
                        ),
                        (round((n.start + n.length) * RATE), 0, channel, key, 0),
                    ]
                )
        data = np.empty((final, 2), dtype=np.int16)
        previous = 0
        for frame, on, ch, key, vel in sorted(actions) + [(final, 0, 0, 0, 0)]:
            stop = min(frame, final)
            if stop > previous:
                data[previous:stop] = synth.get_samples(stop - previous).reshape(-1, 2)
                previous = stop
            if stop >= final:
                break
            if on:
                synth.noteon(ch, key, vel)
            else:
                synth.noteoff(ch, key)
        data[-2205:] = (data[-2205:] * np.linspace(1, 0, 2205)[:, None]).astype("int16")
        return data
    finally:
        synth.delete()


def main():
    import argparse
    from .projects import load
    from .quality import audit

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--track")
    parser.add_argument("--shift", type=int, default=0)
    parser.add_argument("--offset", type=float, default=0)
    parser.add_argument("--gain", type=float, default=1.0)
    parser.add_argument("--instrument")
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--soundfont", type=Path)
    args = parser.parse_args()
    if args.source.suffix.lower() in (".mid", ".midi"):
        song, events = read_midi(args.source)
    else:
        song = load(args.source)
        if not isinstance(song, Song):
            parser.error("Use a Pulse project or MIDI file")
        events = score(song)
    events = edit(
        events,
        args.track,
        shift=args.shift,
        offset=args.offset,
        gain=args.gain,
        kind=args.instrument,
        remove=args.remove,
    )
    if max(x.start for x in events) >= song.seconds:
        parser.error("Offset places notes outside the song")
    audio = (
        soundfont(song, events, args.soundfont)
        if args.soundfont
        else compose(song, events)
    )
    print(audit(audio, song.seconds, RATE, events))
    args.folder.mkdir(parents=True, exist_ok=False)
    (args.folder / "score.mid").write_bytes(midi(song, events))
    with wave.open(str(args.folder / "mix.wav"), "wb") as stream:
        stream.setparams((2, 2, RATE, len(audio), "NONE", "not compressed"))
        stream.writeframes(memoryview(audio).cast("B"))


if __name__ == "__main__":
    main()
