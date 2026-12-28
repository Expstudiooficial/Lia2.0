"""Python code analysis, construction and executed verification.

MCC cell: CELL-007 (Programming)
AST checks alone are never treated as correctness: generated code is run
in a subprocess with a timeout and a restricted environment.
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CodeAnalysis:
    functions: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    lines: int = 0
    syntax_error: str | None = None


@dataclass
class RunResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    timed_out: bool = False


def analyze_python(code: str) -> CodeAnalysis:
    analysis = CodeAnalysis(lines=len(code.splitlines()))
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        analysis.syntax_error = f"line {exc.lineno}: {exc.msg}"
        return analysis
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = ", ".join(a.arg for a in node.args.args)
            analysis.functions.append(f"{node.name}({args})")
        elif isinstance(node, ast.ClassDef):
            analysis.classes.append(node.name)
        elif isinstance(node, ast.Import):
            analysis.imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            analysis.imports.append(node.module or "")
    return analysis


def validate_syntax(code: str) -> tuple[bool, str]:
    try:
        ast.parse(code)
        return True, "syntax OK"
    except SyntaxError as exc:
        return False, f"line {exc.lineno}: {exc.msg}"


def run_python_safely(code: str, timeout: float = 5.0) -> RunResult:
    """Run code in an isolated subprocess.

    Restrictions: separate process, empty temp working directory, minimal
    environment, hard timeout, ``-I`` isolated interpreter flags. This is
    not a full OS sandbox (no network namespace); see docs/ARCHITECTURE.md.
    """
    with tempfile.TemporaryDirectory(prefix="lia-sandbox-") as tmp:
        script = Path(tmp) / "snippet.py"
        script.write_text(code, encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONNOUSERSITE": "1"}
        if os.name == "nt":
            for key in ("SYSTEMROOT", "WINDIR"):
                if os.environ.get(key):
                    env[key] = os.environ[key]
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(script)],
                capture_output=True, text=True, timeout=timeout,
                cwd=tmp, env=env)
            return RunResult(ok=proc.returncode == 0, stdout=proc.stdout,
                             stderr=proc.stderr, returncode=proc.returncode)
        except subprocess.TimeoutExpired as exc:
            return RunResult(ok=False, stdout=exc.stdout or "",
                             stderr="execution timed out", timed_out=True)


# -- code construction from components ---------------------------------------
_OPERATIONS = {
    "add": ("a + b", "return the sum of a and b"),
    "sum": ("a + b", "return the sum of a and b"),
    "subtract": ("a - b", "return a minus b"),
    "multiply": ("a * b", "return the product of a and b"),
    "divide": ("a / b if b != 0 else None", "return a divided by b, or None for b == 0"),
    "maximum": ("a if a >= b else b", "return the larger of a and b"),
    "minimum": ("a if a <= b else b", "return the smaller of a and b"),
    "square": ("a * a", "return a squared"),
    "cube": ("a * a * a", "return a cubed"),
    "is_even": ("a % 2 == 0", "return True when a is even"),
    "is_odd": ("a % 2 != 0", "return True when a is odd"),
    "reverse": ("a[::-1]", "return the reversed sequence"),
    "length": ("len(a)", "return the length of a"),
}
_SINGLE_ARG = {"square", "cube", "is_even", "is_odd", "reverse", "length"}
# Multi-statement components (run 9: "napis mi kod na fibonacciho",
# "write python code to sort a list" used to get irrelevant templates).
_BODY_OPERATIONS = {
    "fibonacci": ("return the n-th Fibonacci number (fibonacci(0)=0)",
                  "    x, y = 0, 1\n"
                  "    for _ in range(a):\n"
                  "        x, y = y, x + y\n"
                  "    return x\n"),
    "factorial": ("return a! (factorial of a)",
                  "    result = 1\n"
                  "    for i in range(2, a + 1):\n"
                  "        result *= i\n"
                  "    return result\n"),
    "sort_list": ("return a new list with the items of a sorted",
                  "    return sorted(a)\n"),
    "is_prime": ("return True when a is a prime number",
                 "    if a < 2:\n"
                 "        return False\n"
                 "    i = 2\n"
                 "    while i * i <= a:\n"
                 "        if a % i == 0:\n"
                 "            return False\n"
                 "        i += 1\n"
                 "    return True\n"),
}
_SINGLE_ARG |= set(_BODY_OPERATIONS)


def detect_operation(description: str) -> str | None:
    # Diacritics-less matching, so Slovak/Czech/German/Spanish operation
    # words work with or without diacritics ("sčíta" == "scita").
    lowered = "".join(
        c for c in unicodedata.normalize("NFKD", description.lower())
        if not unicodedata.combining(c)).replace("ß", "ss")
    for name in list(_OPERATIONS) + list(_BODY_OPERATIONS):
        if name.replace("_", " ") in lowered or name in lowered:
            return name
    if "fibonacci" in lowered:
        return "fibonacci"
    if "factorial" in lowered or "faktorial" in lowered:
        return "factorial"
    if "sort" in lowered or "zorad" in lowered:
        return "sort_list"
    if "prime" in lowered or "prvocisl" in lowered:
        return "is_prime"
    if "adds" in lowered or "adding" in lowered:
        return "add"
    if "multiplies" in lowered:
        return "multiply"
    if "largest" in lowered or "bigger" in lowered:
        return "maximum"
    if "smallest" in lowered or "smaller" in lowered:
        return "minimum"
    # Slovak operation words (diacritics-less).
    slovak_ops = {"scita": "add", "scitava": "add", "sucet": "add",
                  "odcita": "subtract", "rozdiel": "subtract",
                  "vynasobi": "multiply", "nasobi": "multiply",
                  "sucin": "multiply", "vydeli": "divide",
                  "najvacsie": "maximum", "najmensie": "minimum",
                  "druhu mocninu": "square", "tretiu mocninu": "cube",
                  "parne": "is_even", "neparne": "is_odd",
                  "otoci": "reverse", "dlzku": "length"}
    for word, operation in slovak_ops.items():
        if word in lowered:
            return operation
    # Czech operation words (diacritics-less).
    czech_ops = {"secte": "add", "scita": "add", "soucet": "add",
                 "odecte": "subtract", "rozdil": "subtract",
                 "vynasobi": "multiply", "nasobi": "multiply",
                 "soucin": "multiply", "vydeli": "divide",
                 "nejvetsi": "maximum", "nejmensi": "minimum",
                 "druhou mocninu": "square", "treti mocninu": "cube",
                 "sude": "is_even", "liche": "is_odd",
                 "otoci": "reverse", "delku": "length"}
    for word, operation in czech_ops.items():
        if word in lowered:
            return operation
    # German operation words (diacritics-less).
    german_ops = {"addiert": "add", "addieren": "add", "summe": "add",
                  "subtrahiert": "subtract", "differenz": "subtract",
                  "multipliziert": "multiply", "produkt": "multiply",
                  "dividiert": "divide", "quotient": "divide",
                  "grosste": "maximum", "groesste": "maximum",
                  "kleinste": "minimum", "quadrat": "square",
                  "kubik": "cube", "gerade": "is_even",
                  "ungerade": "is_odd", "umkehrt": "reverse",
                  "umdreht": "reverse", "lange": "length",
                  "laenge": "length"}
    for word, operation in german_ops.items():
        if word in lowered:
            return operation
    # Spanish operation words (diacritics-less).
    spanish_ops = {"suma": "add", "sumar": "add", "sume": "add",
                   "resta": "subtract", "restar": "subtract",
                   "diferencia": "subtract",
                   "multiplica": "multiply", "multiplicar": "multiply",
                   "producto": "multiply", "divide": "divide",
                   "dividir": "divide", "cociente": "divide",
                   "mayor": "maximum", "menor": "minimum",
                   "cuadrado": "square", "cubo": "cube",
                   "par": "is_even", "impar": "is_odd",
                   "invierte": "reverse", "invierta": "reverse",
                   "longitud": "length"}
    for word, operation in spanish_ops.items():
        if re.search(rf"\b{word}\b", lowered):
            return operation
    # French operation words (diacritics-less).
    french_ops = {"additionne": "add", "additionner": "add",
                  "somme": "add", "soustrait": "subtract",
                  "soustraire": "subtract", "difference": "subtract",
                  "multiplie": "multiply", "multiplier": "multiply",
                  "produit": "multiply", "divise": "divide",
                  "diviser": "divide", "quotient": "divide",
                  "plus grand": "maximum", "maximum": "maximum",
                  "plus petit": "minimum", "minimum": "minimum",
                  "carre": "square", "cube": "cube", "pair": "is_even",
                  "impair": "is_odd", "inverse": "reverse",
                  "inverser": "reverse", "longueur": "length"}
    for word, operation in french_ops.items():
        if re.search(rf"\b{re.escape(word)}\b", lowered):
            return operation
    # Italian operation words (diacritics-less).
    italian_ops = {"somma": "add", "sommare": "add", "addiziona": "add",
                   "sottrai": "subtract", "sottrarre": "subtract",
                   "differenza": "subtract", "moltiplica": "multiply",
                   "moltiplicare": "multiply", "prodotto": "multiply",
                   "dividi": "divide", "dividere": "divide",
                   "quoziente": "divide", "massimo": "maximum",
                   "minimo": "minimum", "quadrato": "square",
                   "cubo": "cube", "pari": "is_even",
                   "dispari": "is_odd", "inverti": "reverse",
                   "lunghezza": "length"}
    for word, operation in italian_ops.items():
        if re.search(rf"\b{word}\b", lowered):
            return operation
    # Polish operation words (diacritics-less, ł->l).
    polish_ops = {"dodaje": "add", "dodac": "add", "dodawanie": "add",
                  "suma": "add", "odejmuje": "subtract",
                  "odjac": "subtract", "roznica": "subtract",
                  "mnozy": "multiply", "mnozenie": "multiply",
                  "iloczyn": "multiply", "dzieli": "divide",
                  "dzielenie": "divide", "iloraz": "divide",
                  "najwieksza": "maximum", "najwiekszy": "maximum",
                  "najmniejsza": "minimum", "najmniejszy": "minimum",
                  "kwadrat": "square", "szescian": "cube",
                  "parzysta": "is_even", "parzysty": "is_even",
                  "nieparzysta": "is_odd", "nieparzysty": "is_odd",
                  "odwraca": "reverse", "odwroc": "reverse",
                  "dlugosc": "length"}
    lowered_pl = lowered.replace("ł", "l")
    for word, operation in polish_ops.items():
        if re.search(rf"\b{word}\b", lowered_pl):
            return operation
    # Portuguese operation words (diacritics-less).
    portuguese_ops = {"soma": "add", "somar": "add", "adiciona": "add",
                      "subtrai": "subtract", "subtrair": "subtract",
                      "diferenca": "subtract",
                      "multiplica": "multiply",
                      "multiplicar": "multiply", "produto": "multiply",
                      "divide": "divide", "dividir": "divide",
                      "quociente": "divide", "maior": "maximum",
                      "menor": "minimum", "quadrado": "square",
                      "cubo": "cube", "par": "is_even",
                      "impar": "is_odd", "inverte": "reverse",
                      "inverter": "reverse", "comprimento": "length"}
    for word, operation in portuguese_ops.items():
        if re.search(rf"\b{word}\b", lowered):
            return operation
    # Dutch operation words (diacritics-less).
    dutch_ops = {"optelt": "add", "optellen": "add", "optel": "add",
                 "optelsom": "add", "aftrekt": "subtract",
                 "aftrekken": "subtract", "verschil": "subtract",
                 "vermenigvuldigt": "multiply",
                 "vermenigvuldigen": "multiply",
                 "product": "multiply", "deelt": "divide",
                 "delen": "divide", "quotient": "divide",
                 "grootste": "maximum", "kleinste": "minimum",
                 "kwadraat": "square", "kubus": "cube",
                 "oneven": "is_odd", "even": "is_even",
                 "omkeert": "reverse", "omkeren": "reverse",
                 "lengte": "length"}
    for word, operation in dutch_ops.items():
        if re.search(rf"\b{word}\b", lowered):
            return operation
    # Ukrainian operation words (run 11; NFKD above folds ї->і,
    # й->и, so forms are written as they appear after folding).
    ukrainian_ops = {"додає": "add", "додавати": "add",
                     "додавання": "add", "суму": "add", "сума": "add",
                     "віднімає": "subtract", "різниця": "subtract",
                     "різницю": "subtract", "множить": "multiply",
                     "множення": "multiply", "добуток": "multiply",
                     "ділить": "divide", "ділення": "divide",
                     "частка": "divide", "найбільше": "maximum",
                     "максимум": "maximum", "найменше": "minimum",
                     "мінімум": "minimum", "квадрат": "square",
                     "куб": "cube", "парне": "is_even",
                     "непарне": "is_odd", "перевертає": "reverse",
                     "зворотному порядку": "reverse",
                     "довжину": "length", "довжина": "length",
                     "фібоначчі": "fibonacci",
                     "факторіал": "factorial",
                     "сортує": "sort_list",
                     "просте число": "is_prime"}
    for word, operation in ukrainian_ops.items():
        if word in lowered:
            return operation
    # Hungarian operation words (diacritics-less, run 12).
    hungarian_ops = {"osszead": "add", "osszeadni": "add",
                     "osszeg": "add", "kivon": "subtract",
                     "kulonbseg": "subtract", "szoroz": "multiply",
                     "szorzat": "multiply", "oszt": "divide",
                     "hanyados": "divide", "legnagyobb": "maximum",
                     "legkisebb": "minimum", "negyzet": "square",
                     "kob": "cube", "paros": "is_even",
                     "paratlan": "is_odd", "fordit": "reverse",
                     "hossz": "length", "fibonacci": "fibonacci",
                     "faktorialis": "factorial",
                     "rendez": "sort_list", "primszam": "is_prime"}
    for word, operation in hungarian_ops.items():
        if re.search(rf"\b{word}\b", lowered):
            return operation
    # Romanian operation words (diacritics-less, run 13).
    romanian_ops = {"aduna": "add", "adune": "add", "suma": "add",
                    "scade": "subtract", "scada": "subtract",
                    "diferenta": "subtract",
                    "inmulteste": "multiply", "inmulteasca": "multiply",
                    "produsul": "multiply",
                    "imparte": "divide", "imparta": "divide",
                    "catul": "divide", "maximul": "maximum",
                    "minimul": "minimum", "patratul": "square",
                    "cubul": "cube", "par": "is_even",
                    "impar": "is_odd", "inverseaza": "reverse",
                    "lungimea": "length", "fibonacci": "fibonacci",
                    "factorialul": "factorial",
                    "sorteaza": "sort_list", "prim": "is_prime"}
    for word, operation in romanian_ops.items():
        if re.search(rf"\b{word}\b", lowered):
            return operation
    # Slovak/Czech imperative and infinitive forms.
    extra_ops = {"scitaj": "add", "scitat": "add", "odcitaj": "subtract",
                 "vynasob": "multiply", "nasob": "multiply",
                 "vydel": "divide", "secti": "add", "odecitaj": "subtract",
                 "sectete": "add"}
    for word, operation in extra_ops.items():
        if word in lowered:
            return operation
    return None


def simple_verified_script() -> tuple[str, RunResult]:
    """A small starter script, verified by actually running it.

    For generic requests ("code me a simple python script") with
    no named operation: try-to-answer with real, executed code
    plus a question about what it should do, instead of
    honest-unknown about the word "code".
    """
    code = (
        "def greet(name):\n"
        "    return f'Hello, {name}!'\n"
        "\n"
        "print(greet('world'))\n"
        "for i in range(1, 4):\n"
        "    print(i)\n")
    return code, run_python_safely(code)


def generate_function(name: str, operation: str) -> str:
    """Compose a function from a named, tested component."""
    if operation not in _OPERATIONS and operation not in _BODY_OPERATIONS:
        raise ValueError(f"unknown operation component: {operation}")
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
        raise ValueError(f"invalid function name: {name}")
    params = "a" if operation in _SINGLE_ARG else "a, b"
    if operation in _BODY_OPERATIONS:
        doc, body = _BODY_OPERATIONS[operation]
        return (f"def {name}({params}):\n"
                f'    """{doc.capitalize()}."""\n' + body)
    expression, doc = _OPERATIONS[operation]
    return (f"def {name}({params}):\n"
            f'    """{doc.capitalize()}."""\n'
            f"    return {expression}\n")


@dataclass
class VerificationResult:
    code: str
    syntax_ok: bool
    tests_passed: bool
    output: str


def verify_function(name: str, operation: str,
                    cases: list[tuple[tuple, object]]) -> VerificationResult:
    """Generate a function and verify it by executing real test cases."""
    code = generate_function(name, operation)
    syntax_ok, message = validate_syntax(code)
    if not syntax_ok:
        return VerificationResult(code, False, False, message)
    checks = "\n".join(
        f"assert {name}{args!r} == {expected!r}, {name}{args!r}"
        for args, expected in cases)
    result = run_python_safely(code + "\n" + checks + "\nprint('all tests passed')\n")
    return VerificationResult(code, True, result.ok,
                              (result.stdout + result.stderr).strip())


_ERROR_HINTS = [
    ("NameError", "a name is used before it is defined; check spelling and order"),
    ("TypeError", "an operation received a value of the wrong type"),
    ("IndexError", "an index is outside the sequence bounds"),
    ("KeyError", "a dictionary key does not exist; consider .get()"),
    ("ZeroDivisionError", "division by zero; guard the divisor"),
    ("IndentationError", "indentation is inconsistent; use 4 spaces per level"),
    ("SyntaxError", "the code does not parse; check brackets and colons"),
    ("AttributeError", "the object has no such attribute; check its type"),
    ("ValueError", "a value has the right type but an invalid content"),
]


def explain_error(traceback_text: str) -> str:
    for name, hint in _ERROR_HINTS:
        if name in traceback_text:
            line_match = re.search(r"line (\d+)", traceback_text)
            where = f" at line {line_match.group(1)}" if line_match else ""
            return f"{name}{where}: {hint}."
    return "Unrecognized error; read the last line of the traceback first."


# -- whole-program generators (run 12, OP coding) ---------------------
# Each generator returns (code, RunResult) where the code was
# actually executed with assertions in the sandbox; the presented
# code is exactly the verified code. Interactive parts live in
# functions that are not called by the demo, so verification never
# blocks on input.

def classify_code_request(description: str) -> str | None:
    """Classify a generic code request into a program kind.

    calculator / game / todo / password / file_organizer /
    sorting_visualizer, in English, Slovak/Czech and Hungarian
    wording; None when no known kind is named.
    """
    lowered = "".join(
        c for c in unicodedata.normalize("NFKD", description.lower())
        if not unicodedata.combining(c))
    kinds = (
        ("calculator", ("calculator", "calculate", "kalkulack",
                        "szamologep")),
        ("password", ("password", "hesiel", "heslo", "jelszo")),
        ("todo", ("todo", "to-do", "task list", "uloh", "feladat")),
        ("file_organizer", ("file organizer", "organize files",
                            "organizator suborov", "fajl")),
        ("sorting_visualizer", ("sorting visual", "sort visual",
                                "vizualizaciu triedenia",
                                "rendezes vizual")),
        ("game", ("game", "hru", "hra", "jatek", "guess")),
    )
    for kind, needles in kinds:
        if any(n in lowered for n in needles):
            return kind
    return None


def _verified(code: str, checks: str) -> tuple[str, RunResult]:
    return code, run_python_safely(code + "\n" + checks)


def generate_calculator() -> tuple[str, RunResult]:
    """A real calculator: four operations, a safe expression
    evaluator (AST whitelist, no eval), and an interactive loop
    kept behind play()/main guard. Verified by execution."""
    code = '''"""A small, safe calculator."""
import ast
import operator

OPS = {ast.Add: operator.add, ast.Sub: operator.sub,
       ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.USub: operator.neg,
       ast.UAdd: operator.pos}


def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def multiply(a, b):
    return a * b


def divide(a, b):
    if b == 0:
        raise ValueError("cannot divide by zero")
    return a / b


def calculate(expression):
    """Evaluate an arithmetic expression without eval()."""
    tree = ast.parse(expression, mode="eval")

    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(
                node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](walk(node.left),
                                      walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
            return OPS[type(node.op)](walk(node.operand))
        raise ValueError(f"unsupported expression: {expression!r}")

    return walk(tree)


def main():
    print("Calculator. Type an expression, or 'quit'.")
    while True:
        expression = input("> ").strip()
        if expression.lower() in {"quit", "exit", "q"}:
            break
        try:
            print(calculate(expression))
        except (ValueError, SyntaxError, ZeroDivisionError) as exc:
            print("Error:", exc)


if __name__ == "__main__":
    print(calculate("2 + 3 * 4"))   # 14
    print(divide(10, 4))            # 2.5
'''
    checks = (
        "assert add(2, 3) == 5\n"
        "assert subtract(2, 3) == -1\n"
        "assert multiply(3, 4) == 12\n"
        "assert divide(10, 4) == 2.5\n"
        "assert calculate('2 + 3 * 4') == 14\n"
        "assert calculate('(2 + 3) ** 2') == 25\n"
        "try:\n    divide(1, 0)\n    raise AssertionError\n"
        "except ValueError:\n    pass\n"
        "print('calculator verified')\n")
    return _verified(code, checks)


def generate_guess_game() -> tuple[str, RunResult]:
    """Guess-the-number game with testable logic (check_guess)
    separated from input/output. Verified by execution."""
    code = '''"""Guess the number game."""
import random


def check_guess(secret, guess):
    """Return 'low', 'high' or 'correct' for one guess."""
    if guess < secret:
        return "low"
    if guess > secret:
        return "high"
    return "correct"


def play(secret=None, low=1, high=100):
    secret = random.randint(low, high) if secret is None else secret
    attempts = 0
    while True:
        guess = int(input(f"Guess a number {low}-{high}: "))
        attempts += 1
        result = check_guess(secret, guess)
        if result == "correct":
            print(f"Correct in {attempts} attempts!")
            return attempts
        print("Too low." if result == "low" else "Too high.")


if __name__ == "__main__":
    play()
'''
    checks = (
        "assert check_guess(50, 25) == 'low'\n"
        "assert check_guess(50, 75) == 'high'\n"
        "assert check_guess(50, 50) == 'correct'\n"
        "print('game verified')\n")
    # The __main__ guard would start input(); verify the logic by
    # executing the definitions without the main call.
    logic = code.replace("if __name__", "if False and __name__")
    result = run_python_safely(logic + "\n" + checks)
    return code, result


def generate_todo_cli() -> tuple[str, RunResult]:
    """Todo list core (add/list/done/remove) with a tiny CLI.
    Verified by execution."""
    code = r'''"""A tiny todo list."""


class TodoList:
    def __init__(self):
        self.tasks = []

    def add(self, title):
        self.tasks.append({"title": title, "done": False})
        return len(self.tasks)

    def done(self, index):
        self.tasks[index - 1]["done"] = True

    def remove(self, index):
        return self.tasks.pop(index - 1)

    def list(self):
        return [("[x] " if t["done"] else "[ ] ") + t["title"]
                for t in self.tasks]


if __name__ == "__main__":
    todo = TodoList()
    todo.add("learn Python")
    todo.add("build a game")
    todo.done(1)
    print("\n".join(todo.list()))
'''
    checks = (
        "t = TodoList()\n"
        "t.add('a'); t.add('b'); t.done(1)\n"
        "assert t.list() == ['[x] a', '[ ] b']\n"
        "assert t.remove(2)['title'] == 'b'\n"
        "print('todo verified')\n")
    return _verified(code, checks)


def generate_password_generator() -> tuple[str, RunResult]:
    """Password generator using secrets (not random). Verified."""
    code = '''"""Generate strong passwords with the secrets module."""
import secrets
import string


def generate_password(length=16):
    if length < 8:
        raise ValueError("use at least 8 characters")
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    while True:
        password = "".join(secrets.choice(alphabet)
                           for _ in range(length))
        if (any(c.islower() for c in password)
                and any(c.isupper() for c in password)
                and any(c.isdigit() for c in password)):
            return password


if __name__ == "__main__":
    print(generate_password())
'''
    checks = (
        "p = generate_password(20)\n"
        "assert len(p) == 20\n"
        "assert any(c.isdigit() for c in p)\n"
        "assert any(c.isupper() for c in p)\n"
        "print('password verified')\n")
    return _verified(code, checks)


def generate_file_organizer() -> tuple[str, RunResult]:
    """Group files by extension (pure function) + a mover that
    only runs when called explicitly. Verified by execution."""
    code = '''"""Organize files into folders by extension."""
from pathlib import Path

CATEGORIES = {
    "images": {".png", ".jpg", ".jpeg", ".gif", ".webp"},
    "documents": {".pdf", ".txt", ".md", ".docx", ".odt"},
    "audio": {".mp3", ".wav", ".flac", ".ogg"},
    "video": {".mp4", ".mkv", ".avi", ".mov"},
    "code": {".py", ".js", ".ts", ".c", ".cpp", ".rs", ".go"},
}


def category_for(filename):
    suffix = Path(filename).suffix.lower()
    for category, suffixes in CATEGORIES.items():
        if suffix in suffixes:
            return category
    return "other"


def plan_moves(filenames):
    """Return {category: [filenames]} without touching disk."""
    plan = {}
    for name in filenames:
        plan.setdefault(category_for(name), []).append(name)
    return plan


def organize(folder):
    folder = Path(folder)
    for path in folder.iterdir():
        if path.is_file():
            target = folder / category_for(path.name)
            target.mkdir(exist_ok=True)
            path.rename(target / path.name)


if __name__ == "__main__":
    print(plan_moves(["a.png", "b.pdf", "c.py", "d.xyz"]))
'''
    checks = (
        "assert category_for('photo.JPG') == 'images'\n"
        "assert category_for('notes.md') == 'documents'\n"
        "plan = plan_moves(['a.png', 'b.pdf', 'c.png'])\n"
        "assert plan['images'] == ['a.png', 'c.png']\n"
        "print('organizer verified')\n")
    return _verified(code, checks)


def generate_sorting_visualizer() -> tuple[str, RunResult]:
    """Bubble sort with text-bar visualization frames. Verified."""
    code = r'''"""Visualize bubble sort as text bars."""


def bubble_sort_frames(values):
    """Yield a snapshot after every swap."""
    items = list(values)
    for end in range(len(items) - 1, 0, -1):
        swapped = False
        for i in range(end):
            if items[i] > items[i + 1]:
                items[i], items[i + 1] = items[i + 1], items[i]
                swapped = True
                yield list(items)
        if not swapped:
            break
    yield list(items)


def render(values):
    return "\n".join("#" * value + f" {value}" for value in values)


if __name__ == "__main__":
    data = [5, 2, 8, 1, 9, 3]
    for frame in bubble_sort_frames(data):
        print(render(frame))
        print("---")
'''
    checks = (
        "frames = list(bubble_sort_frames([3, 1, 2]))\n"
        "assert frames[-1] == [1, 2, 3]\n"
        "assert render([2]).startswith('##')\n"
        "print('visualizer verified')\n")
    return _verified(code, checks)


_PROGRAM_GENERATORS = {
    "calculator": generate_calculator,
    "game": generate_guess_game,
    "todo": generate_todo_cli,
    "password": generate_password_generator,
    "file_organizer": generate_file_organizer,
    "sorting_visualizer": generate_sorting_visualizer,
}


def generate_program(kind: str) -> tuple[str, RunResult]:
    """Generate + verify a whole program of a known kind."""
    generator = _PROGRAM_GENERATORS.get(kind)
    if generator is None:
        raise ValueError(f"unknown program kind: {kind}")
    return generator()


def explain_generated_code(kind: str, language: str = "en") -> str:
    """Short explanation of how a generated program works, meant
    to be shown after the code (Andrej: explanation at the end)."""
    explanations = {
        "calculator": {
            "en": ("How it works: add/subtract/multiply/divide are "
                   "plain functions; calculate() parses the "
                   "expression with ast and walks only whitelisted "
                   "arithmetic nodes, so it never uses eval() on "
                   "user input. Division by zero raises a clear "
                   "ValueError. Run it and type expressions like "
                   "2 + 3 * 4, or import calculate() in your code."),
            "sk": ("Ako to funguje: add/subtract/multiply/divide sú "
                   "obyčajné funkcie; calculate() rozparsuje výraz "
                   "cez ast a prejde len povolené aritmetické uzly, "
                   "takže nikdy nepoužíva eval() na vstup. Delenie "
                   "nulou vyhodí jasnú ValueError."),
            "hu": ("Így működik: az add/subtract/multiply/divide "
                   "egyszerű függvények; a calculate() ast-vel "
                   "elemzi a kifejezést, és csak engedélyezett "
                   "aritmetikai csomópontokat jár be, tehát sosem "
                   "használ eval()-t. A nullával osztás ValueError-t "
                   "dob."),
            "ro": ("Cum funcționează: add/subtract/multiply/divide sunt funcții simple; calculate() analizează expresia cu ast și parcurge doar noduri aritmetice permise, deci nu folosește niciodată eval() pe date de la utilizator. Împărțirea la zero ridică un ValueError clar."),
        },
        "game": {
            "en": ("How it works: check_guess() is pure logic "
                   "(low/high/correct), play() only handles input "
                   "and counting attempts, so the logic is easy to "
                   "test. Change low/high for a harder game."),
            "sk": ("Ako to funguje: check_guess() je čistá logika "
                   "(low/high/correct), play() rieši len vstup a "
                   "počítanie pokusov."),
            "hu": ("Így működik: a check_guess() tiszta logika "
                   "(low/high/correct), a play() csak a bemenetet "
                   "és a próbálkozások számolását kezeli."),
            "ro": ("Cum funcționează: check_guess() este logică pură (low/high/correct), play() se ocupă doar de citire și de numărarea încercărilor."),
        },
        "todo": {
            "en": ("How it works: TodoList stores tasks as dicts; "
                   "add/done/remove/list are the whole API, so a "
                   "GUI or file saving can be layered on later."),
            "sk": "Ako to funguje: TodoList ukladá úlohy ako dicty; add/done/remove/list je celé API.",
            "hu": "Így működik: a TodoList dictként tárolja a feladatokat; az add/done/remove/list a teljes API.",
            "ro": "Cum funcționează: TodoList păstrează sarcinile ca dicționare; add/done/remove/list este tot API-ul.",
        },
        "password": {
            "en": ("How it works: secrets.choice picks each "
                   "character from a cryptographic source (not "
                   "random), and it retries until lower+upper+digit "
                   "are all present."),
            "sk": "Ako to funguje: secrets.choice vyberá znaky z kryptografického zdroja (nie random).",
            "hu": "Így működik: a secrets.choice kriptográfiai forrásból választ karaktereket (nem random).",
            "ro": "Cum funcționează: secrets.choice alege fiecare caracter dintr-o sursă criptografică (nu random).",
        },
        "file_organizer": {
            "en": ("How it works: category_for() maps extensions "
                   "to folders, plan_moves() shows the plan "
                   "without touching disk, organize() does the "
                   "actual moving only when you call it."),
            "sk": "Ako to funguje: category_for() mapuje prípony na priečinky, plan_moves() ukáže plán bez zásahu do disku.",
            "hu": "Így működik: a category_for() kiterjesztéseket mappel mappákra, a plan_moves() lemez érintése nélkül mutatja a tervet.",
            "ro": "Cum funcționează: category_for() mapează extensiile la foldere, plan_moves() arată planul fără să atingă discul.",
        },
        "sorting_visualizer": {
            "en": ("How it works: bubble_sort_frames() yields a "
                   "snapshot after every swap, render() draws each "
                   "value as a bar of # characters."),
            "sk": "Ako to funguje: bubble_sort_frames() vracia snímku po každej výmene, render() kreslí stĺpce z #.",
            "hu": "Így működik: a bubble_sort_frames() minden csere után pillanatképet ad, a render() #-oszlopokat rajzol.",
            "ro": "Cum funcționează: bubble_sort_frames() dă o fotografie după fiecare schimb, render() desenează coloane din #.",
        },
    }
    entry = explanations.get(kind, {})
    return entry.get(language, entry.get("en", ""))

