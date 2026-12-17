"""Pulse: a local, seedable instrumental composition model and MP4 renderer."""
from dataclasses import dataclass, replace
import os
from pathlib import Path
import random
import re
import secrets
import shutil
import subprocess
import tempfile

from .prism import Picture
from .instruments import EDIT, arrange, layers, timbre

TEMPO = {"synthwave": 108, "lofi": 82, "house": 124, "ambient": 72, "trap": 144}
HELP = ("Try /music synthwave 20s 110 bpm seed 42. Choose synthwave, lofi, "
        "house, ambient or trap, 1–300 whole seconds (5m max) and 60–180 BPM. "
        "Add piano, guitar, marimba, choir, strings, flute or bells. Use /music remix faster, /music remix no drums or /music variation.")
RATE = 44100
NOTES = {name:i for i,names in enumerate("c c#/db d d#/eb e f f#/gb g g#/ab a a#/bb b".split())
         for name in names.split("/")}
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

    def __post_init__(self):
        if (self.output not in ("mp4","wav") or (self.key and self.key not in NOTES) or self.style not in TEMPO or not 1 <= self.seconds <= 300
                or not 60 <= self.bpm <= 180 or not 0 <= self.seed < 2**32):
            raise ValueError(HELP)


def duration(q, default):
    """Parse a single clock value or whole minutes and seconds."""
    words = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty".split()
    numbers = dict(zip(words, list(range(20))+[20,30,40,50,60]))
    q = re.sub(r"\b("+"|".join(words)+r")(?=[ -](?:min|sec))", lambda m:str(numbers[m[0]]), q)
    if re.search(r"\b(?:hours?|hrs?)\b|[.-]\d|\d+\s*h\b", q):
        raise ValueError(HELP)
    clock = re.findall(r"\b(\d+):(\d\d)\b", q)
    mins = re.findall(r"\b(\d+)[ -]?(?:m|min(?:ute)?s?)(?=\b|\d)", q)
    secs = re.findall(r"(?<!\d)(\d+)[ -]?(?:s|secs?|seconds?)\b", q)
    if ":" in q and not clock or len(clock)+len(mins)>1 or len(secs)>1 or (clock and secs):
        raise ValueError(HELP)
    if clock:
        mins, secs = [clock[0][0]], [clock[0][1]]
    if mins and secs and int(secs[0])>=60:
        raise ValueError(HELP)
    if not mins and not secs:
        if re.search(r"\b(?:minutes?|seconds?|mins?|secs?)\b",q):
            raise ValueError(HELP)
        return default
    return 60*int(mins[0] if mins else 0)+int(secs[0] if secs else 0)


