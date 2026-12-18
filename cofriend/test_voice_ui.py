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
