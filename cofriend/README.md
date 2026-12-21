# Cofriend native application

See the [Cofriend 1.6 controls, folder permissions and reference licenses](../docs/REFERENCE.md).

The app entry point, interface, local file tools, reaction store and full template packs are published here for inspection and native builds. They retain the original app copyright and proprietary terms of Andrej (Expstudiooficial). The LIA engine in ../src retains its GPLv3 license. No signing credentials, user data or chat history are needed.

Run `python cofriend/stage.py` from the repository root. This verifies 352 compressed template packs against manifest.json and assembles the Python sources in build/native. From that folder run `flet build windows` on Windows or `flet build apk` on a machine with the Android toolchain. The public workflow uses standard GitHub-hosted runners.

The app uses Flet 1.1.4. Windows includes an FFmpeg fallback. Android uses WAV as its local music format. Blender rendering and SoundFont synthesis require separate desktop programs.
