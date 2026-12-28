"""Public compositional acceptance set. All expectations come from the fixtures or independent oracles."""

from __future__ import annotations
from datetime import datetime, timedelta
from itertools import permutations, product
from string import ascii_uppercase
from math import ceil
import re
from scenarios import Case


def distinct_requests(make, n):
    seen = set()
    for _ in range(n * 10):
        c = make()
        if c.prompts in seen:
            continue
        seen.add(c.prompts)
        yield c
        if len(seen) == n:
            return
    raise ValueError(f"{c.group}: need more distinct scenarios")


CITIES = dict(
    zip(
        "Slovakia Austria Slovakia Italy Canada France Japan Finland Hungary Norway Germany Poland Spain Portugal Egypt Sweden Britain Iceland Denmark China Thailand Kenya Australia Greece Ireland Belgium India Chile Colombia Mexico Latvia Estonia Czechia Bulgaria Croatia Serbia Romania Indonesia".split(),
        "Bratislava Vienna Bratislava Rome Ottawa Paris Tokyo Helsinki Budapest Oslo Berlin Warsaw Madrid Lisbon Cairo Stockholm London Reykjavik Copenhagen Beijing Bangkok Nairobi Canberra Athens Dublin Brussels Delhi Santiago Bogota Mexico Riga Tallinn Prague Sofia Zagreb Belgrade Bucharest Jakarta".split(),
    )
)
# Avoid alternatives and changing capitals in the exercise.
for item in ("Indonesia", "Britain", "Colombia", "Mexico", "Iceland"):
    CITIES.pop(item)
NAMES = "Mira Ada Vera Sara Daniel Rufus Omar Joel Eliot Tom Casey Oscar Eric Max Nora Evan Emma Leo Lina Hanna Ava Ivan Felix Lena Kai Ben Maya Nina Peter Lucy Finn Alice Sam Alex".split()
ROOMS = "garage bedroom kitchen attic hall office basement studio garden cellar porch van shed lobby car".split()
ITEMS = "watch ring ticket glove pen ball scarf camera phone toy map wallet book letter spoon key passport coin card notebook remote badge brush tablet hammer".split()
FOOD = "pizza berries cereal apples broccoli peaches tofu olives pears bread cheese pasta oranges bananas carrots mushrooms toast mangoes tacos plums rice".split()
LEADS = (
    "",
    "hey LIA, ",
    "hi! ",
    "please ",
    "yo ",
    "could you help me, ",
    "hey there, ",
    "ok so ",
    "hey mate, ",
    "can you tell me ",
)
BAD = [r"not in my knowledge", r"teach (?:me|it)", r"what shall we", r"\bno idea\b"]


