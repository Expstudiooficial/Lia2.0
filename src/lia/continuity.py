"""Small, bounded conversation frames. All amounts are integer minor units."""

import re

PRICE = r"([$€£])\s*(\d{1,8}(?:,\d{3}){0,2}(?:\.\d{1,2})?)(?![\d.,]\d|\d)"
NAME = r"([a-z0-9][a-z0-9 +'-]{0,40}?)"


def amount(m):
    whole, _, frac = m.replace(",", "").partition(".")
    return int(whole) * 100 + int(frac.ljust(2, "0"))


def money(q, state):
    budget = re.fullmatch(
        r"(?:(?:actually|what if|now) )?(?:(?:i have |i've got )?(?:a |my )?budget(?: is| of|:)?|i can spend) "
        + PRICE
        + r"(?: for (.{1,60}))?",
        q,
    )
    if not budget:
        budget = re.fullmatch(
            r"(?:i have|i've got|i can use) "
            + PRICE
            + r" (?:to spend|available|set aside)(?: (?:on|for) (.{1,60}))?",
            q,
        )
    if budget:
        symbol, value, title = budget.groups()
        if title or state.get("currency") != symbol:
            state.clear()
        state.update(currency=symbol, limit=amount(value))
    if "currency" not in state:
        return
    symbol = state["currency"]

    def fmt(n):
        return f"{symbol}{n//100:,}" + (f".{n%100:02d}" if n % 100 else "")

    items = state.setdefault("items", {})
    left = state["limit"] - sum(items.values())

    def balance(n):
        return f"{fmt(n)} left" if n >= 0 else f"{fmt(-n)} over budget"

    if budget:
        return f"Budget set to {fmt(state['limit'])}. You have {balance(left)}. What needs to fit in it?"
    if re.fullmatch(
        r"(?:how much (?:do i have left|is left|have i spent|is that)|what's left|show (?:my )?budget|total|breakdown)",
        q,
    ):
        details = ", ".join(f"{k} {fmt(v)}" for k, v in items.items())
        return (
            (details + ". " if details else "")
            + f"{fmt(sum(items.values()))} allocated out of {fmt(state['limit'])}. {balance(left)}."
        )
    if q in ("reset budget", "clear budget"):
        state.clear()
        return "Cleared this chat's budget and items."
    check = re.fullmatch(
        r"(?:can i afford|what if i (?:buy|add)|could i buy) (?:an? )?"
        + PRICE
        + r"(?: .{1,60})?",
        q,
    )
    if check:
        if check[1] != symbol:
            return f"Please give the price in {symbol} so I can compare it."
        n = left - amount(check[2])
        return (
            "Yes" if n >= 0 else "No"
        ) + f", you'd have {balance(n)}. I haven't added it."
    remove = re.fullmatch(r"(?:remove|drop|delete) (?:the )?" + NAME, q)
    if remove and remove[1] in items:
        return f"Removed {remove[1]}. You have {balance(left+items.pop(remove[1]))}."
    if not re.search(r"[$€£]", q):
        return
    changes = {}
    for part in re.split(
        r", +| and | plus ",
        re.sub(r"^(?:actually|no|correction)[, :] +|^actually ", "", q),
    ):
        hit = re.fullmatch(
            r"(?:the |my |an? )?" + NAME + r" (?:is|costs?|was|will cost|=) " + PRICE,
            part,
        )
        if hit:
            name, unit, value = hit.groups()
            if name.startswith(
                ("what ", "if ", "how ", "is ", "would ", "can ", "could ")
            ):
                return
        else:
            hit = re.fullmatch(
                r"(?:(?:i spent|add|i paid) )?"
                + PRICE
                + r" (?:for|on) (?:the |an? )?"
                + NAME,
                part,
            )
            if not hit:
                return
            unit, value, name = hit.groups()
        if unit != symbol:
            return f"Please use {symbol} throughout. No items changed."
        if name in changes:
            return f"Which price should I use for {name}? I haven't changed anything."
        changes[name] = amount(value)
    if len(items.keys() | changes.keys()) > 60:
        return "This budget holds 60 items. Remove one before adding another."
    items.update(changes)
    return money("breakdown", state)


