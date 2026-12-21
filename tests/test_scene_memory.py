import os
import random
import tempfile
import unittest
from lia import LiaEngine


class SceneTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = os.path.join(folder.name, "chat.sqlite3")
        self.connect()
        self.cid = self.e.memory.create_conversation("work")

    def connect(self):
        self.e = LiaEngine(memory_path=self.file, defer_packs=True)
        self.addCleanup(self.e.close)

    def ask(self, text):
        return self.e.respond(text, conversation_id=self.cid).text

    def test_move_container_with_revisions_and_reopen(self):
        self.ask("I put my gloves inside the brown bag. The bag is in the car.")
        self.ask("I moved the bag to the hall")
        self.assertIn("hall", self.ask("Where are my gloves now?"))
        self.ask("What is 4 times 7?")
        self.e.close()
        self.connect()
        self.assertIn("car", self.ask("Where were the gloves before?"))
        self.assertIn("hall", self.ask("Where are they now?"))
        self.assertIn("gloves", self.ask("What's inside the hall?"))
        self.cid = self.e.memory.create_conversation("other")
        self.assertNotIn("hall", self.ask("where are my gloves?"))

    def test_disambiguate_by_color_and_by_order(self):
        self.ask("My watch is in a silver case and my ring is in a wooden case.")
        self.assertIn("Which one", self.ask("I moved the case to the van"))
        self.assertIn("wooden", self.ask("the wooden one"))
        self.assertNotIn("van", self.ask("Where is my watch?"))
        self.assertIn("van", self.ask("Where is the ring?"))
        self.assertIn("Which one", self.ask("Where is my case?"))
        self.assertIn("wooden", self.ask("the latter"))
        self.assertNotIn("wooden", self.ask("and the other one?"))

    def test_reject_cycle_across_multiple_edits(self):
        self.ask("the toy is in the bag. the bag is in a cart.")
        self.assertIn(
            "itself",
            self.ask("I put the cart in the shed. I put the shed inside the bag."),
        )
        self.assertNotIn("shed", self.ask("Where is the toy?"))
        self.assertIn(
            "shed", self.ask("If I move the cart to the shed, where would the toy be?")
        )
        self.assertNotIn("shed", self.ask("Where is the toy?"))

    def test_holder_transfers_and_drops(self):
        self.ask(
            "Malik is at school. Jo went to the store. Malik took a book. He handed the book to Jo."
        )
        self.assertIn("store", self.ask("Where is the book now?"))
        self.assertIn("Malik", self.ask("Who had it before?"))
        self.assertIn("Jo", self.ask("Who has the book?"))
        self.ask("Jo dropped the book. Jo walked to the office.")
        self.assertIn("store", self.ask("where is the book?"))
        self.assertNotIn("office", self.ask("where is it?"))

    def test_nonliteral_prepositions(self):
        for q in [
            "My brother is in a hurry",
            "My cousin is in a bad mood",
            "I am in love",
            "I am in charge",
            "My game is in development",
        ]:
            self.assertNotIn(
                self.e.respond(q, conversation_id=self.cid).intent,
                ("scene_update", "memory_query"),
            )
        self.assertNotIn("brother", repr(self.e._context.get("scene_memory", {})))

    def test_anchored_position_gets_invalidated(self):
        self.ask("The mouse is under the lamp")
        self.ask("I put the lamp on my desk")
        self.assertNotIn("desk", self.ask("Where is the mouse?"))
        self.assertIn("lamp", self.ask("Where was it before?").lower())

    def test_unseen_paths(self):
        rng = random.Random(6521)
        for i in range(24):
            self.cid = self.e.memory.create_conversation("trial")
            places = rng.sample(
                "closet study library shed car kitchen warehouse".split(), 3
            )
            box = rng.choice("cooler bag suitcase box pot".split())
            item = rng.choice("pencil apple mitten map orange coin".split())
            self.ask(f"The {item} is in the {box}. The {box} is in the {places[0]}.")
            for place in places[1:]:
                self.ask(f"I put the {box} in the {place}.")
            self.assertIn(places[2], self.ask(f"Where is the {item}?"))
            self.assertIn(places[1], self.ask("Where was it before?"))
            self.assertIn(places[0], self.ask("Where was it originally?"))
