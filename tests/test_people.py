from lia import LiaEngine
import unittest


class RelationalNotes(unittest.TestCase):
    def setUp(self):
        self.e = LiaEngine(defer_packs=True)
        self.addCleanup(self.e.close)
        self.chat = self.e.memory.create_conversation()

    def ask(self, text):
        return self.e.respond(text, conversation_id=self.chat).text

    def test_preference_and_correction(self):
        self.ask("I have a hamster called Nutmeg")
        self.ask("She loves apples")
        self.assertIn("apples", self.ask("What does my hamster like?"))
        self.ask("No, she dislikes them")
        self.assertIn("No.", self.ask("Does Nutmeg like apples?"))
        self.ask("What is the capital of Italy?")
        self.assertIn("Nutmeg", self.ask("What is my hamster's name?"))
        self.assertNotIn(
            "likes apples",
            self.ask("What do you know about Nutmeg?").replace("dislikes", ""),
        )

    def test_distinct_roles(self):
        self.ask("My little brother is Joel and my sister is called Tess")
        self.ask("Tess likes piano. Joel prefers drums.")
        self.assertIn("Joel", self.ask("Who likes drums?"))
        self.assertIn("piano", self.ask("what does my sister like?"))
        self.assertIn("Tess", self.ask("who likes piano?"))
        self.ask("Actually my sister is named Cass")
        self.assertIn("Cass", self.ask("who likes piano?"))
        self.assertNotIn("Cass", self.ask("who is Tess?"))
        self.assertIn("Joel", self.ask("what is my brother called?"))

    def test_ambiguity_can_be_resolved(self):
        self.ask("Lou and Sarah both like strawberries")
        self.assertIn("Lou or Sarah", self.ask("She hates broccoli"))
        self.assertIn("Lou hates broccoli", self.ask("Lou"))
        self.assertNotIn("broccoli", self.ask("What do you remember about Sarah?"))

    def test_unrelated_or_idiomatic(self):
        for text in (
            "My cat is orange",
            "My friend is tired",
            "My partner is excited",
            "My teacher is late",
            "What if Leo loves tea?",
        ):
            self.assertNotEqual(
                self.e.respond(text, conversation_id=self.chat).intent, "personal_note"
            )
        self.assertNotIn("orange", self.ask("what is my cat called?"))

    def test_fields_forget_isolation(self):
        self.ask("My friend Luka lives in Dublin")
        self.ask("Luka is 25 years old")
        self.ask("Luka's favourite drink is mint tea")
        self.assertIn("Dublin", self.ask("Where does my friend live?"))
        self.assertIn("25", self.ask("how old is he?"))
        self.assertIn("mint tea", self.ask("What's his favorite drink?"))
        other = self.e.memory.create_conversation()
        self.assertNotIn(
            "Luka", self.e.respond("Who is my friend?", conversation_id=other).text
        )
        self.ask("forget my friend")
        self.assertNotIn("Dublin", self.ask("Where does Luka live?"))

    def test_no_overreach(self):
        self.ask("Theo doesn't hate sushi")
        self.assertNotIn("Yes.", self.ask("Does Theo like sushi?"))
        self.assertIn("No.", self.ask("Does Theo hate sushi?"))
        self.assertNotIn("sushi", self.ask("What does he like?"))
