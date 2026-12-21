import os
import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace
import importlib.util


@unittest.skipUnless(
    importlib.util.find_spec("flet_audio_recorder")
    and importlib.util.find_spec("flet_audio"),
    "voice controls",
)
class VoiceUI(unittest.IsolatedAsyncioTestCase):
    async def test_interrupt_and_close(self):
        from lia.voice_ui import VoicePanel

        app = SimpleNamespace(
            engine=Mock(), page=Mock(), effort="low", conversation_id=3
        )
        v = VoicePanel(app)
        self.assertEqual(len(v.voice.options), 54)
        self.assertFalse(v.running)
        v.mic = AsyncMock()
        v.player = AsyncMock()
        v.detector = Mock()
        v.detector.feed.return_value = (True, [])
        v.running = v.playing = True
        old = v.model.generation
        await v.stream(SimpleNamespace(chunk=b"hello"))
        v.player.pause.assert_awaited_once()
        self.assertFalse(v.valid(old))
        await v.turn(None, old)
        app.engine.respond.assert_not_called()
        await v.close()
        v.mic.cancel_recording.assert_awaited_once()
        self.assertFalse(v.running)

    @unittest.skipUnless(
        os.environ.get("LIA_TEST_SPEECH") == "1",
        "requires installed voice pack",
    )
    async def test_real_speech_interrupts_before_second_answer(self):
        """Use real audio and engine with virtual microphone and speaker endpoints."""
        import numpy as np
        from lia import LiaEngine
        from lia.speech import speak
        from lia.voice_ui import VoicePanel
        from lia.reasoning import Effort

        engine = LiaEngine(defer_packs=True)
        self.addCleanup(engine.close)
        app = Mock(
            engine=engine,
            effort=Effort.AUTO,
            speaker="af_heart",
            conversation_id=engine.memory.create_conversation("audio"),
        )
        tasks = []

        def spawn(fn, *args):
            tasks.append(asyncio.create_task(fn(*args)))

        app.page.run_task = spawn
        panel = VoicePanel(app)
        panel.mic = AsyncMock()
        panel.player = AsyncMock()
        self.addAsyncCleanup(panel.close)
        started = asyncio.Event()
        panel.player.play.side_effect = started.set
        await panel.switch(None)
        self.assertTrue(panel.running, panel.status.value)

        async def feed(text, voice):
            x, rate = await asyncio.to_thread(speak, text, voice)
            samples = np.interp(
                np.arange(0, len(x), rate / 16000), np.arange(len(x)), x
            )
            raw = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes() + bytes(
                32000
            )
            for i in range(0, len(raw), 640):
                await panel.stream(SimpleNamespace(chunk=raw[i : i + 640]))

        await feed("What is the capital of France?", "am_michael")
        await asyncio.wait_for(started.wait(), 40)
        self.assertIn("Paris", panel.reply.value)
        self.assertEqual(panel.player.src[:4], b"RIFF")
        started.clear()
        await feed("How much is fifteen percent of two hundred?", "af_bella")
        panel.player.pause.assert_awaited_once()
        await asyncio.wait_for(started.wait(), 40)
        self.assertIn("= 30", panel.reply.value)
        await panel.state(SimpleNamespace(state=SimpleNamespace(value="completed")))
        await asyncio.wait_for(asyncio.gather(*tasks), 5)
        self.assertFalse(panel.playing)
        self.assertEqual(panel.status.value, "Listening…")

    async def test_cancel_before_microphone_start(self):
        from lia.voice_ui import VoicePanel

        app = SimpleNamespace(
            engine=Mock(), page=Mock(), effort="low", conversation_id=3
        )
        panel = VoicePanel(app)
        panel.mic = AsyncMock()

        async def change_state():
            await panel.lifecycle(SimpleNamespace(state=SimpleNamespace(value="hide")))
            return True

        panel.mic.has_permission.side_effect = change_state
        await panel.switch(None)
        panel.mic.start_recording.assert_not_awaited()
        self.assertFalse(panel.running)
        await panel.close()

    async def test_caption_never_becomes_a_chat_message(self):
        from lia.voice_ui import VoicePanel

        app = SimpleNamespace(
            engine=Mock(), page=Mock(), effort="low", conversation_id=5
        )
        panel = VoicePanel(app)
        panel.running = True
        panel.detector = Mock(active=True)
        panel.mic = AsyncMock()
        with patch("lia.voice_ui.transcribe", return_value="I have a") as decode:
            await panel.preview([1], 0)
            self.assertIn("I have a", panel.heard.value)
            self.assertTrue(panel.heard.visible)
            await panel.interrupt()
            self.assertFalse(panel.heard.visible)
            await panel.preview([1], 0)
            self.assertEqual(decode.call_count, 1)
        app.engine.respond.assert_not_called()
        await panel.close()

    async def test_selected_input_and_noise_setting(self):
        from lia.voice_ui import VoicePanel

        app = SimpleNamespace(
            engine=Mock(), page=Mock(), effort="low", conversation_id=3
        )
        panel = VoicePanel(app)
        config = panel.mic.configuration
        panel.mic = AsyncMock()
        panel.mic.configuration = config
        dev = SimpleNamespace(id="21", label="Headset")
        panel.mic.get_input_devices.return_value = [dev]
        await panel.enumerate_mics()
        panel.device.value = "21"
        panel.clean.value = False
        with patch("lia.voice_ui.Detector"):
            await panel.switch(None)
        self.assertIs(config.device, dev)
        self.assertFalse(config.suppress_noise)
        self.assertTrue(panel.device.disabled)
        await panel.close()
        self.assertFalse(panel.device.disabled)

    async def test_transcript_review_is_private_until_sent(self):
        from lia.voice_ui import VoicePanel
        from lia.reasoning import Effort

        app = Mock(
            engine=Mock(), effort=Effort.AUTO, conversation_id=21, speaker="af_heart"
        )
        panel = VoicePanel(app)
        self.addAsyncCleanup(panel.close)
        panel.mic = AsyncMock()
        panel.detector = Mock()
        panel.player = AsyncMock()
        panel.running = True
        panel.review.value = True
        with patch("lia.voice_ui.transcribe", return_value="wrong phrase"):
            await panel.turn([], 0)
            await panel.stream(SimpleNamespace(chunk=b"1234"))
            panel.detector.feed.assert_not_called()
            self.assertTrue(panel.correction.visible)
            self.assertEqual(panel.draft.value, "wrong phrase")
            await panel.discard_draft(None)
            self.assertFalse(panel.correction.visible)
            self.assertEqual(panel.draft.value, "")
            await panel.turn([], panel.model.generation)
        self.assertTrue(panel.correction.visible)
        panel.draft.value = "/music 5s"
        await panel.submit_draft(None)
        app.engine.respond.assert_not_called()
        panel.draft.value = "What are we gonna do?"
        app.engine.respond.return_value = SimpleNamespace(
            text="Try a riddle.", message_id=7
        )
        with patch("lia.voice_ui.phrases", return_value=[]):
            await panel.submit_draft(None)
            await panel.submit_draft(None)
        app.engine.respond.assert_called_once()
        self.assertEqual(app.engine.respond.call_args.args[0], "What are we gonna do?")
        self.assertFalse(panel.correction.visible)
        self.assertTrue(panel.reply.visible)
