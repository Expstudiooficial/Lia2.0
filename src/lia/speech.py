"""Offline speech I/O. Models load on first use and never replace the LIA engine."""

import ctypes as c
import json, os, platform, struct, sys, threading, wave, io
from functools import lru_cache
from .voice_pack import KOKORO, WHISPER, location
from . import _speech_abi as abi

SPEAKERS = "af_alloy af_aoede af_bella af_heart af_jessica af_kore af_nicole af_nova af_river af_sarah af_sky am_adam am_echo am_eric am_fenrir am_liam am_michael am_onyx am_puck am_santa bf_alice bf_emma bf_isabella bf_lily bm_daniel bm_fable bm_george bm_lewis ef_dora em_alex ff_siwis hf_alpha hf_beta hm_omega hm_psi if_sara im_nicola jf_alpha jf_gongitsune jf_nezumi jf_tebukuro jm_kumo pf_dora pm_alex pm_santa zf_xiaobei zf_xiaoni zf_xiaoxiao zf_xiaoyi zm_yunjian zm_yunxi zm_yunxia zm_yunyang em_santa".split()
_talk = threading.Lock()
_listen = threading.Lock()


@lru_cache(maxsize=1)
def runtime():
    root = location()
    if not all(
        path.is_file()
        for path in (
            root / KOKORO / "voices.bin",
            root / KOKORO / "model.int8.onnx",
            root / WHISPER / "base-encoder.int8.onnx",
            root / WHISPER / "base-decoder.int8.onnx",
            root / "silero_vad.onnx",
        )
    ):
        raise ValueError("Install the voice pack with python -m lia.voice_pack first.")
    if sys.platform == "win32":
        folder = root / "windows"
        ort = folder / "onnxruntime.dll"
        api = folder / "sherpa-onnx-c-api.dll"
    else:
        arch = (
            "armeabi-v7a"
            if struct.calcsize("P") == 4
            else (
                "arm64-v8a"
                if platform.machine().lower() in ("arm64", "aarch64", "arm64-v8a")
                else "x86_64"
            )
        )
        folder = root / "linux" if (root / "linux").exists() else root / arch
        ort = folder / "libonnxruntime.so.bin"
        api = folder / "libsherpa-onnx-c-api.so.bin"
    dep = c.CDLL(str(ort), mode=c.RTLD_GLOBAL)
    lib = c.CDLL(str(api))
    lib.ort = dep
    handle = c.c_void_p
    i, s, p = abi.I, abi.S, abi.P
    audio = c.POINTER(abi.GeneratedAudio)
    for name, args, result in [
        (
            "CreateVoiceActivityDetector",
            [c.POINTER(abi.VadModelConfig), c.c_float],
            handle,
        ),
        ("DestroyVoiceActivityDetector", [handle], None),
        ("VoiceActivityDetectorAcceptWaveform", [handle, p, i], None),
        ("VoiceActivityDetectorDetected", [handle], i),
        ("VoiceActivityDetectorEmpty", [handle], i),
        ("VoiceActivityDetectorFront", [handle], c.POINTER(abi.SpeechSegment)),
        ("VoiceActivityDetectorPop", [handle], None),
        ("DestroySpeechSegment", [c.POINTER(abi.SpeechSegment)], None),
        ("CreateOfflineTts", [c.POINTER(abi.OfflineTtsConfig)], handle),
        ("OfflineTtsNumSpeakers", [handle], i),
        ("OfflineTtsGenerate", [handle, s, i, c.c_float], audio),
        ("DestroyOfflineTtsGeneratedAudio", [audio], None),
        ("CreateOfflineRecognizer", [c.POINTER(abi.OfflineRecognizerConfig)], handle),
        ("DestroyOfflineRecognizer", [handle], None),
        ("CreateOfflineStream", [handle], handle),
        ("DestroyOfflineStream", [handle], None),
        ("AcceptWaveformOffline", [handle, i, p, i], None),
        ("DecodeOfflineStream", [handle, handle], None),
        ("GetOfflineStreamResultAsJson", [handle], handle),
        ("DestroyOfflineStreamResultJson", [handle], None),
    ]:
        f = getattr(lib, "SherpaOnnx" + name)
        f.argtypes = args
        f.restype = result
        setattr(lib, name, f)
    return lib


