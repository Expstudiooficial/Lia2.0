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
