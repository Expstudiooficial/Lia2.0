"""Non-snapshot program tests, generated inputs and checks on scoping."""

import random
import re
import tempfile
import unittest
from pathlib import Path
from lia import LiaEngine
from lia.diagnostics import inspect, preview_fix
from lia.sequence_program import compile_program, SAFE


class ProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = LiaEngine(defer_packs=True)
        cls.addClassCleanup(cls.e.close)

    def setUp(self):
        self.cid = self.e.memory.create_conversation()

    def ask(self, q):
        return self.e.respond(q, conversation_id=self.cid)

    def generated(self, q):
        r = self.ask(q)
        self.assertIn("checks passed", r.text)
        source = re.search(r"```python\n(.*?)\n```", r.text, re.S)[1]
        scope = {"__builtins__": SAFE}
        exec(source, scope)
        return scope["select_items"]

    def test_numeric(self):
        largest = self.generated(
            "Write a function in Python for the 6 largest unique numbers"
        )
        smallest = self.generated("Actually the smallest 2 instead")
        mods = self.generated("Python keep numbers divisible by 4 and square them")
        priority = self.generated(
            "write a python function to square numbers, then take the three largest"
        )
        later = self.generated(
            "write a python function to take the top three numbers then square them"
        )
        rng = random.Random(67)
        for _ in range(120):
            v = [rng.randrange(-40, 40) for _ in range(rng.randrange(0, 51))]
            copy = list(v)
            self.assertEqual(largest(v), sorted(set(v), reverse=True)[:6])
            self.assertEqual(smallest(v), sorted(set(v))[:2])
            self.assertEqual(mods(v), [i * i for i in v if i % 4 == 0])
            self.assertEqual(priority(v), sorted([i * i for i in v], reverse=True)[:3])
            self.assertEqual(later(v), [i * i for i in sorted(v, reverse=True)[:3]])
            self.assertEqual(v, copy)

    def test_text_and_windows(self):
        fn = self.generated(
            "Write Python to trim strings, remove empty strings, lowercase and deduplicate them"
        )
        self.assertEqual(fn(["  ", "Apple ", "", "APPLE", " SMÖR "]), ["apple", "smör"])
        fn = self.generated("write Python for sliding windows of 3 items")
        self.assertEqual(fn([0, 5, 1, 2]), [[0, 5, 1], [5, 1, 2]])
        self.assertEqual(fn([1, 2]), [])
        fn = self.generated("Python function for chunks of 2 items")
        self.assertEqual(fn([1, 2, 3]), [[1, 2], [3]])
        fn = self.generated("Python compute the running sum of a list of numbers")
        self.assertEqual(fn([3, -1, 7, 9]), [3, 2, 9, 18])

    def test_program_inference(self):
        f = self.generated(
            "Infer a Python rule from [1,3,3] -> [1,3], [4,2,1,1] -> [1,2,4]"
        )
        self.assertEqual(f([4, 8, -2, 2, 2]), [-2, 2, 4, 8])
        self.assertIn("[-2, 2, 4, 8]", self.ask("try [4,8,-2,2,2]").text)
        self.assertIn("assert select_items", self.ask("add tests").text)
        self.assertEqual(
            self.ask("infer Python: [3] -> [4], [3] -> [2]").intent, "contradiction"
        )

    def test_closed_grammar(self):
        for steps in [
            [("items.pop()", 2)],
            [("take", "42")],
            [("open", 1)],
            [("square", 1.3)],
            [("chunk", 0)],
            [("sum", 0), ("unique", 0)],
        ]:
            with self.assertRaises(ValueError):
                compile_program(steps)

    def test_symbol_bindings(self):
        src = "from math import sqrt\nclass C:\n    def go(self, ns):\n        return [sqrt(n) for n in ns]"
        self.assertFalse(inspect(src))
        self.assertFalse(
            inspect("def outer(a):\n    def inner(b):return a+b\n    return inner")
        )
        issue = inspect("def total(row):\n    return row['price'] * units")
        self.assertEqual((issue[0].line, issue[0].name), (2, "units"))
        self.assertIn(
            "None",
            self.ask(
                "please fix\n```python\ndef append(v, items=[]):\n    items.append(v)\n    return items\n```"
            ).text,
        )
        self.assertIn("items", self.ask("explain it").text)
        self.assertIn(
            "SyntaxError",
            self.ask(
                "Why is this broken?\n```py\ndef badge(n)\n    return str(n)\n```"
            ).text,
        )
        self.assertIn(
            "Mutation",
            self.ask("Review this\n```py\nxs = [3]\nxs = xs.sort()\n```").text,
        )

    def test_no_pasted_execution(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / "marker"
            msg = f"Review\n```python\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n```"
            self.assertEqual(self.ask(msg).intent, "code_review")
            self.assertFalse(marker.exists())
