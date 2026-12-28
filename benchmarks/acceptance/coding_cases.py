"""Generate programming tasks with independent input/output examples and web contracts."""

from __future__ import annotations
from itertools import product
from statistics import median
import math
import operator
import re
from scenarios import Case
from code_checks import validate, close


def sites(rng):
    # Subject, platform, feature set and revision are part of the task.
    subjects = {
        "bakery": ("Cedar Crust", "bread|pastr|bake|loaf"),
        "coffee shop": ("Elio Coffee", "coffee|espresso|latte|roast"),
        "photography portfolio": ("Lumi Field", "portraits?|landscape|photograph"),
        "pizza place": ("Basil Works", "pizza|margherita|mozzarella"),
        "music festival": ("Night Shift", "stage|lineup|music|festival"),
        "game studio": ("Pixel Alchemy", "game|play"),
        "bike repair shop": ("Freewheel", "bike|repair|tune.up"),
        "florist": ("Bud and Stem", "flowers?|bouquet|bloom|floral"),
        "book shop": ("Oak Leaf", "books?|readers?|fiction"),
        "architecture studio": ("Cobalt Arch", "architect|building|space|interior"),
        "fitness studio": ("Move Lab", "training|fitness|class|strength"),
        "travel blog": ("Open Atlas", "journey|travel|destination|trip"),
    }
    frames = [
        "hi code me a cool {tech} website for my {topic}",
        "hey LIA, could u build a {topic} landing page using {tech}",
        "write a responsive {tech} site for a {topic}",
        "I need a {tech} homepage for my {topic}",
        "yo can ya make me a {topic} web page in {tech}",
        "pls create a {tech} webiste for a {topic}",
        "design an accessible {topic} website in {tech}",
        "code a {topic} site with {tech}",
        "make me a {tech} website for a {topic}",
        "would you put together a {tech} page for my {topic}",
    ]
    additions = [
        ("a contact section", "contact"),
        ("an about section", "about"),
        ("a gallery", "gallery"),
        ("pricing", "pricing"),
        ("a FAQ", "faq"),
        ("a counter with plus and minus buttons", "counter"),
        ("a theme toggle", "theme"),
        ("a working to-do list", "todo"),
    ]
    shades = ["red", "teal", "pink", "blue", "purple", "orange", "green", "gold"]
    for i, ((topic, (title, match)), tech, (feature, fid), color) in enumerate(
        product(subjects.items(), ("HTML", "Python", "Flask"), additions, shades)
    ):
        intro = rng.choice(frames).format(tech=tech, topic=topic)
        desc = rng.choice([" called ", " named ", " titled "]) + f'"{title}"'
        intro += desc
        if i % 4 == 0:
            prompts = (
                intro,
                f"add {feature} please",
                f"make the accent {color} instead",
            )
        elif i % 4 == 1:
            prompts = (
                intro + f" with {feature}",
                f"now change the accent color to {color}",
            )
        else:
            prompts = intro + f" with {feature} and a {color} accent"
        yield Case(
            "web-revisions" if isinstance(prompts, tuple) else "web",
            prompts,
            "site",
            dict(title=title, tech=tech, feature=fid, color=color, subject=match),
        )


def pipelines(rng):
    # The oracle does not import the compiler's operations or example generation.
    comparisons = {
        "greater than": operator.gt,
        "less than": operator.lt,
        "at least": operator.ge,
        "at most": operator.le,
        "divisible by": lambda x, t: x % t == 0,
    }
    maps = {
        "square them": lambda xs: [x * x for x in xs],
        "double them": lambda xs: [x + x for x in xs],
        "remove duplicates": lambda xs: list(dict.fromkeys(xs)),
        "reverse the order": lambda xs: list(reversed(xs)),
        "sort ascending": sorted,
        "sort descending": lambda xs: sorted(xs, reverse=True),
        "take absolute values": lambda xs: list(map(abs, xs)),
        "cube them": lambda xs: [x * x * x for x in xs],
    }
    ends = {
        "return the list": lambda x: x,
        "return the sum": sum,
        "return the count": len,
        "return the first 3 items": lambda x: x[:3],
        "return the last 2 items": lambda x: x[-2:],
    }
    for lang in ("Python", "JavaScript"):
        for (cmp, fn), k, (desc, op), (end, out) in product(
            comparisons.items(), range(2, 12), maps.items(), ends.items()
        ):
            num = k if cmp == "divisible by" or lang == "Python" else -k
            first = rng.choice(
                [
                    "write",
                    "hi can you code",
                    "please implement",
                    "yo gimme",
                    "can u give me",
                    "build",
                    "I need",
                ]
            )
            name = rng.choice(
                [
                    "handle",
                    "collect",
                    "take",
                    "pick",
                    "process",
                    "reduceItems",
                    "findItems",
                ]
            )
            word = rng.choice(
                [lang, lang.lower(), "JS" if lang == "JavaScript" else "py"]
            )
            task = f"{first} a {word} function named {name} to keep numbers {cmp} {num}, then {desc}, then {end}"
            samples = [
                [],
                [num + 1, num, num - 1],
                [-28, -5, 2, 0, 2, 19, -7, 7, -4, 100, 2, -28, 3, 14, 9, 7],
                [num * 2, num * 4, 0, -num, 0, num, num, num * 2, num * 3, num * 5],
                [rng.randint(-90, 90) for _ in range(24)],
            ]
            cases = [([xs], out(op([x for x in xs if fn(x, num)]))) for xs in samples]
            yield Case(
                lang.lower() + "-pipeline", task, "function", (lang, name, cases)
            )