def quantities(rng):
    def arithmetic():
        op, word = rng.choice(
            [
                ("*", "times"),
                ("+", "plus"),
                ("-", "minus"),
                ("*", "multiplied by"),
                ("+", "+"),
                ("-", "−"),
            ]
        )
        a, b = rng.randint(10, 350), rng.randint(2, 81)
        result = {"*": a * b, "+": a + b, "-": a - b}[op]
        p = f"{rng.choice(LEADS)}what is {a} {word} {b}?"
        return Case("math-with-greetings", p, "number", result)

    yield from distinct_requests(arithmetic, 460)

    def corrections():
        a, b, c = rng.sample(range(3, 96), 3)
        return Case(
            "edit-calculation",
            (f"Multiply {a} by {b}.", f"Use {c} in place of {b}.", "Double that."),
            "turns",
            [rf"\b{n}\b" for n in (a * b, a * c, a * c * 2)],
        )

    yield from distinct_requests(corrections, 400)

    def money():
        m = rng.choice(["£", "$", "€"])
        a = rng.randint(50, 350)
        b, c = rng.randint(4, 23) + 0.25, rng.randint(4, 23) + 0.5
        p = rng.choice(
            [
                f"I have {m}{a}. I spent {m}{b:.2f} and {m}{c:.2f}. How much is left?",
                f"My budget is {m}{a}. I paid {m}{b:.2f} for the train and {m}{c:.2f} for lunch. What's left?",
                f"I started with {m}{a}. I spent {m}{b:.2f} and then {m}{c:.2f}. How much money do I have left?",
            ]
        )
        return Case("budget", p, "number", a - b - c)

    yield from distinct_requests(money, 420)

    def capacity():
        per = rng.randint(2, 71)
        n = rng.randint(80, 4000)
        obj = rng.choice(
            [
                "reports",
                "shirts",
                "pages",
                "boxes",
                "orders",
                "parcels",
                "stickers",
                "tickets",
            ]
        )
        period = rng.choice(["day", "week", "hour", "month"])
        p = f"I finish {per} {obj} each {period}. I have {n} {obj} left. How many {period}s will I need?"
        return Case("round-up", p, "quantity", (ceil(n / per), period))

    yield from distinct_requests(capacity, 400)

    def units():
        a, b, k = rng.choice(
            [
                ("meters", "centimeters", 100),
                ("kg", "g", 1000),
                ("litres", "millilitres", 1000),
                ("miles", "km", 1.609344),
                ("hours", "minutes", 60),
                ("feet", "inches", 12),
                ("km", "m", 1000),
                ("days", "hours", 24),
                ("inches", "cm", 2.54),
                ("cm", "m", 0.01),
            ]
        )
        n = rng.randint(3, 700)
        p = f"Convert {n} {a} to {b}."
        return Case("units", p, "number", round(n * k, 6))

    yield from distinct_requests(units, 500)

    def time():
        base = datetime(2026, 1, 1, rng.randint(0, 23), rng.randint(0, 59))
        k = rng.randint(1, 530)
        sense = rng.choice([-1, 1])
        clock = base.strftime("%H:%M")
        expected = (base + timedelta(minutes=k * sense)).strftime("%H:%M")
        p = rng.choice(
            [
                f"What time is {k} minutes {'after' if sense==1 else 'before'} {clock}?",
                (
                    f"I have to get there by {clock}. The walk takes {k} minutes. When should I leave?"
                    if sense == -1
                    else f"A train leaves at {clock} and takes {k//60} hours and {k%60} minutes. When will I arrive?"
                ),
            ]
        )
        return Case("clock", p, "contains", [expected])

    yield from distinct_requests(time, 520)

    def percentage():
        n = rng.randint(5, 229) * 20
        pct = rng.choice([5, 12.5, 15, 20, 25, 30, 40, 50, 60, 70, 75])
        factor = rng.choice([-1, 1])
        adj = "grew" if factor == 1 else "fell"
        p = f"It {adj} from {n} units to {n*(1+factor*pct/100):g} units. What is the percent change?"
        return Case(
            "rate",
            p,
            "quantity",
            (pct, "increas|grew|growth" if factor == 1 else "decreas|fell|declin"),
        )

    yield from distinct_requests(percentage, 400)

    def order():
        numbers = [rng.randint(-90, 98) for _ in range(rng.randint(3, 11))]
        desc = rng.choice([True, False])
        p = (
            "Return "
            + ", ".join(map(str, numbers))
            + " in "
            + ("descending" if desc else "ascending")
            + " order as a JSON array."
        )
        return Case("structured-output", p, "json", sorted(numbers, reverse=desc))

    yield from distinct_requests(order, 400)


