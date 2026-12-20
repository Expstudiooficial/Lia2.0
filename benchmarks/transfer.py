"""Cross-version PI test harness. No model-specific imports until after cases are generated.

Use PYTHONPATH=src LIA_MIN_THINK=0 python benchmarks/transfer.py OUT --seed N
Do not use the release seed during development. Pattern families are public.
"""

import argparse
import ast
from collections import defaultdict
import json
from pathlib import Path
import random
import re
import statistics
import time


def num(x):
    return r"(?<![\d.])" + re.escape(f"{x:g}") + r"(?:\.0+)?(?!\d|\.\d)"


def cases(seed, rounds):
    rand = random.Random(seed)
    cities = dict(
        France="Paris",
        Germany="Berlin",
        Poland="Warsaw",
        Italy="Rome",
        Japan="Tokyo",
        Spain="Madrid",
        Slovakia="Bratislava",
        Austria="Vienna",
        Portugal="Lisbon",
        Canada="Ottawa",
        Egypt="Cairo",
        Hungary="Budapest",
    )
    social = [
        ("hey there, got a minute to talk?", r"talk|mind|listen|going|chat"),
        ("I had a rough day and could use a listener", r"listen|rough|happen|hear"),
        (
            "I'm nervous about a presentation tomorrow",
            r"rehears|practice|presentation|nervous",
        ),
        (
            "kinda proud of myself, I just finished my first app!",
            r"congrat|proud|app|well done",
        ),
        ("I finally got my bike working", r"bike|fix|working"),
        ("hey lia, how's it going?", r"doing|well|hello|good|ready"),
        ("I could really use a break from work.", r"break|rest|walk|pause"),
        ("I don't want advice. Can I just vent?", r"listen|vent|hear"),
        ("I'm frustrated because my project keeps failing", r"frustrat|fail|project"),
        ("I'm exhausted and I can't focus", r"break|rest|tired|exhaust"),
        ("I feel a bit lonely tonight", r"lonely|company|talk|listen"),
        ("I passed my driving test today!", r"congrat|passed|exciting|well done"),
    ]
    for i in range(rounds):
        names = rand.sample(
            "Lina Ravi Noa Farah Pia Leo Tara Iris Sam Ben Jo Ada Ivan Ella Kai Uma Ava Nia Zed".split(),
            4,
        )
        a, b, c, d = names
        x, y, z = rand.sample(range(3, 19), 3)
        noun = rand.choice(
            [
                "badges",
                "mugs",
                "pens",
                "postcards",
                "coins",
                "tickets",
                "beads",
                "stickers",
            ]
        )
        s, t = rand.sample(list(cities), 2)
        speed = rand.randint(32, 94)
        yield "everyday", [social[i % len(social)]]
        yield "facts", [
            (
                rand.choice(
                    [
                        f"What's the capital of {s}?",
                        f"Can you tell me the capital of {s}?",
                    ]
                ),
                cities[s],
            )
        ]
        yield "typos", [
            (
                rand.choice(
                    [
                        f"whts the capitel of {s}?",
                        f"what is teh captial of {s} pls?",
                        f"whats the capial of {s}",
                    ]
                ),
                cities[s],
            )
        ]
        yield "instruction", [
            (
                f"Give me the capitals of {s} and {t}, in that order. Just the names.",
                r"^" + cities[s] + r"[, /;\n]+(?:and )?" + cities[t] + r"[.!]?$",
            )
        ]
        yield "instruction", [
            (f"What is {x} times {y}? Answer with only the number.", f"^{x*y}$")
        ]
        yield "multipart", [
            (
                f"What's the capital of {s}? Also, what is {x} plus {y}?",
                cities[s],
                num(x + y),
            )
        ]
        yield "reference", [
            (f"Tell me the capital of {t}.", cities[t]),
            (f"And {s}?", cities[s]),
        ]
        yield "logic", [
            (
                f"{a} is older than {b}. {b} is older than {c}. Is {c} older than {a}?",
                r"^no\b|younger|not older",
            )
        ]
        yield "reasoning", [
            (
                f"If {a} is ready then {b} is awake. If {b} is awake then {c} is alert. {a} is ready. Is {c} alert?",
                r"^yes\b|is alert\b",
                c,
            )
        ]
        yield "counterfactual", [
            (
                f"If {a} is late then {b} is worried. {a} is late. Is {b} worried?",
                r"^yes\b",
            ),
            (
                f"What if {a} is not late instead?",
                r"cannot|can't|no longer|unknown|undetermined|insufficient|not enough|doesn.t follow",
            ),
        ]
        yield "deduction", [
            (
                f"All {a.lower()}ks are {b.lower()}ns. All {b.lower()}ns are {c.lower()}fs. Is every {a.lower()}k a {c.lower()}f?",
                r"^yes\b|^all\b",
            )
        ]
        yield "uncertainty", [
            (
                f"If {a} is tired then {b} is quiet. {b} is quiet. Must {a} be tired?",
                r"^no\b|not necessarily|cannot|unknown|not enough|can.t tell",
            )
        ]
        yield "contradiction", [
            (
                f"{a} is taller than {b}. {b} is taller than {c}. {c} is taller than {a}. Can all these be true?",
                r"contradict|cycle|conflict|inconsistent|impossible|^no\b",
            )
        ]
        yield "planning", [
            (
                f"Order these tasks: {b} after {a}, {d} after {c}, {c} after {b}.",
                rf"\b{a}\b.*\b{b}\b.*\b{c}\b.*\b{d}\b",
            )
        ]
        yield "optimization", [
            (
                f"I have {x+y+z-1} minutes. {a} takes {x} minutes, {b} takes {y} minutes and {c} takes {z} minutes. Which tasks fill the most time without going over?",
                num(x + y + z - min(x, y, z)),
            )
        ]
        yield "math", [(f"What is ({x} + {y}) * {z}?", num((x + y) * z))]
        yield "math", [(f"Solve {x}x + {y} = {x*z+y}", r"x\s*=\s*" + num(z))]
        yield "math", [(f"Find the average of {x}, {x+y}, and {x+2*y}.", num(x + y))]
        price = rand.randrange(100, 600, 20)
        pct = rand.choice((10, 15, 20, 25, 30, 35))
        yield "commerce", [
            (
                f"A jacket costs ${price}. What do I pay after a {pct}% discount?",
                num(price * (100 - pct) / 100),
            )
        ]
        yield "commerce", [
            (
                f"I bought {x} boxes of {y} {noun} each and gave away {min(z,x*y)} {noun}. How many are left?",
                num(x * y - min(z, x * y)),
            )
        ]
        yield "units", [
            (
                f"A cyclist travels {speed*x} km in {x} hours. What's the average speed?",
                num(speed),
                r"km/h|kph|kilomet(er|re)s per hour",
            )
        ]
        yield "units", [
            (f"How many grams are in {x} kg and {y} g combined?", num(x * 1000 + y))
        ]
        yield "correction", [
            (f"My budget is ${price+100}", num(price + 100)),
            (f"The camera costs ${price}", num(100)),
            (f"Actually the camera costs ${price-z}", num(100 + z)),
            ("What's left?", num(100 + z)),
        ]
        yield "memory", [
            (f"My {noun} are in the {a} drawer", a),
            (f"I moved my {noun} to the {b} drawer", b),
            (f"Where are my {noun} now?", b),
        ]
        yield "quantity_context", [
            (f"{a} has {x} {noun}.", num(x)),
            (f"{b} has {y} more {noun} than {a}.", num(x + y)),
            (f"How many {noun} do {a} and {b} have together?", num(x + x + y)),
        ]
        yield "clarification", [
            (f"Convert {x} kilometers.", r"\?|which unit|target unit"),
            ("To meters.", num(x * 1000)),
        ]
        yield "ambiguity", [
            (
                f"{a} and {b} both have {noun}. How many does she have?",
                r"\?",
                r"which|who|mean|refer|ambiguous|how many",
            )
        ]
        yield "error_recovery", [
            (
                f"Convert {x} liters to seconds.",
                r"incompatible|different|can.t|cannot|not convert|not possible|volume",
            )
        ]
        yield "code", [
            (
                f"Write a Python function to return the {x} largest unique numbers from a list.",
                "@syntax",
                r"set\(|dict.fromkeys|not in",
                num(x),
            )
        ]
        yield "code", [
            (
                f"Write Python to keep even numbers above {x} and square them.",
                "@syntax",
                r"%\s*2|& 1",
                num(x),
                r"\*\*\s*2|\w+\s*\*\s*\w+",
            )
        ]
        yield "debug", [
            (
                f"What is wrong with this Python?\n```python\ndef cost(n):\n    return n * pr{a.lower()}\n```",
                f"pr{a.lower()}",
                r"undefined|not defined|unbound|parameter|nameerror|missing",
            )
        ]
        yield "instructions", [
            (
                f"Sort these numbers from smallest to largest, no explanation: {z}, {y}, {x}",
                r"^\[?" + r"[, ]+".join(map(str, sorted((x, y, z)))) + r"\]?[.]?$",
            )
        ]


