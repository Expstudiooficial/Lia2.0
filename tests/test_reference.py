"""Cross-book and cross-turn lookup regressions."""

import unittest
from lia import LiaEngine
from lia.voice import LiaVoice


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.e = LiaEngine(defer_packs=True)
        self.addCleanup(self.e.close)
        self.voice = LiaVoice(self.e, self.e.memory.create_conversation())
        self.ask = self.voice.answer

    def test_book_indexes(self):
        store = self.e.templates
        lib = store.reference
        self.assertEqual(lib.errors, [])
        self.assertEqual(lib.total, 1_924_123)
        self.assertEqual(len(store), store.indexed_count() + lib.total)
        for k in ("intents", "domains", "languages"):
            self.assertEqual(sum(store.stats()[k].values()), len(store))
        for kind in lib.intents:
            first = next(lib.by_intent(kind, 1)).template()
            self.assertEqual(first.intent, kind)
            self.assertEqual(store.get(first.id), first)
        self.assertIsNone(store.get("ref:words:-1:0"))
        self.assertIsNone(store.get("ref:sound:99999999:0"))
        self.assertIn(
            "joyful", store.search("joyful", intent="synonym")[0].template.purpose
        )
        self.assertIn(
            "Slovakia", store.by_purpose("Bratislava", intent="location")[0].text
        )

    def test_meaning_and_ambiguity(self):
        text = self.ask("What does bank mean?").text
        self.assertIn("financial", text)
        self.assertIn("water", text)
        self.assertIn("water", self.ask("as in the river").text)
        self.assertIn("canoe", self.ask("an example").text)
        self.assertIn("financial", self.ask("another meaning").text)
        self.assertIn("verb", self.ask("What does run mean as a verb?").text)
        self.assertIn("run", self.ask("give me an example").text)
        a = self.ask("define serendipity")
        self.assertIn("serendipity", self.e.templates.get(a.template_ids[0]).purpose)
        self.assertIn("WordNet", str(a.trace))
        self.assertIn("happiness", self.ask("what is happiness?").text)
        self.assertIn("unhappiness", self.ask("opposite?").text)
        self.assertNotIn("PHP", self.ask("What is a piano made of?").text)
        self.assertIn("keyboard", self.ask("What are the parts of a piano?").text)

    def test_locations_and_sound(self):
        self.assertIn("Slovakia", self.ask("where is Bratislava?").text)
        self.assertIn("Europe/Bratislava", self.ask("and the time zone?").text)
        self.assertIn("snapshot", self.ask("its population").text)
        self.assertIn("Canada", self.ask("Where is London, Canada?").text)
        self.assertRegex(
            self.ask("how far is Vienna from Bratislava?").text, r"\b5[0-9]\.\d km"
        )
        self.assertIn(
            "3 syllables", self.ask("How many syllables does strawberry have?").text
        )
        self.assertIn("pronunciation", self.ask("how do I pronounce it?").intent)
        self.assertIn("rhyme", self.ask("what rhymes with night?").text)
        self.assertIn("streda", self.ask("How do you say Wednesday in Slovak?").text)
        self.assertIn("Mittwoch", self.ask("and in German?").text)

    def test_boundaries(self):
        self.ask("Where is Bratislava?")
        self.assertNotIn(
            "Slovakia",
            self.e.respond(
                "its population?", conversation_id=self.e.memory.create_conversation()
            ).text,
        )
        self.assertIn("Paris", self.ask("what's the capital of France?").text)
        self.assertNotIn("definition", self.ask("I have a cold and a headache").intent)
        self.ask("My keys are in my bag")
        self.assertIn("bag", self.ask("Where are my keys?").text)