def worlds(rng):
    def capitals():
        a, b, c = rng.sample(list(CITIES), 3)
        p = (
            f"{rng.choice(LEADS)}what's the capital of {a}?",
            f"and {b}?",
            f"how about {c}?",
        )
        return Case("country-dialogues", p, "turns", [CITIES[x] for x in (a, b, c)])

    yield from distinct_requests(capitals, 520)

    def fact():
        a, b = rng.sample(NAMES, 2)
        x, y = rng.sample(FOOD, 2)
        p = (
            f"My brother is {a} and my sister is called {b}.",
            f"{b} likes {y}. {a} prefers {x}.",
            f"Who likes {x}?",
        )
        return Case("relations", p, "terms", ([rf"\b{a}\b"], [rf"\b{b}\b"] + BAD))

    yield from distinct_requests(fact, 500)

    def pets():
        a = rng.choice(NAMES)
        animal = rng.choice(["cat", "dog", "hamster", "rabbit", "parrot", "pet turtle"])
        snack = rng.choice(FOOD)
        p = (
            f"I have a {animal} called {a}.",
            f"She loves {snack}.",
            f"What is the capital of {rng.choice(list(CITIES))}?",
            f"What does {a} like?",
        )
        return Case("pet-memory", p, "terms", ([snack], BAD))

    yield from distinct_requests(pets, 430)

    def profile():
        a, b = rng.sample(list(CITIES.values()), 2)
        p = (f"I live in {a}.", f"Actually, I meant {b}.", "Where do I live?")
        return Case("memory-edit", p, "terms", ([rf"\b{b}\b"], [rf"\b{a}\b"] + BAD))

    yield from distinct_requests(profile, 400)

    def location():
        a, b = rng.sample(ROOMS, 2)
        obj = rng.choice(ITEMS)
        container = rng.choice(
            ["case", "bag", "box", "cart", "basket", "backpack", "suitcase", "pouch"]
        )
        p = (
            f"I put my {obj} inside the {container}. The {container} is in the {a}.",
            f"I moved the {container} to the {b}.",
            f"Where is my {obj} now?",
        )
        return Case(
            "nested-containers", p, "terms", ([rf"\b{b}\b"], BAD + [rf"\b{a}\b"])
        )

    yield from distinct_requests(location, 540)

    def hypothetical():
        obj = rng.choice(ITEMS)
        a, b = rng.sample(ROOMS, 2)
        p = (
            f"The {obj} is in the {a}.",
            f"If I move the {obj} to the {b}, where would the {obj} be?",
            f"Where is my {obj} now?",
        )
        return Case(
            "hypothetical", p, "turns", [".", rf"\b{b}\b", rf"^(?!.*\b{b}\b).*\b{a}\b"]
        )

    yield from distinct_requests(hypothetical, 410)

    def order():
        a, b, c = rng.sample(NAMES, 3)
        last = rng.choice([True, False])
        q = f"{a} arrived after {b} and {b} arrived after {c}. Who arrived {'last' if last else 'first'}?"
        return Case(
            "ordering",
            q,
            "pattern",
            rf"^(?:The (?:first|last) (?:person )?(?:is |was )?)?[\s*]*\b{a if last else c}\b",
        )

    yield from distinct_requests(order, 500)

    def logic():
        a, b, c, d = rng.sample("ABCDEFGHJKLMNPQRSTUVWXZ", 4)
        mode = rng.randrange(3)
        query = f"If {a} and {b} then {c}. If {c} then {d}. {a}. "
        query += f"{b}. " if mode != 1 else ""
        query += f"Not {d}. " if mode == 2 else ""
        return Case(
            "logical-entailment",
            query + f"Is {d} true?",
            "pattern",
            [
                r"^Yes\b",
                "undetermined|unknown|cannot conclude",
                "contradiction|both|conflict",
            ][mode],
        )

    yield from distinct_requests(logic, 510)

    def extraction():
        s = rng.choice(list(CITIES) + list(CITIES.values()) + NAMES + ITEMS)
        k = rng.randint(1, min(6, len(s) - 1))
        side = rng.choice(["first", "last"])
        case = rng.choice(["uppercase", "lowercase"])
        target = s[:k] if side == "first" else s[-k:]
        p = f"Extract the {side} {k} letters of {s} in {case}."
        return Case(
            "strings",
            p,
            "exact",
            target.upper() if case == "uppercase" else target.lower(),
        )

    yield from distinct_requests(extraction, 400)


