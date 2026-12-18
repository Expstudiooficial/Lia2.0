"""LIA 2.0 app entry point (Flet: Windows + Android).

Packaged by `flet build apk` / `flet build windows`; see docs/RELEASES.md.
"""
import flet as ft

from lia.gui import main

if __name__ == "__main__":
    ft.run(main)