def strings(rng):
    for lang in ("Python", "JavaScript"):
        for lower, strip, nonempty, unique, order, size in product(
            ["lowercase", "uppercase", ""],
            [True, False],
            [True, False],
            [True, False],
            ["sort alphabetically", "sort by length", "reverse the list", ""],
            range(1, 7),
        ):
            steps = [
                s
                for s in (
                    "trim whitespace" if strip else "",
                    lower,
                    "remove empty strings" if nonempty else "",
                    "remove duplicates" if unique else "",
                    order,
                    f"take the first {size} items",
                )
                if s
            ]
            name = rng.choice(["cleanItems", "tidyNames", "parseItems", "take_words"])
            lead = rng.choice(
                ["hey write me", "make", "generate", "could you code", "implement"]
            )
            p = (
                f"{lead} a {lang} function called {name} for a list of strings: "
                + ", then ".join(steps)
            )
            checks = []
            for sample in [
                [],
                ["", "  ", "c", "  ", " B", "a "],
                [
                    "hello",
                    "Cat",
                    "  DOG ",
                    "dog",
                    "dog",
                    "apple",
                    "A",
                    "Z",
                    "Zoo",
                    " ",
                    " cat  ",
                ],
                [
                    "bee ",
                    "a",
                    "bee",
                    "  x",
                    "Cat",
                    "cat",
                    "cat",
                    "dog",
                    " PINE",
                    "Cherry",
                    "",
                ],
            ]:
                xs = list(sample)
                if strip:
                    xs = [x.strip() for x in xs]
                if lower:
                    xs = [x.lower() if lower == "lowercase" else x.upper() for x in xs]
                if nonempty:
                    xs = [x for x in xs if x]
                if unique:
                    xs = list(dict.fromkeys(xs))
                if order == "sort alphabetically":
                    xs.sort(key=str.lower)
                if order == "sort by length":
                    xs.sort(key=len)
                if order == "reverse the list":
                    xs.reverse()
                checks.append(([sample], xs[:size]))
            yield Case(lang.lower() + "-strings", p, "function", (lang, name, checks))


def sql(rng):
    for t, g, v in product(
        [
            "shipments",
            "orders",
            "expenses",
            "sales",
            "ledger",
            "rides",
            "payments",
            "tickets",
            "runs",
            "bills",
        ],
        ["region", "agent", "category", "team", "store", "department"],
        ["cost", "amount", "score", "distance"],
    ):
        for agg in ["average", "sum", "min", "max", "count"]:
            limit = rng.randint(1, 4)
            lower = rng.choice([True, False])
            metric = "count rows" if agg == "count" else agg + " of " + v
            prompt = rng.choice(
                [
                    "write SQL to ",
                    "SQL: ",
                    "give me an SQLite query to ",
                    "please write a SQL query to ",
                ]
            )
            prompt += rng.choice(
                [f"{metric} per {g} in {t}", f"{metric} in {t} grouped by {g}"]
            )
            prompt += f" with {'at least' if lower else 'at most'} {limit} rows"
            data = {
                letter: [rng.randint(-20, 120) for _ in range(n)]
                for n, letter in enumerate("ACBED", 1)
            }
            op = dict(
                count=len, average=lambda x: sum(x) / len(x), sum=sum, min=min, max=max
            )[agg]
            expected = sorted(
                (key, op(row))
                for key, row in data.items()
                if (len(row) >= limit if lower else len(row) <= limit)
            )
            # The count task omits the measure column. Ensure each schema has a different count query.
            if agg == "count" and v != "cost":
                continue
            yield Case("sql-groups", prompt, "sql", (t, g, v, data, expected))
        for kind in ["duplicate", "unique"]:
            repeated = kind == "duplicate"
            query = f"Find {kind} {g} values in {t} using SQL, return {g} and the count"
            if v != "cost":
                continue
            data = {"West": [1, 2], "North": [-1], "South": [0, 0, 0], "East": [0]}
            result = sorted(
                (k, len(row)) for k, row in data.items() if (len(row) > 1) == repeated
            )
            yield Case("sql-frequency", query, "sql", (t, g, v, data, result))


