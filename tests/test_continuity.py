import importlib.util
import tempfile
import unittest
from pathlib import Path
from lia import LiaEngine


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.engine = LiaEngine(defer_packs=True)
        self.addCleanup(self.engine.close)
        self.cid = self.engine.memory.create_conversation("case")

    def ask(self, q):
        return self.engine.respond(q, conversation_id=self.cid).text

    def test_budget(self):
        self.ask("My budget is €1,240.25")
        self.assertIn(
            "€924.15", self.ask("The screen costs €300.10 and the cable is €16")
        )
        self.assertIn("€930.15", self.ask("Actually the cable is €10"))
        self.assertIn("€0.01 over", self.ask("Can I afford a €930.16 desk?"))
        self.assertIn("No items changed", self.ask("lamp is €50 and pen is $3"))
        self.assertIn("€930.15", self.ask("total"))
        self.assertIn("€940.15", self.ask("remove cable"))
        cid = self.cid
        self.cid = self.engine.memory.create_conversation("other")
        self.assertNotIn("€940.15", self.ask("total"))
        self.cid = cid
        self.assertIn("€940.15", self.ask("breakdown"))

    def test_choices(self):
        self.ask(
            "I am comparing tablets. Lime costs £400 and has 8 GB. Ice costs £370 and has 16 GB."
        )
        self.assertIn("ICE", self.ask("which has more RAM?"))
        self.assertIn("£30 less", self.ask("how much more is Ice than Lime?"))
        self.assertIn("£10 left", self.ask("what if my budget is £380?"))

    def test_tasks(self):
        self.ask("My tasks are pack lunch, pack bags and print tickets")
        self.assertIn("Which task", self.ask("I finished pack"))
        self.assertNotIn("bags", self.ask("I finished the second one"))
        self.assertIn("charge phone", self.ask("add charge phone to my list"))
        self.assertNotIn("lunch", self.ask("done with lunch"))

    def test_transfer(self):
        self.ask("I have 2 hours until my meeting and it takes 50 minutes to get there")
        self.assertIn("55 minutes", self.ask("what if I need 15 minutes extra?"))

    def test_code_choice(self):
        self.ask("I want to make a game but I need help")
        self.ask("the first one")
        code = self.ask("show me the code").split("```python")[1].split("```")[0]
        compile(code, "guess.py", "exec")
        self.ask("the second one")
        self.assertIn("secret", self.ask("give me an example"))
        self.assertIn("Paris", self.ask("What is the capital of France?"))

    def test_music_choice(self):
        self.ask("I'm torn between guitar and piano")
        self.assertIn("guitar", self.ask("I want something portable"))
        self.ask("I have 25 minutes daily")
        self.assertIn("25 minutes", self.ask("make a weekly plan"))

    def test_new_scores(self):
        from lia.music import parse, score
        from lia.prism import cover_for

        for style in ("bossa", "reggae", "cinematic"):
            song = parse("/music " + style + " 10s wav singer auto seed 5")
            self.assertEqual(song.style, style)
            self.assertTrue(cover_for(song).scene)
            self.assertTrue(any(note.kind == "singer" for note in score(song)))

    @unittest.skipUnless(
        importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL"),
        "image extra",
    )
    def test_landscape(self):
        from lia.prism import plan, draw, library, soundtrack
        from lia.projects import save, load

        for scene in ("islands", "canyon"):
            spec, _ = plan(
                "/image " + scene + " 320x240 snow seed 91", library(), None, None
            )
            self.assertEqual(spec.scene, scene)
            a = draw(spec, library())
            self.assertEqual(a.size, (320, 240))
            self.assertEqual(a.tobytes(), draw(spec, library()).tobytes())
            self.assertIn("seed 91", soundtrack(spec))
            with tempfile.TemporaryDirectory() as path:
                self.assertEqual(load(save(spec, Path(path) / "art.png")), spec)

    def test_spoken_budget(self):
        self.ask("I have nine hundred dollars to spend on a PC")
        self.assertIn("$550", self.ask("the GPU costs three hundred and fifty dollars"))
        self.assertIn("$50", self.ask("Can I afford a five hundred dollar screen?"))
        self.assertIn("$550", self.ask("show my budget"))

    def test_multiturn_travel(self):
        self.assertIn(
            "How long", self.ask("My train leaves in one hour and twenty minutes")
        )
        self.assertIn("55 minutes", self.ask("twenty-five minutes"))
        self.assertIn("45 minutes", self.ask("what if I need ten minutes extra?"))
        self.assertIn(
            "65 minutes",
            self.ask("I have a meeting in two hours and it's a 55-minute drive"),
        )

    def test_reports(self):
        self.ask("Should I learn Python or JavaScript?")
        self.ask("I want to automate reports")
        code = self.ask("yes please").split("```python")[1].split("```")[0]
        self.assertIn("csv.DictReader", code)
        compile(code, "report.py", "exec")
