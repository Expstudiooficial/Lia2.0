"""Pattern induction and independent CLI tests on fresh files."""

import itertools
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from lia import LiaEngine
from lia.records import verify
from lia.deliberation import Turn
from lia.reasoning import Effort


class ExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = LiaEngine(defer_packs=True)
        cls.addClassCleanup(cls.e.close)

    def setUp(self):
        self.cid = self.e.memory.create_conversation()

    def ask(self, text):
        return self.e.respond(text, conversation_id=self.cid).text

    def test_patterns(self):
        for prompt, value in [
            ("Predict the next 2 terms in the sequence 4, 9, 16, 25, 36", "49, 64"),
            ("and the next one?", "81"),
            ("1 1 2 3 5. What comes next?", "8"),
            ("Continue the pattern: 5 7 11 13 17 19", "23"),
            ("Next in this series: 2, -4, 8, -16, 32", "-64"),
            ("Continue 8 7 8 7 8 7", "8"),
            ("France is to Paris as Austria is to what?", "Vienna"),
            ("cat is to tac as bird is to what?", "drib"),
        ]:
            with self.subTest(prompt=prompt):
                self.assertIn(value, self.ask(prompt))
        self.assertIn("Which relationship", self.ask("2 is to 4 as 3 is to what?"))
        self.assertNotIn(
            "Grossglockner", self.ask("France is to Paris as Austria is to what?")
        )
        self.assertIn(
            "hint", self.ask("Continue the pattern: 5, 1, 23, 67, -3, 10, 97, 113, 289")
        )

    def test_formats(self):
        for source, target in itertools.product(
            ("json", "jsonl", "csv", "tsv"), repeat=2
        ):
            with self.subTest(source=source, target=target), Turn(Effort.HIGH) as turn:
                verify(
                    {
                        "source": source,
                        "destination": target,
                        "names": ["City", "sum"],
                        "order": "sum",
                        "numeric": True,
                        "where": ("sum", ">", 3),
                    },
                    turn,
                )

    def test_cli(self):
        self.ask("Write Python to convert a CSV file to JSON")
        self.ask("keep only userId, name")
        self.ask("order by name")
        self.ask("use JSON Lines instead")
        output = self.ask("filter where price >= 25")
        code = output.split("```python\n")[1].split("```")[0]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "demo.csv"
            dst = root / "output.jsonl"
            script = root / "convert.py"
            script.write_text(code, encoding="utf-8")
            src.write_text(
                '\ufeffuserId,name,price\n4,Zoë,28\n3,"Ada, Jr",42\n2,Bo,3\n',
                encoding="utf-8",
            )
            cmd = [sys.executable, "-I", script, src, dst]
            subprocess.run(cmd, check=True, capture_output=True, timeout=5, cwd=td)
            content = dst.read_text(encoding="utf-8")
            self.assertEqual(
                list(map(json.loads, content.splitlines())),
                [dict(userId="3", name="Ada, Jr"), dict(userId="4", name="Zoë")],
            )
            src.write_text("userId,name,price\n2,Other,70\n", encoding="utf-8")
            p = subprocess.run(cmd, capture_output=True, timeout=5, cwd=td)
            self.assertNotEqual(p.returncode, 0)
            self.assertEqual(content, dst.read_text(encoding="utf-8"))

    def test_project_audience(self):
        plan = self.ask(
            "I'm planning to build a local calendar app for students. Could you outline the first three steps?"
        )
        self.assertIn("event", plan)
        self.assertIn("SQLite", plan)
        self.assertIn("students", plan)
        timed = self.ask("I have 50 minutes")
        self.assertEqual(sum(int(x) for x in re.findall(r"(\d+) min", timed)), 50)
        self.assertIn("blank", self.ask("Explain step 2"))
        self.assertIn(
            "booking", self.ask("I'm thinking of building an app for dog walkers")
        )
