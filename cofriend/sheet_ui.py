"""Touch-friendly, two-bar piano roll with a short, cancellable audition."""

from __future__ import annotations

import asyncio
import math
import threading
from dataclasses import replace
import flet as ft
from .piano_roll import ALLOWED, INSTRUMENTS, entries, edit, insert, snippet
from .genres import GENRES

I = ft.Icons
ACCENT = "#FFBD91"


def name(pitch):
    return ("C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B")[
        pitch % 12
    ] + str(pitch // 12 - 1)


class Sheet:
    def __init__(self, editor):
        self.editor = editor
        self.track = "lead"
        self.first = 0
        self.key = None
        self.new = None
        self.error = ""
        self.player = None
        self.cancel = None
        self.playing = False
        self.instrument = "piano"

    def halt(self):
        if self.cancel:
            self.cancel.set()
        self.playing = False
        if self.player:
            old, self.player = self.player, None
            self.editor.page.run_task(self.release, old)

    async def release(self, player):
        player.on_state_change = None
        try:
            await player.release()
        except Exception:
            pass

    async def audition(self, e):
        if self.playing:
            self.halt()
            self.editor.show()
            return
        from flet_audio import Audio

        cancel = threading.Event()
        self.cancel = cancel
        self.playing = True
        self.error = ""
        self.editor.show()
        p = self.editor.p
        length = GENRES[p.style].meter * 2
        try:
            data = await asyncio.to_thread(snippet, p, self.first, length, cancel)
            if cancel.is_set() or self.editor.cancel.is_set():
                return

            async def ended(ev):
                if ev.state.value == "completed" and self.player is sound:
                    self.player = None
                    self.playing = False
                    await self.release(sound)
                    if not self.editor.cancel.is_set():
                        self.editor.show()

            sound = Audio(src=data, on_state_change=ended)
            self.player = sound
            self.editor.page.update()
            await sound.play()
        except Exception as exc:
            if not cancel.is_set():
                self.error = str(exc) or "The preview couldn't play."
                self.halt()
                self.editor.show()

    def move(self, amount):
        self.halt()
        self.first += amount
        self.key = self.new = None
        self.editor.show()

    def choose(self, e):
        self.track = e.control.value
        self.key = self.new = None
        self.editor.show()

    def select(self, key):
        self.key = key
        self.new = None
        self.error = ""
        self.editor.show()

    def commit(self, fn):
        try:
            song = fn()
            self.error = ""
            self.new = None
            self.editor.change(song)
        except (ValueError, TypeError) as exc:
            self.error = str(exc)
            self.editor.show()

    def draw(self, controls):
        p = self.editor.p
        meter = GENRES[p.style].meter
        length = 2 * meter
        total = p.bpm * p.seconds / 60
        self.first = min(
            max(0, self.first), max(0, (math.ceil(total / length) - 1) * length)
        )
        seq = entries(p)
        tracks = list(
            dict.fromkeys(n.note.track for n in seq if n.note.track in ALLOWED)
        )
        if not tracks:
            tracks = ["lead"]
        if self.track not in tracks:
            self.track = tracks[0]
        events = [
            entry
            for entry in seq
            if entry.note.track == self.track
            and self.first <= entry.note.start * p.bpm / 60 < self.first + length
        ]
        width = min(
            660, max(268, (getattr(self.editor.page, "width", None) or 1000) - 142)
        )
        left = 33
        grid = width - left
        step = grid / length
        pitch = [round(e.note.pitch) for e in events]
        focus = next(
            (x for x in events if x.key == self.key), events[0] if events else None
        )
        chosen = round(focus.note.pitch) if focus else 60
        if self.new:
            chosen = self.new[1]
        top = min(
            127,
            max(16, min(chosen + 14, max(chosen + 3, max(pitch, default=chosen) + 2))),
        )
        bottom = top - 16
        if pitch and top - bottom >= max(pitch) - min(pitch) + 2:
            bottom = max(0, min(bottom, min(pitch) - 1))
            top = bottom + 16
        height = 13
        index = self.first // meter + 1
        back = ft.IconButton(
            I.CHEVRON_LEFT,
            tooltip="Previous bars",
            disabled=self.first == 0,
            on_click=lambda e: self.move(-length),
        )
        forward = ft.IconButton(
            I.CHEVRON_RIGHT,
            tooltip="Next bars",
            disabled=self.first + length >= total,
            on_click=lambda e: self.move(length),
        )
        controls.append(
            ft.Row(
                wrap=True,
                controls=[
                    ft.Dropdown(
                        width=140,
                        dense=True,
                        value=self.track,
                        label="Instrument track",
                        options=[
                            ft.DropdownOption(key=t, text=t.title()) for t in tracks
                        ],
                        on_select=self.choose,
                    ),
                    ft.Row(
                        [back, ft.Text(f"Bars {index}–{index+1}", size=13), forward],
                        tight=True,
                        spacing=0,
                    ),
                    ft.FilledButton(
                        content="Stop" if self.playing else "Play bars",
                        icon=I.STOP if self.playing else I.PLAY_ARROW,
                        on_click=self.audition,
                    ),
                ],
            )
        )
        tiles = []
        for i in range(17):
            pitch_no = top - i
            sharp = pitch_no % 12 in (1, 3, 6, 8, 10)
            tiles.append(
                ft.Container(
                    left=left,
                    top=height * i,
                    width=grid,
                    height=height - 1,
                    bgcolor="#1C2029" if sharp else "#292E39",
                )
            )
            if not sharp:
                tiles.append(
                    ft.Text(
                        name(pitch_no), left=4, top=height * i, size=9, color="#AAB5C6"
                    )
                )
        for j in range(length * 2):
            tiles.append(
                ft.Container(
                    left=left + j * step / 2,
                    top=0,
                    width=1,
                    height=17 * height,
                    bgcolor=(
                        "#707985"
                        if j % (2 * meter) == 0
                        else "#444C57" if j % 2 == 0 else "#303640"
                    ),
                )
            )

        def place(e):
            pos = e.local_position
            if pos is None or pos.x < left:
                return
            t = int((pos.x - left) / step * 4) + self.first * 4
            if 0 <= t < total * 4:
                self.new = (t, top - int(pos.y / height))
                self.key = None
                self.editor.show()

        gridview = ft.GestureDetector(
            left=0,
            top=0,
            width=width,
            height=height * 17,
            on_tap_up=place,
            content=ft.Container(bgcolor="#161922", content=ft.Stack(tiles)),
        )
        hits = [gridview]
        for x in events:
            n = x.note
            if not bottom <= round(n.pitch) <= top:
                continue
            u = left + step * (n.start * p.bpm / 60 - self.first)
            w = min(width - u, max(7, step * n.length * p.bpm / 60 - 1))
            color = (
                "#70798A"
                if x.removed
                else (
                    ACCENT
                    if x is focus and not self.new
                    else "#D7BAFF" if x.changed else "#72DBC1"
                )
            )
            hits.append(
                ft.Container(
                    left=u,
                    top=height * (top - round(n.pitch)),
                    width=w,
                    height=height - 1,
                    bgcolor=color,
                    border_radius=3,
                    tooltip=f"{name(round(n.pitch))}   {n.start:.2f} s",
                    on_click=lambda e, k=x.key: self.select(k),
                )
            )
        if self.new:
            hits.append(
                ft.Container(
                    left=left + (self.new[0] / 4 - self.first) * step,
                    top=height * (top - self.new[1]),
                    width=step / 4,
                    height=height - 1,
                    bgcolor=ACCENT,
                    border_radius=2,
                )
            )
        controls.append(
            ft.Row(
                [
                    ft.Container(
                        content=ft.Stack(hits, width=width, height=height * 17),
                        border_radius=8,
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    )
                ],
                scroll=ft.ScrollMode.AUTO,
            )
        )
        if self.error:
            controls.append(ft.Text(self.error, color=ft.Colors.ERROR))
        controls.append(
            ft.Text(
                "Select a note or tap an empty cell to add one. Each bar starts at a bright line.",
                size=12,
            )
        )
        if self.new:
            tick, number = self.new

            def add():
                self.key = (self.track, "new", len(p.added))
                return insert(p, self.track, tick, number, kind=self.instrument)

            controls.append(
                ft.Row(
                    wrap=True,
                    controls=[
                        ft.Dropdown(
                            label="Sound",
                            width=140,
                            value=self.instrument,
                            options=[
                                ft.DropdownOption(key=t, text=t.title())
                                for t in INSTRUMENTS
                            ],
                            on_select=lambda e: setattr(
                                self, "instrument", e.control.value
                            ),
                        ),
                        ft.FilledButton(
                            content=f"Insert {name(number)}",
                            on_click=lambda e: self.commit(add),
                        ),
                        ft.TextButton(
                            content="Cancel", on_click=lambda e: self.select(None)
                        ),
                    ],
                )
            )
        elif focus:
            self.key = focus.key
            key = self.key
            n = focus.note
            changes = next(
                (v[3:] for v in p.edits if v[:3] == key), (int(n.pitch), 0, 100, 100)
            )
            pitch, shift, stretch, volume = changes
            added = key[1] == "new"

            def amend(**kw):
                self.commit(lambda: edit(p, key, **kw))

            def pair(label, down, up):
                return ft.Row(
                    [
                        ft.IconButton(
                            I.REMOVE,
                            icon_size=16,
                            tooltip="Decrease " + label,
                            on_click=lambda e: down(),
                        ),
                        ft.Text(label, size=12),
                        ft.IconButton(
                            I.ADD,
                            icon_size=16,
                            tooltip="Increase " + label,
                            on_click=lambda e: up(),
                        ),
                    ],
                    spacing=0,
                    tight=True,
                )

            controls.append(
                ft.Row(
                    wrap=True,
                    spacing=5,
                    controls=[
                        pair(
                            "Pitch " + name(pitch),
                            lambda: amend(pitch=pitch - 1),
                            lambda: amend(pitch=pitch + 1),
                        ),
                        pair(
                            f"Start {n.start:.2f}s",
                            lambda: amend(shift=shift - 1),
                            lambda: amend(shift=shift + 1),
                        ),
                        pair(
                            f"Length {n.length:.2f}s",
                            lambda: amend(stretch=max(10, stretch - 25)),
                            lambda: amend(stretch=stretch + 25),
                        ),
                        pair(
                            f"Velocity {min(127,round(n.volume*360))}",
                            lambda: amend(volume=max(0, volume - 10)),
                            lambda: amend(volume=volume + 10),
                        ),
                    ],
                )
            )
            controls.append(
                ft.Row(
                    wrap=True,
                    controls=[
                        ft.Text(
                            f"{n.kind.title()}  ·  {n.section.title()}  ·  MIDI {pitch}",
                            size=12,
                        ),
                        ft.TextButton(
                            content="Restore" if focus.removed else "Remove note",
                            on_click=lambda e: (
                                amend(reset=True) if focus.removed else amend(volume=0)
                            ),
                        ),
                        ft.TextButton(
                            content="Reset note",
                            disabled=not focus.changed or added,
                            on_click=lambda e: amend(reset=True),
                        ),
                        ft.TextButton(
                            content="Clear edits",
                            disabled=not (p.edits or p.added),
                            on_click=lambda e: self.editor.change(
                                replace(p, edits=(), added=())
                            ),
                        ),
                    ],
                )
            )
