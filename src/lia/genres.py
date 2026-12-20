"""Pulse orchestra definitions. Position symbols are sixteenth-note ticks in hex.

The grammar describes harmonic rhythm, meter, voicing, ensemble, feel and
independent player patterns. Pieces are developed from a song-specific motif.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Idiom:
    bpm: int
    meter: int
    changes: tuple
    voicing: str
    lead: str
    comp: str
    bass: str
    gesture: str
    chords: tuple
    low: tuple
    phrase: tuple
    kick: tuple
    snare: tuple
    cymbal: tuple
    feel: float
    room: int
    form: str


def _ticks(s):
    return tuple(int(c, 16) for c in s if c != "-")


def band(
    bpm,
    harmony,
    chords,
    instruments,
    gesture,
    keys,
    bass,
    melody,
    kit,
    swing=0,
    room=25,
    form="IVCVCBCO",
    meter=4,
):
    progressions = tuple(tuple(int(n) for n in cycle) for cycle in harmony.split("/"))
    inst = instruments.split()
    patterns = tuple(map(_ticks, (keys, bass, melody, *kit.split("/"))))
    if any(n >= meter * 4 for pattern in patterns for n in pattern):
        raise ValueError("Beat outside measure")
    return Idiom(
        bpm, meter, progressions, chords, *inst, gesture, *patterns, swing, room, form
    )


GENRES = {
    # Guitar-led, verse/chorus and small ensembles.
    "pop": band(
        112,
        "0453/5304/3054",
        "add9",
        "piano clean electricbass",
        "strum",
        "06a",
        "068a",
        "0368be",
        "068a/4c/02468ace",
        0.012,
        29,
    ),
    "rock": band(
        121,
        "0634/0363/5304",
        "power",
        "drive drive electricbass",
        "strum",
        "0368ace",
        "02468ace",
        "048ae",
        "068b/4c/02468ace",
        0.004,
        18,
        "IVCVCSCO",
    ),
    "metal": band(
        162,
        "0065/0563/0326",
        "power",
        "drive drive electricbass",
        "chug",
        "01246789acde",
        "01246789acde",
        "02679ce",
        "0123689abcde/48c/02468ace",
        0,
        12,
        "IRVRVCBSRO",
    ),
    "folk": band(
        86,
        "0340/0534/3204",
        "open",
        "flute guitar upright",
        "pick",
        "02468a",
        "06",
        "02479",
        "06/8/02468a",
        0.031,
        34,
        "IVVCSVCO",
        3,
    ),
    "acoustic": band(
        94,
        "0523/3400/0534",
        "add9",
        "guitar guitar upright",
        "pick",
        "023689ac",
        "08a",
        "036ac",
        "08/4c/026ace",
        0.026,
        32,
        "IVCVCBO",
    ),
    "country": band(
        109,
        "0030/0304/4500",
        "open",
        "steel guitar upright",
        "boom",
        "48c",
        "08",
        "0247ace",
        "08/4c/02468ace",
        0.073,
        20,
        "IVCVCVSO",
    ),
    "blues": band(
        84,
        "000033004300/030033004304",
        "dominant",
        "drive organ electricbass",
        "comp",
        "047ac",
        "048c",
        "037acd",
        "08a/4c/03478bcf",
        0.126,
        24,
        "VSVSVO",
    ),
    "funk": band(
        106,
        "0030/0603/0034",
        "ninth",
        "brass clean slap",
        "chop",
        "1369be",
        "03689bdf",
        "0369ad",
        "039a/4c/01245689acde",
        0.038,
        10,
        "IRVRVBSRO",
    ),
    "soul": band(
        76,
        "0314/2510/3140",
        "seventh",
        "reed rhodes electricbass",
        "comp",
        "05ab",
        "069c",
        "0378bd",
        "06a/4c/02468ace",
        0.087,
        39,
        "IVCVCBCO",
    ),
    "jazz": band(
        128,
        "1400/2514/6034",
        "ninth",
        "reed piano upright",
        "comp",
        "36a",
        "048c",
        "0369ce",
        "08/4c/0478cf",
        0.142,
        41,
        "IVSSVBO",
    ),
    "bossa": band(
        104,
        "1405/6251/1430",
        "seventh",
        "flute guitar upright",
        "comp",
        "036ab",
        "068e",
        "0368bd",
        "068e/36b/02468ace",
        0.016,
        24,
        "IVSVCO",
    ),
    "reggae": band(
        78,
        "0343/0453/5304",
        "seventh",
        "organ clean electricbass",
        "chop",
        "26ae",
        "267ae",
        "269e",
        "8/8/02468ace",
        0.049,
        27,
        "IVCRVCSCO",
    ),
    "ska": band(
        146,
        "0340/0404/0534",
        "triad",
        "brass clean upright",
        "chop",
        "26ae",
        "048c",
        "02468ae",
        "08/4c/246ace",
        0.015,
        17,
        "IRVCRVCO",
    ),
    # Acoustic, chamber and score writing. Multiple actual bar lengths.
    "classical": band(
        76,
        "0434/0514/0254",
        "triad",
        "strings piano cello",
        "alberti",
        "02468ace",
        "08",
        "02468ac",
        "0/8/048c",
        0,
        53,
        "IVSBVSO",
    ),
    "orchestral": band(
        92,
        "0534/0324/3540",
        "open",
        "brass strings cello",
        "tremolo",
        "02468ace",
        "048c",
        "047ac",
        "08/ce/48c",
        0,
        61,
        "IVRBCSCO",
    ),
    "cinematic": band(
        84,
        "0526/0364/6203",
        "suspended",
        "strings pad cello",
        "swell",
        "08",
        "06ac",
        "08bc",
        "06ac/c/08e",
        0,
        71,
        "IVBDRCO",
    ),
    "waltz": band(
        148,
        "0340/2504/0514",
        "seventh",
        "reed piano upright",
        "boom",
        "48",
        "0",
        "02468a",
        "0/48/02468a",
        0.032,
        42,
        "IVSVBO",
        3,
    ),
    "chamber": band(
        94,
        "0214/0340/5234",
        "triad",
        "flute strings cello",
        "legato",
        "06",
        "048",
        "0358a",
        "0/8/048",
        0.005,
        44,
        "IVBVSO",
        3,
    ),
    "ambient": band(
        72,
        "0003/0253/0055",
        "suspended",
        "bells pad strings",
        "swell",
        "0",
        "0",
        "06c",
        "0/-/8",
        0.007,
        86,
        "IVDSO",
    ),
    "experimental": band(
        99,
        "0613/0246/0351",
        "quartal",
        "glass fm upright",
        "scatter",
        "057af",
        "039d",
        "01579cf",
        "07d/5a/1369ce",
        0.027,
        56,
        "ISRDBSO",
    ),
    # Beat and dance forms.
    "electronic": band(
        122,
        "0245/0534/3006",
        "suspended",
        "fm synth sub",
        "gate",
        "0369ce",
        "0368be",
        "0269be",
        "048a/4c/0268ae",
        0,
        31,
        "IVRBDRRO",
    ),
    "synthwave": band(
        108,
        "0526/0354/6302",
        "add9",
        "saw pad electricbass",
        "swell",
        "08",
        "02468ace",
        "0468be",
        "048c/4c/0268ae",
        0.007,
        52,
        "IVCVCBSCO",
    ),
    "lofi": band(
        82,
        "1405/3210/0251",
        "ninth",
        "piano rhodes upright",
        "comp",
        "0a",
        "068",
        "0369c",
        "079/4c/0268ade",
        0.093,
        35,
        "IVDVSVO",
    ),
    "hiphop": band(
        94,
        "0003/0623/5300",
        "seventh",
        "fm rhodes sub",
        "chop",
        "036b",
        "039ae",
        "036ae",
        "037a/4c/024689ce",
        0.099,
        21,
        "IVCVSCO",
    ),
    "trap": band(
        144,
        "0060/0506/0320",
        "open",
        "bells pad sub",
        "space",
        "0e",
        "03be",
        "06be",
        "037be/8/02468acdef",
        0.022,
        33,
        "IVRDVRBO",
    ),
    "house": band(
        124,
        "0034/5304/0453",
        "seventh",
        "saw piano electricbass",
        "chop",
        "26ae",
        "26ae",
        "0368ae",
        "048c/4c/26ae",
        0.016,
        27,
        "IVCVCBCO",
    ),
    "techno": band(
        136,
        "0000/0060/0030",
        "power",
        "fm synth sub",
        "gate",
        "037ab",
        "2379bef",
        "03589bf",
        "048c/c/026aef",
        0,
        22,
        "IRDRBRSO",
    ),
    "dnb": band(
        174,
        "0623/0526/0054",
        "suspended",
        "saw pad reese",
        "space",
        "0a",
        "036ad",
        "0278de",
        "0a/4c/0246789ace",
        0.008,
        28,
        "IVRDRBRO",
    ),
    "trance": band(
        138,
        "5304/0345/5034",
        "add9",
        "saw synth sub",
        "pick",
        "02468ace",
        "26ae",
        "02468ace",
        "048c/4c/0268ae",
        0,
        60,
        "IVRBDRSO",
    ),
    "disco": band(
        116,
        "1403/0254/0354",
        "seventh",
        "strings clean slap",
        "chop",
        "26ae",
        "02468ace",
        "0368ace",
        "048c/4c/02468ace",
        0.03,
        24,
        "IVCVCSCO",
    ),
    "garage": band(
        131,
        "0251/1405/2360",
        "ninth",
        "organ rhodes sub",
        "comp",
        "26bd",
        "036ad",
        "1357ad",
        "069e/4c/2367abef",
        0.108,
        19,
        "IVRDBVRO",
    ),
    "dubstep": band(
        142,
        "0605/0206/0353",
        "power",
        "fm pad reese",
        "gate",
        "07bc",
        "0378be",
        "078bf",
        "037a/8/2468ae",
        0,
        38,
        "IVRDBRO",
    ),
    "arcade": band(
        152,
        "0425/0364/5304",
        "triad",
        "chip chip chip",
        "alberti",
        "02468ace",
        "048c",
        "024678ace",
        "08a/4c/02468ace",
        0,
        5,
        "IVCSVCO",
    ),
    "afrobeat": band(
        103,
        "0036/0363/0356",
        "ninth",
        "brass clean electricbass",
        "chop",
        "269d",
        "0359af",
        "1369be",
        "036ac/4b/03568bde",
        0.047,
        21,
        "IRVSRVCO",
    ),
}
TEMPO = {name: profile.bpm for name, profile in GENRES.items()}
ALIASES = {
    "8bit": "arcade",
    "drum and bass": "dnb",
    "drum n bass": "dnb",
    "drum & bass": "dnb",
    "drum 'n' bass": "dnb",
    "d&b": "dnb",
    "drum-and-bass": "dnb",
    "hip hop": "hiphop",
    "hip-hop": "hiphop",
    "lo-fi": "lofi",
    "lo fi": "lofi",
    "heavy metal": "metal",
    "synth wave": "synthwave",
    "afro beat": "afrobeat",
    "bossa nova": "bossa",
    "rock and roll": "rock",
    "edm": "electronic",
    "8-bit": "arcade",
    "chiptune": "arcade",
    "swing": "jazz",
    "fingerstyle": "acoustic",
}
SILENT_DRUMS = {"ambient", "folk", "classical", "acoustic", "chamber", "waltz"}
PARTS = dict(
    I="intro",
    V="verse",
    C="chorus",
    B="bridge",
    D="breakdown",
    S="instrumental",
    R="drop",
    O="outro",
)


def form(song):
    style = GENRES[song.style]
    if song.form:
        return song.form
    beats = (song.seconds - song.outro) * song.bpm / 60
    bars = beats / style.meter
    if bars < 3:
        return ("verse",)
    if bars < 7:
        return ("verse", "chorus" if "C" in style.form else "instrumental")
    if bars < 13:
        return tuple(
            PARTS[k]
            for k in (
                "IVCO" if "C" in style.form else "IVRO" if "R" in style.form else "IVSO"
            )
        )
    return tuple(PARTS[k] for k in style.form)


def spans(song):
    """Bar-locked section boundaries shared by the composer, timeline and MIDI."""
    names = form(song)
    beats = (song.seconds - song.outro) * song.bpm / 60
    length = GENRES[song.style].meter
    explicit = getattr(song, "spans", ())
    if explicit and len(explicit) == len(names):
        boundaries = [
            sum(explicit[:n]) * beats / sum(explicit) for n in range(len(explicit))
        ]
    elif beats >= length * len(names):
        # Prefer shorter intros and endings to let the theme develop.
        weights = [0.6 if k in ("intro", "outro") else 1.0 for k in names]
        total = int(beats // length)
        free = total - len(names)
        boundaries = [
            length * (n + round(free * sum(weights[:n]) / sum(weights)))
            for n in range(len(names))
        ]
    else:
        boundaries = [i * beats / len(names) for i in range(len(names))]
    result = list(zip(names, boundaries, boundaries[1:] + [beats]))
    if song.outro:
        result.append(("outro", beats, song.seconds * song.bpm / 60))
    return tuple(result)


def region(song, beat):
    return next(
        (name for name, _, end in spans(song) if beat < end), spans(song)[-1][0]
    )
