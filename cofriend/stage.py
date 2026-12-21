"""Build the native source tree without changing the engine distribution."""

import gzip
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent


def stage(target, full=True):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "pyproject.toml", target / "pyproject.toml")
    src = target / "src"
    src.mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "main.py", src / "main.py")
    shutil.copytree(ROOT / "assets", src / "assets", dirs_exist_ok=True)
    lia = src / "lia"
    shutil.copytree(
        ROOT.parent / "src" / "lia",
        lia,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.db", "packs"),
    )
    for name in (
        "app_features",
        "gui",
        "reactions",
        "workbench",
        "studio_ui",
        "voice_ui",
        "shell_ui",
        "code_ui",
        "sheet_ui",
    ):
        shutil.copyfile(ROOT / (name + ".py"), lia / (name + ".py"))
    if full:
        books = lia / "data" / "reference"
        catalog = json.loads((books / "manifest.json").read_bytes())
        for book in ("places", "sound", "words", "names"):
            payload = (books / (book + ".lia")).read_bytes()
            if hashlib.sha256(payload).hexdigest() != catalog[book]["sha256"]:
                raise ValueError("Mismatched reference book " + book)
        del payload
        source = ROOT / "packs"
        dest = lia / "data" / "packs"
        dest.mkdir(exist_ok=True)
        manifest = (source / "manifest.json").read_bytes()
        for row in json.loads(manifest)["packs"]:
            name = row["file"]
            if Path(name).name != name or not name.endswith(".jsonl"):
                raise ValueError("Invalid pack path")
            data = gzip.decompress((source / (name + ".gz")).read_bytes())
            if hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise ValueError("Mismatched pack " + name)
            (dest / name).write_bytes(data)
        (dest / "manifest.json").write_bytes(manifest)


if __name__ == "__main__":
    stage(ROOT.parent / "build" / "native")
