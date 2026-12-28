"""Install the optional, pinned speech backends. No microphone or remote inference."""

import hashlib, os, shutil, sys, tarfile, tempfile, urllib.request
from pathlib import Path

KOKORO = "kokoro-int8-multi-lang-v1_0"
WHISPER = "sherpa-onnx-whisper-base"
RELEASE = "v1.12.36"
FILES = {
    "tts-models": (
        KOKORO,
        "986f8279096a8feeba7debbb229c9d878cb52caed46ad53279b2a0557bf121d7",
    ),
    "asr-models": (
        WHISPER,
        "911b2083efd7c0dca2ac3b358b75222660dc09fb716d64fbfc417ba6c99ff3de",
    ),
    "android": (
        "sherpa-onnx-v1.12.36-android",
        "c8a03a8947406558063e302f5d763f0a7d101ec88d436cc678840590460740ab",
    ),
    "windows": (
        "sherpa-onnx-v1.12.36-win-x64-shared-MD-MinSizeRel-lib",
        "89eeae7cf47db45b7ee061b5f141b5971eb723903294e4bc95c33cf87ee3bf2e",
    ),
    "linux": (
        "sherpa-onnx-v1.12.36-linux-x64-shared-lib",
        "edf2f9d7f0cd654235dc09a9f501b96e797080d687237299d3b439ca0ab7d129",
    ),
}


def location():
    built = Path(__file__).parent / "data" / "speech"
    return (
        built
        if built.is_dir()
        else Path(os.getenv("LIA_SPEECH_DIR", Path.home() / ".lia" / "speech"))
    )


def install(root, target, cache):
    for key in ("tts-models", "asr-models", target):
        name, digest = FILES[key]
        path = cache / (name + ".tar.bz2")
        if not path.exists():
            tag = RELEASE if key == target else key
            url = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/{tag}/{path.name}"
            print("Fetching", name, flush=True)
            with urllib.request.urlopen(url, timeout=150) as r, path.open("wb") as w:
                shutil.copyfileobj(r, w)
        h = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1048576), b""):
                h.update(block)
        if h.hexdigest() != digest:
            raise ValueError("Unexpected SHA-256 for " + name)
        with tarfile.open(path, "r|bz2") as tar:
            for entry in tar:
                if not entry.isfile():
                    continue
                parts = Path(entry.name).parts
                if ".." in parts or entry.name.startswith("/") or "\\" in entry.name:
                    raise ValueError("Invalid archive path")
                filename = parts[-1]
                if key == "asr-models":
                    if filename not in (
                        "base-encoder.int8.onnx",
                        "base-decoder.int8.onnx",
                        "base-tokens.txt",
                    ):
                        continue
                if key == target:
                    if filename not in (
                        "sherpa-onnx-c-api.dll",
                        "onnxruntime.dll",
                        "onnxruntime_providers_shared.dll",
                        "libsherpa-onnx-c-api.so",
                        "libonnxruntime.so",
                    ):
                        continue
                    arch = parts[-2] if key == "android" else key
                    if arch == "x86":
                        continue
                    out = (
                        root
                        / arch
                        / (filename if key == "windows" else filename + ".bin")
                    )
                else:
                    out = root.joinpath(*parts)
                out.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(entry) as src, out.open("wb") as f:
                    shutil.copyfileobj(src, f)
    vad = cache / "silero_vad.onnx"
    if not vad.exists():
        urllib.request.urlretrieve(
            "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx",
            vad,
        )
    if (
        hashlib.sha256(vad.read_bytes()).hexdigest()
        != "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"
    ):
        raise ValueError("Invalid Silero model")
    shutil.copyfile(vad, root / vad.name)
    (root / "NOTICE.txt").write_text(
        "Kokoro-82M v1.0 by hexgrad and sherpa-onnx by k2-fsa, Apache 2.0. Silero VAD by Silero Team, Whisper Base by OpenAI and ONNX Runtime by Microsoft, MIT. eSpeak NG data under GPL. See https://github.com/k2-fsa/sherpa-onnx and https://github.com/espeak-ng/espeak-ng.",
        encoding="utf8",
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        if len(sys.argv) > 1:
            install(Path("build/native/src/lia/data/speech"), sys.argv[1], Path(tmp))
        else:
            install(
                location(), "windows" if sys.platform == "win32" else "linux", Path(tmp)
            )
