"""Cross-check local theory and search behaviour on generated and handwritten inputs."""

import itertools
import random
import unittest
from lia import LiaEngine
from lia.constraints import schedule
from lia.deliberation import Turn, Limits
from lia.inference import closure, backward
from lia.optimise import pack, shortest
from lia.reasoning import Effort


class Constraints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = LiaEngine(defer_packs=True)
        cls.addClassCleanup(cls.e.close)

    def setUp(self):
        self.cid = self.e.memory.create_conversation()

    def ask(self, text, **kw):
        return self.e.respond(text, conversation_id=self.cid, **kw)

    def test_scoped_logic(self):
        facts = len(self.e.kb)
        a = self.ask("If P and Q then R. If R then S. P. Q. Is S true?")
        self.assertTrue(a.text.startswith("Yes"), a)
        self.assertTrue(any("backward" in line for line in a.trace))
        self.assertIn("undetermined", self.ask("What if not Q instead?").text)
        self.assertTrue(self.ask("Is S true?").text.startswith("Yes"))
        self.assertIn("undetermined", self.ask("Actually not Q").text)
        self.assertEqual(self.ask("Is S true?").intent, "uncertain")
        self.assertEqual(len(self.e.kb), facts)
        self.assertNotEqual(
            self.ask("What is the capital of Latvia?").intent, "deduction"
        )
        self.assertNotEqual(self.ask("Is S true?").intent, "deduction")

    def test_no_converse(self):
        a = self.ask(
            "If Lina is home, the light is on. The light is on. Must Lina be home?"
        )
        self.assertIn("not necessarily", a.text)
        self.assertLess(a.confidence, 0.5)
        a = self.ask("If R then S. If S then R. Is R true?")
        self.assertEqual(a.intent, "uncertain")
        a = self.ask(
            "If the soil is dry then the plant is wilting. If the root is damaged then the plant is wilting. The plant is wilting. What could explain the plant is wilting?"
        )
        self.assertEqual(a.intent, "hypothesis")
        self.assertIn("soil", a.text)
        self.assertIn("root", a.text)
        a = self.ask(
            "If the sky is clear then the path is dry. The sky is clear. The path is not dry. Is the path dry?"
        )
        self.assertEqual(a.intent, "contradiction")

    def test_quantified(self):
        self.assertIn(
            "not a tool",
            self.ask(
                "All swords are weapons. No weapons are tools. Rax is a sword. Is Rax a tool?"
            ).text,
        )
        self.assertEqual(
            self.ask("All robins are birds. Aki is a bird. Is Aki a robin?").intent,
            "uncertain",
        )
        self.assertEqual(
            self.ask(
                "All narks are worps. All worps are grins. Is every nark a grin?"
            ).intent,
            "deduction",
        )

    def test_order_and_route(self):
        self.assertIn(
            "Sol",
            self.ask(
                "Sol is older than Amna. Amna is older than Sunny. Who is the oldest?"
            ).text,
        )
        self.assertTrue(self.ask("Is Sunny older than Sol?").text.startswith("No."))
        self.assertIn("Amna", self.ask("Why?").text)
        self.assertIn(
            "cycle",
            self.ask(
                "X is larger than Y. Y is larger than Z. Z is larger than X. Is this possible?"
            ).text,
        )
        self.assertIn(
            "A → C → B", self.ask("Order a, b and c. C before B, A first.").text
        )
        self.assertEqual(self.ask("What if C is last?").intent, "contradiction")
        self.assertIn(
            "cycle",
            self.ask("Order the tasks: test after build, build after test.").text,
        )
        a = self.ask(
            "A-B 4, A-C 7, B-C 2, C-D 3. Shortest path from A to D?",
            effort="extra high",
        )
        self.assertIn("A → B → C → D", a.text)
        self.assertIn("9", a.text)
        self.assertTrue(any("relaxation" in t for t in a.trace))
        self.assertIn(
            "No route",
            self.ask(
                "Gamma -> Beta 8, Alpha -> Gamma 4. Shortest path from Beta to Alpha?"
            ).text,
        )

    def test_budgets(self):
        q = " ".join(f"If p{i} then p{i+1}." for i in range(24)) + " p0. Is p24 true?"
        self.assertEqual(self.ask(q, effort="low").intent, "inconclusive")
        self.assertEqual(self.ask(q, effort="high").intent, "inconclusive")
        r = self.ask(q, effort="extra_high")
        self.assertEqual(r.intent, "deduction")
        self.assertTrue(any("reversed rule order" in t for t in r.trace))
        self.assertEqual(self.ask(q, limits=Limits(depth=16)).intent, "inconclusive")
        self.assertEqual(self.ask(q).effort, Effort.ULTRA_HIGH)

    def test_allocation(self):
        r = self.ask(
            "I have 90 minutes. Swim takes 35 minutes, read takes 55 minutes, walk takes 85 minutes. Pick tasks to fill the time.",
            effort="ultra high",
        )
        self.assertIn("Swim, Read", r.text)
        self.assertTrue(any("subsets" in t for t in r.trace))
        self.assertIn("Walk", self.ask("I have 86 minutes instead.").text)
        self.assertIn("Read", self.ask("Walk takes 95 minutes now").text)

    def test_fuzz_certificates(self):
        rng = random.Random(113)
        for _ in range(85):
            names = list("abcdefg"[: rng.randrange(3, 8)])
            with Turn(Effort.ULTRA_HIGH) as t:
                tests = []
                for i in range(rng.randrange(2, 8)):
                    a, b = rng.sample(names, 2)
                    op = rng.choice(
                        ("before", "next", "near", "apart", "place", "avoid")
                    )
                    tests.append(
                        (
                            op,
                            a,
                            (
                                rng.randrange(len(names))
                                if op in ("place", "avoid")
                                else b
                            ),
                        )
                    )
                a = schedule(names, tests, t)
                self.assertIn(a.intent, ["order", "contradiction"])
            with Turn(Effort.ULTRA_HIGH) as t:
                tasks = [(x, rng.randrange(2, 90), rng.randrange(1, 80)) for x in names]
                cap = rng.randrange(30, 200)
                ix, used, score = pack(tasks, cap, t)
                self.assertLessEqual(used, cap)
                self.assertEqual(sum(tasks[i][2] for i in ix), score)
            with Turn(Effort.ULTRA_HIGH) as t:
                edges = [
                    (*rng.sample(names, 2), rng.randrange(0, 20))
                    for _ in range(len(names) * 3)
                ]
                result = shortest(edges, names[0], names[-1], t)
                # Independent enumeration of all simple paths for small graphs.
                costs = {
                    (i, j): min(w for a, b, w in edges if (a, b) == (i, j))
                    for i, j, _ in edges
                }
                best = float("inf")
                for k in range(len(names) - 1):
                    for body in itertools.permutations(names[1:-1], k):
                        path = (names[0], *body, names[-1])
                        best = min(
                            best,
                            sum(
                                costs.get((a, b), float("inf"))
                                for a, b in zip(path, path[1:])
                            ),
                        )
                self.assertEqual(result[1] if result else float("inf"), best)
            with Turn(Effort.ULTRA_HIGH) as t:
                facts = rng.sample(names, 2)
                rules = [
                    (tuple(rng.sample(names, rng.choice([1, 2]))), rng.choice(names))
                    for _ in range(10)
                ]
                derived = closure(facts, rules, t)
                for name in names:
                    self.assertEqual(name in derived, backward(name, facts, rules, t))