@lru_cache(maxsize=1)
def tts():
    lib = runtime()
    root = location() / KOKORO
    cfg = abi.OfflineTtsConfig()
    cfg.model.num_threads = 2
    cfg.model.provider = b"cpu"
    k = cfg.model.kokoro
    k.model = os.fsencode(root / "model.int8.onnx")
    k.voices = os.fsencode(root / "voices.bin")
    k.tokens = os.fsencode(root / "tokens.txt")
    k.data_dir = os.fsencode(root / "espeak-ng-data")
    k.lexicon = b",".join(
        os.fsencode(root / f"lexicon-{name}.txt") for name in ("us-en", "zh")
    )
    k.length_scale = 1
    cfg.max_num_sentences = 1
    cfg.silence_scale = 0.65
    handle = lib.CreateOfflineTts(c.byref(cfg))
    if not handle or lib.OfflineTtsNumSpeakers(handle) != len(SPEAKERS):
        raise ValueError("Kokoro v1.0 voice table unavailable.")
    return handle


def speak(text, speaker="af_heart", speed=1.0):
    import numpy as np

    if not 0 < len(text.strip()) <= 500 or not 0.6 <= speed <= 1.6:
        raise ValueError("Invalid speech length or speed.")
    with _talk:
        lib = runtime()
        data = lib.OfflineTtsGenerate(
            tts(), text.encode(), SPEAKERS.index(speaker), speed
        )
        if not data:
            raise ValueError("Kokoro could not pronounce this text.")
        try:
            a = data.contents
            if a.n <= 0 or not a.samples:
                raise ValueError("No audio for this phrase.")
            return np.ctypeslib.as_array(a.samples, shape=(a.n,)).copy(), a.sample_rate
        finally:
            lib.DestroyOfflineTtsGeneratedAudio(data)


def wav(samples, rate):
    import numpy as np

    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", "NONE"))
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


_rec = None


def transcribe(samples, language="en", rate=16000):
    import numpy as np

    global _rec
    x = np.ascontiguousarray(samples, dtype=np.float32)
    if x.ndim != 1 or not 0 < len(x) <= 30 * rate or not np.isfinite(x).all():
        raise ValueError("Expected up to 30 seconds of mono audio.")
    if np.max(np.abs(x)) < 0.003:
        return ""
    if language not in ("en", "sk", "auto"):
        raise ValueError("Choose English, Slovak or automatic recognition.")
    with _listen:
        lib = runtime()
        if not _rec or _rec[0] != language:
            if _rec:
                lib.DestroyOfflineRecognizer(_rec[1])
                _rec = None
            root = location() / WHISPER
            cfg = abi.OfflineRecognizerConfig()
            cfg.feat_config = abi.FeatureConfig(16000, 80)
            m = cfg.model_config
            m.provider = b"cpu"
            m.num_threads = 3
            m.model_type = b"whisper"
            m.tokens = os.fsencode(root / "base-tokens.txt")
            m.whisper.encoder = os.fsencode(root / "base-encoder.int8.onnx")
            m.whisper.decoder = os.fsencode(root / "base-decoder.int8.onnx")
            m.whisper.language = b"" if language == "auto" else language.encode()
            m.whisper.task = b"transcribe"
            cfg.decoding_method = b"greedy_search"
            rec = lib.CreateOfflineRecognizer(c.byref(cfg))
            if not rec:
                raise ValueError("Whisper Base could not load.")
            _rec = language, rec
        stream = lib.CreateOfflineStream(_rec[1])
        if not stream:
            raise ValueError("Cannot create recognition stream.")
        try:
            lib.AcceptWaveformOffline(stream, rate, x.ctypes.data_as(abi.P), len(x))
            lib.DecodeOfflineStream(_rec[1], stream)
            ptr = lib.GetOfflineStreamResultAsJson(stream)
            if not ptr:
                return ""
            try:
                return json.loads(c.string_at(ptr))["text"].strip()
            finally:
                lib.DestroyOfflineStreamResultJson(ptr)
        finally:
            lib.DestroyOfflineStream(stream)


