# Cofriend native application

[App source](../cofriend) · [Native builds](https://github.com/Expstudiooficial/Lia2.0/actions/workflows/cofriend.yml) · [Downloads](https://github.com/Expstudiooficial/Lia2.0/releases)

The public repository contains both the small engine distribution and the complete native app source. The app builds from the same commit as the engine. A native release tag is the source of truth for the code in that binary. Changes after the tag are available through a newer build or the Python package.

## Build locally

1. Run `python cofriend/stage.py` from the checkout. This assembles build/native and verifies each of 352 compressed JSONL packs before writing it. Allow 1 GB for expanded data, plus space for the build tools.
2. Install the Flet CLI matching cofriend/pyproject.toml and the platform toolchain. In build/native run `flet build windows` on Windows or `flet build apk` with the Android toolchain.
3. For a small UI test, stage the source, install Flet and the creative extras, set PYTHONPATH to build/native/src and run `python -m unittest discover -s cofriend`.

## Build and publish on GitHub

A maintainer can dispatch **Build Cofriend 1.2.0** on main. Choose both or one platform. Standard Windows and Ubuntu runners package the app. The workflow launches the Windows executable, checks responsiveness and packages its complete directory. For Android it validates ZIP integrity, manifest presence and APK signature. Successful packages get separate releases and SHA-256 files. Existing releases are never overwritten. Bump version names, tags and build numbers before shipping a new version.

For an Android startup check dispatch **Verify public Cofriend APK** with the numeric build run ID. It installs the matching artifact on a clean emulator and checks the foreground activity. This is separate from APK integrity and does not exercise every feature.

Windows builds are unsigned. Extract the entire archive before starting the executable. Android builds use a debug signature. A different signing key prevents an in-place upgrade. Export important chats before uninstalling any older build. Android renders WAV locally. MP4 and local Blender rendering require desktop tools.

The engine wheel has a different release workflow. It excludes native interface files, user data and the expanded pack archive.

## Verification and recovery

The 1.2.0 packages were compiled by [build 50300444856](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50300444856). The first combined publisher failed. [The per-platform publisher](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50302399735) recovered both packages from the original artifacts, compared their SHA-256 digests with GitHub and published them. The native workflow now calls that publisher.

To recover an interrupted upload while the build artifacts are retained, run **Publish existing Cofriend packages** with the original build ID and affected platform. It checks the workflow, branch, dispatch event and existing release tag before using the package. A recovery cannot replace a public release or create a missing tag. Only the native build can automatically create its own version tags.

| Cofriend 1.2.0 | SHA-256 |
| --- | --- |
| Windows ZIP | `ae4f8cdd14b48cd09c11a8e793b0efd278962f048dcc124a206106d77a02c4a2` |
| Android APK | `f4b3d8b4eec55b07b615fd5ad17a21f604111a0c72a1bce03d14eb67201e3a89` |
