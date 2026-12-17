"""Seeded rhythm and voicing decisions, measured in sixteenth notes."""
import random


def rhythm(style,seed,bar):
    r = random.Random(seed*397+bar//16)
    kick = r.choice({
        "house": [(0,4,8,12),(0,4,8,11,12),(0,4,7,10,12)],
        "lofi": [(0,7,10),(0,3,9,14),(0,6,8),(0,10,13)],
        "trap": [(0,3,11,14),(0,7,10),(0,5,12,15)],
        "ambient": [(0,), (0,10)],
        "synthwave": [(0,8),(0,6,8,14),(0,4,8,12)]}[style])
    snare = (8,) if style=="trap" else (4,12)
    hat = r.choice([(2,6,10,14), (0,2,5,6,10,13,14), (0,3,6,8,11,14), tuple(range(0,16,2))])
    bass = r.choice([(0,6,9,14),(0,8),(2,6,10,14),(0,3,7,10,13),(0,5,12)])
    if style=="ambient":
        bass = r.choice([(0,), (4,), ()])
    density = r.randint(2,4) if style=="ambient" else r.randint(3,7)
    lead = sorted(r.sample(range(0,16),density))
    if bar%4==3:
        lead = [n for n in lead if n<12]+[12]
        hat += (13,15)
    return kick,snare,hat,bass,lead