class Detector:
    """One local Silero stream per active microphone. 16 kHz mono PCM16."""

    def __init__(self):
        self.lib = runtime()
        cfg = abi.VadModelConfig()
        cfg.silero_vad = abi.SileroVadModelConfig(
            os.fsencode(location() / "silero_vad.onnx"), 0.55, 0.62, 0.18, 512, 22
        )
        cfg.sample_rate = 16000
        cfg.num_threads = 1
        self.handle = self.lib.CreateVoiceActivityDetector(c.byref(cfg), 30)
        if not self.handle:
            raise ValueError("Silero could not start.")
        self.active = False
        self.pending = b""
        self.buffer = bytearray()
        self.received = 0
        self.onset = 0

    def _slice(self, start, end):
        import numpy as np

        offset = self.received - len(self.buffer) // 2
        begin = max(offset, start)
        finish = min(end, self.received)
        if finish <= begin:
            return np.empty(0, dtype="f")
        return (
            np.frombuffer(
                self.buffer,
                dtype="<i2",
                count=finish - begin,
                offset=(begin - offset) * 2,
            ).astype("f")
            / 32768
        )

    def preview(self):
        if self.handle and self.active:
            return self._slice(max(self.onset, self.received - 128000), self.received)
        return None

    def close(self):
        if self.handle:
            self.lib.DestroyVoiceActivityDetector(self.handle)
            self.handle = None
            self.pending = b""
            self.buffer.clear()
            self.active = False

    def feed(self, chunk):
        import numpy as np

        if not self.handle:
            return False, []
        buf = self.pending + chunk
        complete = len(buf) // 1024 * 1024
        self.pending = buf[complete:]
        started = False
        phrases = []
        lib = self.lib
        for frame in np.frombuffer(buf[:complete], dtype="<i2").reshape(-1, 512):
            # Feed gated audio to Silero only. Sending these zeroed frames to
            # Whisper would also cut out fricatives and weak syllables.
            self.buffer.extend(frame.tobytes())
            self.received += 512
            if len(self.buffer) > 960000:
                del self.buffer[:32000]
            x = frame.astype("f") / 32768
            power = np.abs(np.fft.rfft(x)) ** 2 + 1e-14
            if np.exp(np.mean(np.log(power))) / np.mean(power) > 0.42:
                x.fill(0)
            lib.VoiceActivityDetectorAcceptWaveform(
                self.handle, x.ctypes.data_as(abi.P), 512
            )
            active = bool(lib.VoiceActivityDetectorDetected(self.handle))
            if active and not self.active:
                self.onset = max(0, self.received - 10400)
                started = True
            self.active = active
            while not lib.VoiceActivityDetectorEmpty(self.handle):
                ptr = lib.VoiceActivityDetectorFront(self.handle)
                try:
                    seg = ptr.contents
                    if 2400 <= seg.n <= 480000:
                        raw = self._slice(seg.start - 2880, seg.start + seg.n + 1440)
                        if len(raw) >= seg.n and len(raw) <= 480000:
                            phrases.append(raw)
                        else:
                            phrases.append(
                                np.ctypeslib.as_array(
                                    seg.samples, shape=(seg.n,)
                                ).copy()
                            )
                finally:
                    lib.DestroySpeechSegment(ptr)
                    lib.VoiceActivityDetectorPop(self.handle)
        return started, phrases
