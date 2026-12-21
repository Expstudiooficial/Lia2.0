"""Explicit microphone session. Local recognition and cancellable speech playback."""

import asyncio
import time
import flet as ft
from .speech import SPEAKERS, Detector, transcribe, speak, wav
from .voice import LiaVoice, transcript, phrases


class VoicePanel:
    def __init__(self, app):
        import flet_audio as audio
        import flet_audio_recorder as rec

        self.app = app
        self.page = app.page
        self.model = LiaVoice(app.engine, app.conversation_id, app.effort)
        self.mic = rec.AudioRecorder(
            configuration=rec.AudioRecorderConfiguration(
                encoder=rec.AudioEncoder.PCM16BITS,
                channels=1,
                sample_rate=16000,
                suppress_noise=True,
                cancel_echo=True,
                auto_gain=True,
            ),
            on_stream=self.stream,
        )
        self.player = audio.Audio(on_state_change=self.state)
        self.detector = None
        self.closed = False
        self.session = 0
        self.running = False
        self.playing = False
        self.done = asyncio.Event()
        self.status = ft.Text("Microphone off", weight=ft.FontWeight.BOLD, expand=True)
        self.heard = ft.Text(
            "", selectable=True, size=14, color=ft.Colors.ON_SURFACE_VARIANT
        )
        self.reply = ft.Text("", selectable=True, size=17)
        self.review = ft.Switch(label="Review before sending", value=False)
        self.review_token = None
        self.draft = ft.TextField(
            label="Check what I heard",
            multiline=True,
            min_lines=1,
            max_lines=4,
            border_radius=16,
        )
        self.correction = ft.Column(
            [
                self.draft,
                ft.Row(
                    [
                        ft.FilledButton(
                            content="Send",
                            icon=ft.Icons.SEND_ROUNDED,
                            on_click=self.submit_draft,
                        ),
                        ft.TextButton(content="Discard", on_click=self.discard_draft),
                    ],
                    wrap=True,
                ),
            ],
            tight=True,
            visible=False,
        )
        self.language = ft.Dropdown(
            label="Listen in",
            value="en",
            options=[
                ft.DropdownOption(key=k, text=v)
                for k, v in (("en", "English"), ("sk", "Slovak"), ("auto", "Auto"))
            ],
        )
        self.voice = ft.Dropdown(
            label="Kokoro voice",
            value=getattr(app, "speaker", "af_heart"),
            options=[
                ft.DropdownOption(
                    key=name, text=f"{name[3:].title()} · {name[:2].upper()}"
                )
                for name in SPEAKERS
            ],
        )
        self.previewing = self.partial = False
        self.last_preview = self.last_meter = 0.0
        self.devices = {}
        self.device = ft.Dropdown(
            label="Microphone",
            value="default",
            expand=True,
            options=[ft.DropdownOption(key="default", text="System default")],
        )
        self.refresh = ft.IconButton(
            ft.Icons.REFRESH, tooltip="Find microphones", on_click=self.enumerate_mics
        )
        self.clean = ft.Switch(label="Noise suppression", value=True)
        self.speed = ft.Slider(
            min=0.7, max=1.4, value=1.0, divisions=14, label="{value}×", expand=True
        )
        self.live = ft.Switch(label="Live captions", value=True)
        self.level = ft.ProgressBar(
            value=0, height=6, border_radius=6, color=ft.Colors.PRIMARY
        )
        self.log = ft.Column(tight=True, spacing=6)
        self.toggle = ft.FilledButton(
            content="Start listening", icon=ft.Icons.MIC_NONE, on_click=self.switch
        )
        self.options = ft.Column(
            [
                ft.Row([self.device, self.refresh]),
                ft.ResponsiveRow([self.language, self.voice], run_spacing=12),
                ft.Row([ft.Text("Speech rate", size=13), self.speed]),
                ft.Row([self.clean, self.live], wrap=True),
            ],
            tight=True,
            visible=False,
            spacing=12,
        )
        self.settings_button = ft.TextButton(
            content="Voice settings", icon=ft.Icons.TUNE, on_click=self.toggle_settings
        )
        self.dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("LIA Voice"),
            on_dismiss=self.close,
            content=ft.Column(
                width=460,
                height=275,
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=12,
                controls=[
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.GRAPHIC_EQ, color=ft.Colors.PRIMARY),
                            self.status,
                        ]
                    ),
                    self.level,
                    self.heard,
                    self.correction,
                    self.reply,
                    ft.Row(
                        [
                            self.toggle,
                            ft.OutlinedButton(
                                content="Interrupt", on_click=self.interrupt
                            ),
                        ],
                        wrap=True,
                    ),
                    self.review,
                    ft.Text(
                        "Audio stays on this device. Only sent transcripts appear in chat.",
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Divider(height=1),
                    self.settings_button,
                    self.options,
                    self.log,
                ],
            ),
            actions=[ft.TextButton(content="End session", on_click=self.finish)],
        )
        self.language.col = self.voice.col = {"xs": 12, "sm": 6}
        self.heard.visible = self.reply.visible = False
        self.previous_lifecycle = getattr(
            self.page, "on_app_lifecycle_state_change", None
        )
        self.previous_disconnect = getattr(self.page, "on_disconnect", None)
        self.page.on_app_lifecycle_state_change = self.lifecycle
        self.page.on_disconnect = self.close

    def toggle_settings(self, e):
        self.options.visible = not self.options.visible
        self.settings_button.content = (
            "Hide voice settings" if self.options.visible else "Voice settings"
        )
        self.resize()
        self.page.update()

    def resize(self):
        height = 275 + (272 if self.options.visible else 0)
        if self.correction.visible:
            height += 160
        if self.heard.visible or self.reply.visible:
            height += 145
        if self.log.controls:
            height += 85
        self.dialog.content.height = min(height, 670)

    def clear_draft(self):
        self.review_token = None
        self.review.disabled = False
        self.draft.value = ""
        self.correction.visible = False

    async def discard_draft(self, e):
        if self.review_token is not None:
            self.clear_draft()
            await self.interrupt()

    async def submit_draft(self, e):
        token = self.review_token
        if token is None or not self.valid(token):
            return
        text = transcript(self.draft.value or "")
        if not text or text.startswith("/"):
            self.show("Enter a message. Use chat for commands.")
            return
        self.clear_draft()
        await self.turn(None, token, approved=text)

    def show(self, text):
        if not self.closed:
            self.status.value = text
            self.resize()
            self.page.update()

    async def enumerate_mics(self, e=None):
        if self.running or self.closed:
            return
        try:
            available = await self.mic.get_input_devices()
            if self.running or self.closed:
                return
            self.devices = {str(d.id): d for d in available}
            self.device.options = [
                ft.DropdownOption(key="default", text="System default")
            ]
            for k, d in self.devices.items():
                self.device.options.append(
                    ft.DropdownOption(key=k, text=d.label or "Microphone " + k)
                )
            if self.device.value not in self.devices:
                self.device.value = "default"
            self.show("Microphone off")
        except Exception:
            self.show("Using the system microphone")

    def configure(self, active):
        for field in (self.device, self.refresh, self.clean, self.language):
            field.disabled = active

    async def lifecycle(self, e):
        if e.state.value in ("hide", "pause", "detach", "inactive") and (
            self.running or self.toggle.disabled
        ):
            await self.stop()

    async def finish(self, e):
        await self.close(e)
        self.page.pop_dialog()

    async def close(self, e=None):
        if self.closed:
            return
        self.closed = True
        await self.stop()
        self.page.on_app_lifecycle_state_change = self.previous_lifecycle
        self.page.on_disconnect = self.previous_disconnect
        # Release bound callbacks so Flet can collect both audio services.
        self.player.on_state_change = None
        self.mic.on_stream = None
        self.app.voice_panel = None

    async def stop(self):
        self.session += 1
        self.running = False
        await self.interrupt()
        if self.detector:
            self.detector.close()
            self.detector = None
            try:
                await self.mic.cancel_recording()
            except Exception:
                try:
                    await self.mic.stop_recording()
                except Exception:
                    pass
        self.configure(False)
        self.level.value = 0
        self.toggle.content = "Start listening"
        self.show("Microphone off")

    async def switch(self, e):
        if self.closed or self.toggle.disabled:
            return
        epoch = self.session
        if self.running:
            await self.stop()
            return
        self.toggle.disabled = True
        self.show("Checking microphone…")
        try:
            if not await self.mic.has_permission():
                self.show("Allow microphone access in device settings.")
                return
            if self.closed or self.session != epoch:
                return
            self.configure(True)
            self.detector = await asyncio.to_thread(Detector)
            if self.closed or self.session != epoch:
                self.detector.close()
                self.detector = None
                return
            config = self.mic.configuration
            config.device = self.devices.get(self.device.value)
            config.suppress_noise = self.clean.value
            if not await self.mic.start_recording(configuration=config):
                raise RuntimeError("The microphone could not start.")
            if self.closed or self.session != epoch:
                await self.mic.cancel_recording()
                return
            self.running = True
            self.toggle.content = "Mute mic"
            self.show("Listening…")
        except Exception as exc:
            await self.stop()
            self.show(str(exc))
        finally:
            self.toggle.disabled = False
            if not self.closed:
                self.page.update()

    async def interrupt(self, e=None):
        self.clear_draft()
        self.model.interrupt()
        if self.partial:
            self.partial = False
            self.heard.visible = False
        self.done.set()
        if self.playing:
            self.playing = False
            try:
                await self.player.pause()
            except Exception:
                pass
        if self.running:
            self.show("Listening…")

    async def state(self, e):
        if e.state.value == "completed":
            self.done.set()

    async def stream(self, e):
        if not self.running or not self.detector:
            return
        if self.app.conversation_id != self.model.conversation_id:
            await self.stop()
            return
        # While reviewing, discard incoming audio before VAD or transcription.
        if self.review_token is not None:
            return
        start, segments = self.detector.feed(e.chunk)
        now = time.monotonic()
        if start:
            self.last_preview = now - 0.75
            await self.interrupt()
        if not self.running:
            return
        if now - self.last_meter >= 0.10:
            import numpy as np

            signal = np.frombuffer(
                e.chunk[: len(e.chunk) // 2 * 2], dtype="<i2"
            ).astype("f")
            if signal.size:
                self.level.value = min(1.0, float(np.sqrt(np.mean(signal**2))) / 6500)
                self.last_meter = now
                self.page.update()
        if segments:
            self.partial = False
            self.heard.visible = False
        elif (
            self.live.value
            and self.detector.active
            and not self.previewing
            and now - self.last_preview > 1.85
        ):
            snippet = self.detector.preview()
            if snippet is not None and len(snippet) > 16000:
                self.previewing = True
                self.last_preview = now
                self.page.run_task(self.preview, snippet, self.model.generation)
        for samples in segments:
            token = self.model.generation
            self.page.run_task(self.turn, samples, token)

    async def preview(self, samples, token):
        # A local sliding-window decode. Never send partial text to LIA.
        try:
            if not self.valid(token):
                return
            draft = transcript(
                await asyncio.to_thread(transcribe, samples, self.language.value)
            )
            if (
                self.valid(token)
                and self.detector
                and self.detector.active
                and self.live.value
                and draft
            ):
                self.heard.value = "… " + draft[-270:]
                self.heard.visible = self.partial = True
                self.page.update()
        except (ValueError, RuntimeError, OSError):
            pass
        finally:
            self.previewing = False

    def valid(self, t):
        return (
            self.running
            and not self.closed
            and self.model.generation == t
            and self.app.conversation_id == self.model.conversation_id
        )

    async def turn(self, samples, t, *, approved=None):
        if not self.valid(t) or self.review_token is not None:
            return
        try:
            if approved is None:
                self.show("Transcribing…")
                text = transcript(
                    await asyncio.to_thread(transcribe, samples, self.language.value)
                )
            else:
                text = approved
            if not self.valid(t) or self.review_token is not None:
                return
            if not text or text.lower().strip(" .!?") in (
                "stop",
                "pause",
                "quiet",
                "stop talking",
                "ticho",
            ):
                self.show("Listening…")
                return
            self.partial = False
            if approved is None and self.review.value:
                self.review_token = t
                self.draft.value = text
                self.correction.visible = self.review.disabled = True
                self.heard.visible = False
                self.level.value = 0
                self.show("Review · Input ignored until you send or discard")
                return
            if self.reply.visible:
                self.log.controls[0:0] = [
                    ft.Text(self.previous_text, size=13, selectable=True),
                    ft.Text("LIA · " + self.reply.value, size=13, selectable=True),
                ]
                del self.log.controls[6:]
                self.reply.visible = False
            self.heard.value = "You · " + text
            self.heard.visible = True
            if text.startswith("/"):
                self.show("Type slash commands in chat.")
                return
            self.show("Thinking…")
            stamp = time.time()
            limits = getattr(getattr(self.app, "shell", None), "limits", None)
            from .deliberation import Limits

            result = await asyncio.to_thread(
                self.model.answer,
                text,
                t,
                limits if isinstance(limits, Limits) else None,
            )
            if (
                not self.closed
                and self.app.conversation_id == self.model.conversation_id
            ):
                self.app._add_bubble("user", text, stamp)
                self.app._add_bubble(
                    "lia", result.text, time.time(), message_id=result.message_id
                )
                self.app.last_message = text
                self.app.last_response = result
                self.page.update()
            if not self.valid(t):
                return
            self.previous_text = self.heard.value
            self.reply.value = result.text[:540]
            self.reply.visible = True
            if hasattr(self.app, "_maybe_title_conversation"):
                self.app._maybe_title_conversation(text)
                self.app._refresh_drawer()
            self.app.speaker = self.voice.value
            for phrase in phrases(result.text):
                self.show("Preparing voice…")
                audio, rate = await asyncio.to_thread(
                    speak, phrase, self.app.speaker, float(self.speed.value)
                )
                if not self.valid(t):
                    return
                self.player.src = wav(audio, rate)
                self.done.clear()
                self.playing = True
                self.show("Speaking · Talk or tap to interrupt")
                await self.player.play()
                if not self.valid(t):
                    return
                await asyncio.wait_for(self.done.wait(), len(audio) / rate + 6)
                if not self.valid(t):
                    return
                self.playing = False
            self.show("Listening…")
        except Exception as exc:
            if self.valid(t):
                await self.interrupt()
                self.show(f"Listening · {str(exc) or 'Playback timed out'}")