def parse(text, last=None):
    q = re.sub(r"\s+", " ", text.lower().strip().rstrip(".!?")).replace("lo-fi", "lofi")
    export = re.fullmatch(r"(?:export|save)(?: it| the song| the track)? (?:as |to )?(?:a )?(wav|mp4)",q)
    if last and export:
        return replace(last,output=export[1])
    tempo_edit = re.fullmatch(r"(?:set (?:the )?tempo to|make it|change it to) (\d+) bpm",q)
    if last and tempo_edit:
        return replace(last,bpm=int(tempo_edit[1]))
    transpose = re.fullmatch(r"(?:transpose|switch|change|move)(?: it)? to "+KEY,q)
    if last and transpose:
        return replace(last,key=transpose[1],dark=transpose[2]=="minor")
    resize = re.fullmatch(r"(?:make it|extend it to|shorten it to|change (?:it|the duration) to) ((?:\d+[ -]?(?:minutes?|mins?|m|seconds?|secs?|s)(?: and | )?){1,2}|\d+:\d\d)(?: long)?",q)
    if last and resize:
        return replace(last,seconds=duration(resize[1],last.seconds))
    command = re.match(r"^/music(?: |$)", q)
    if command:
        q = q[command.end():]
        if q in ("", "help"):
            raise ValueError(HELP)
    elif not re.fullmatch(
            r"(?:(?:can|could|would) you )?(?:please )?(?:make|generate|compose|create|produce)"
            r"(?: me)?(?: [\w-]+){0,8} (?:music|track|song|instrumental|beat)"
            r"(?: (?:for |at |in |with |please|no |without |\d).*)?", q):
        if not last or not (re.fullmatch(EDIT, q) or re.fullmatch(r"(?:remix it|make it (?:faster|slower|darker|brighter)|remove the drums)", q)):
            return None
    if re.search(r"\b(?:lyrics|words|code|script|playlist|player|app|video game)\b", q):
        if not command and not re.search(r"\b(lyrics|words)\b", q):
            return None
        raise ValueError("Pulse can sing wordless vowels only. " + HELP)
    if not command and re.search(r"\b(?:not|never|don't|how to|that plays|that makes)\b", q):
        return None
    if re.search(r"\b(?:rock|metal|jazz|classical|country|reggae|orchestral)\b", q):
        raise ValueError(HELP)
    edit = bool(re.fullmatch(EDIT, q) or re.match(r"(remix|variation|make it|remove the drums)\b", q))
    if edit and not last:
        raise ValueError("Create a track in this chat first. " + HELP)
    base = last if edit else Song("synthwave", 20, 108, secrets.randbits(32))
    style = next((s for s in TEMPO if re.search(rf"\b{s}\b", q)), base.style)
    def number(pattern, default):
        match = re.search(pattern, q)
        return int(match[1]) if match else default
    tempo = base.bpm if style == base.style else TEMPO[style]
    tempo += 12 if "faster" in q else -12 if "slower" in q else 0
    drums = base.drums if style == base.style else style != "ambient"
    parts, drums = layers(q, base.parts, drums)
    key = re.search(r"\b"+KEY+r"\b",q)
    dark = False if re.search("bright|happy|uplifting", q) else True if "dark" in q else base.dark
    formats = set(re.findall(r"\b(?:wav|mp4)\b",q))
    if len(formats)>1:
        raise ValueError("Choose WAV or MP4 for this export.")
    return Song(style, duration(q, base.seconds),
                number(r"\b(\d+)\s*bpm\b", tempo),
                number(r"\bseed (\d+)", secrets.randbits(32) if q in ("variation", "remix it", "remix") else base.seed),
                drums, key[2]=="minor" if key else dark, parts, key[1] if key else base.key,
                base.backdrop, next(iter(formats),base.output))