def compare(q, state):
    parts = re.split(r"[.;] +| and (?=\w+ costs )", q)
    if len(parts) >= 2:
        rows = [
            re.fullmatch(
                NAME
                + r" (?:costs|is) "
                + PRICE
                + r"(?: and has (\d{1,5}) gb(?: of ram)?)?",
                p,
            )
            for p in parts
        ]
        if not rows[0] and re.search(r"choosing|comparing|deciding", parts[0]):
            rows.pop(0)
        if 2 <= len(rows) <= 8 and all(rows):
            if len({r[2] for r in rows}) > 1:
                return "These prices use different currencies. Can you give them in one currency?"
            prices = {r[1].upper(): amount(r[3]) for r in rows}
            if len(prices) != len(rows):
                return "Give each option a different name so I can compare them."
            state.update(
                prices=prices,
                unit=rows[0][2],
                ram={r[1].upper(): int(r[4]) for r in rows if r[4]},
            )
            q = "compare them"
    if not state:
        return
    costs = state["prices"]

    def fmt(v):
        return state["unit"] + f"{v//100}" + (f".{v%100:02d}" if v % 100 else "")

    low, high = min(costs.values()), max(costs.values())
    if q in (
        "compare them",
        "which is cheaper",
        "which one is cheaper",
        "which is cheapest",
        "which is more expensive",
        "which costs more",
        "which is the cheapest",
    ):
        details = [
            f"{k} costs {fmt(v)}"
            + (f" with {state['ram'][k]} GB" if k in state["ram"] else "")
            for k, v in sorted(costs.items(), key=lambda x: x[1])
        ]
        return ". ".join(details) + (
            ". Same price." if low == high else f". The price gap is {fmt(high-low)}."
        )
    if q in (
        "which has more ram",
        "which has the most memory",
        "which has more memory",
    ) and len(state["ram"]) == len(costs):
        largest = max(state["ram"].values())
        return (
            ", ".join(k for k, v in state["ram"].items() if v == largest)
            + f" with {largest} GB."
        )
    gap = re.fullmatch(r"how much more is (.+?)(?: than (.+))?", q)
    if gap and gap[1].upper() in costs:
        name = gap[1].upper()
        other = (
            gap[2].upper()
            if gap[2]
            else min((k for k in costs if k != name), key=costs.get)
        )
        if other in costs:
            diff = costs[name] - costs[other]
            return f"{name} costs " + (
                f"{fmt(abs(diff))} {'more' if diff>0 else 'less'} than {other}."
                if diff
                else f"the same as {other}."
            )
    cap = re.fullmatch(
        r"(?:what if my budget is|which can i afford (?:for|with)|which fit under) "
        + PRICE,
        q,
    )
    if cap and cap[1] == state["unit"]:
        fits = [
            f"{k} ({fmt(amount(cap[2])-v)} left)"
            for k, v in costs.items()
            if v <= amount(cap[2])
        ]
        return (
            "Within budget: " + ", ".join(fits) + "."
            if fits
            else "None fit. The cheapest costs " + fmt(low) + "."
        )


SKILLS = {
    "piano": (
        "play a five-note pattern with one hand",
        "the keys are in order and each press gives a clear note",
    ),
    "guitar": (
        "switch slowly between Em and Am",
        "you can accompany a song with two chords and carry the instrument around",
    ),
    "javascript": (
        "make a button change its label",
        "browsers run JavaScript directly and you can see the effect on the page",
    ),
    "python": (
        "write a short guessing game",
        "you can run a small program without setting up a web page",
    ),
    "coding": (
        "write a function and check it on three inputs",
        "small tests tell you exactly what needs fixing",
    ),
    "drawing": (
        "sketch a mug using ellipses and straight lines",
        "one object is enough to practice proportion and shading",
    ),
    "music": (
        "record a four-beat loop",
        "you can hear timing problems each time it repeats",
    ),
}
EXAMPLES = {
    "javascript": """Save this as index.html and open it in a browser. Each click updates the counter.
```html
<button id="count">Clicks: 0</button>
<script>
const button = document.querySelector('#count');
let clicks = 0;
button.onclick = () => { button.textContent = 'Clicks: ' + (++clicks); };
</script>
```""",
    "python": """Save this as game.py and run python game.py. You have five guesses.
```python
import random

secret = random.randint(1, 20)
for turn in range(5):
    guess = input("Guess 1 to 20: ").strip()
    if not guess.isdecimal() or len(guess) > 2:
        print("Please enter a number.")
        continue
    number = int(guess)
    if number == secret:
        print("You won!")
        break
    print("Higher" if number < secret else "Lower")
else:
    print("It was", secret)
```""",
}


