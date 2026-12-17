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

from .instruments import EDIT, arrange, layers, timbre

TEMPO = {"synthwave": 108, "lofi": 82, "house": 124, "ambient": 72, "trap": 144}
HELP = ("Try /music synthwave 20s 110 bpm seed 42. Choose synthwave, lofi, "
        "house, ambient or trap, 1–30 whole seconds and 60–180 BPM. "
        "Add piano, guitar, choir, strings, flute or bells. Use /music remix faster, /music remix no drums or /music variation.")
RATE = 44100


@dataclass(frozen=True)
class Song:
    style: str
    seconds: int
    bpm: int
    seed: int
    drums: bool = True
    dark: bool = True
    parts: tuple[str, ...] = ()

    def __post_init__(self):
        if (self.style not in TEMPO or not 1 <= self.seconds <= 30
                or not 60 <= self.bpm <= 180 or not 0 <= self.seed < 2**32):
            raise ValueError(HELP)


def parse(text, last=None):
    q = re.sub(r"\s+", " ", text.lower().strip().rstrip(".!?")).replace("lo-fi", "lofi")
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
    if re.search(r"\b(?:minutes?|mins?|hours?)\b|[.-]\d|\d+\s*m\b|\d+:\d+", q):
        raise ValueError(HELP)
    if re.search(r"\b(?:one|two|three|four|five|ten|fifteen|twenty|thirty|sixty)[ -]seconds?\b", q):
        raise ValueError("Use digits for the duration. " + HELP)
    base = last if edit else Song("synthwave", 20, 108, secrets.randbits(32))
    style = next((s for s in TEMPO if re.search(rf"\b{s}\b", q)), base.style)
    def number(pattern, default):
        match = re.search(pattern, q)
        return int(match[1]) if match else default
    tempo = base.bpm if style == base.style else TEMPO[style]
    tempo += 12 if "faster" in q else -12 if "slower" in q else 0
    drums = base.drums if style == base.style else style != "ambient"
    parts, drums = layers(q, base.parts, drums)
    return Song(style, number(r"\b(\d+)[ -]?(?:s|secs?|seconds?)\b", base.seconds),
                number(r"\b(\d+)\s*bpm\b", tempo),
                number(r"\bseed (\d+)", secrets.randbits(32) if q in ("variation", "remix it", "remix") else base.seed),
                drums, False if re.search("bright|happy|uplifting", q) else True if "dark" in q else base.dark,
                parts)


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
    progression = rng.choice([(0, -2, 2, -1), (0, 3, -2, 4), (0, -1, -2, -1)])
    motif = [rng.choice([0, 2, 4, 7]) for _ in range(8)]
    mellow = song.style in ("ambient", "lofi")

    def voice(start, length, volume, pan, kind, degree=0):
        i = int(start * RATE)
        if i >= n:
            return
        t = np.arange(min(n-i, int(length * RATE))) / RATE
        pitch = root + 12 * (degree // 7) + scale[degree % 7]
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
        d = progression[(bar//4)%4]
        arrange(song.parts, voice, bar, d, beat, end, motif)
        for j in range(4):
            voice(bar*beat, beat*4.6, .045 if song.parts else .12, (j-1.5)*.33, "pad", d+j*2)
        for k in range(8):
            b = bar + k/2
            if b >= end:
                break
            t = beat*(b + (.075 if k%2 and song.style == "lofi" else 0))
            if k in ((1,3,5,7) if song.style == "house" else (0,3,4,6)):
                voice(t, beat*.72, .29, 0, "bass", d-7)
            if k in (0,3,5) or (bar >= 4 and k in (2,6) and not mellow):
                note = motif[k if bar%8 == 0 else 7-k]
                voice(t, beat*1.7, .055 if song.parts else .19, .23*(-1)**k, "lead", d+7+note)
            if song.drums and (bar or beats < 12 or k == 0):
                if k in {"house": (0,2,4,6), "trap": (0,3,7)}.get(song.style,(0,4,5)):
                    voice(t,.4,.65,0,"kick")
                if k in ((4,) if song.style == "trap" else (2,6)):
                    voice(t,.23,.39,-.07,"snare")
                voice(t,.12,.17 if k%2 else .09,.35,"hat")
                if song.style == "trap" and k >= 6:
                    voice(t+beat/4,.08,.12,-.35,"hat")
    for d in (() if end >= beats else (-7,0,2,4,7)):
        voice(end*beat, song.seconds-end*beat, .2, d/20, "pad", d)
    for delay, gain in ((.75,.19),(1.5,.09)):
        offset = int(delay*beat*RATE)
        mix[offset:] += gain*mix[:-offset,::-1]
    fade = min(n//3, RATE//2)
    mix[-fade:] *= np.linspace(1,0,fade)[:,None]
    mix = np.tanh(mix*1.45)
    return (mix*(17000/max(.01,float(np.abs(mix).max())))).astype("<i2")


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
    for frame in range(song.seconds*24):
        start = frame*RATE//24
        chunk = samples[start:start+2048].mean(axis=1)/32768
        fft = abs(np.fft.rfft(chunk*np.hanning(len(chunk)),2048))
        bars = np.maximum(.84*bars,np.log1p(fft[np.geomspace(2,450,48).astype(int)])*9)
        glow = max(glow*.81,min(1,fft[2:5].max()/115))
        image = sky.copy()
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
    encoder = shutil.which("ffmpeg")
    if not encoder:
        from imageio_ffmpeg import get_ffmpeg_exe
        encoder = get_ffmpeg_exe()
    audio = compose(song)
    folder = Path(directory).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    name = f"Pulse-{song.style}-{song.seed}-{secrets.token_hex(4)}.mp4"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        pcm = Path(tmp)/"song.pcm"
        pcm.write_bytes(audio.tobytes())
        target = Path(tmp)/name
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


def music_turn(message, previous):
    try:
        song = parse(message, previous)
        if song is None:
            return None
        path = render(song, os.getenv("LIA_MUSIC_DIR") or Path.home()/"Music"/"LIA")
    except ValueError as exc:
        return str(exc), previous
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError):
        return ("Pulse couldn't export the MP4. Check for NumPy, FFmpeg with H.264 and AAC "
                "or imageio-ffmpeg, and a writable Music folder."), previous
    return (f"Pulse · {song.style} · {song.seconds}s · {song.bpm} BPM · seed {song.seed}\n"
            f"Layers: {', '.join(song.parts) or 'synth'} · {'drums' if song.drums else 'no drums'}\n\n"
            f"[Open MP4]({path.as_uri()})\n\n{path}\n\nTry /music remix faster or /music variation."), song
