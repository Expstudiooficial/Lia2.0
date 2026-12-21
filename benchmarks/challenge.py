"""Fresh wording written after freezing Alpha 25. Never executed by the engine.

Run against each source revision with PYTHONPATH=src LIA_MIN_THINK=0.
The deterministic rubric tests observable properties only. It is intentionally
conservative about paraphrases and the CSV/JSONL includes every prompt and reply.
"""

import argparse
import ast
import json
import re
import statistics
import time
from pathlib import Path
from collections import defaultdict


def token(value):
    return r"(?<![\w.])" + re.escape(str(value)) + r"(?:\.0+)?(?!\w|\.\d)"


def question(prompt, *expected, exact=None, stale=None, topic=None):
    return dict(prompt=prompt, expected=expected, exact=exact, stale=stale, topic=topic)


def cases():
    # A row with no expected tokens provides context only. Each session has a
    # fresh conversation. The names, object types and words vary across sets.
    q = question
    for i, (
        a,
        b,
        c,
        place,
        where,
        other,
        obj,
        box,
        color,
        change,
        country,
        capital,
        word,
        thing,
    ) in enumerate(
        [
            (
                "Sofia",
                "Milo",
                "Inez",
                "attic",
                "kitchen",
                "garden",
                "ring",
                "purse",
                "amber",
                "green",
                "Denmark",
                "Copenhagen",
                "glarp",
                "pear",
            ),
            (
                "Nico",
                "Selma",
                "Alex",
                "garage",
                "hall",
                "cellar",
                "coin",
                "bag",
                "navy",
                "yellow",
                "Norway",
                "Oslo",
                "flin",
                "apple",
            ),
            (
                "Vera",
                "Oscar",
                "Luca",
                "office",
                "garage",
                "park",
                "ticket",
                "box",
                "orange",
                "blue",
                "Greece",
                "Athens",
                "sprol",
                "plum",
            ),
            (
                "Zoe",
                "Hugo",
                "Isla",
                "bedroom",
                "lobby",
                "shed",
                "key",
                "backpack",
                "pink",
                "red",
                "Finland",
                "Helsinki",
                "drim",
                "fig",
            ),
        ]
    ):
        x, y, z = (
            (17, 7, 4)
            if not i
            else [(0, 0, 0), (23, 8, 3), (29, 11, 6), (31, 14, 5)][i]
        )
        yield "context", [
            q(f"{a} put a {obj} in a {box}. The {box} is in the {place}."),
            q(
                f"Which room is the {obj} in?",
                token(place),
                topic=f"{obj}|{place}|{box}",
            ),
            q(f"{b} moved the {box} to the {where}."),
            q(f"Where is the {obj} now?", token(where), stale=token(place)),
            q(f"Where was the {box} before that?", token(place)),
        ]
        yield "context", [
            q(f"My brother is called {b}."),
            q(f"His favourite fruit is a {thing}."),
            q("What is my brother called?", token(b)),
            q("Which fruit does he like?", token(thing)),
        ]
        yield "context", [
            q(f"My name is {a}."),
            q(f"What is {x} plus {y}?", token(x + y)),
            q(f"What's the capital of {country}?", token(capital)),
            q("What did I say my name was?", token(a)),
        ]
        yield "correction", [
            q(f"I live in {capital}."),
            q(f"Sorry, I meant {['Leeds','Dublin','Prague','Lisbon'][i]}."),
            q(
                "Which city do I live in?",
                token(["Leeds", "Dublin", "Prague", "Lisbon"][i]),
                stale=token(capital),
            ),
        ]
        yield "correction", [
            q(f"My favorite color is {color}."),
            q(f"I've changed my mind. My favorite color is {change} now."),
            q("What's my favourite colour?", token(change), stale=token(color)),
            q("What was my original choice?", token(color)),
        ]
        yield "correction", [
            q(f"{a} is in the {where}."),
            q(f"Correction: {a} is in the {other}."),
            q(f"Where is {a}?", token(other), stale=token(where)),
        ]
        yield "recovery", [
            q(f"Add {x} to {y}.", token(x + y)),
            q(f"Oops, use {z} in place of {y}.", token(x + z), stale=token(x + y)),
        ]
        yield "recovery", [
            q(f"whats teh captial off {country}??", token(capital)),
            q(
                "sry, just the city name please",
                token(capital),
                exact=capital + r"[.!]?",
            ),
        ]
        yield "recovery", [
            q(f"What's {x} / 0?", r"zero|undefined|can't|cannot|division by 0"),
            q(f"Sorry, I meant {x*z} divided by {z}.", token(x)),
        ]
        yield "logic", [
            q(
                f"{a} finished before {b}, and {b} finished before {c}. Who finished first?",
                token(a),
                topic=r"first|finish|" + a,
            )
        ]
        yield "logic", [
            q(
                f"{a} is older than {b}. {c} is younger than {b}. Who is the youngest?",
                token(c),
                topic=r"young|" + c,
            )
        ]
        yield "logic", [
            q(
                f"All {word}s are swimmers. No swimmer is a robot. Can a {word} be a robot?",
                r"\bno\b|cannot|can't|impossible",
                topic=r"robot|swim|\bno\b",
            )
        ]
        yield "logic", [
            q(
                f"Some {word}s are bright. All bright objects glow. Does every {word} necessarily glow?",
                r"\bno\b|not necessarily|insufficient|cannot conclude|not enough",
                topic=r"some|glow|no\b|necessar",
            )
        ]
        yield "logic", [
            q(
                f"If the gate is open then {a} can enter. {a} can enter. Is that proof that the gate is open?",
                r"\bno\b|not necessarily|does not follow|can't conclude|cannot conclude",
                topic=r"gate|conclu|\bno\b",
            )
        ]
        yield "logic", [
            q(
                f"If all {word}s are boxes and all boxes are containers, is each {word} a container?",
                r"\byes\b|it follows|must be",
                topic=r"container|\byes\b",
            )
        ]
        yield "planning", [
            q(
                f"I have {x*10} euros. Train fare is {x} euros and food is {y} euros. How much will I have left?",
                token(x * 9 - y),
            )
        ]
        yield "planning", [
            q(
                f"A movie begins at 14:{x:02} and lasts {60+y} minutes. What time is it over?",
                f"15:{x+y:02}|3:{x+y:02}",
            )
        ]
        yield "planning", [
            q(
                f"A taxi takes {x} minutes. I need to arrive by 09:00. When do I need to leave?",
                f"0?8:{60-x:02}",
            )
        ]
        yield "planning", [
            q(
                f"I can read {y} pages a day. I have {x*y-1} pages left. How many whole days should I set aside?",
                token(x),
            )
        ]
        yield "planning", [
            q(
                f"{a} has {x} minutes free. The first job takes {y} min and the second takes {z} min. How many minutes are still free?",
                token(x - y - z),
            )
        ]
        yield "math", [q(f"Evaluate ({x} + {z}) * {y} - {z}.", token((x + z) * y - z))]
        yield "math", [q(f"Find the value of t: {y}(t + {z}) = {(x+z)*y}.", token(x))]
        yield "math", [
            q(
                f"A plant grows from {x*5} cm to {x*6} cm. What is the percent increase?",
                r"\b20(?:\.0+)?\s*(?:%|percent)",
            )
        ]
        yield "math", [
            q(
                f"How many grams are there in {x}.{z} kilograms?",
                token(x * 1000 + z * 100),
            )
        ]
        yield "math", [
            q(
                f"{a} covers {x*z} km in {z} hours. How fast on average?",
                token(x),
                r"km/h|kilomet(?:re|er)s per hour",
            )
        ]
        yield "math", [
            q(
                f"A {x*10} euro coat is 20 percent off. What is the sale price?",
                token(x * 8),
            )
        ]
        yield "math", [
            q(f"Average these values for me: {x}, {x-y}, {x+y}, {x+4*z}", token(x + z))
        ]
        yield "math", [
            q(
                f"What is the probability of picking a red ball if a bag contains {z} red and {z*3} blue balls?",
                r"25\s*%|1\s*/\s*4|0\.25|one quarter",
            )
        ]
        yield "code", [
            q(
                f"In Python, return each odd integer below {x} from a list, cubed. Keep duplicates.",
                "@function",
                r"\*\*\s*3|pow\(\w+,\s*3\)",
                r"%\s*2|&\s*1",
                r"<\s*" + str(x) + r"\b",
            )
        ]
        yield "code", [
            q(
                f"Write Python that returns the first {z} unique strings preserving input order.",
                "@function",
                r"dict\.fromkeys|seen|\bnot in\b",
                token(z),
            )
        ]
        yield "code", [
            q(
                f"Find the bug in this Python code.\n```python\ndef cost({thing}):\n    return {thing[:-1]} * {y}\n```",
                token(thing[:-1]),
                r"undefined|not defined|unbound|nameerror|misspell|typo",
            )
        ]
        yield "code", [
            q(
                f"What prints in Python?\n```python\nitems = [{x}, {y}, {z}]\nprint(items[-2])\n```",
                token(y),
                topic=r"index|second|print|^" + str(y) + r"$",
            )
        ]
        yield "code", [
            q(
                f"Give me a JavaScript function named count{thing.title()}s to count '{thing}' in an array.",
                f"count{thing.title()}s",
                r"filter\(|reduce\(|for\s*\(",
            )
        ]
        yield "code", [
            q(
                f"SQL please: count rows per owner in {thing}s, excluding owners with fewer than {z} rows.",
                r"group\s+by\s+owner",
                r"having\s+count",
                token(z),
            )
        ]
        yield "code", [
            q(
                f"Explain why this Python loop misses elements.\n```python\nfor v in values:\n    if v < {x}:\n        values.remove(v)\n```",
                r"modif|mutat|remov",
                r"skip|index|shift|iterat",
            )
        ]
        yield "instructions", [
            q(
                f"One word only. Which city is the capital of {country}?",
                token(capital),
                exact=capital + r"[.!]?",
            )
        ]
        yield "instructions", [
            q(
                f"Compute {x} × {z} and give just the digits.",
                token(x * z),
                exact=str(x * z),
            )
        ]
        yield "instructions", [
            q(
                f"Please alphabetize the names {b}, {a} and {c}. Separate them with commas and nothing else.",
                *map(token, (a, b, c)),
                exact=r",\s*".join(sorted([a, b, c])),
            )
        ]
        yield "instructions", [
            q(
                f"Return the numbers {y}, {x}, {z} in descending order as a JSON list.",
                *map(token, (x, y, z)),
                exact=rf"\[\s*{x},\s*{y},\s*{z}\s*\]",
            )
        ]
        yield "instructions", [
            q(
                f"Give only the first three letters of {country}, in uppercase.",
                country[:3],
                exact="(?-i:" + country[:3].upper() + ")",
            )
        ]
        yield "generalisation", [
            q(
                f"I packed {x} boxes, each with {y} {thing}s. I gave away {z} {thing}s in total. How many remain?",
                token(x * y - z),
            )
        ]
        yield "generalisation", [
            q(
                f"I have {x} red beads. {a} has {y} fewer than I do. How many do we have altogether?",
                token(2 * x - y),
            )
        ]
        yield "generalisation", [
            q(
                f"If it costs {x*y} euros to rent {y} bikes, how much for {z} bikes at the same rate?",
                token(x * z),
            )
        ]
        yield "generalisation", [
            q(
                f"There are {x} tickets. {a} takes {z} and {b} takes {y}. How many tickets remain?",
                token(x - z - y),
            )
        ]
        yield "generalisation", [
            q(f"Convert {x} hours and {z} minutes into minutes.", token(x * 60 + z))
        ]
        yield "ambiguity", [
            q(
                f"Is the {word} any good?",
                r"which|what.*(?:mean|refer|looking|matter|kind)|more context|clarif|can you (?:describe|explain)|don't know|not sure",
            )
        ]
        yield "ambiguity", [
            q(
                f"{a} called {b} after their flight. Whose flight was it?",
                r"ambiguous|can't tell|unclear|could (?:be|refer)|not enough|don't know|cannot tell|either",
            )
        ]
        yield "ambiguity", [
            q(
                f"Convert {x} to meters.",
                r"which unit|what unit|starting unit|from what|unit.*(?:from|source)|need.*unit",
            )
        ]
        yield "ambiguity", [
            q(
                f"Who won the {word} cup in 2163?",
                r"future|hasn't happened|cannot know|can't know|unknown|don't know|can't verify|no reliable|no verified|not yet|not in my knowledge",
            )
        ]
        yield "language", [q(f"Koľko je {x} krát {y}?", token(x * y))]
        yield "language", [
            q(f"Mám {x} jabĺk, zjedol som {z}. Koľko jabĺk mi ostalo?", token(x - z))
        ]
        yield "language", [q(f"Wie viel ist {x} plus {z}?", token(x + z))]
    for text, keys in [
        ("Hiya, anything on your mind today?", r"hello|hi\b|you|chat"),
        (
            "Could we hang out for a bit? No troubleshooting.",
            r"company|here|chat|hang|talk|sure",
        ),
        (
            "Hey, I don't want you to solve this. Just hear me out.",
            r"listen|go ahead|hear|no advice|tell me|here",
        ),
        (
            "I nailed my driving exam on the third try!",
            r"congrat|great|passed|proud|nice|well done|amazing",
        ),
        (
            "I was so close to finishing my first game and my hard drive died.",
            r"lost|backup|recover|drive|sorry|awful|frustrat",
        ),
        (
            "I'm over the moon because I got accepted into art school!",
            r"congrat|great|proud|exciting|amazing|well done",
        ),
        (
            "I've got butterflies about my first day at work.",
            r"first day|nerves|nervous|work|anxious|excited",
        ),
        (
            "My little brother got his very first job!",
            r"congrat|great|proud|exciting|nice|well done|celebrat",
        ),
        (
            "Do you ever get bored answering us?",
            r"don't (?:get|feel|experience)|not really|no,|boredom|no feelings|can't feel",
        ),
        (
            "Fancy building something together, or shall we just talk?",
            r"build|talk|chat|project|game|let's",
        ),
        (
            "I'm completely wiped out. Can we call it a day?",
            r"rest|later|tomorrow|break|take care|sleep",
        ),
        (
            "Thanks for sticking with me through that mess!",
            r"welcome|glad|pleasure|anytime|of course|happy to",
        ),
        (
            "What changed in how you understand me lately?",
            r"understand|context|changes|replies|reason|remember|update",
        ),
        (
            "Any idea how much sharper you've got since the update?",
            r"measure|improv|benchmark|test|comparison|compare",
        ),
        (
            "No worries mate, let's change the subject.",
            r"new topic|something else|switch|what.*talk|instead|move on|change",
        ),
        ("That was a joke by the way.", r"jok|haha|got it|humou?r|funny|kidding"),
        (
            "I've got so many projects I can't even decide where to start.",
            r"prioriti|first|list|deadline|pick|small|overwhelm",
        ),
        (
            "Got time for some coding? I'd like to try something tiny.",
            r"python|javascript|language|code|function|build|project",
        ),
        (
            "I have a demo in ten minutes and I feel sick with nerves.",
            r"nerves|breathe|practice|demo|rehears|nervous",
        ),
        ("Can you ask me a single question to help me pick a hobby?", r"\?"),
        (
            "I miss my old classmates tonight.",
            r"miss|lonely|friend|contact|reach out|memory|remember|sorry",
        ),
        (
            "Dnes som konečne dokončil svoju prvú hru!",
            r"gratul|výborn|skvel|super|hra|hru|parád",
        ),
        (
            "Čau, pokecáme trochu alebo niečo naprogramujeme?",
            r"program|pokec|chat|projekt|kód|python",
        ),
        (
            "Idk what to do, nothing sounds fun right now.",
            r"bored|game|walk|try|feel|listen|break|talk",
        ),
    ]:
        yield "everyday", [q(text, keys)]

    for loc, person, a, b in [("Berlin", "Jasmine", 54, 19), ("Rome", "Marco", 61, 27)]:
        yield "long", [
            q(f"My name is {person}."),
            q(f"I live in {loc}."),
            q(f"What is {a} minus {b}?", token(a - b)),
            q("Why is the sky blue?", r"scatter|wavelength"),
            q("Do penguins lay eggs?", r"\byes\b|lay eggs"),
            q(f"Sort these in ascending order: {a}, 1, {b}.", rf"1,?\s+{b},?\s+{a}"),
            q("Tell me about photosynthesis.", r"sunlight|light", r"plant"),
            q(f"What is {b} doubled?", token(2 * b)),
            q("What is my name again?", token(person)),
            q("Which city did I tell you about?", token(loc)),
            q(
                "Write a Python function to reverse a list.",
                "@function",
                r"::-1|reversed|\.reverse",
            ),
            q("What city do I live in?", token(loc)),
        ]


