import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path

from lia.engine import LiaEngine
from lia.music import parse, compose
from lia.programming import run_python_safely


class Skills(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = LiaEngine(defer_packs=True)

    def setUp(self):
        self.chat = self.engine.memory.create_conversation("New")

    def ask(self, msg):
        return self.engine.respond(msg, conversation_id=self.chat).text

    def test_compare(self):
        self.ask("Liam is younger than Aria")
        self.ask("Milo is younger than Liam")
        self.assertIn("Aria", self.ask("Who is oldest?"))
        self.assertIn("No.", self.ask("Is Milo older than Aria?"))
        self.assertIn("Liam", self.ask("why?"))
        self.assertIn("conflict", self.ask("Aria is younger than Milo"))
        self.assertIn("can't establish", self.ask("Is Aria older than Leo?"))

    def test_event(self):
        self.ask("My team call is at 9am")
        self.ask("move it to 12:45")
        self.ask("My flight is at 6pm")
        self.ask("move it to 28:00")
        self.ask("hello")
        self.assertIn("12:45", self.ask("When is my team call?"))
        self.assertIn("6:00 pm", self.ask("When is my flight?"))
        other = self.engine.memory.create_conversation("Other")
        self.assertNotIn("6:00 pm",self.engine.respond("When is my flight?", conversation_id=other).text)

    def test_group(self):
        for prompt, expected in [
            ("Python group records by team and sum points", 6),
            ("use average instead",3),("skip missing fields",3),
            ("min points",0),("max points",6),("count rows",2)]:
            answer = self.ask(prompt)
            code = answer.split("```" + "python\n")[1].split("```")[0]
            rows = [dict(team="a",points=0),dict(team="a",points=6),dict(team="b",points=4)]
            if prompt=="skip missing fields":
                rows.extend([{},dict(team="a",points=None)])
            run = run_python_safely(code + f"\nassert summarize({rows!r}) == {{'a':{expected},'b':{1 if prompt=='count rows' else 4}}}\nassert summarize([])=={{}}")
            self.assertTrue(run.ok,run.stderr)

    @patch("lia.music.render",return_value=Path.cwd()/"Pulse-example.mp4")
    def test_layers(self, render):
        self.ask("Make a piano song with guitar seed 42")
        self.ask("add strings and voices")
        self.ask("remove guitar")
        self.assertEqual(render.call_args.args[0].parts, ("piano","strings","choir"))
        self.ask("what is 2 + 5?")
        self.ask("make it faster")
        self.assertEqual(render.call_count,3)
        self.ask("/music remix add flute")
        self.assertEqual(render.call_args.args[0].seed,42)
        self.assertIn("flute",render.call_args.args[0].parts)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "optional media tools")
    def test_audio(self):
        import numpy as np
        samples = []
        for part in ("piano","guitar","strings","bells","flute","choir"):
            current = compose(parse(f"/music ambient 2s seed 11 {part}"))
            for prior in samples:
                self.assertGreater(np.std(current.astype(float)-prior),100)
            samples.append(current)

    def test_traceback(self):
        message = 'Traceback (most recent call last):\n  File "main.py", line 5\n  File "app.py", line 91\nNameError: name \'itemCount\' is not defined'
        reply = self.ask(message)
        self.assertIn("91",reply)
        self.assertIn("itemCount",reply)
        self.assertIn("enumerate",self.ask("IndexError: list index out of range"))

    def test_mutes(self):
        song = parse("/music house piano guitar choir")
        edit = parse("remove guitar and drums", song)
        self.assertFalse(edit.drums)
        self.assertEqual(edit.parts, ("piano","choir"))

    def test_story(self):
        self.assertIn("after school", self.ask("Something strange happened after school"))
        self.assertIn("react", self.ask("We saw a fox in a shopping cart"))
        self.assertIn("get it back", self.ask("A crow took my bracelet"))
