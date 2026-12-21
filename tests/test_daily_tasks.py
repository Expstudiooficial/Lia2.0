"""Regression and invariance checks for the follow-up to 2.0.0a25."""

import json
import re
import shutil
import sqlite3
import subprocess
import unittest
from lia import LiaEngine


class DailyTasks(unittest.TestCase):
    def setUp(self):
        self.engine = LiaEngine(defer_packs=True)
        self.addCleanup(self.engine.close)
        self.cid = self.engine.memory.create_conversation()

    def ask(self, text):
        return self.engine.respond(text, conversation_id=self.cid).text

    def test_calendar_boundaries(self):
        self.assertIn(
            "00:25 the next day",
            self.ask(
                "A train leaves at 23:10 and takes 1 hour and 15 minutes. When will I arrive?"
            ),
        )
        self.assertIn(
            "23:46 the previous day",
            self.ask(
                "I have to get there by 00:25. The walk takes 39 minutes. When should I leave?"
            ),
        )
        self.assertIn("25 minutes", self.ask("How long between 11:50 pm and 12:15 am?"))
        self.assertIn("12:35", self.ask("What time is 35 minutes after 12:00 pm?"))
        self.assertIn("00:35", self.ask("What time is 35 minutes after 12:00 am?"))

    def test_resources(self):
        self.assertIn(
            "34.5", self.ask("I have £60. I spent £17.50 and £8. How much is left?")
        )
        self.assertIn(
            "exchange rate",
            self.ask("My budget is 100 dollars. I spent 17 euros. What's left?"),
        )
        self.assertIn(
            "short",
            self.ask(
                "I have 15 minutes free. The trip takes 22 minutes. How much time is left?"
            ),
        )
        self.assertIn(
            "7",
            self.ask(
                "There were 20 cookies. Peter ate 8 and Anna took 5. How many remain?"
            ),
        )
        self.assertIn("7", self.ask("Mám 25 eur, minul som 18. Koľko mi zostalo?"))
        self.assertNotIn(
            "7 cookies",
            self.ask(
                "There were 20 cookies. We ate 8 and sold 5 boxes. How many remain?"
            ),
        )

    def test_progress(self):
        self.assertIn(
            "12.5% decrease",
            self.ask("It fell from 80 units to 70 units. What is the percent change?"),
        )
        self.assertIn(
            "undefined",
            self.ask("We grew from 0 to 70. What's the percentage increase?"),
        )
        self.assertIn(
            "8 weeks",
            self.ask(
                "I finish 4 reports each week. I have 30 reports left. How many weeks will I need?"
            ),
        )
        self.assertIn(
            "75%",
            self.ask(
                "What is the chance of selecting a white marble from 8 black and 24 white marbles?"
            ),
        )

    def test_math_reset(self):
        self.assertIn("28", self.ask("Multiply 7 by 4"))
        self.assertIn("63", self.ask("Use 9 in place of 4."))
        self.assertIn("11", self.ask("Subtract 16 from 27"))
        self.assertIn("unit", self.ask("Convert 15 into metres."))
        self.assertIn("0.15", self.ask("cm"))

    def test_formatting(self):
        self.assertEqual(
            self.ask("One word only. Which city is the capital of Japan?"), "Tokyo"
        )
        self.assertEqual(
            json.loads(self.ask("Return 8, 3, 5 in ascending order as a JSON array.")),
            [3, 5, 8],
        )
        self.assertEqual(
            self.ask("Extract the last four letters of Budapest in uppercase."), "PEST"
        )
        self.assertEqual(
            self.ask("Alphabetise names Yara, Ola and Kai. Separate them with commas."),
            "Kai, Ola, Yara",
        )
        self.assertEqual(self.ask("Evaluate 22 × 6 and show only the digits."), "132")

    def test_people_history_is_local(self):
        self.ask("I live in Brno.")
        self.ask("Actually, I meant Olomouc.")
        self.assertIn("Olomouc", self.ask("Where do I live?"))
        self.ask("My favorite instrument is piano.")
        self.ask("On second thought, my favorite instrument is guitar instead.")
        self.assertIn("guitar", self.ask("What's my favourite instrument?"))
        self.assertIn("piano", self.ask("What was my original preference?"))
        self.ask("Forget my favorite instrument.")
        self.assertNotIn("piano", self.ask("What was my first choice?"))
        self.cid = self.engine.memory.create_conversation()
        self.assertNotIn("Olomouc", self.ask("Where do I live?"))

    def test_location_during_story(self):
        self.ask("Ada hid the ticket inside the bag. The bag is in the bedroom.")
        self.assertIn("bedroom", self.ask("Which room is the ticket in?"))
        self.assertIn(
            "ambiguous",
            self.ask("Alex met Jamie before their concert. Whose concert was it?"),
        )

    def test_rate_guard(self):
        self.assertNotIn(
            "12 days",
            self.ask(
                "I read 10 pages per day. I have 119 magazines left. How many days?"
            ),
        )
        self.assertNotIn(
            "10 minutes",
            self.ask(
                "I have 30 minutes. Some tasks take 20 minutes each. How much time is left?"
            ),
        )

    def test_deduction(self):
        self.assertTrue(
            self.ask(
                "All mergs are pilots. No pilot is a fish. Can a merg be a fish?"
            ).startswith("No")
        )
        self.assertTrue(
            self.ask(
                "If all wams are boats and all boats are vehicles, is every wam a vehicle?"
            ).startswith("Yes")
        )
        self.assertIn(
            "Tara → Pat → Ali",
            self.ask(
                "Ali arrived after Pat and Pat arrived after Tara. Who arrived first?"
            ),
        )

    def test_static_output(self):
        reply = self.ask(
            "What is printed?\n```python\nseq = ['cat', 'owl', 'frog']\nprint(seq[-1],len(seq))\nprint(seq[:2])\n```"
        )
        self.assertIn("frog 3\n['cat', 'owl']", reply)
        for snippet in (
            "print(9/0)",
            "items=[3]\nprint(items[5])",
            "print(run())",
            "print = len\nprint('name')",
            "print('ab' * 1000000000)",
            "print(open('x'))",
        ):
            self.assertNotIn(
                "Expected output",
                self.ask("What does this print?\n```python\n" + snippet + "\n```"),
            )
        self.assertIn(
            "skip",
            self.ask(
                "What's wrong?\n```python\nfor a in scores:\n    if a<3:\n        scores.remove(a)\n```"
            ),
        )

    def test_sql_results(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(
            "create table bills(team text, cost real); insert into bills values ('A', 1), ('A', 4), ('B', 8);"
        )
        for task, expected in [
            ("SQL to count rows per team in bills with at least 2 rows", [("A", 2)]),
            (
                "Write SQL to find the sum of cost per team in bills",
                [("A", 5.0), ("B", 8.0)],
            ),
            (
                "SQL: average cost in bills grouped by team excluding groups with more than 1 row",
                [("B", 8.0)],
            ),
        ]:
            answer = self.ask(task)
            query = re.search(r"```sql\n([^\x60]+?)\n```", answer)
            self.assertIsNotNone(query, answer)
            self.assertEqual(sorted(db.execute(query[1]).fetchall()), expected)
        self.assertNotIn(
            "```sql",
            self.ask("SQL to count rows in bills grouped by team; DROP TABLE bills"),
        )

    @unittest.skipUnless(shutil.which("node"), "Node is optional")
    def test_js_results(self):
        for task, call in [
            (
                "Write a JavaScript function named countRed to count 'Red' in an array ignoring case.",
                "countRed(['red','Red',1,null])",
            ),
            (
                "Give me a JS function to count 65 in a list.",
                "countMatches(['65',65,66,65])",
            ),
            (
                "Write a JavaScript function to count matching items in an array.",
                "countMatches(['hello', 'world','hello'], 'hello')",
            ),
        ]:
            answer = self.ask(task)
            found = re.search(r"```javascript\n([^\x60]+?)\n```", answer)
            self.assertIsNotNone(found, answer)
            result = subprocess.run(
                ["node", "-e", found[1] + "\nconsole.log(" + call + ")"],
                capture_output=True,
                check=True,
                timeout=5,
                text=True,
            )
            self.assertEqual(result.stdout.strip(), "2")
