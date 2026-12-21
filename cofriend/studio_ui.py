"""Non-destructive scene and score editor for Cofriend."""

from dataclasses import replace
from io import BytesIO
import threading
import time
import flet as ft
from .atlas import COLORS
from .prism import Picture, draw, library
from .music import score
from .score import section, revise
from .scene_edit import dimensions, QHD


def timeline(song):
    if song.arranger >= 2:
        from .genres import spans

        return [(n, a * 60 / song.bpm, b * 60 / song.bpm) for n, a, b in spans(song)]
    bars = []
    for beat in range(0, (song.seconds * song.bpm + 59) // 60, 4):
        name = section(song, beat)
        end = min(song.seconds, (beat + 4) * 60 / song.bpm)
        if bars and bars[-1][0] == name:
            bars[-1] = (name, bars[-1][1], end)
        else:
            bars.append((name, beat * 60 / song.bpm, end))
    return bars


def preview(pic):
    w, h = dimensions(pic)
    factor = min(1, 420 / max(w, h))
    im = draw(
        replace(
            pic,
            traced=False,
            resolution=(max(1, round(w * factor)), max(1, round(h * factor))),
        ),
        library(),
    )
    buf = BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def options(items):
    return [ft.DropdownOption(key=x, text=x.title()) for x in items]


class Editor:
    def __init__(self, app):
        self.app = app
        self.page = app.page
        self.chat = app.conversation_id
        engine = app.engine
        self.ctx = engine.studio_snapshot(self.chat)
        from .sheet_ui import Sheet

        self.sheet = Sheet(self)
        self.pane = "Arrange"
        self.cancel = threading.Event()
        self.body = ft.Column(width=670, tight=True, scroll=ft.ScrollMode.AUTO)
        self.dialog = ft.AlertDialog(
            title=ft.Text("Creative Studio"),
            on_dismiss=self.dismiss,
            content=self.body,
            actions=[ft.TextButton(content="Close", on_click=self.close)],
        )
        self.generation = 0
        self.pending = False
        self.pick(
            self.ctx.get("last_intent") == "music"
            and self.ctx.get("song")
            or self.ctx.get("picture")
            or self.ctx.get("song")
        )

    def dismiss(self, e=None):
        self.sheet.halt()
        self.cancel.set()
        self.generation += 1

    def close(self, e=None):
        self.dismiss()
        self.generation += 1
        self.page.pop_dialog()

    def pick(self, p):
        self.sheet.halt()
        self.pane = "Arrange"
        self.p = p
        self.past = []
        self.future = []
        self.selected = 0
        self.show()

    def change(self, p):
        if p == self.p:
            return
        self.sheet.halt()
        if not isinstance(p, Picture) and (p.edits or p.added):
            try:
                score(p)
            except ValueError as exc:
                self.sheet.error = str(exc)
                self.app._snack(str(exc))
                return
        self.past = (self.past + [self.p])[-16:]
        self.future = []
        self.p = p
        self.show()

    def history(self, undo):
        self.sheet.halt()
        src, dest = (self.past, self.future) if undo else (self.future, self.past)
        if src:
            dest.append(self.p)
            self.p = src.pop()
            self.show()

    def command(self, text):
        self.close()
        self.app._prefill(text)

    def switch(self, mode):
        self.sheet.halt()
        self.pane = mode
        self.show()

    def show(self):
        self.generation += 1
        controls = self.body.controls
        controls.clear()
        song = self.p is not None and not isinstance(self.p, Picture)
        self.dialog.title.value = (
            "Pulse Studio" if song else "Prism Studio" if self.p else "Creative Studio"
        )
        buttons = []
        for key, label, prompt in (
            (
                "picture",
                "Prism",
                "/image template character/fox/crown square night seed 7",
            ),
            ("song", "Pulse", "/music lofi piano 16s wav seed 7"),
        ):
            obj = self.ctx.get(key)
            buttons.append(
                ft.OutlinedButton(
                    content=label if obj else "New " + label,
                    on_click=lambda e, o=obj, q=prompt: (
                        self.pick(o) if o else self.command(q)
                    ),
                )
            )
        if song:
            buttons = [
                (
                    ft.FilledTonalButton(
                        content=name, on_click=lambda e, v=name: self.switch(v)
                    )
                    if self.pane == name
                    else ft.TextButton(
                        content=name, on_click=lambda e, v=name: self.switch(v)
                    )
                )
                for name in (
                    ("Arrange", "Piano roll", "Voice", "Effects")
                    if self.p.arranger >= 2
                    else ("Arrange", "Voice", "Effects")
                )
            ]
        controls.append(ft.Row(wrap=True, controls=buttons))
        if not self.p:
            controls.append(
                ft.Row(
                    wrap=True,
                    controls=[
                        ft.OutlinedButton(
                            content=name, on_click=lambda e, q=prompt: self.command(q)
                        )
                        for name, prompt in (
                            ("Archipelago", "/image islands sunset"),
                            ("Canyon", "/image canyon dawn"),
                            ("Bossa nova", "/music bossa g major 16s wav"),
                            ("Reggae", "/music reggae c major 16s wav"),
                            ("Film score", "/music cinematic 20s wav"),
                            ("Lake print", "/image pagoda sunset"),
                            ("Jellyfish", "/image jellyfish night"),
                            ("Sculta", "/image 3d teal orrery square 2k"),
                            ("Sculpture", "/image 3d gold metal knot night"),
                            ("Swing", "/music jazz 16s wav"),
                            ("Fingerstyle", "/music folk g major 16s wav"),
                            ("Chiptune", "/music arcade 16s wav"),
                            ("Chamber", "/music classical 16s wav"),
                        )
                    ],
                )
            )
        if self.p is None:
            controls.append(
                ft.Text(
                    "Start a scene or track. Return here after generating it to edit layers or arrange the song."
                )
            )
        else:
            if isinstance(self.p, Picture):
                self.layers(controls)
            else:
                self.tracks(controls)
            controls.append(
                ft.Row(
                    wrap=True,
                    controls=[
                        ft.TextButton(
                            content="Undo",
                            disabled=not self.past,
                            on_click=lambda e: self.history(True),
                        ),
                        ft.TextButton(
                            content="Redo",
                            disabled=not self.future,
                            on_click=lambda e: self.history(False),
                        ),
                        ft.FilledButton(content="Render copy", on_click=self.export),
                    ],
                )
            )
        self.page.update()

    def layers(self, controls):
        p = self.p
        thumb = ft.Image(src="", height=162, fit=ft.BoxFit.CONTAIN, visible=False)
        loading = ft.Text("Preparing preview…", size=12)
        controls.extend(
            [ft.Container(content=thumb, alignment=ft.Alignment.CENTER), loading]
        )
        ticket = self.generation

        def paint():
            try:
                result = preview(p)
            except Exception as exc:
                if ticket == self.generation:
                    loading.value = str(exc)
                    self.page.update()
                return
            if ticket == self.generation:
                thumb.src = result
                thumb.visible = True
                loading.value = "Preview · " + (p.recipe or p.scene)
                self.page.update()

        self.page.run_thread(paint)
        controls.append(
            ft.Dropdown(
                label="Light",
                value=p.palette,
                options=options(library()["palettes"]),
                on_select=lambda e: self.change(replace(p, palette=e.control.value)),
            )
        )
        size = QHD[p.shape]
        w, h = dimensions(p)
        controls.append(
            ft.Row(
                wrap=True,
                controls=[
                    ft.Text(f"Output   {w} × {h}"),
                    ft.OutlinedButton(
                        content="Standard",
                        disabled=not p.resolution,
                        on_click=lambda e: self.change(replace(p, resolution=())),
                    ),
                    ft.OutlinedButton(
                        content=f"2K   {size[0]} × {size[1]}",
                        disabled=p.resolution == size,
                        on_click=lambda e: self.change(replace(p, resolution=size)),
                    ),
                ],
            )
        )
        if not p.layers:
            return
        i = min(self.selected, len(p.layers) - 1)
        a = p.layers[i]

        def select(e):
            self.selected = int(e.control.value)
            self.show()

        def adjust(**changes):
            layers = list(p.layers)
            layers[i] = replace(a, **changes)
            self.change(replace(p, layers=tuple(layers)))

        controls.append(
            ft.Dropdown(
                label="Layer",
                value=str(i),
                options=[
                    ft.DropdownOption(key=str(j), text=f"{j+1}  {v.name.title()}")
                    for j, v in enumerate(p.layers)
                ],
                on_select=select,
            )
        )
        controls.append(
            ft.Row(
                wrap=True,
                spacing=4,
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.CIRCLE,
                        icon_color=c,
                        tooltip=name,
                        on_click=lambda e, n=name: adjust(color=n),
                    )
                    for name, c in COLORS.items()
                ],
            )
        )
        for key, label, maximum in (
            ("x", "X", 100),
            ("y", "Y", 100),
            ("size", "Size", 120),
            ("angle", "Rotate", 360),
        ):
            scale = 1 if key == "angle" else 100
            controls.append(
                ft.Row(
                    controls=[
                        ft.Text(label, width=52),
                        ft.Slider(
                            expand=True,
                            min=5 if key == "size" else 0,
                            max=maximum,
                            divisions=maximum,
                            value=getattr(a, key) * scale % 360,
                            label="{value}",
                            on_change_end=lambda e, k=key, s=scale: adjust(
                                **{k: e.control.value / s}
                            ),
                        ),
                    ]
                )
            )
        controls.append(
            ft.TextButton(
                content="Remove layer",
                on_click=lambda e: self.change(
                    replace(p, layers=p.layers[:i] + p.layers[i + 1 :])
                ),
            )
        )

    def tracks(self, controls):
        p = self.p
        from .speech import SPEAKERS
        from .music import parse

        bars = timeline(p)
        if self.pane == "Piano roll":
            self.sheet.draw(controls)
            return
        if self.pane == "Effects":
            for key, cap in (
                ("compression", 100),
                ("treble", 100),
                ("delay", 100),
                ("reverb", 100),
                ("width", 180),
            ):
                controls.append(ft.Text(key.title()))
                controls.append(
                    ft.Slider(
                        min=0,
                        max=cap,
                        value=getattr(p, key),
                        divisions=cap // 5,
                        label="{value}%",
                        on_change_end=lambda e, k=key: self.change(
                            replace(p, **{k: int(e.control.value)})
                        ),
                    )
                )
            return
        if self.pane == "Voice":
            singer = ft.Dropdown(
                label="Kokoro · melodic speech",
                value=(
                    p.singer
                    if p.singer in SPEAKERS
                    else getattr(self.app, "speaker", "af_heart")
                ),
                options=options(SPEAKERS),
            )
            words = ft.TextField(
                label="English lyric · up to 32 short words",
                value=" ".join(p.syllables) or "follow the river and carry me home",
                max_length=220,
            )

            def apply_voice(e):
                try:
                    self.change(
                        parse(
                            f"/music remix singer {singer.value} sing {words.value}", p
                        )
                    )
                except ValueError as exc:
                    words.error = str(exc)
                    self.page.update()

            controls.extend(
                [
                    singer,
                    words,
                    ft.Row(
                        wrap=True,
                        controls=[
                            ft.OutlinedButton(
                                content="Set vocal", on_click=apply_voice
                            ),
                            ft.OutlinedButton(
                                content="Instrumental",
                                on_click=lambda e: self.change(
                                    replace(p, singer="", syllables=())
                                ),
                            ),
                        ],
                    ),
                ]
            )
            return
        import os

        if os.getenv("LIA_WAV_ONLY") != "1":
            controls.append(
                ft.Dropdown(
                    label="Output",
                    options=options(["wav", "mp4"]),
                    value=p.output,
                    on_select=lambda e: self.change(replace(p, output=e.control.value)),
                )
            )

        controls.append(
            ft.Text(f"{p.seconds} seconds   ·   {p.bpm} BPM   ·   {p.style.title()}")
        )
        controls.append(
            ft.Row(
                spacing=2,
                controls=[
                    ft.Container(
                        expand=max(1, round((end - start) * 100)),
                        height=28,
                        bgcolor={
                            "intro": "#546d93",
                            "verse": "#3f847d",
                            "chorus": "#bb7047",
                            "bridge": "#835fb5",
                            "outro": "#566981",
                            "breakdown": "#556399",
                            "instrumental": "#557D6C",
                            "drop": "#A85469",
                        }[name],
                        border_radius=4,
                        tooltip=f"{name} {start:.1f}–{end:.1f}s",
                        content=ft.Text(
                            name[0].upper(),
                            text_align=ft.TextAlign.CENTER,
                            color="#ffffff",
                        ),
                    )
                    for name, start, end in bars
                ],
            )
        )
        labels = list(dict.fromkeys(x[0] for x in bars))
        choice = ft.Dropdown(
            label="Section", options=options(labels), value=labels[0], expand=True
        )
        controls.append(
            ft.Row(
                controls=[
                    choice,
                    ft.OutlinedButton(
                        content="Regenerate",
                        on_click=lambda e: self.change(
                            revise("regenerate " + choice.value, p)
                        ),
                    ),
                ]
            )
        )
        controls.append(
            ft.Slider(
                min=60,
                max=180,
                divisions=120,
                value=p.bpm,
                label="{value} BPM",
                on_change_end=lambda e: self.change(
                    replace(p, bpm=int(e.control.value))
                ),
            )
        )
        events = score(replace(p, muted=(), solo="", gains=(), levels=()))
        for name in dict.fromkeys(n.track for n in events):
            controls.append(
                ft.Slider(
                    min=0,
                    max=200,
                    divisions=40,
                    value=dict(p.levels).get(name, 100),
                    label=name.title() + " · {value}%",
                    on_change_end=lambda e, n=name: self.change(
                        parse(f"set {n} to {int(e.control.value)}%", p)
                    ),
                )
            )
            controls.append(
                ft.Row(
                    controls=[
                        ft.Text(name.title(), expand=True),
                        ft.TextButton(
                            content="Unmute" if name in p.muted else "Mute",
                            on_click=lambda e, n=name: self.change(
                                revise(("unmute " if n in p.muted else "mute ") + n, p)
                            ),
                        ),
                        ft.TextButton(
                            content="All" if p.solo == name else "Solo",
                            on_click=lambda e, n=name: self.change(
                                revise(("unsolo " if p.solo == n else "solo ") + n, p)
                            ),
                        ),
                    ]
                )
            )
        bars = timeline(p)
        from .genres import GENRES

        controls.extend(
            [
                ft.Dropdown(
                    label="Ensemble",
                    value=p.style,
                    options=options(GENRES),
                    on_select=lambda e: self.change(
                        replace(
                            p,
                            style=e.control.value,
                            arranger=max(2, p.arranger),
                            bpm=GENRES[e.control.value].bpm,
                        )
                    ),
                ),
                ft.Text("Energy and arrangement"),
                ft.Slider(
                    min=0,
                    max=100,
                    divisions=20,
                    value=p.energy,
                    label="{value}%",
                    on_change_end=lambda e: self.change(
                        replace(
                            p, arranger=max(2, p.arranger), energy=int(e.control.value)
                        )
                    ),
                ),
                ft.Switch(
                    label="Vocal harmonies",
                    value=p.harmonies,
                    disabled=not p.singer,
                    on_change=lambda e: self.change(
                        replace(
                            p, arranger=max(2, p.arranger), harmonies=e.control.value
                        )
                    ),
                ),
            ]
        )

    def export(self, event):
        self.sheet.halt()
        if self.pending or self.app._busy or self.chat != self.app.conversation_id:
            return
        self.pending = True
        self.app._busy = True
        self.generation += 1
        self.body.controls = [
            ft.ProgressBar(),
            ft.Text("Rendering a new copy…"),
            ft.TextButton(content="Cancel", on_click=self.close),
        ]
        self.page.update()

        def worker():
            try:
                text, mid = self.app.engine.render_project(
                    self.chat, self.p, self.cancel
                )
                if self.cancel.is_set():
                    return
                self.close()
                if self.chat == self.app.conversation_id:
                    self.app._add_bubble("lia", text, time.time(), message_id=mid)
                    self.app._refresh_drawer()
            except Exception as exc:
                if not self.cancel.is_set():
                    self.close()
                    self.app._snack(str(exc))
            finally:
                self.app._busy = False
                self.page.update()

        self.page.run_thread(worker)
