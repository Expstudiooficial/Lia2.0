import unittest
from lia.music import parse
from lia.engine import LiaEngine
from lia.programming import run_python_safely


class RevisionTests(unittest.TestCase):
    def test_duration(self):
        for prompt in ("Make me a five-minute piano song", "/music 5M", "/music 300s",
                       "/music 5:00", "/music 5 minutes", "/music 4m60s"):
            if prompt.endswith("60s"):
                with self.assertRaises(ValueError):
                    parse(prompt)
            else:
                self.assertEqual(parse(prompt).seconds,300)
        old = parse("/music ambient piano 2m30s seed 1")
        self.assertEqual(old.seconds,150)
        new = parse("make it 4 minutes and 5 seconds", old)
        self.assertEqual((new.seconds,new.parts,new.seed), (245,("piano",),1))

    def test_time(self):
        engine = LiaEngine(defer_packs=True)
        for q, expected in [("My call is at 11:45 am","11:45 am"),
                            ("move it 30 minutes later","12:15 pm"),
                            ("My exam is at 00:15","00:15"),
                            ("move it 30 minutes earlier","midnight"),
                            ("list my events","12:15 pm"),
                            ("cancel my call","Removed"),
                            ("when is my call?", "don't have")]:
            self.assertIn(expected, engine.respond(q).text)

    def test_group(self):
        engine = LiaEngine(defer_packs=True)
        for prompt, expected in [("Python group rows by city and median price", {"X":4,"Y":5}),
                                 ("count distinct price", {"X":2,"Y":2})]:
            code = engine.respond(prompt).text.split("```" + "python\n")[1].split("```")[0]
            rows = [dict(city=k,price=v) for k,v in zip("XXYYY",[2,6,5,5,9])]
            run = run_python_safely(code + f"\nassert summarize({rows!r}) == {expected!r}")
            self.assertTrue(run.ok,run.stderr)
