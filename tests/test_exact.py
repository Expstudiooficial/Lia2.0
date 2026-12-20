"""Public solver tests. The program itself has no benchmark data dependency."""

import unittest
from lia import LiaEngine
from lia.deliberation import Limits
from lia.reasoning import Effort
from lia.algebra import math_query
from lia.deliberation import Turn
import random


class ExactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = LiaEngine(defer_packs=True)
        cls.addClassCleanup(cls.e.close)

    def setUp(self):
        self.cid = self.e.memory.create_conversation()

    def ask(self, text, **kw):
        return self.e.respond(text, conversation_id=self.cid, **kw).text

    def test_exact(self):
        self.assertEqual(self.ask("0.1 + 0.2. Only the number"), "0.3")
        self.assertIn("0.6", self.ask("double it"))
        self.assertIn("7/15", self.ask("What is 1/5 + 4/15?"))
        self.assertIn("undefined", self.ask("12/(4-4)"))
        self.assertIn("0.525", self.ask(".5 + .025"))
        self.assertIn("powers", self.ask("solve x*(x-1)*(x-2)=0"))
        self.assertIn("x = -2 or x = 3", self.ask("solve x^2 - x = 6"))
        self.assertIn("no solution", self.ask("3x+9=3x+6").lower())
        self.assertIn("Infinitely", self.ask("solve x+2 = 2+x"))
        self.assertIn("whole exponent", self.ask("2 ^ (2 ^ 64)"))
        self.assertIn("zero divisor", self.ask("solve x/x=1"))
        self.assertIn("−64", self.ask("9^900000"))

    def test_generated_systems(self):
        rnd = random.Random(44)
        for _ in range(100):
            a, b, c, d, x, y = rnd.sample(range(1, 62), 6)
            if a * d == c * b:
                continue
            with Turn(Effort.HIGH) as t:
                a = math_query(f"{a}x+{b}y={a*x+b*y}, {c}x+{d}y={c*x+d*y}", {}, {}, t)
                self.assertEqual(a.value, f"x = {x}, y = {y}")

    def test_commerce_and_statistics(self):
        self.assertIn(
            "$61.05",
            self.ask(
                "It's $70 with a 10% discount and a 5% discount and a 2% fee. What's the price?"
            ),
        )
        self.assertEqual(
            self.ask("Find the median of 9, 8, 2 and 3. Just the number"), "5.5"
        )
        self.assertEqual(
            self.ask("Sort from highest to lowest: 0.5, 0, -0.5, 8"), "8, 0.5, 0, -0.5"
        )
        self.assertIn(
            "18",
            self.ask(
                "I have 5 crates of 4 bowls. I donated 2 bowls. How many are left?"
            ),
        )
        self.assertIn("40", self.ask("What percentage of 25 is 10?"))

    def test_dimension(self):
        self.assertIn("Which unit", self.ask("Convert 6 ft"))
        self.assertIn("182.88", self.ask("to centimeters"))
        self.assertIn("1.8288", self.ask("and in meters"))
        self.assertIn("0.42", self.ask("convert 4200 cm² into m²"))
        self.assertIn("milliliters", self.ask("how many milliliters in 2 L and 150 ml"))
        self.assertIn("absolute zero", self.ask("Convert -5 kelvin to celsius"))
        self.assertIn("mass", self.ask("convert 4 grams to inches"))
        self.assertIn("10 m/s", self.ask("I ran 1.8 km in 3 minutes. How fast in m/s?"))

    def test_projection(self):
        self.assertEqual(
            self.ask("hey lia, tell me the capitel of Italy and France. Names only."),
            "Rome, Paris",
        )
        self.assertIn("Tokyo", self.ask("What about Japan?"))
        self.assertIn("seed", self.ask("How do you know?"))
        self.assertIn(
            "2 + 5 = 7", self.ask("What's the capital of Belgium? Also, calculate 2+5.")
        )
        self.assertIn("21", self.ask("triple it"))
        self.assertIn(
            "operation limit", self.ask("solve 9x+1=37", limits=Limits(operations=1))
        )
        self.assertIn("63", self.ask("triple it"))
        self.assertEqual(
            self.ask("What is 3 + 8? Then double that. Just the numbers"), "11\n22"
        )


if __name__ == "__main__":
    unittest.main()
