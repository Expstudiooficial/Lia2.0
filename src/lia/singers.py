"""Small formant synthesizer for monophonic, pitched syllables."""
from .speech import SPEAKERS
import random
import re

FEMALE = "ada belle cora dawn eve faye gia hana iris jade kira luna maya nova opal pia rose sky".split()
MALE = "ash ben cole dane eli finn gray hugo ivan jules kai leo max nico orion pax rio sol".split()
VOICES = FEMALE + MALE
MENU = ("Choose a synthetic singer with /music lofi singer luna, or say 'use a male voice'. "
        "These voices sing syllables. Try /music house singer kai sing la na oh.\n\n"
        "Female: "+", ".join(FEMALE)+"\n\nMale: "+", ".join(MALE))
MENU += "\n\nKokoro · /music folk singer af_heart sing follow the river home\n"+", ".join(SPEAKERS)
VOWELS = {"ah":(780,1150,2650),"oh":(490,860,2480),"oo":(345,760,2200),
          "ee":(310,2150,2900),"eh":(550,1770,2550),"ahh":(740,1200,2600)}
SYLLABLES = {"la":"ah","na":"ah","ma":"ah","do":"oo","da":"ah","lo":"oh",
             "lu":"oo","mi":"ee","me":"ee","no":"oh","hey":"eh","ha":"ah",
             "ya":"ah","ooh":"oo",**{k:k for k in VOWELS}}


# One note per word. The first and last formants describe a vowel glide.
WORDS = {
    "we":("oo","ee"), "go":("oh","oo"), "home":("oh","oo"),
    "stay":("eh","ee"), "with":("oo","ee"), "you":("ee","oo"),
    "my":("ah","ee"), "sky":("ah","ee"), "fly":("ah","ee"),
    "high":("ah","ee"), "so":("oh","oo"), "free":("ee","ee"),
    "love":("ah","ah"), "the":("eh","ah"), "moon":("oo","oo"),
    "light":("ah","ee"), "night":("ah","ee"), "dream":("ee","ee"),
    "rise":("ah","ee"), "shine":("ah","ee"), "blue":("oo","oo"),
    "i":("ah","ee"), "see":("ee","ee"), "be":("ee","ee")
}


def select(q,style,seed,previous,syllables):
    line = re.search(r"\b(?:sing|lyrics) (.+)$",q)
    if line:
        q=q[:line.start()].strip()
    if re.search(r"\b(?:instrumental|no vocals?|without vocals?|remove (?:the )?singer)\b",q):
        return "",()
    requested=re.search(r"\b(?:kokoro|singer|voice) (?:named )?([a-z]{2}_[a-z]+)\b",q)
    if requested and requested[1] not in SPEAKERS:raise ValueError(MENU)
    kokoro=requested[1] if requested else "af_heart" if re.search(r"\bkokoro\b",q) else previous if previous in SPEAKERS and line else ""
    if kokoro:
        lyrics=tuple(re.findall(r"[a-z]+(?:'[a-z]+)?",line[1])) if line else syllables
        if line and (not 1<=len(lyrics)<=32 or any(len(w)>24 for w in lyrics) or re.search(r"[^a-z ,.!?'\"-]",line[1])):
            raise ValueError("Use up to 32 short English words after sing.")
        return kokoro,lyrics or ("we","rise","above","the","clouds")
    if previous in SPEAKERS and re.search(r"\b(?:voice|singer|vocals?)\b",q):
        syllables=()
    if line:
        syllables = tuple(line[1].replace("-"," ").replace(","," ").strip('"').split())
        if not 1<=len(syllables)<=32 or not all(s in SYLLABLES or s in WORDS for s in syllables):
            raise ValueError("Use up to 32 syllables at the end of the prompt: "+", ".join([*SYLLABLES,*WORDS]))
    named = re.search(r"\b(?:voice|singer) (?:named )?([a-z]+)\b",q)
    before = re.search(r"\b("+"|".join(VOICES)+r")(?:'s)? (?:voice|vocals)\b",q)
    if before:
        return before[1],syllables
    if named and named[1] in VOICES:
        return named[1],syllables
    if named and named[1] not in ("auto","male","female","sing","with","in","for","seed","wav","mp4","about","at","and"):
        raise ValueError(MENU)
    gender = re.search(r"\b(male|female)\b",q)
    if gender or re.search(r"\b(?:singer|vocals?|singing|voice)\b",q) or (line and not previous):
        pool = (FEMALE if gender[1]=="female" else MALE) if gender else VOICES
        # Favour lighter registers for dance and lower ones for slower tracks.
        target = {"bossa":2,"reggae":2,"cinematic":1,"house":4,"ambient":1,"lofi":2,"trap":0,"synthwave":3,"jazz":2,"classical":1,"folk":2,"arcade":4,"pop":3,"metal":0,"rock":3,"soul":1,"dnb":4}.get(style,2)
        choices = [name for name in pool if abs(VOICES.index(name)%6-target)<=1]
        return random.Random(seed+39).choice(choices),syllables
    return previous,syllables


