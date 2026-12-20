"""Cross-topic conversation tests with a disk-backed restart and copy boundaries."""

import unittest
from pathlib import Path
import tempfile
from lia import LiaEngine


class DiscourseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = LiaEngine(defer_packs=True)
        cls.addClassCleanup(cls.e.close)

    def setUp(self):
        self.cid = self.e.memory.create_conversation()

    def ask(self, q):
        return self.e.respond(q, conversation_id=self.cid).text

    def test_listen_and_switch(self):
        self.assertIn("listen", self.ask("Can I just vent?"))
        self.assertIn("listen", self.ask("My friends ignored me again"))
        self.assertNotIn("should", self.ask("and then I felt awful"))
        self.assertIn("moment", self.ask("Actually any advice?"))
        self.assertIn("Paris", self.ask("What's the capital of France?"))
        self.assertNotIn("advice", self.ask("and Austria?"))

    def test_nonliteral(self):
        self.assertNotIn("congrat", self.ask("I'm not proud of myself").lower())
        self.assertNotIn("congrat", self.ask("I passed out").lower())
        self.assertNotIn("congrat", self.ask("My dog passed away").lower())
        self.assertNotIn("dictionary", self.ask("I finished the report today"))
        self.assertIn(
            "practice",
            self.ask("I have a midterm exam and I'm anxious. Any ideas?").lower(),
        )
        self.assertIn("I won't assume", self.ask("I'm not worried now"))
        self.assertNotIn("you feel", self.ask("My friend is sad"))

    def test_disk_resume(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "history.db"
            e = LiaEngine(memory_path=db, defer_packs=True)
            a = e.memory.create_conversation()
            b = e.memory.create_conversation()
            try:
                for q in [
                    "What is 4 * 19?",
                    "I meant 5 not 4",
                    "who's a good friend?",
                    "What is the capital of Spain?",
                ]:
                    e.respond(q, conversation_id=a)
            finally:
                e.close()
            e = LiaEngine(memory_path=db, defer_packs=True)
            try:
                self.assertIn(
                    "190",
                    e.respond(
                        "Back to my calculation, double that", conversation_id=a
                    ).text,
                )
                self.assertNotIn(
                    "190", e.respond("Back to math", conversation_id=b).text
                )
                e.forget_context(a)
                self.assertNotIn(
                    "190", e.respond("Back to the math", conversation_id=a).text
                )
            finally:
                e.close()

    def test_long_recall(self):
        self.ask("I lost my headphones on the ferry")
        self.assertIn("ferry", self.ask("where did I lose them?"))
        for _ in range(24):
            self.ask("2+2")
        self.assertIn(
            "headphones on the ferry", self.ask("What did I say about the ferry?")
        )
        self.assertNotIn(
            "headphones",
            self.e.respond(
                "What did I say about the ferry?",
                conversation_id=self.e.memory.create_conversation(),
            ).text,
        )

    def test_repair(self):
        self.ask("Solve 3x+2=14")
        self.assertIn("input", self.ask("I think you got that wrong"))
        self.assertIn("x = 5", self.ask("Change 14 to 17"))
        self.ask("What is 6+6?")
        self.assertIn("Which occurrence", self.ask("I meant 7 instead of 6"))

    def test_slovak(self):
        self.assertIn("čas", self.ask("Čau, máš chvíľku?"))
        self.assertIn("vyskúšať", self.ask("Bojím sa zajtrajšej skúšky"))
        self.assertIn("vetou", self.ask("Áno"))

    def test_unknown(self):
        for prompt in (
            "They left me on read again",
            "My notebook is upstairs",
            "What about the exchange rate?",
            "My workspace doesn't smell right",
        ):
            self.assertNotIn("is not in my knowledge", self.ask(prompt))
