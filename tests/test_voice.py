import importlib.util
import unittest
from unittest.mock import Mock, patch
from lia.voice import LiaVoice, transcript, spoken, phrases
from lia.speech import SPEAKERS
from lia.music import parse, score


class VoiceTests(unittest.TestCase):
    def test_same_chat(self):
        engine = Mock()
        profile = LiaVoice(engine, 17)
        profile.answer("hello")
        engine.respond.assert_called_once_with(
            "hello", effort=profile.effort, conversation_id=17, store_as="hello"
        )
        self.assertIs(profile.engine.templates, engine.templates)
        old = profile.generation
        self.assertNotEqual(profile.interrupt(), old)

    def test_speech(self):
        self.assertEqual(transcript("Hey, Leah!"), "Hey, Lia!")
        self.assertEqual(transcript("My name is Leah"), "My name is Leah")
        self.assertEqual(transcript("[Music]"), "")
        self.assertNotIn("print", spoken("```py\nprint(12)\n```"))
        self.assertEqual(list(phrases("Hi. What's next?")), ["Hi.", "What's next?"])

    def test_pulse(self):
        from lia.projects import save, load
        import tempfile
        from pathlib import Path

        self.assertEqual(len(set(SPEAKERS)), 54)
        song = parse("/music folk 9s singer af_heart sing paper airplanes fly")
        self.assertEqual(song.singer, "af_heart")
        self.assertEqual(
            [e.lyric for e in score(song) if e.kind == "singer"][:3],
            ["paper", "airplanes", "fly"],
        )
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(load(save(song, Path(d) / "a.wav")), song)
        self.assertEqual(parse("use singer am_michael", song).syllables, song.syllables)
        self.assertEqual(parse("use singer luna", song).syllables, ())
        for q in ("/music singer af_fake", "/music singer am_echo sing " + "one " * 33):
            with self.assertRaises(ValueError):
                parse(q)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "optional voice extra")
    def test_frequency(self):
        import numpy as np
        from lia.pitched_voice import pitched, source

        source.cache_clear()
        tone = np.sin(2 * np.pi * 175 * np.arange(24000) / 24000)
        with patch("lia.speech.speak", return_value=(tone, 24000)):
            x = pitched("af_heart", "blue", np.arange(44100) / 44100, 220, 1)
        f = np.argmax(abs(np.fft.rfft(x)))
        self.assertLess(abs(f - 220), 6)
        source.cache_clear()

    def test_spoken_quantities(self):
        from lia import LiaEngine

        engine = LiaEngine(defer_packs=True)
        self.addCleanup(engine.close)
        voice = LiaVoice(engine, engine.memory.create_conversation("talk"))
        self.assertIn("= 30", voice.answer("How much is 15% of 200?").text)
        self.assertIn(
            "Ethan", voice.answer("Nora has seven more books than Ethan.").text
        )
        self.assertIn("13 books", voice.answer("Thirteen.").text)
        self.assertIn("20 books", voice.answer("How many books does Nora have?").text)