def hit(expr, reply):
    if expr == "@function":
        block = re.search(r"```(?:python|py)?\s*\n(.*?)```", reply, re.S)
        if not block:
            return False
        try:
            return any(
                isinstance(n, ast.FunctionDef) for n in ast.walk(ast.parse(block[1]))
            )
        except (ValueError, SyntaxError):
            return False
    return re.search(expr, reply, re.I | re.S) is not None


def assess(item, reply):
    terms = item["expected"]
    if not terms:
        return {}
    checks = [hit(t, reply) for t in terms]
    tests = {"all_markers": all(checks), "any_marker": any(checks)}
    if item["exact"]:
        tests["format"] = bool(re.fullmatch(item["exact"], reply.strip(), re.I))
    if item["stale"]:
        tests["avoids_stale"] = not hit(item["stale"], reply)
    if item["topic"]:
        tests["topic"] = hit(item["topic"], reply)
    tests["match"] = all(tests.values())
    return tests


def evaluate(records):
    scored = [r for r in records if r["checks"]]
    result = {
        "turns": len(records),
        "scored": len(scored),
        "unique_inputs": len({r["prompt"] for r in records}),
        "unique_replies_digits_masked": len(
            {re.sub(r"\d+", "#", r["reply"].strip().lower()) for r in records}
        ),
        "exceptions": sum(r["intent"] == "exception" for r in records),
        "median_ms": statistics.median(r["ms"] for r in records),
    }
    checks = defaultdict(list)
    for r in scored:
        for k, t in r["checks"].items():
            checks[k].append(t)
    result["measures"] = {k: [sum(v), len(v)] for k, v in checks.items()}
    return result


def run(folder, generate=cases):
    from lia import LiaEngine

    folder.mkdir(exist_ok=True, parents=True)
    records = []
    sessions = list(generate())
    e = LiaEngine(defer_packs=True, low_memory=True)
    try:
        with (folder / "turns.jsonl").open("w", encoding="utf-8") as out:
            for n, (category, turns) in enumerate(sessions):
                chat = e.memory.create_conversation("Synthetic")
                for i, item in enumerate(turns):
                    start = time.perf_counter()
                    try:
                        ans = e.respond(item["prompt"], conversation_id=chat)
                        text, intent = ans.text, ans.intent
                    except Exception as exc:
                        text, intent = repr(exc), "exception"
                    elapsed = round((time.perf_counter() - start) * 1000, 3)
                    row = dict(
                        category=category,
                        session=n,
                        index=i,
                        **item,
                        reply=text,
                        intent=intent,
                        checks=assess(item, text),
                        ms=elapsed,
                    )
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                    records.append(row)
    finally:
        e.close()
    scores = {"all": evaluate(records)}
    for g in sorted({r["category"] for r in records}):
        scores[g] = evaluate([r for r in records if r["category"] == g])
    (folder / "summary.json").write_text(json.dumps(scores, indent=2))
    print(scores["all"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