def sing(name, syllable, t, hz, duration, gesture=None):
    import numpy as np
    if name in SPEAKERS:
        from .pitched_voice import pitched
        return pitched(name,syllable,t,hz,duration,gesture)
    i = VOICES.index(name)
    register = i%6
    family = (i%18)//6
    shift = (.90 if name in MALE else 1.08)+register*.028
    # Fold pitches by octaves into each singer's range.
    low = (89 if name in MALE else 165)*2**(register/12)
    while hz<low:
        hz *= 2
    while hz>=low*2:
        hz /= 2
    vibrato = np.sin(2*np.pi*(4.4+.22*register+.13*family)*t)*np.minimum(1,t*4)
    phase = 2*np.pi*hz*(t-.0023*(1-np.exp(-34*t))) + hz*(.0011+.00044*family)*vibrato
    if gesture is not None:
        phase = gesture.phase(t,hz,duration)
    word = WORDS.get(syllable)
    vowel = VOWELS[word[0] if word else SYLLABLES[syllable]]
    glide = np.clip((t/duration-.42)*2.6,0,1) if word else 0
    final = VOWELS[word[1]] if word else vowel
    start = {"l":(380,1300,2600),"n":(240,1500,2300),"m":(230,1100,2150),
             "d":(320,1900,2600),"y":VOWELS["ee"]}.get(syllable[0],vowel)
    blend = np.minimum(1,t/(.055+.013*family))
    result = np.zeros_like(t)
    for h in range(1,min(45,int(4800/hz)+1)):
        f = h*hz
        def weight(bands):
            return sum(g*np.exp(-((f-b*shift)/width)**2)
                       for b,g,width in zip(bands,(1,.6,.26+.1*family),(140,175,240)))
        sustained = weight(vowel)
        if word:
            sustained = sustained + glide*(weight(final)-sustained)
        amp = .2/h + ((1-blend)*weight(start)+blend*sustained)/h**(.2+.17*family)
        result += amp*np.sin(h*phase)
    envelope = np.minimum(1,t*30)*np.minimum(1,(duration-t)*10)
    if word:
        if syllable.endswith(("m","n")):
            nasal = np.clip((t/duration-.75)*5,0,1)
            result = result*(1-nasal)+.42*nasal*np.sin(phase)
        if syllable.startswith(("s","f","h","th")):
            hiss = np.random.default_rng(i).standard_normal(len(t))
            onset = np.clip((.09-t)*22,0,1)
            result = result*(1-onset)+.15*onset*np.diff(hiss,prepend=0)
        if syllable.startswith(("b","g","d")):
            result *= np.minimum(1,t*75)
    if gesture is not None:
        envelope *= gesture.gain(t,duration)
    return np.tanh(result)*envelope
