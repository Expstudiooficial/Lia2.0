"""End-to-end transcript regressions and context boundaries."""

from pathlib import Path
import tempfile
import unittest
from lia import LiaEngine
from lia.voice import LiaVoice, transcript


class EverydaySpeech(unittest.TestCase):
    def setUp(self):
        self.e = LiaEngine(defer_packs=True)
        self.addCleanup(self.e.close)
        self.voice = LiaVoice(self.e, self.e.memory.create_conversation())

    def ask(self, text):
        return self.voice.answer(transcript(text)).text

    def test_spoken_invitation(self):
        self.ask("Hi Lia")
        self.ask("Hello")
        reply = self.ask("I don't know what do you think we should work on?")
        self.assertIn("Python", reply)
        self.assertIn("song", reply)
        self.assertIn("game.py", self.ask("idk u choose"))
        self.assertIn("three tries", self.ask("bet lol"))
        self.assertIn("python game.py", self.ask("how do i run it?"))
        self.assertIn("song", self.ask("how abt a song"))
        self.assertIn("train", self.ask("let's do it"))
        self.assertIn("chord", self.ask("go for it"))
        self.assertEqual(
            self.e.memory.history(self.voice.conversation_id)[6].text, "idk u choose"
        )

    def test_text_slang_and_replies(self):
        for question in (
            "What are we gonna do?",
            "so what're we gonna do now?",
            "IDK, what do u wanna do?",
            "wht should we try today",
        ):
            with self.subTest(question=question):
                self.assertIn("riddle", self.ask(question))
                self.assertIn("keys", self.ask("ok go ahead"))
                self.assertIn("got it", self.ask("a keyboard"))
        self.assertIn("going to", self.ask("what does gonna mean"))
        self.assertIn("honest", self.ask("what does no cap mean?"))
        self.assertIn(
            "right back", self.ask('someone just sent "brb" what does that mean')
        )
        self.assertIn("you", self.ask("wyd rn"))
        self.assertIn("up", self.ask("wsg lia"))
        self.assertIn("day", self.ask("ngl im kinda cooked rn"))
        self.assertIn("math test", self.ask("math test tmrw"))
        self.assertIn("leave it", self.ask("i dont wanna talk about it actually"))

    def test_context_controls(self):
        self.assertIn("due", self.ask("What are we going to do about rent?"))
        self.assertIn("outside", self.ask("what are we gonna do if it starts raining"))
        self.assertIn("Paris", self.ask("yo whats the capital of France rn"))
        self.assertIn("python", self.ask("yo can u code me smth simple in python pls"))
        self.assertIn("quiz.py", self.ask("something useful for students"))
        self.assertIn("30", self.ask("15% of 200"))
        self.assertNotIn("quiz.py", self.ask("ok go ahead"))
        self.assertIn("slope", self.ask("What does bank mean?"))
        self.assertNotIn(
            "chatting", self.ask("What's up with my python script it keeps crashing")
        )
        self.assertNotIn("Thanks!", self.ask("I am sick"))
        self.assertNotIn("Thanks!", self.ask("The kitchen is on fire!"))
        self.assertNotIn("game.py", self.ask("Don't write code"))
        self.assertNotIn("game.py", self.ask('define "what are we gonna do"'))

    def test_slovak(self):
        self.assertIn("rozprávam", self.ask("Nazdar čo porábaš?"))
        self.assertIn("hádankou", self.ask("neviem co myslis ze by sme mali robit"))
        self.assertIn("klávesy", self.ask("dajme nieco male"))
        self.assertIn("klávesnica", self.ask("je to klávesnica"))
        self.assertIn("neviem", self.ask("Čo znamená idk?"))

    def test_reopen_and_other_chat(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "chat.db"
            e = LiaEngine(memory_path=p, defer_packs=True)
            cid = e.memory.create_conversation()
            e.respond("Do you wanna make an app or music?", conversation_id=cid)
            e.close()
            e = LiaEngine(memory_path=p, defer_packs=True)
            try:
                self.assertNotIn(
                    "train",
                    e.respond(
                        "second one", conversation_id=e.memory.create_conversation()
                    ).text,
                )
                self.assertIn(
                    "train", e.respond("second one", conversation_id=cid).text
                )
                self.assertIn(
                    "index.html",
                    e.respond("no the other one", conversation_id=cid).text,
                )
            finally:
                e.close()

    def test_roast_requires_an_explicit_request(self):
        self.assertIn("tabs", self.ask("roast me"))
        self.assertNotIn("tabs", self.ask("Why is the sky blue?"))
        self.assertNotIn("roast mode", self.ask("How are you?"))

    def test_contextual_slang(self):
        self.ask("hey dude what's happening")
        self.ask("just chilling, wbu?")
        self.assertIn("keys", self.ask("i'm down"))
        self.assertIn("got it", self.ask("do you mean my keyboard?"))
        self.ask("hey, what's the move for tonight?")
        self.assertIn("game.py", self.ask("the second sounds fun"))
        self.assertIn("calculator.py", self.ask("maybe a calculator in python"))
        self.assertIn("calculator.py", self.ask("how do i run this?"))
        self.assertIn("electrodes", self.ask("how do batteries work?"))
        self.assertIn("flashlight", self.ask("give me an example"))
        self.assertIn("Sun", self.ask("why does the moon change shape?"))
        self.assertIn("why", self.ask("what do you think it means if you're ignored?"))
        self.assertIn(
            "choice", self.ask("I'd like to learn python, but where do I begin?")
        )
        self.assertIn("if name:", self.ask("sure"))
        self.assertIn("foo", self.ask("It says NameError name foo is not defined"))
        self.ask("tell me a joke")
        self.assertIn("bicycle", self.ask("lmao another one"))

    def test_listen_and_correct(self):
        self.ask("Can I talk to you about my friends?")
        self.assertIn("listen", self.ask("i just need someone to listen"))
        self.assertIn("listening", self.ask("my friend stood me up"))
        self.assertNotIn(
            "→", self.ask("i'm not asking what it means i'm just talking to you")
        )
        self.ask("co by si chcel robit dnes")
        self.assertIn("klávesy", self.ask("neviem ty vyber"))
        self.assertIn("klávesnica", self.ask("je to klavesnica"))

    def test_speak_the_result(self):
        from lia.voice import spoken

        result = self.ask("how do i pronounce strawberry")
        self.assertIn("strawberry", spoken(result))
        self.assertNotIn("(US)", spoken(result))
        self.assertIn("7 over 15", spoken("The result is 7/15."))
        self.assertNotIn("example.org", spoken("See https://example.org/doc"))
        self.assertNotIn("/home/", spoken("Saved at /home/demo/song.wav"))

    def test_audio_followups(self):
        self.assertIn("riddle", self.ask("I'm just chilling, how about you?"))
        self.assertIn("keys", self.ask("Sure"))
        self.assertIn("hint", self.ask("Is it a piano?"))
        self.assertIn(
            "web app", self.ask("Do you feel like making a beat or a website?")
        )
        self.assertIn("index.html", self.ask("second one please"))
        self.assertNotIn(
            "Abidjan", self.ask("What time will my cousin call me tomorrow?")
        )
        self.assertIn("Did you mean Bratislava?", self.ask("Where is Bradislava?"))
        self.assertIn("Europe/Bratislava", self.ask("What time zone is it in?"))
        self.assertIn("snapshot", self.ask("And its population?"))
