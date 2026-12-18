"""Build pinned Sculta native libraries before Flet packages the Python assets."""

import os
from pathlib import Path
import subprocess
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sculta-source"
DATA = ROOT / "build/native/src/lia/data"
REV = "72f85d57e766fcaab7cf7d23e638c77cd653566a"


def command(*args, **kw):
    subprocess.run(args, cwd=SOURCE, check=True, **kw)


def build(target=None, linker=None):
    cmd = ["cargo", "build", "--locked", "--release", "-p", "sculta-wasm"]
    env = os.environ.copy()
    folder = SOURCE / "target"
    if target:
        cmd += ["--target", target]
        folder /= target
        env["CARGO_TARGET_" + target.upper().replace("-", "_") + "_LINKER"] = str(
            linker
        )
        env["RUSTFLAGS"] = "-C link-arg=-Wl,-z,max-page-size=16384"
    command(*cmd, env=env)
    return (
        folder
        / "release"
        / ("sculta_wasm.dll" if sys.platform == "win32" else "libsculta_wasm.so")
    )


def main(android):
    if (
        subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True
        ).strip()
        != REV
    ):
        raise ValueError("Unexpected Sculta revision")
    host = build()
    sys.path.insert(0, str(ROOT / "src"))
    from lia.sculta import binding, native

    png, model = native(binding(host), b"body = sphere(1)\n", b"iso", 256)
    if not png.startswith(b"\x89PNG") or model[:4] != b"glTF":
        raise RuntimeError("Sculta failed to render")
    if android:
        targets = {
            "arm64": ("aarch64-linux-android", "aarch64-linux-android"),
            "armv7": ("armv7-linux-androideabi", "armv7a-linux-androideabi"),
            "x86_64": ("x86_64-linux-android", "x86_64-linux-android"),
        }
        ndk = (
            Path(os.environ["ANDROID_NDK_HOME"])
            / "toolchains/llvm/prebuilt/linux-x86_64/bin"
        )
        command("rustup", "target", "add", *(t for t, _ in targets.values()))
        for name, (target, prefix) in targets.items():
            shutil.copyfile(
                build(target, ndk / (prefix + "24-clang")), DATA / f"sculta-{name}.bin"
            )
    else:
        shutil.copyfile(host, DATA / "sculta-windows.bin")
    # Include the exact library sources, license and lockfile with the application.
    with zipfile.ZipFile(
        DATA / "Sculta-0.4.7-source.zip", "w", zipfile.ZIP_DEFLATED
    ) as z:
        for folder in ("crates", "grammar"):
            for f in (SOURCE / folder).rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(SOURCE))
        for name in ("Cargo.toml", "Cargo.lock", "LICENSE", "README.md"):
            z.write(SOURCE / name, name)
        z.write(__file__, "cofriend/build_sculta.py")
    shutil.copyfile(SOURCE / "LICENSE", DATA / "Sculta-LICENSE.txt")


if __name__ == "__main__":
    main(sys.argv[1] == "android")
