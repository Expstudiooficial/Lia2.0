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
        self.running = False
        self.playing = False
        self.done = asyncio.Event()
        self.status = ft.Text("Microphone off", weight=ft.FontWeight.BOLD)
        self.heard = ft.Text("", selectable=True)
        self.reply = ft.Text("", selectable=True)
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
        self.toggle = ft.FilledButton(content="Start listening", on_click=self.switch)
        self.dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("LIA Voice"),
            on_dismiss=self.close,
            content=ft.Column(
                width=420,
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    ft.Text(
                        "Local audio · Transcripts stay in this chat. Use headphones to prevent echo.",
                        size=12,
                    ),
                    self.language,
                    self.voice,
                    self.status,
                    self.heard,
                    self.reply,
                    ft.Row(
                        wrap=True,
                        controls=[
                            self.toggle,
                            ft.OutlinedButton(
                                content="Interrupt", on_click=self.interrupt
                            ),
                        ],
                    ),
                ],
            ),
            actions=[ft.TextButton(content="End session", on_click=self.finish)],
        )
        self.page.on_app_lifecycle_state_change = self.lifecycle
        self.page.on_disconnect = self.close

    def show(self, text):
        if not self.closed:
            self.status.value = text
            self.page.update()

    async def lifecycle(self, e):
        if e.state.value in ("hide", "pause", "detach", "inactive") and self.running:
            await self.stop()

    async def finish(self, e):
        await self.close(e)
        self.page.pop_dialog()

    async def close(self, e=None):
        if self.closed:
            return
        self.closed = True
        await self.stop()
        self.page.on_app_lifecycle_state_change = None
        self.page.on_disconnect = None
        self.app.voice_panel = None

    async def stop(self):
        self.running = False
        await self.interrupt()
        if self.detector:
            self.detector.close()
            self.detector = None
            try:
                await self.mic.cancel_recording()
            except Exception:
                await self.mic.stop_recording()
        self.toggle.content = "Start listening"
        self.show("Microphone off")

    async def switch(self, e):
        if self.running:
            await self.stop()
            return
        self.toggle.disabled = True
        self.show("Checking microphone…")
        try:
            if not await self.mic.has_permission():
                self.show("Allow microphone access in device settings.")
                return
            if self.closed:
                return
            self.detector = Detector()
            if not await self.mic.start_recording():
                raise RuntimeError("The microphone could not start.")
            if self.closed:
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
        self.model.interrupt()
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
        start, segments = self.detector.feed(e.chunk)
        if start:
            await self.interrupt()
        for samples in segments:
            token = self.model.generation
            self.page.run_task(self.turn, samples, token)

    def valid(self, t):
        return (
            self.running
            and not self.closed
            and self.model.generation == t
            and self.app.conversation_id == self.model.conversation_id
        )

    async def turn(self, samples, t):
        if not self.valid(t):
            return
        try:
            self.show("Transcribing…")
            text = transcript(
                await asyncio.to_thread(transcribe, samples, self.language.value)
            )
            if not self.valid(t):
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
            self.heard.value = "You · " + text
            if text.startswith("/"):
                self.show("Type slash commands in chat.")
                return
            self.show("Thinking…")
            self.app._add_bubble("user", text, time.time())
            result = await asyncio.to_thread(self.model.answer, text)
            if self.app.conversation_id == self.model.conversation_id:
                self.app._add_bubble(
                    "lia", result.text, time.time(), message_id=result.message_id
                )
                self.app.last_message = text
                self.app.last_response = result
                self.page.update()
            if not self.valid(t):
                return
            self.reply.value = result.text[:540]
            self.app.speaker = self.voice.value
            for phrase in phrases(result.text):
                self.show("Preparing voice…")
                audio, rate = await asyncio.to_thread(speak, phrase, self.app.speaker)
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
