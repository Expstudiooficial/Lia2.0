"""Instrument voices and arrangement for Pulse. Degrees refer to the current scale."""
import re

ALIASES = {
    "piano": "pianos?|keys",
    "guitar": "guitars?",
    "strings": "strings|violins?|cellos?",
    "flute": "flutes?",
    "bells": "bells?|chimes",
    "marimba": "marimbas?",
    "choir": "choir|voices?|vocals?|singing",
}
INSTRUMENT = "|".join(ALIASES.values())
EDIT = rf"(?:please )?(?:add|remove|drop|mix in|bring back) (?:a |the |some )?(?:{INSTRUMENT}|drums)(?:(?:,? and |, )(?:{INSTRUMENT}|drums))*"


def layers(q, previous, drums):
    selected = set(previous)
    remove = False
    for m in re.finditer(rf"\b(no|without|remove|drop|with|add|plus|bring back|mix in|drums|{INSTRUMENT})\b", q):
        word = m[0]
        name = next((k for k, pattern in ALIASES.items() if re.fullmatch(pattern, word)), None)
        if word == "drums":
            drums = not remove
        elif name:
            if remove:
                selected.discard(name)
            else:
                selected.add(name)
        else:
            remove = word in ("no", "without", "remove", "drop")
    return tuple(k for k in ALIASES if k in selected), drums


def timbre(kind, t, p, frequency, duration):
    import numpy as np
    if kind == "piano":
        # Stretched partials, detuned unison and a fast hammer transient.
        x = .48*np.sin(p) + .28*np.sin(p*1.0019)
        for h in range(2, 8):
            x += .8/h*np.sin(p*h*(1+.00013*h*h))*np.exp(-h*t)
        # Quieter sympathetic resonance under the struck note.
        return x*np.exp(-1.6*t) + .07*np.sin(p*.998)*np.exp(-.72*t)
    if kind == "guitar":
        # Pick position suppresses individual harmonics. High partials decay first.
        x = np.zeros_like(t)
        for h in range(1, 11):
            x += np.sin(.23*np.pi*h)/h*np.sin(p*h)*np.exp(-(2+.47*h)*t)
        body = .09*np.sin(2*np.pi*104*t)+.06*np.sin(2*np.pi*208*t)
        return x + body*np.exp(-12*t) + .06*np.sin(2.003*p)*np.exp(-1.7*t)
    if kind == "marimba":
        # Tuned bar modes with a short mallet attack and a resonant fundamental.
        return (np.sin(p)*np.exp(-5*t) + .36*np.sin(4*p)*np.exp(-16*t)
                + .12*np.sin(9.2*p)*np.exp(-38*t))
    if kind == "bells":
        return (np.sin(p)+.42*np.sin(2.71*p)*np.exp(-4*t)+.18*np.sin(5.43*p))*np.exp(-2*t)
    vibrato = p + .004*frequency/5.3*np.sin(2*np.pi*5.3*t)*np.minimum(1,t*5)
    envelope = np.sin(np.pi*t/duration)**.65
    if kind == "flute":
        return (np.sin(vibrato)+.17*np.sin(2*vibrato))*envelope
    if kind == "strings":
        return sum((np.sin(vibrato*h)+np.sin(p*1.005*h))*(.48/h)
                   for h in range(1,7))*envelope
    # Voiced vowel, moving from rounded "oo" into open "ah".
    x = np.zeros_like(t)
    blend = np.minimum(1,t/duration*1.8)
    for h in range(1, min(22, int(4000/frequency)+1)):
        f = h*frequency
        oo = np.exp(-((f-360)/160)**2)+.55*np.exp(-((f-850)/210)**2)
        ah = np.exp(-((f-780)/200)**2)+.65*np.exp(-((f-1210)/185)**2)
        level = (.35/h + ((1-blend)*oo+blend*ah)+.18*np.exp(-((f-2650)/260)**2))
        x += level*np.sin(vibrato*h)
    return np.tanh(.75*x)*envelope


def arrange(parts, voice, bar, d, beat, end, motif):
    def play(kind, offset, length, volume, pan, degree):
        if bar+offset < end:
            voice((bar+offset)*beat, length*beat, volume, pan, kind, d+degree)

    for part in parts:
        if part == "piano":
            pattern = ((0,4,7,9,4,2,7,4), (0,7,4,9,7,4,2,4),
                       (0,2,4,7,9,7,4,2), (0,4,9,7,4,2,0,4))[(bar//4)%4]
            for j, degree in enumerate(pattern):
                if j == 7 and bar%16 == 12:
                    continue
                play(part, j/2, 1.65, .21 if j%2 == 0 else .15, -.22, degree)
        elif part == "marimba":
            for j, offset in enumerate((0,.75,1.5,2.25,2.75,3.5)):
                degree = (0,4,7,9,7,4)[j if bar%8==0 else 5-j]
                play(part, offset, .95, .25 if j%3==0 else .18, .24*(-1)**j, degree)
        elif part == "guitar":
            rhythm = (0,1.5,2.5,3.5) if bar%8 == 0 else (0,1,2.5)
            for start in rhythm:
                up = start%1 != 0
                for i, degree in enumerate((9,7,4) if up else (0,4,7,9)):
                    play(part, start+.014*i/beat, .92 if up else 1.7,
                         .125 if up else .17, .37, degree)
        elif part in ("strings","choir"):
            for i, degree in enumerate((0,2,4)):
                play(part, .012*i, 4.1, .14 if part == "strings" else .23, .42*(i-1), degree)
        else:
            for j, offset in enumerate((0,1.5,2.5)):
                play(part, offset, 1.55, .15, -.3, 7+motif[(bar+j)%8])