def coach(q, s):
    options = re.fullmatch(
        r"(?:i'm (?:torn|deciding|choosing) between|should i|do i|would you|is it better to|which should i learn[,]?) (?:(?:learn(?:ing)?|start with|pick|choose) )?(\w+) (?:and|or|vs) (?:learn(?:ing)? )?(\w+)(?: first| as a beginner)?",
        q,
    )
    if options and options[1] != options[2]:
        if all(o in SKILLS for o in options.groups()):
            s.clear()
            s["choices"] = options.groups()
            return (
                " ".join(f"With {o} you can {SKILLS[o][0]}." for o in options.groups())
                + " What would you like to make first?"
            )
        return
    if re.fullmatch(
        r"i (?:want to|wanna|would like to) (?:make|build|create) a (?:simple )?game(?: but .+)?",
        q,
    ):
        s.clear()
        s["choices"] = ("python", "javascript")
        s["game"] = True
        return "Let's start with a guessing game. Would you prefer Python in a terminal or JavaScript in a browser?"
    choices = s.get("choices", ())
    chosen = s.get("chosen")
    if choices and (
        q in choices
        or re.match(
            r"^(?:i (?:want|need|prefer|like|plan|am)|for |to |build |make |websites?$|browser$|terminal$|data analysis$|portable$|travel$|which |(?:the )?(?:first|second))",
            q,
        )
    ):
        pick = None
        if q in choices:
            pick = q
        elif re.fullmatch(r"(?:the )?(?:first|second)(?: one)?", q):
            pick = choices[int("second" in q)]
        elif (
            re.search(r"\b(?:websites?|web pages?|browser|front end)\b", q)
            and "javascript" in choices
        ):
            pick = "javascript"
        elif (
            re.search(r"\b(?:automate|scripts?|data analysis|terminal)\b", q)
            and "python" in choices
        ):
            pick = "python"
        elif (
            re.search(r"\b(?:portable|travel|campfire|chords)\b", q)
            and "guitar" in choices
        ):
            pick = "guitar"
        elif re.fullmatch(
            r"which(?: one)? is (?:easier|easiest|better)(?: for (?:a beginner|beginners|me))?",
            q,
        ):
            pick = next((x for x in ("piano", "python") if x in choices), None)
        if pick:
            s["chosen"] = pick
            s["reports"] = pick == "python" and any(
                term in q for term in ("automate", "report", "data analysis")
            )
            if s["reports"]:
                return "I'd start with Python. Try totaling a column from a CSV report, then check it against a few rows by hand. Want a small example?"
            if s.get("game"):
                return f"Let's make a {pick} guessing game. Pick a secret number from 1 to 20, compare each guess and show Higher or Lower. Want the code?"
            return f"I'd start with {pick} because {SKILLS[pick][1]}. First, {SKILLS[pick][0]}."
    duration = re.fullmatch(
        r"i (?:only )?have (\d{1,3}) (?:minutes?|mins?)(?: a day| daily)?(?:,? what can i do to (?:get better at|practice) (\w+))?",
        q,
    )
    if duration and (duration[2] or chosen) in SKILLS and 3 <= int(duration[1]) <= 240:
        chosen = duration[2] or chosen
        n = int(duration[1])
        s.update(chosen=chosen, minutes=n)
        warm = max(1, n // 5)
        return f"For {n} minutes of {chosen}, spend {warm} reviewing yesterday's work or setting up, {n-2*warm} trying to {SKILLS[chosen][0]}, and {warm} checking what improved."
    if chosen:
        task, why = SKILLS[chosen]
        if q in ("why", "why that one", "why do you think so", "why did you pick that"):
            return f"I suggested {chosen} because {why}. Try to {task} and see if it suits you."
        if q in (
            "give me a plan for the first week",
            "make a weekly plan",
            "give me a weekly plan",
            "what about the first week",
            "make me a plan",
            "give me a plan",
        ):
            return f"Try {s.get('minutes',15)} minutes a day. Days 1–2: {task}. Days 3–4: repeat from memory and isolate the hardest step. Days 5–6: change one detail and try again. Day 7: compare today's attempt with day one."
        if chosen in EXAMPLES and (
            (
                (s.get("game") or s.get("reports"))
                and q in ("yes", "yes please", "sure", "ok", "yeah")
            )
            or re.fullmatch(
                r"(?:can you |could you )?(?:show|give|write)(?: me)? (?:the |a |an )?(?:small |simple )?(?:example|code)(?: please)?",
                q,
            )
        ):
            if s.get("reports") and chosen == "python":
                return """This Python example totals the amount column. The sample should print 27.75.
```python
import csv
from decimal import Decimal
from io import StringIO

report = StringIO("item,amount\\nPaper,12.50\\nInk,15.25\\n")
rows = csv.DictReader(report)
print(sum(Decimal(row["amount"]) for row in rows))
```"""
            if s.get("game") and chosen == "javascript":
                return """Save as game.html, then open it in a browser. Reload to play again.
```html
<label>Guess 1–20 <input id="guess" type="number" min="1" max="20"></label>
<button id="play">Try</button><output id="result"></output>
<script>
const secret = 1 + Math.floor(Math.random()*20);
const play = document.querySelector('#play');
play.onclick = () => {
  const x = document.querySelector('#guess').valueAsNumber;
  document.querySelector('#result').value =
    !Number.isInteger(x) || x < 1 || x > 20 ? 'Enter a whole number from 1 to 20' :
    x === secret ? 'You won!' : x < secret ? 'Higher' : 'Lower';
  if (x === secret) play.disabled = true;
};
</script>
```"""
            return EXAMPLES[chosen]


def follow(message, context):
    if len(message) > 600:
        return
    q = " ".join(message.lower().replace("’", "'").strip(" .!?").split())
    if not q:
        return
    data = context.setdefault("frames", {})

    def reply(text):
        if "```" not in text:
            text = re.sub(
                r"\b(python|javascript)\b",
                lambda m: {"python": "Python", "javascript": "JavaScript"}[m[0]],
                text,
            )
        return text, "continuity", "en", None

    if q in ("forget this plan", "clear this plan", "start over with the plan"):
        data.clear()
        return reply("I cleared our working plan in this chat.")
    if data.get("tasks") and data.get("budget") and q == "what's left":
        return reply("Do you mean the remaining tasks or the remaining budget?")
    if re.search(
        r"\b(?:hours?|minutes?|dollars?|euros?|pounds?|spend|budget|costs?|paid|afford|travel|flight|meeting|bus|train|class|appointment)\b|\d(?:hrs?|mins?)\b",
        q,
    ):
        q = normalize_units(q)
    if data.get("coach") and context.get("last_intent") == "continuity":
        free = re.fullmatch(
            r"(?:i (?:can spare|have|only have|can do) |about )?(half an hour|an hour|a quarter of an hour|\d{1,3} (?:hours?|minutes?|mins?))(?: every (?:morning|evening|day)| daily| a day| each day)?",
            q,
        )
        if free:
            span = free[1]
            n = {"half an hour": 30, "an hour": 60, "a quarter of an hour": 15}.get(
                span
            )
            if n is None:
                n = int(span.split()[0]) * (60 if "hour" in span else 1)
            q = f"i have {n} minutes daily"
    if context.get("last_intent") != "continuity":
        for key in ("options", "obstacle", "device"):
            data.pop(key, None)
    tasks = checklist(q, data)
    if tasks:
        return reply(tasks)
    for name, fn in (
        ("compare", compare),
        ("budget", money),
        ("coach", coach),
        ("coach", learning),
    ):
        if (
            name == "compare"
            and data.get("budget")
            and not re.search(r"choosing|comparing|deciding", q)
            and re.search(r"costs| is [€£$]", q)
            and not q.startswith("what if")
        ):
            continue
        if fn is coach and context.get("last_intent") != "continuity":
            data.pop(name, None)
        answer = fn(q, data.setdefault(name, {}))
        if answer:
            return reply(answer)
    answer = everyday(q, data)
    if answer:
        return reply(answer)
    success = re.search(
        r"\bi (?:finally |just )?got (?:my |the )?([\w '-]{1,48}) working$", q
    )
    if success:
        data["win"] = success[1]
        return reply(
            f"You got your {success[1]} working! "
            + (
                "Save a copy and take a break. What was the last thing you fixed?"
                if "tired" in q
                else "What finally made it click?"
            )
        )
    if data.get("win") and q in (
        "what did i just get working",
        "what did i get working",
        "what did i just finish",
    ):
        return reply(f"You got your {data['win']} working.")
    if data.get("win") and re.fullmatch(r"you (?:actually )?remembered[ :)]+", q):
        return reply(
            f"Yes, your {data['win']}! I can follow what you've told me in this chat."
        )
    answer = travel_plan(q, data)
    if answer:
        return reply(answer)


def normalize_units(q):
    """Normalize money and elapsed time only when a unit anchors the number."""
    from .language import replace_english_number_words

    q = re.sub(r"\b(?:half an hour|half (?:an? )?hr)\b", "30 minutes", q)
    q = re.sub(r"\b(?:a quarter of an hour|quarter hour)\b", "15 minutes", q)
    q = re.sub(r"\b(?:an hour|one hour) and a half\b", "90 minutes", q)
    q = re.sub(r"\ban hour\b", "1 hour", q)
    q = re.sub(r"\b(\d+)[ -]?(?:mins?|minutes?)\b", r"\1 minutes", q)
    q = re.sub(r"\b(\d+)[ -]?(?:hrs?|hours?)\b", r"\1 hours", q)
    units = r"(?:hours?|minutes?|dollars?|euros?|pounds?)"

    def words(m):
        original = m[1].split()
        for i in range(len(original)):
            v = replace_english_number_words(" ".join(original[i:]).replace("-", " "))
            if v.isdigit() and original[i] != "and":
                return " ".join(original[:i] + [v])
        return m[1]

    q = re.sub(r"\b([a-z-]+(?: [a-z-]+){0,5})(?= " + units + r"\b)", words, q)

    def together(m):
        return str(60 * int(m[1]) + int(m[2])) + " minutes"

    q = re.sub(r"\b(\d{1,2}) hours? (?:and )?(\d{1,2}) minutes?\b", together, q)
    return re.sub(
        r"(?<![.$€£\d])(\d{1,8}(?:\.\d{1,2})?) (dollar|euro|pound)s?\b",
        lambda m: {"dollar": "$", "euro": "€", "pound": "£"}[m[2]] + m[1],
        q,
    )


def travel_plan(q, data):
    if not re.search(
        r"\b(?:train|flight|bus|appointment|class|meeting|minutes?|hours?|leave|how much time)\b",
        q,
    ):
        return
    event = r"(train|flight|bus|appointment|class|meeting)"
    duration = r"(\d{1,3}) (hours?|minutes?)"
    q = re.sub(
        r"\b(?:my |i have (?:an? |my ))"
        + event
        + r" (?:starts |leaves |is )?in "
        + duration,
        r"i have \2 \3 until my \1",
        q,
    )
    q = re.sub(
        r"(?:it's |it is )?(?:a |an )?" + duration + r" (?:drive|walk|ride|commute)$",
        r"it takes \1 \2 to get there",
        q,
    )
    q = q.replace(", and ", " and ")

    def minutes(n, unit):
        return int(n) * (60 if unit.startswith("hour") else 1)

    start = re.fullmatch(
        r"i have "
        + duration
        + r" (?:until|before) my "
        + event
        + r"(?:(?: and |, |\. )(.+))?",
        q,
    )
    if start:
        deadline = minutes(start[1], start[2])
        data["travel"] = (deadline, None, start[3])
        if not start[4]:
            return f"How long will it take you to get to your {start[3]}?"
        q = start[4]
    if not data.get("travel"):
        return
    deadline, trip, kind = data["travel"]
    leg = re.fullmatch(
        r"(?:actually |about )?(?:it takes |it'll take |i need )?"
        + duration
        + r"(?: to get there| to get to the station)?",
        q,
    )
    if leg and (trip is None or q.startswith(("it takes", "it'll take", "actually"))):
        trip = minutes(leg[1], leg[2])
        data["travel"] = (deadline, trip, kind)
    elif start and not leg:
        return "How long is the trip? Please give the time in minutes or hours."
    elif q not in (
        "when should i leave",
        "how much time do i have",
        "when do i need to leave",
        "when should i go",
    ) and not re.fullmatch(r"what if i need \d{1,3} minutes? extra", q):
        return
    if trip is None:
        return f"How long is the journey to your {kind}?"
    buffer = int(q.split()[4]) if q.startswith("what if") else 0
    spare = deadline - trip - buffer
    formula = f"{deadline} − {trip}" + (f" − {buffer}" if buffer else "")
    return f"From the time you gave, {formula} = {spare} minutes. " + (
        f"Leave within {spare} minutes for your {kind}. Allow extra time for delays or check-in."
        if spare >= 0
        else f"You'd be {-spare} minutes short even if you leave immediately."
    )


def learning(q, s):
    goal = re.fullmatch(
        r"(?:i(?:'m| am) (?:trying|going) to|i wanna|i want to|i'd like to|i'm gonna) (?:learn|practice|get better at) ([a-z][a-z +#-]{1,48}?)(?: (?:from scratch|as a beginner))?",
        q,
    )
    if goal:
        subject = goal[1]
        if re.search(
            r"\b(?:python|coding|programming|how|to|or|and|because|but|with)\b", subject
        ):
            return
        s.clear()
        if subject in SKILLS:
            s["chosen"] = subject
            return f"For {subject}, start small. Try to {SKILLS[subject][0]}. How much time can you set aside each day?"
        s["subject"] = subject
        return f"What would you like to be able to do with {subject}? Give me an example or tell me how much time you have each day."
    if "subject" in s:
        duration = re.fullmatch(
            r"(?:i have |about )?(\d{1,3}) (?:minutes?|mins?)(?: a day| daily)?", q
        )
        if duration and 3 <= int(duration[1]) <= 240:
            n = int(duration[1])
            k = max(1, n // 5)
            return f"For {n} minutes of {s['subject']}, spend {k} minutes studying a worked example, {n-2*k} reproducing it from memory and {k} comparing the two. Start tomorrow with the first difference you spot."


def checklist(q, data):
    items = data.get("tasks", [])
    start = re.fullmatch(
        r"(?:my (?:to-do list|todo list|tasks)(?: is| are|:)|i (?:need|have) to) (.+)",
        q,
    )
    if start and (
        "," in start[1] or ("list" in q or "tasks" in q) and " and " in start[1]
    ):
        entries = re.split(r", (?:and )?| and ", start[1])
        if not 2 <= len(entries) <= 12 or any(len(e) > 64 or not e for e in entries):
            return
        items = list(dict.fromkeys(entries))
        data["tasks"] = items
    elif not items:
        return
    elif q in (
        "what's left",
        "what do i still need to do",
        "show my tasks",
        "what's next",
        "what is left",
        "what else do i need to do",
    ):
        pass
    elif q in ("clear my tasks", "clear my list"):
        data.pop("tasks")
        return "Cleared your list."
    else:
        done = re.fullmatch(
            r"(?:i (?:just )?(?:finished|did|completed)|done with|remove|mark) (.+?)(?: as done| done)?",
            q,
        )
        if done:
            term = done[1]
            indices = {"first": 0, "second": 1, "third": 2, "last": len(items) - 1}
            index = indices.get(re.sub(r"^the | one$", "", term))
            if index is None:
                matches = [
                    i
                    for i, item in enumerate(items)
                    if set(term.split()) <= set(item.split())
                ]
                if not matches:
                    return
                if len(matches) > 1:
                    return (
                        "Which task did you mean? "
                        + " or ".join(items[i] for i in matches)
                        + "?"
                    )
                index = matches[0]
            if index >= len(items):
                return "I only have " + str(len(items)) + " remaining."
            items.pop(index)
        elif (
            q.startswith("add ")
            and q.endswith(" to my list")
            and len(items) < 12
            and 15 < len(q) <= 79
        ):
            items.append(q[4:-11])
        else:
            return
    if not items:
        data.pop("tasks")
        return "All done. Nothing left on your list."
    return "Still to do\n" + "\n".join(
        f"{i}. {item}" for i, item in enumerate(items, 1)
    )


def everyday(q, data):
    """Ask about missing information without guessing the cause or the user's priorities."""
    if re.fullmatch(
        r"(?:(?:hi|hey|hello)[ ,]+)?(?:lia[ ,]+)?(?:can|could|shall) we (?:just )?(?:talk|chat)(?: for (?:a bit|a while|a minute))?(?: please)?",
        q,
    ):
        return "Of course. What's been on your mind today?"
    decision = re.fullmatch(
        r"(?:i can't decide (?:whether to|between)|i'm (?:stuck|torn) between|should i) (.{2,48}?) (?:or|and) (.{2,48})",
        q,
    )
    if (
        decision
        and not q.startswith("should i")
        and not re.search(r"\b(?:hurt|harm|kill|suicide|die|overdose)\b", q)
    ):
        data["options"] = decision.groups()
        a, b = decision.groups()
        return f"What's pulling you toward each option? If you had to choose right now, would you rather {a} or {b}?"
    if data.get("options"):
        pick = re.fullmatch(
            r"(?:maybe |probably |i think |i'd prefer )?(?:the )?(first|second)(?: one)?",
            q,
        )
        if pick:
            selection = data.pop("options")[int(pick[1] == "second")]
            return f"You're leaning toward “{selection}”. What's the biggest downside for you?"
    stuck = re.fullmatch(
        r"i(?:'m| am| feel) (?:really |so )?(?:stuck|lost|blocked|overwhelmed) (?:on|with|by) (.{2,80})",
        q,
    )
    if stuck:
        data["obstacle"] = re.sub("^my ", "your ", stuck[1])
        return f"Let's narrow it down. With {data['obstacle']}, is the hard part getting started, deciding what comes next, or fixing something that broke?"
    if data.get("obstacle") and q in (
        "getting started",
        "starting",
        "the first one",
        "i don't know where to start",
        "what comes next",
        "fixing something that broke",
    ):
        topic = data.pop("obstacle")
        if "broke" in q:
            return f"What changed just before the problem with {topic}? Tell me what you expected and what actually happened."
        return f"What's one result you could show someone today for {topic}? Write it in one sentence, then try the smallest step that would make it visible."
    fault = re.fullmatch(
        r"my ([a-z0-9 -]{2,36}) (?:won't|doesn't|will not|does not) (turn on|boot|start|charge|connect|open|load|work|run)",
        q,
    )
    if data.get("device") and re.search(
        r"\b(flashes|blinks|beeps|lights up|flashing|blinking|beeping)\b", q
    ):
        device = data.pop("device")
        return f"The pattern could be a diagnostic code, but its meaning depends on the {device} model. What is the make and model, and does the same pattern repeat after a pause?"
    if fault:
        device, action = fault.groups()
        data["device"] = device
        if device in ("phone", "laptop", "tablet", "computer", "pc") and action in (
            "turn on",
            "boot",
            "charge",
            "start",
        ):
            return f"Does your {device} show a light or charging icon? If it's dry, undamaged and cool, try a known working compatible charger and outlet. Stop if it heats up or looks swollen."
        return f"When you try to {action} your {device}, do you see an error, a brief response, or nothing at all? What changed since it last worked?"
    failure = re.fullmatch(
        r"i(?:'m| am) trying to (.{2,60}) (?:but|and) it keeps (.{2,50})", q
    )
    if failure:
        return f"You're trying to {failure[1]}, and it keeps {failure[2]}. Does that happen immediately or only after a particular step?"
    if re.fullmatch(
        r"i (?:feel like|think) (?:none of my ideas are (?:any )?good|all my ideas (?:are bad|suck))",
        q,
    ):
        return "That sounds discouraging. Want to pick one idea and tell me what you liked about it before you started judging it?"
