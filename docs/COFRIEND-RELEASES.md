# Cofriend native application

[App source](../cofriend) · [Native builds](https://github.com/Expstudiooficial/Lia2.0/actions/workflows/cofriend.yml) · [Downloads](https://github.com/Expstudiooficial/Lia2.0/releases)

The public repository contains both the small engine distribution and the complete native app source. The app builds from the same commit as the engine. A native release tag is the source of truth for the code in that binary. Changes after the tag are available through a newer build or the Python package.

## Build locally

1. Run `python cofriend/stage.py` from the checkout. This assembles build/native and verifies each of 352 compressed JSONL packs before writing it. Allow 1 GB for expanded data, plus space for the build tools.
2. For the embedded modeler install stable Rust and clone [Sculta](https://github.com/wrong-nebula/sculta) into `sculta-source` at commit `72f85d57e766fcaab7cf7d23e638c77cd653566a`. Run `python cofriend/build_sculta.py windows` on x64 Windows or `python cofriend/build_sculta.py android` on x64 Linux with ANDROID_NDK_HOME set. This copies native libraries and the corresponding source archive into the staged app.
3. To include local voice, run `python src/lia/voice_pack.py windows` or `python src/lia/voice_pack.py android` from the checkout. This verifies pinned SHA-256 digests and stages the models and native libraries. Without this step the voice tools require a separately installed pack.
4. Install the Flet CLI matching cofriend/pyproject.toml and the platform toolchain. In build/native run `flet build windows` on Windows or `flet build apk` with the Android toolchain.
5. For a small UI test, stage the source, install Flet and the creative extras, set PYTHONPATH to build/native/src and run `python -m unittest discover -s cofriend`.

## Build and publish on GitHub

A maintainer can dispatch **Build Cofriend 1.4.2** on main. Choose both or one platform. Standard Windows and Ubuntu runners package the app. The workflow launches the Windows executable, checks responsiveness and packages its complete directory. For Android it validates ZIP integrity, manifest presence and APK signature. Successful packages get separate releases and SHA-256 files. Existing releases are never overwritten. Bump version names, tags and build numbers before shipping a new version.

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

## Cofriend 1.3.0

[Build 50356362301](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50356362301) packaged the x64 Windows DLL and the ARM64, ARMv7 and x86-64 Android libraries from the pinned Sculta source. Both downloaded archives matched their published SHA-256 files. [Android launch check](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50359408061).

| Download | SHA-256 |
| --- | --- |
| [Windows ZIP](https://github.com/Expstudiooficial/Lia2.0/releases/tag/cofriend-v1.3.0-windows) | `dc3b8d4a18494c4a2b076fc4120d972b39726f0775a20d32444e5f0c14c873df` |
| [Android APK](https://github.com/Expstudiooficial/Lia2.0/releases/tag/cofriend-v1.3.0-android) | `05b7ab2dae3d0f7529bea592f7e02765dde77d7cdc86493535353904979f5cce` |

## Reproduce the voice test

After staging the Python app, install its dependencies and run `python -m lia.voice_pack` on x64 Linux or Windows if the staged app does not contain a matching pack. Set `PYTHONPATH` to `build/native/src`, `LIA_TEST_SPEECH=1` and `LIA_MIN_THINK=0`. Run `python -m unittest discover -s cofriend -v`. The integration test feeds two synthesized questions into the recorder callback and checks playback interruption, replies and return to listening. It substitutes the physical microphone and player. Check permissions, echo and latency on the target device separately.

## Cofriend 1.4.0

[Native build](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50362966089) · [Android launch](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50365962819)

```text
edee2fd6ad430544bb658652d5a8c6d9213a620d021c9f4e132b9ac1db22bc9f  cofriend-1.4.0-android.apk
35eb17fc6cf071e80d3e3a21f0e9510ac97775044f77c3fec138835f72f564c2  cofriend-1.4.0-windows.zip
```

## Cofriend 1.4.2

[Native build](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50546410375) · [Android launch](https://github.com/Expstudiooficial/Lia2.0/actions/runs/50548349999)

The 1.4.1 builds completed but tag creation failed. The published 1.4.2 packages include the subsequent spoken amount and travel changes. Windows passed its window check. Android stayed in the foreground for six consecutive emulator samples. These checks cover launch only.

```text
3ddb96d0ea2a02c214f249cf58c1b8a67b6777493e16caf6dd4cfbfcd0865b14  cofriend-1.4.2-android.apk
b31f83d59c38f1a2da0115664fd8282ca950eb7678f0f3765035eff2f6f82411  cofriend-1.4.2-windows.zip
```