def numeric_functions(rng):
    actions = {
        "convert Celsius to Fahrenheit": lambda n: n * 9 / 5 + 32,
        "convert Fahrenheit to Celsius": lambda n: (n - 32) * 5 / 9,
        "convert miles to km": lambda n: n * 1.609344,
        "convert kilometers to miles": lambda n: n / 1.609344,
        "convert minutes to seconds": lambda n: n * 60,
        "convert hours to seconds": lambda n: n * 3600,
        "convert kg to pounds": lambda n: n / 0.45359237,
        "convert inches to centimeters": lambda n: n * 2.54,
        "compute the area of a circle given its radius": lambda n: math.pi * n**2,
        "compute the circumference of a circle given its radius": lambda n: 2
        * math.pi
        * n,
        "check if a number is prime": lambda n: n > 1
        and all(n % d for d in range(2, math.isqrt(n) + 1)),
        "return the factorial of a number": math.factorial,
        "check for a leap year": lambda n: n % 4 == 0
        and (n % 100 != 0 or n % 400 == 0),
    }
    for (task, fn), lang, name in product(
        actions.items(),
        ["Python", "JavaScript"],
        [
            "convert",
            "run",
            "checkValue",
            "get_result",
            "solve",
            "calculate",
            "calc",
            "answer",
            "findIt",
            "transform",
        ],
    ):
        prompt = rng.choice(
            [
                "hey could you write a",
                "make me a",
                "I want a",
                "code a",
                "write a",
                "generate a",
            ]
        )
        prompt += f" {lang} function named {name} to {task}"
        nums = (
            [1900, 2000, 2024, 2023, 2100, 2400]
            if "year" in task
            else (
                [0, 1, 2, 3, 5, 11, 12]
                if "factorial" in task
                else (
                    [-1, 0, 1, 2, 3, 4, 7, 9, 23, 25, 71, 81, 91, 97]
                    if "prime" in task
                    else [0, 1, 2, 3.55, 11.06, 56.9, 100]
                )
            )
        )
        yield Case(
            "units-and-math",
            prompt,
            "function",
            (lang, name, [([n], fn(n)) for n in nums]),
        )


def reading(rng):
    for i in range(900):
        name = rng.choice(
            ["scores", "a", "temps", "values", "ages", "data", "points", "sizes", "xs"]
        )
        values = rng.sample(range(-100, 150), rng.randint(4, 11))
        pre = rng.choice(
            [
                "What does this print?",
                "What is printed?",
                "What's the output here?",
                "show me the output",
                "what will this python code output?",
            ]
        )
        expr, calc = rng.choice(
            [
                ("len({})", len),
                ("sum({})", sum),
                ("max({})", max),
                ("min({})", min),
                ("{}[::-1]", lambda xs: xs[::-1]),
                ("{}[1:-1]", lambda xs: xs[1:-1]),
                ("sorted({})", sorted),
                ("{}[-2]", lambda xs: xs[-2]),
                ("{}[::2]", lambda xs: xs[::2]),
            ]
        )
        p = (
            pre
            + "\n```python\n"
            + name
            + " = "
            + repr(values)
            + "\nprint("
            + expr.format(name)
            + ")\n```"
        )
        expected = str(calc(values))
        yield Case(
            "trace", p, "pattern", r"(?m)^[ `]*" + re.escape(expected) + r"[ `]*$"
        )


def ranked(rng):
    for t, g, v, direction, k in product(
        [
            "items",
            "sales",
            "rankings",
            "listings",
            "cities",
            "visits",
            "schools",
            "stations",
        ],
        ["name", "label", "place", "region"],
        ["total", "visitors", "price", "height", "population"],
        ["highest", "lowest"],
        [1, 2, 3, 5],
    ):
        query = f"{rng.choice(['SQL','write SQL','SQLite query'])} to get {g} and {v} for the {k} {direction} {v} values in {t}"
        data = dict(zip("AFCBDE", ([x] for x in rng.sample(range(3, 180), 6))))
        out = sorted(
            ((s, row[0]) for s, row in data.items()),
            key=lambda r: r[1],
            reverse=direction == "highest",
        )[:k]
        yield Case("sql-ranked", query, "ordered_sql", (t, g, v, data, out))


def edge_cases(rng):
    # This includes negation and requests for definitions that resemble build requests.
    for thing, words in {
        "HTML": "markup|structure|tag",
        "CSS": "style|layout|color",
        "JavaScript": "interact|programming|browser",
        "Python": "language|interpreter",
        "SQL": "database|quer",
        "Flask": "framework|python",
        "a function": "reus|call|input|block",
        "a loop": "repeat|iterat",
        "a variable": "value|stor|name",
        "a website": "browser|pages?|domain",
        "a server": "requests?|respond|clients?",
        "an API": "interface|request|communicat",
        "a database": "data|quer|records?",
    }.items():
        for lead, body, tail in product(
            ["hi ", "", "hey, ", "yo LIA "],
            [
                "please explain ",
                "what is ",
                "can u tell me what ",
                "what do you mean by ",
            ],
            [
                "? No code please.",
                "? Don't build anything.",
                "? I'm just asking, no examples.",
            ],
        ):
            q = lead + body + thing + (" is" if body.endswith("what ") else "") + tail
            yield Case(
                "explain-only",
                q,
                "terms",
                (
                    [words],
                    ["```", "not in my knowledge", "[Ww]hat (?:shall|should) we"],
                ),
            )


def cases(rng):
    yield from sites(rng)
    yield from pipelines(rng)
    yield from strings(rng)
    yield from sql(rng)
    yield from ranked(rng)
    yield from numeric_functions(rng)
    yield from reading(rng)
    yield from edge_cases(rng)