def evaluate(rows):
    by = defaultdict(list)
    for row in rows:
        by[row["category"]].append(row)
    result = {}
    for name, group in [("all", rows), *sorted(by.items())]:
        texts = [re.sub(r"\d+", "#", r["answer"].strip().lower()) for r in group]
        result[name] = dict(
            turns=len(group),
            matched=sum(r["match"] for r in group),
            complete_sessions=sum(
                all(x["match"] for x in group if x["session"] == s)
                for s in {r["session"] for r in group}
            ),
            sessions=len({r["session"] for r in group}),
            distinct_after_masking_digits=len(set(texts)),
            median_ms=round(statistics.median(r["ms"] for r in group), 3),
        )
    return result


def matches(pattern, answer):
    if pattern == "@syntax":
        code = re.search(r"```(?:python|py)?\s*\n(.*?)```", answer, re.S)
        if not code:
            return False
        try:
            return any(
                isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                for n in ast.walk(ast.parse(code[1]))
            )
        except (ValueError, SyntaxError):
            return False
    return bool(re.search(pattern, answer.strip(), re.I | re.S))


def run(target, seed, rounds, full=False):
    prompts = list(cases(seed, rounds))
    from lia import LiaEngine

    target.mkdir(parents=True, exist_ok=True)
    records = []
    e = LiaEngine(defer_packs=not full, low_memory=True)
    with (target / "turns.jsonl").open("w") as out:
        for i, (category, turns) in enumerate(prompts):
            chat = e.memory.create_conversation("Synthetic")
            for n, (query, *gold) in enumerate(turns):
                start = time.perf_counter()
                try:
                    reply = e.respond(query, conversation_id=chat)
                    answer, intent = reply.text, reply.intent
                except Exception as exc:
                    answer, intent = repr(exc), "exception"
                elapsed = round((time.perf_counter() - start) * 1000, 3)
                abstain = bool(
                    re.search(
                        "not in my knowledge|tell me a bit more about|teach it to me",
                        answer,
                        re.I,
                    )
                )
                row = dict(
                    seed=seed,
                    session=i,
                    index=n,
                    category=category,
                    prompt=query,
                    gold=gold,
                    answer=answer,
                    intent=intent,
                    ms=elapsed,
                    match=not abstain
                    and intent != "exception"
                    and all(matches(p, answer) for p in gold),
                )
                records.append(row)
                print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
    e.close()
    result = evaluate(records)
    (target / "summary.json").write_text(json.dumps(result, indent=2))
    print(result["all"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--rounds", type=int, default=10)
    p.add_argument("--full", action="store_true")
    args = p.parse_args()
    run(args.out, args.seed, args.rounds, args.full)