def language(rng):
    glossary = {
        "brb": "right back",
        "idk": "don't know|do not know",
        "imo": "in my opinion",
        "fyi": "for your information",
        "ngl": "not going to lie|not gonna lie",
        "btw": "by the way",
        "afk": "away from keyboard",
        "hbu": "how about you",
        "nvm": "never mind",
        "wdym": "what do you mean",
        "wbu": "what about you",
        "tbh": "to be honest",
        "gotta": "got to|have to",
        "wanna": "want to",
        "gonna": "going to",
        "irl": "in real life",
        "omw": "on my way",
        "tysm": "thank you so much",
        "ik": "i know",
        "no cap": "honest|not.*lying|the truth",
    }

    def slang():
        term = rng.choice(list(glossary))
        p = rng.choice(LEADS) + rng.choice(
            [
                f"what does {term} mean?",
                f'what does "{term}" mean?',
                f'can you explain the slang "{term}"?',
                f'someone just sent "{term}" what does that mean',
                f"what is {term} short for?",
            ]
        )
        return Case("slang", p, "terms", ([glossary[term]], BAD))

    yield from distinct_requests(slang, 450)
    facts = {
        "the sky blue": "scatter|wavelength",
        "the ocean salty": "salt|dissolved|mineral",
        "ice slippery": "water|melt|friction",
        "grass green": "chlorophyll|reflect",
        "Mars red": "iron|rust",
        "the sun hot": "fusion|hydrogen",
        "sleep important": "memory|rest|brain|repair",
        "the moon visible at night": "sunlight|reflect",
        "water important for plants": "photosynth|nutrient|grow|cell",
        "a rainbow curved": "angle|circle|cone|refract",
        "the Earth round": "gravit",
        "a leap year necessary": "orbit|365|calendar",
    }
    for (topic, word), lead, frame in product(
        facts.items(),
        LEADS,
        [
            "why is {}?",
            "can you explain why {}?",
            "i was wondering why {}",
            "tell me why {}",
        ],
    ):
        rest = topic.split()
        # Use full natural phrases rather than moving the copula inside a noun phrase.
        if frame.startswith("why"):
            frame = frame.format(topic)
        else:
            left, right = topic.split(" ", 1)
            if left in ("the", "a"):
                split = 3 if topic.startswith("a leap ") else 2
            else:
                split = 1
            rest.insert(split, "is")
            frame = frame.format(" ".join(rest))
        yield Case("why", lead + frame, "terms", ([word], BAD))
    for (issue, indicator), lead, tail in product(
        {
            "I finally passed my exam": "congrat|great|well done|amazing|celebrat|fantastic|nice",
            "I just got a new job": "congrat|celebrat|exciting|wonderful|job|first day",
            "I can't decide what to do": "could|let's|maybe|suggest|how about|pick",
            "I feel lonely tonight": "here|listen|company|lonely|talk|alone",
            "I had a really rough day": "sorry|hard|tough|rough|listen|happened",
            "I'm really nervous about my interview": "nerv|stress|interview|practice|worry|anx",
            "I'm bored": "play|try|game|story|joke|riddle|something",
            "I need someone to listen": "listen|here|take your time",
            "I don't want to talk about it": "leave it|change|no pressure|something else|that's okay|take your time",
            "I miss my friend": "miss|hard|friend|hear|lonely|wish",
            "I lost my keys": "last|check|retrace|pocket|looked|frustrat",
            "My computer is running slow": "memory|task manager|disk|storage|CPU|program|startup|app|process",
            "I keep procrastinating": "task|small|minutes|start|step",
            "I forgot my homework": "teacher|class|time|school|tell|due",
            "I'm stuck on my homework": "subject|question|exercise|problem|step|part",
        }.items(),
        LEADS[:6],
        [".", " tbh", " right now", " :(", " ngl", " actually"],
    ):
        yield Case(
            "everyday",
            lead + issue + tail,
            "terms",
            (
                [indicator],
                BAD + [r"From my knowledge about", "I am running on", "roast mode"],
            ),
        )

    def sk():
        a, b = rng.sample(range(15, 400), 2)
        p = rng.choice(
            [
                f"Mám {a+b} eur, minul som {b}. Koľko mi zostalo?",
                f"Vypočítaj {b} + {a-b}",
                f"Koľko je {a+b} mínus {b}?",
            ]
        )
        return Case("slovak", p, "number", a)

    yield from distinct_requests(sk, 420)

    def practical():
        n, k = rng.randint(2, 13), rng.randint(1, 18)
        recipe = rng.choice(
            [
                "bread",
                "pizza",
                "pancakes",
                "soup",
                "salad",
                "rice",
                "pasta",
                "cake",
                "waffles",
            ]
        )
        qty = rng.randint(5, 45) * n
        ingredient = rng.choice(
            ["flour", "sugar", "butter", "salt", "milk", "chocolate", "cheese"]
        )
        unit = rng.choice(["grams", "g"])
        if k == n:
            k += 2
        q = f"A {recipe} recipe for {n} people uses {qty} {unit} of {ingredient}. How much {ingredient} do I need for {k} people?"
        return Case("scaling", q, "quantity", (qty * k // n, r"\bgrams?\b|\bg\b"))

    yield from distinct_requests(practical, 450)

    def ambiguity():
        a, b = rng.sample(NAMES, 2)
        item = rng.choice(ITEMS)
        p = f"{a} met {b} before their {item} arrived. Whose {item} was it?"
        return Case(
            "ambiguous-pronoun",
            p,
            "pattern",
            "ambiguous|can't tell|not clear|unclear|could (mean|refer|be)|which (person|one)",
        )

    yield from distinct_requests(ambiguity, 370)


def cases(rng):
    yield from quantities(rng)
    yield from worlds(rng)
    yield from language(rng)