def compose(song):
    """Build a stereo arrangement with a returning motif and a closing cadence."""
    import numpy as np
    rng = random.Random(song.seed)
    noise = np.random.default_rng(song.seed)
    beat = 60 / song.bpm
    n = RATE * song.seconds
    mix = np.zeros((n, 2), dtype=np.float32)
    scale = (0, 2, 3, 5, 7, 8, 10) if song.dark else (0, 2, 4, 5, 7, 9, 11)
    root = rng.randrange(45, 52)
    if song.key:
        root = 42 + (NOTES[song.key]-42)%12
    progression = rng.choice([(0, -2, 2, -1), (0, 3, -2, 4), (0, -1, -2, -1)])
    motif = [rng.choice([0, 2, 4, 7]) for _ in range(8)]
    mellow = song.style in ("ambient", "lofi")

    # Keep performance randomness independent of the harmony and drum noise.
    player = random.Random(song.seed ^ 0x317)
    intensity = 1.0

    def voice(start, length, volume, pan, kind, degree=0):
        human = kind in song.parts
        spread = .009 if human else .003
        start = max(0, start + player.triangular(-spread, spread, 0))
        volume *= player.uniform(.85,1.08) * intensity
        if human:
            length *= player.uniform(.93,1.05)
        i = int(start * RATE)
        if i >= n:
            return
        t = np.arange(min(n-i, int(length * RATE))) / RATE
        pitch = root + 12 * (degree // 7) + scale[degree % 7]
        if human:
            pitch += player.uniform(-.035,.035)
        p = 2*np.pi*440*2**((pitch-69)/12)*t
        if kind in song.parts:
            x = timbre(kind, t, p, 440*2**((pitch-69)/12), length)
        elif kind == "kick":
            x = np.sin(2*np.pi*(49*t + 1.65*(1-np.exp(-65*t))))*np.exp(-10*t)
        elif kind in ("hat", "snare"):
            z = noise.standard_normal(len(t)+1)
            x = np.diff(z)*.25*np.exp(-t*48) if kind == "hat" else (
                z[1:]*.36 + .45*np.sin(2*np.pi*188*t))*np.exp(-18*t)
        elif kind == "bass":
            x = np.tanh(1.6*np.sin(p)+.32*np.sin(2*p))*np.exp(-t*1.6)
        elif kind == "pad":
            x = (.55*np.sin(p)+.38*np.sin(p*1.004)+.15*np.sin(2*p))*np.sin(np.pi*t/length)**.7
        else:
            x = np.sin(p + (.65 if mellow else 1.7)*np.sin(2*p)*np.exp(-9*t))*np.exp(-3.7*t)
        x *= volume*np.minimum(1,t*350)*np.clip((length-t)*45,0,1)
        mix[i:i+len(t),0] += x*(1-pan)
        mix[i:i+len(t),1] += x*(1+pan)

    beats = song.seconds / beat
    end = max(1, int(beats)-2)
    for bar in range(0, end, 4):
        # Eight-bar phrases with contrasting bridges and a quieter final cadence.
        phrase, pos = divmod(bar//4,8)
        bridge = phrase%4 == 2
        intro = beats > 28 and bar < 8
        outro = beats > 28 and end-bar <= 8
        intensity = (.72 if intro or outro else .89 if bridge else 1) * (.93+.02*pos)
        harmony = (3, 0, -2, 4) if bridge else progression
        d = harmony[pos%4]
        if pos == 7:
            d = 4 if phrase%2 else -1
        parts = song.parts
        if intro or outro:
            parts = parts[:1]
        elif bridge and len(parts)>1:
            parts = parts[1:]
        phrase_motif = motif.copy()
        if phrase%2:
            phrase_motif.reverse()
        if pos >= 4:
            phrase_motif[3] = 2 if pos < 7 else 0
        arrange(parts, voice, bar, d, beat, end, phrase_motif)
        for j in range(4):
            voice(bar*beat, beat*4.6, .045 if song.parts else .12, (j-1.5)*.33, "pad", d+j*2)
        for k in range(8):
            b = bar + k/2
            if b >= end:
                break
            t = beat*(b + (.075 if k%2 and song.style == "lofi" else 0))
            if not intro and k in ((1,3,5,7) if song.style == "house" else (0,3,4,6)):
                voice(t, beat*.72, .29, 0, "bass", d-7)
            if k in (0,3,5) or (bar >= 4 and k in (2,6) and not mellow):
                note = phrase_motif[k if bar%8 == 0 else 7-k]
                voice(t, beat*1.7, .055 if song.parts else .19, .23*(-1)**k, "lead", d+7+note)
            if song.drums and not (intro or outro or (bridge and pos<2)) and (bar or beats < 12 or k == 0):
                if k in {"house": (0,2,4,6), "trap": (0,3,7)}.get(song.style,(0,4,5)):
                    voice(t,.4,.65,0,"kick")
                if k in ((4,) if song.style == "trap" else (2,6)):
                    voice(t,.23,.39,-.07,"snare")
                voice(t,.12,.17 if k%2 else .09,.35,"hat")
                if song.style == "trap" and k >= 6:
                    voice(t+beat/4,.08,.12,-.35,"hat")
    for d in (() if end >= beats else (-7,0,2,4,7)):
        voice(end*beat, song.seconds-end*beat, .2, d/20, "pad", d)
    # Early stereo room reflections, then quieter tempo-synced repeats.
    for delay, gain in ((.019/beat,.11),(.037/beat,.075),(.061/beat,.045),(.75,.13),(1.5,.06)):
        offset = int(delay*beat*RATE)
        for stop in range(n,offset,-RATE):
            start = max(offset,stop-RATE)
            mix[start:stop] += gain*mix[start-offset:stop-offset,::-1]
    fade = min(n//3, RATE//2)
    mix[-fade:] *= np.linspace(1,0,fade)[:,None]
    mix *= 1.25
    np.tanh(mix, out=mix)
    mix *= 17000/max(.01,float(mix.max()),-float(mix.min()))
    return mix.astype("<i2")


def frames(song, samples):
    """Sunset, layered ridges and a spectrum driven by the actual mix."""
    import numpy as np
    y, x = np.ogrid[:360,:640]
    r = np.hypot(x-320,y-158)
    sky = np.array([9,7,32]) + np.exp(-r[:,:,None]/165)*[190,36,101]
    rng = np.random.default_rng(song.seed)
    sky[rng.integers(0,200,300), rng.integers(0,640,300)] += 90
    foreground = np.zeros_like(sky)
    for i in range(4):
        ridge = np.interp(x,np.arange(0,661,20),rng.normal(0,10,34))
        mask = y > 235 + i*20 - abs(x-320)*.25 + ridge
        foreground[mask] = [66-17*i,16-3*i,95-21*i]
    sky = sky.astype("uint8")
    mask = foreground[:,:,0] > 0
    sky[mask] = foreground[mask]
    glow = 0
    bars = np.zeros(48)
    colors = np.linspace([255,213,122],[255,46,127],360)
    if song.backdrop:
        from PIL import Image, ImageOps
        from .prism import draw, library
        poster = draw(song.backdrop,library())
        sky = np.array(ImageOps.fit(poster,(640,360),method=Image.Resampling.LANCZOS))
        sky[240:] = (sky[240:]*np.linspace(1,.32,120)[:,None,None]).astype("uint8")
    for frame in range(song.seconds*24):
        start = frame*RATE//24
        chunk = samples[start:start+2048].mean(axis=1)/32768
        fft = abs(np.fft.rfft(chunk*np.hanning(len(chunk)),2048))
        bars = np.maximum(.84*bars,np.log1p(fft[np.geomspace(2,450,48).astype(int)])*9)
        glow = max(glow*.81,min(1,fft[2:5].max()/115))
        image = sky.copy()
        if not song.backdrop:
            sun = (r < 90+6*glow) & ((y < 160) | ((y+frame//3)%10 > (y-160)/16))
            yy, xx = np.where(sun & ~mask)
            image[yy, xx] = colors[yy]
        for j,h in enumerate(bars):
            col = 178+6*j
            image[306-int(h):308,col:col+4] = [95+3*j,230-2*j,255]
        image[328:330,176:464] = [63,43,92]
        image[328:330,176:176+round(288*(frame+1)/(24*song.seconds))] = [245,196,144]
        yield image.tobytes()


def render(song, directory):
    audio = compose(song)
    folder = Path(directory).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    name = f"Pulse-{song.style}-{song.seed}-{secrets.token_hex(4)}.{song.output}"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        target = Path(tmp)/name
        if song.output == "wav":
            import wave
            with wave.open(str(target),"wb") as stream:
                stream.setparams((2,2,RATE,len(audio),"NONE","not compressed"))
                stream.writeframes(memoryview(audio).cast("B"))
            return target.replace(folder/name)
        encoder = shutil.which("ffmpeg")
        if not encoder:
            from imageio_ffmpeg import get_ffmpeg_exe
            encoder = get_ffmpeg_exe()
        pcm = Path(tmp)/"song.pcm"
        audio.tofile(pcm)
        args = [encoder, "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", "640x360", "-r", "24", "-i", "-", "-f", "s16le", "-ar", str(RATE),
                "-ac", "2", "-i", str(pcm), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(target)]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
            try:
                for data in frames(song, audio):
                    proc.stdin.write(data)
                proc.stdin.close()
                if proc.wait(timeout=30):
                    raise RuntimeError("MP4 encoding failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
        return target.replace(folder/name)


def music_turn(message, previous, *, backdrop=None):
    try:
        song = parse(message, previous)
        if song is None:
            return None
        if backdrop is not None:
            song = replace(song,backdrop=backdrop)
        path = render(song, os.getenv("LIA_MUSIC_DIR") or Path.home()/"Music"/"LIA")
    except ValueError as exc:
        return str(exc), previous
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError):
        if song.output == "wav":
            return "Pulse couldn't export WAV. Check NumPy and the Music folder.",previous
        return ("Pulse couldn't export the MP4. Check for NumPy, FFmpeg with H.264 and AAC "
                "or imageio-ffmpeg, and a writable Music folder."), previous
    tonality = f" · {song.key.capitalize()} {'minor' if song.dark else 'major'}" if song.key else ""
    return (f"Pulse · {song.style} · {song.seconds}s · {song.bpm} BPM{tonality} · seed {song.seed}\n"
            f"Layers: {', '.join(song.parts) or 'synth'} · {'drums' if song.drums else 'no drums'}\n\n"
            f"[Open {song.output.upper()}]({path.as_uri()})\n\n{path}\n\nTry /music remix faster or /music variation."), song
