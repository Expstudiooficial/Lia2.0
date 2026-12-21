"""Fresh tasks authored after the Alpha 26 engine freeze.

Run this after installing one of the wheels with LIA_MIN_THINK=0.
Use a clean new output directory. Read all replies, not just marker counts.
"""

from pathlib import Path
import sys
import challenge

q = challenge.question
n = challenge.token


def tasks():
    yield "context", [
        q("Please call me Bianca."),
        q("What is 49 times 7?", n(343)),
        q("Remind me of my name again?", n("Bianca")),
    ]
    yield "context", [
        q("My pet turtle is called Coco."),
        q("She loves lettuce."),
        q("What does Coco enjoy?", n("lettuce")),
        q("How old is Coco?", r"haven't|unknown|don't|never|not told|didn't"),
    ]
    yield "context", [
        q("I left a spare key in the toolbox."),
        q("The toolbox is in the laundry room."),
        q("Which room is my spare key in?", r"laundry room"),
        q("I carried the toolbox to the car."),
        q("Can you tell me where my spare key is?", r"\bcar\b", stale="laundry"),
    ]
    yield "context", [
        q("My preferred editor is Vim."),
        q("On second thought, my preferred editor should be Helix."),
        q("What is my preferred editor?", n("Helix"), stale="vim"),
        q("What was my first pick?", n("Vim")),
    ]
    yield "context", [
        q("Please convert 27 to litres.", r"unit|from what"),
        q("Milliliters.", n("0.027")),
        q("Double that.", n("0.054")),
    ]
    yield "context", [
        q("The wallet is on the bed."),
        q("Imagine I moved the wallet to the desk. Where would it be?", n("desk")),
        q("Where is it now?", n("bed"), stale="desk"),
    ]
    yield "context", [
        q("My nephew's name is Colin."),
        q("Colin lives in Oslo."),
        q("What is the capital of Latvia?", n("Riga")),
        q("Where does my nephew live?", n("Oslo")),
    ]
    yield "context", [
        q("I am thinking about learning guitar."),
        q("What instrument did I mention?", n("guitar")),
    ]
    samples = {
        "everyday": [
            (
                "Could I have your company for a while?",
                r"company|here|talk|chat|listen",
            ),
            (
                "I don't need tips today. I just need someone to listen.",
                r"listen|here|go ahead|take your time",
            ),
            (
                "I just aced my physics final!",
                r"congrat|great|well done|amazing|celebrat|fantastic",
            ),
            (
                "My phone broke right before the concert.",
                r"phone|backup|repair|frustrat|concert",
            ),
            (
                "I feel a bit embarrassed. I waved at someone who wasn't waving at me.",
                r"embarrass|awkward|happens|human|uncomfortable",
            ),
            (
                "When I said brilliant I was being sarcastic.",
                r"sarcas|got it|jok|literally|meant",
            ),
            ("Let's switch topics and have a laugh.", r"joke|instead|talk|funny|topic"),
            (
                "What can I do in Cofriend without wifi?",
                r"offline|local|connection|internet",
            ),
            (
                "Som trochu nervózny z pohovoru.",
                r"pohovor|nerv|tr[ée]m|skús|stres|pocit",
            ),
        ],
        "numbers": [
            ("Work out 6.25 times 3, then double the result.", n("37.5")),
            ("Can you solve for p in 4(p - 1) = 28?", r"p\s*=\s*8"),
            ("Average of these measurements: 3.5, 6.5, 8, 2", r"\b5(?:\.0+)?\b"),
            ("Calculate the percentage decrease from 320 to 264.", n("17.5")),
            (
                "I have 51 euros. I paid 12.50 euros for lunch and 7 euros for coffee. How much is left?",
                n("31.5"),
            ),
            ("Find 15% of 36 and add 4.", n("9.4")),
            (
                "My train departs at 09:25 and takes 2 hours 47 minutes. When do I arrive?",
                r"12:12",
            ),
            ("It's 11:15 pm. What time will it be in 115 minutes?", r"0?1:10"),
            ("How many minutes elapsed between 17:57 and 18:16?", n("19")),
            (
                "I must arrive by 6:30 pm. The journey is 1 hour 12 minutes. What time do I depart?",
                r"17:18|5:18",
            ),
            (
                "How many full days to finish 314 puzzles if I do 17 puzzles per day?",
                n(19),
            ),
            ("The table seats 6 people. How many tables will 41 guests need?", n(7)),
            ("If four passes cost 112 euros, what does one pass cost?", n(28)),
            ("Koľko je 61 mínus 17?", n(44)),
            ("Mal som 120 eur a minul som 43. Koľko mi zostalo?", n(77)),
            ("A car covers 151.2 kilometres in 2.4 hours. How fast on average?", n(63)),
            (
                "A jar has 13 white and 7 black stones. What is the probability of drawing a black stone?",
                r"35%|0\.35|7/20",
            ),
            ("How many grams in 2 kg and 35 g?", r"2[,]?035"),
        ],
        "logic": [
            (
                "All thurls are machines. No machine is an animal. Could a thurl be an animal?",
                r"^no\b|cannot",
            ),
            (
                "Some werts are yellow. All yellow things shine. Do all werts shine?",
                r"^no|not necessarily|insufficient",
            ),
            (
                "If ink spills then the page stains. The page stains. Does it follow that ink spills?",
                r"^no|not necessarily|does not follow|uncertain",
            ),
            (
                "Kai finished after Gil, and Gil finished after Lou. Who came first?",
                r"lou.{1,12}gil.{1,12}kai|^lou[.!]?$",
            ),
            (
                "Ava is older than Finn. Finn is older than Ava. Is that consistent?",
                r"contradict|cycle|inconsisten|impossible|^no",
            ),
            (
                "Zara called Pedro during their presentation. Whose presentation was it?",
                r"ambiguous|unclear|cannot tell|either",
            ),
            (
                "Every lens is an object. Is every object a lens?",
                r"not necessarily|^no|cannot|unknown|undetermined|doesn.t follow",
            ),
            ("If A then B. If B then C. If C then D. A. Is D true?", r"^yes\b|follows"),
        ],
        "code": [
            (
                "In SQL, find the maximum of score per player in games.",
                r"max\(score\).*from games.*group by player",
            ),
            (
                "SQL query to count records from payments by account with more than 8 rows.",
                r"having count\(\*\) > 8",
            ),
            (
                "Generate JavaScript function named countOpen that counts 'open' in a list.",
                r"countOpen.*=== .open.",
            ),
            (
                "Write Python to trim words, lowercase them and return the last 2 unique strings.",
                r"def .*strip\(\).*lower\(\).*fromkeys.*-2",
            ),
            (
                "What does Python print?\n```python\nxs = [9, 2, 4, 6]\nprint(xs[::-2])\n```",
                r"\[6, 2\]",
            ),
            (
                "Why is my result None?\n```python\nn = [3, 2, 1]\nn = n.sort()\n```",
                r"(?:returns|return value is) None",
            ),
            (
                "Write a Python generator that yields the running maximum from a stream.",
                r"def .+yield",
            ),
            (
                "Give me TypeScript to turn a Map into an object.",
                r"Object.fromEntries|reduce\(",
            ),
            (
                "What happens if I change a list during a for loop in Python?",
                r"skip|unexpected|iterator|indices",
            ),
        ],
    }
    for area, rows in samples.items():
        for text, expect in rows:
            yield area, [q(text, expect)]
    for prompt, exact in [
        ("Calculate 126 divided by 3. Only the answer.", "42"),
        ("Give me only the last two letters of Monaco, in uppercase", "CO"),
        ("Give the capitals of Kenya and Spain. Names only.", r"Nairobi[,\s]+Madrid"),
        ("One word only: what is the capital of Iceland?", r"Reykjav[ií]k"),
        (
            "Sort 4, -2, 0, 9 in descending order as a JSON array.",
            r"\[9,\s*4,\s*0,\s*-2\]",
        ),
        (
            "Alphabetize the words apricot, apricots, grape and apple.",
            r"apple, apricot, apricots, grape",
        ),
        ("Write the letters of echo backwards. No explanation.", "ohce"),
    ]:
        yield "format", [q(prompt, exact, exact=exact)]


if __name__ == "__main__":
    challenge.run(Path(sys.argv[1]), tasks)
