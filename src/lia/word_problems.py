"""Small, dimension-aware plans for finite resources and deadlines.

Require a target, account for every given number, and reject incompatible units.
A plan is constructed before mutating conversation state. Times are local clock
times without daylight-saving transitions or date assumptions.
"""

from __future__ import annotations

import re
from fractions import Fraction as F
from math import ceil
from .algebra import fmt, scalar
from .deliberation import Answer

N = r"\d{1,12}(?:\.\d{1,6})?"
CLOCK = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)\s*(am|pm)?(?![\d:])")
DURATION = re.compile(rf"\b({N})\s*(hours?|hrs?|minutes?|mins?)\b")
MONEY = re.compile(
    rf"(?<![\w.-])(?:([$£€])\s*({N})|({N})[ -](euros?|dollars?|pounds?|usd|gbp|eur)\b)"
)
CURRENCIES = {
    "euro": "€",
    "eur": "€",
    "dollar": "$",
    "usd": "$",
    "pound": "£",
    "gbp": "£",
}
REMAINS = r"\b(?:remain(?:ing|s)?|left(?: over)?|still (?:free|available)|spare|to spare|unspent|change (?:do|will))\b"


def money(m):
    return F(m[2] or m[3]), m[1] or CURRENCIES[m[4].removesuffix("s")]


def duration(m):
    return F(m[1]) * (60 if m[2].startswith("h") else 1)


def explain(text):
    return Answer(text, "clarify", 0.25)


def schedule(q, state, turn):
    wd = re.search(
        r"\b(?:if )?(?:today is|it is|it's)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b[^.?]{0,60}\b(?:(?:in|after)\s+(\d{1,6})\s+days?|(\d{1,6})\s+days?\s+ago)\b",
        q,
    )
    if wd:
        days_list = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        idx = days_list.index(wd[1].capitalize())
        if wd[2]:
            offset = int(wd[2])
            target = days_list[(idx + offset) % 7]
            proof = f"{days_list[idx]} + {offset} days (mod 7 = {offset % 7}) = {target}."
        else:
            offset = int(wd[3])
            target = days_list[(idx - offset) % 7]
            proof = f"{days_list[idx]} − {offset} days (mod 7 = {offset % 7}) = {target}."
        turn.charge()
        return Answer(f"{target}.", "calendar", 0.97, (proof,), target)
    clocks = list(CLOCK.finditer(q))
    spans = list(DURATION.finditer(q))
    if not clocks and not spans:
        return
    if re.search(r"\d", DURATION.sub("", CLOCK.sub("", q))):
        return
    if re.search(
        r"\b(?:concurrent|overlap|simultaneous\w*|every|per|either|or|each|different time zones?|yesterday|tomorrow)\b",
        q,
    ):
        return
    if not clocks:
        if (
            len(spans) >= 2
            and re.search(REMAINS, q)
            and re.search(
                r"\b(?:have|has|got|allow|budget|free|available|spare)\b",
                q[: spans[0].end() + 12],
            )
        ):
            if re.search(
                r"\b(?:each|concurrent|simultaneous|overlap|every|or|per)\b", q
            ):
                return
            costs = [duration(m) for m in spans]
            return balance(costs, "minutes", state, turn)
        return
    points = []
    for m in clocks:
        hour, minute, half = m.groups()
        h = int(hour)
        if half:
            if not 1 <= h <= 12:
                return explain(
                    "For a 12-hour time, give an hour from 1 to 12 with AM or PM."
                )
            h = h % 12 + 12 * (half == "pm")
        points.append(h * 60 + int(minute))
    if (
        len(points) == 2
        and not spans
        and re.search(r"\b(?:elapsed|between|how long|how many minutes|duration)\b", q)
    ):
        diff = (points[1] - points[0]) % 1440
        if not diff:
            return explain("Are both times on the same day or a day apart?")
        if re.search(r"how many (?:whole )?hours", q):
            return scalar(
                F(diff, 60),
                state,
                turn,
                f"Elapsed time is {diff} minutes.",
                "duration",
                "hours",
            )
        return scalar(
            diff,
            state,
            turn,
            "Count forward to the second clock time"
            + (" across midnight." if points[1] < points[0] else "."),
            "duration",
            "minutes",
        )
    if len(points) != 1 or not spans:
        return
    backwards = bool(
        re.search(r"\b(?:leave|depart|set off|head out|start|begin)\b", q)
        and re.search(r"\b(?:arriv\w*|by|deadline|due|end\w*|finish\w*|get there)\b", q)
        and re.search(
            r"\b(?:when|what time|how early|latest)\b[^.?]{0,60}\b(?:leave|depart|set off|head out|start|begin)\b",
            q,
        )
    )
    forwards = bool(
        re.search(
            r"\b(?:when|what time|until when)\b[^?.]{0,65}\b(?:done|finished|over|finish|end|arrive|get there|reach|back|stop|ready|will it be)\w*\b",
            q,
        )
    )
    if not backwards and not forwards:
        if re.search(r"\bbefore\b", q) and "after" not in q:
            backwards = True
        elif not re.search(r"\bafter\b", q) or "before" in q:
            return
    if re.search(
        r"\b(?:every|timezone|time zone|earlier than|late by|delay(?:ed)?|excluding|overlap|simultaneous\w*|either|or)\b",
        q,
    ):
        return
    total = sum(map(duration, spans))
    if total.denominator != 1:
        return explain("Please give the duration in whole minutes.")
    turn.charge(1 + len(spans))
    delta = -int(total) if backwards else int(total)
    days, left = divmod(points[0] + delta, 1440)
    value = f"{left//60:02}:{left%60:02}"
    offset = {0: "", -1: " the previous day", 1: " the next day"}.get(
        days, f" ({days:+d} days)"
    )
    proof = f"{clocks[0][0].strip()} {'−' if backwards else '+'} {abs(delta)} minutes = {value}{offset}."
    if (left - delta) % 1440 != points[0]:
        return
    turn.event("verify", "Reversed the duration to check the clock time")
    return Answer(f"{value}{offset}.", "schedule", 0.94, (proof,), value + offset)


def balance(values, unit, state, turn):
    start, *costs = values
    result = start - sum(costs)
    turn.charge(len(values))
    proof = " − ".join(map(fmt, values)) + " = " + fmt(result)
    if result < 0 and unit not in {"minutes", "$", "€", "£"}:
        return explain(
            f"The quantities would leave a negative count of {unit}. Did you start with more?"
        )
    if result < 0:
        return Answer(
            f"You're short by {fmt(-result)} {unit}.",
            "balance",
            0.93,
            (proof,),
            fmt(result),
        )
    if unit in {"$", "€", "£"}:
        state.update(scalar=str(result), unit=unit)
        return Answer(
            f"{unit}{fmt(result)} left.", "balance", 0.94, (proof,), fmt(result)
        )
    return scalar(result, state, turn, proof, "balance", unit)


def quantities(q, state, turn):
    if (
        not 2 <= len(q) <= 820
        or not re.search(r"\d", q)
        or re.search(r"\d{13}|\d\.\d{7}|[-−]\d", q)
    ):
        return
    if re.search(
        r"\b(?:not|except|never|instead|unless|twice|half|didn't|don't|ignore|excluding|hypothetical|at least|at most)\b",
        q,
    ):
        return
    if q.startswith(("mám ", "mam ", "mal som ", "mala som ")):
        from .language import normalize

        plain = normalize(q)
        sk_grp = re.fullmatch(
            r"(?:mam|mal som|mala som) (\d+) ([a-z]+)[.,;\s]+(?:kupim|kupil som|kupila som|dostal som|dostala som) (\d+) ([a-z]+) po (\d+) ([a-z]+)[.,?\s]+kolko(?: [a-z]+){0,4}(?: spolu| dokopy| mam)?",
            plain,
        )
        if sk_grp:
            a, b, c = int(sk_grp[1]), int(sk_grp[3]), int(sk_grp[5])
            ans = a + b * c
            turn.language = "sk"
            turn.charge(2)
            return scalar(ans, state, turn, f"{a} + {b} × {c} = {ans}.", "groups", leading="Spolu máš ")
        change = r"(?:zjedol|zjedla|zjedli|minul|minula|dal|dala|stratil|stratila|predal|predala|dostal|dostala|kupil|kupila|nasiel|nasla)"
        sk = re.fullmatch(
            rf"(?:mam|mal som|mala som) (\d+) ([a-z ]{{1,26}}?)[,.; ]+({change}) som (\d+)(?: (?:z nich|ich))?[.?, ]+kolko(?: [a-z]+){{0,4}} (?:zostalo|ostalo|zostava|ostava|mam|mam teraz)",
            plain,
        )
        if sk:
            a, b = int(sk[1]), int(sk[4])
            op = 1 if sk[3].startswith(("dostal", "kupil", "nas")) else -1
            turn.language = "sk"
            turn.charge(2)
            if a + b * op < 0:
                return explain(
                    "Výsledok by bol záporný. Môžeš skontrolovať pôvodný počet?"
                )
            return scalar(
                a + b * op,
                state,
                turn,
                f"{a} {'+' if op>0 else '−'} {b} = {a+op*b}.",
                "groups",
                leading="Teraz máš ",
            )
    numbers = re.findall(N, q)
    if len(numbers) > 14:
        return
    plan = schedule(q, state, turn)
    if plan:
        return plan
    # Handle "saved/has A dollars and earned B dollars per hour for C hours" OR "earn $R per hour and work H hours"
    wage = re.search(
        rf"\b(?:saved|has|had|starts? with)\s+([$€£]?{N})(?:\s+(?:dollars?|euros?|pounds?))?[^.?]{{0,30}}\b(?:earned|earns|made|makes)\s+([$€£]?{N})(?:\s+(?:dollars?|euros?|pounds?))?\s+(?:per|an)\s+hour\s+for\s+({N})\s+hours?",
        q,
    )
    if wage:
        base_v = F(wage[1].lstrip("$€£"))
        rate_v = F(wage[2].lstrip("$€£"))
        hrs_v = F(wage[3])
        ans = base_v + rate_v * hrs_v
        turn.charge(2)
        return scalar(ans, state, turn, f"{fmt(base_v)} + {fmt(rate_v)} × {fmt(hrs_v)} = {fmt(ans)}.", "wage")
    wage2 = re.search(
        rf"\b(?:earn|earns|earned|make|makes|made|paid)\s+([$€£]?{N})(?:\s+(?:dollars?|euros?|pounds?))?\s+(?:per|an)\s+hour\b[^.?]{{0,40}}\b(?:work|works|worked)\s+(?:for\s+)?({N})\s+hours?",
        q,
    )
    if wage2:
        rate_v = F(wage2[1].lstrip("$€£"))
        hrs_v = F(wage2[2])
        ans = rate_v * hrs_v
        turn.charge(1)
        return scalar(ans, state, turn, f"{fmt(rate_v)} × {fmt(hrs_v)} = {fmt(ans)}.", "wage")
    # Handle "Peter has 20 tickets, buys 9 more, and gets 4 as a gift."
    add_chain = re.search(
        rf"\b(?:has|had|starts? with)\s+(\d{{1,12}})\s+([a-z]+)[,. ]+.*?\b(?:buys?|bought|gets?|got|receives?|received|finds?|found|adds?|added)\s+(\d{{1,12}})\b",
        q,
    )
    if add_chain and re.search(r"\bhow many\b", q) and not re.search(r"\b(?:each|per|of \d+|lost|gave|sold|ate|used|spent|off|discount)\b", q):
        tail = q[add_chain.start():]
        ops = re.findall(r"\b(has|had|starts? with|buys?|bought|gets?|got|receives?|received|finds?|found|adds?|added)\s+(\d{1,12})\b", tail)
        if len(ops) >= 2 and len(ops) == len(re.findall(N, q)):
            total = sum(int(n) for _, n in ops)
            proof = " + ".join(n for _, n in ops) + f" = {total} {add_chain[2]}."
            turn.charge(len(ops))
            return scalar(total, state, turn, proof, "groups", add_chain[2])
    # Handle "A bus starts with N passengers. A get off and B get on ..., then C get off ..."
    bus_start = re.search(rf"\b(?:has|had|starts? with)\s+(\d{{1,12}})\s+([a-z]+)\b", q)
    if bus_start and re.search(r"\bget(?:s|ting)?\s+(?:off|on)\b", q) and re.search(r"\b(?:remain|left|now|many)\b", q):
        events = list(re.finditer(rf"(\d{{1,12}})\s+get(?:s|ting)?\s+(off|on)\b", q[bus_start.end():]))
        if events and 1 + len(events) == len(re.findall(N, q)):
            total = int(bus_start[1])
            parts_p = [str(total)]
            for ev in events:
                v = int(ev[1])
                if ev[2] == "on":
                    total += v
                    parts_p.append(f"+ {v}")
                else:
                    total -= v
                    parts_p.append(f"− {v}")
            turn.charge(len(events))
            return scalar(total, state, turn, " ".join(parts_p) + f" = {total} {bus_start[2]}.", "balance", bus_start[2])
    if len(numbers) < 2:
        return
    vals = list(map(F, numbers))
    amounts = list(MONEY.finditer(q))
    if len(amounts) == len(vals) and re.search(REMAINS, q):
        if not re.search(
            r"\b(?:cost|costs|spent|bought|spend|paid|purchase|fee|fare|price|pay|rent|deduct|use|used|bill|allocate|gave|expenses?|tickets?)\b",
            q,
        ):
            return
        if not re.search(
            r"\b(?:have|had|has|budget|start(?:ed)? with|available|saved|gave me|earnt|earned)\b",
            q[: amounts[0].start()],
        ):
            return
        if re.search(
            r"\b(?:receive\w*|earn\w*|refund\w*|give\w* me|gave me|income|bonus|won|sold|each|per|or|owe\w*)\b",
            q[amounts[0].end() :],
        ):
            return
        units = {money(m)[1] for m in amounts}
        if len(units) != 1:
            return explain(
                "These amounts use different currencies. Which exchange rate should I apply?"
            )
        return balance(vals, units.pop(), state, turn)
    if len(vals) == 2:
        a, b = vals
        if re.search(
            r"\b(?:percentage|percent|%)\s*(?:change|increase|decrease|growth|drop|gain|loss)\b",
            q,
        ) and (
            pair := re.search(
                rf"\bfrom ({N})(?:\s*([a-z]+))? to ({N})(?:\s*([a-z]+))?", q
            )
        ):
            if pair[2] and pair[4] and pair[2] != pair[4]:
                return
            if a == 0:
                return explain(
                    "A relative change from zero is undefined. Would you like the absolute change?"
                )
            change = 100 * (b - a) / a
            turn.charge(3)
            proof = f"({fmt(b)} − {fmt(a)}) ÷ {fmt(a)} × 100 = {fmt(change)}%."
            return Answer(
                f"{fmt(abs(change))}% {'increase' if change>0 else 'decrease' if change<0 else 'change'}.",
                "percent",
                0.97,
                (proof,),
                fmt(change),
            )
        rate = re.search(
            rf"\b({N}) ([a-z]+) (?:per|a|an|each|every) (day|week|month|hour|minute|year)\b",
            q,
        )
        if rate and re.search(rf"\bhow many (?:full |whole )?{rate[3]}s\b", q):
            other = q[: rate.start()] + q[rate.end() :]
            count = re.search(rf"\b({N}) {re.escape(rate[2])}\b", other)
            if count and F(rate[1]) > 0:
                n, speed = F(count[1]), F(rate[1])
                raw = n / speed
                whole = ceil(raw)
                turn.charge(3)
                return Answer(
                    f"{whole} {rate[3]}{'s' if whole!=1 else ''} at that rate.",
                    "rates",
                    0.94,
                    (
                        f"{fmt(n)} ÷ {fmt(speed)} = {fmt(raw)}. Allow a full period for any remainder.",
                    ),
                    str(whole),
                )
        if (
            m := re.search(
                rf"\b({N}) (?:[a-z]+ ){{0,3}}(?:items|[a-z]+s)\b.{{0,55}}?({N}) (fewer|less|more) than (?:me|i do|i have|him|her|them)\b",
                q,
            )
        ) and re.search(r"\b(?:altogether|in total|combined|together)\b", q):
            diff = b if m[3] == "more" else -b
            if a + diff < 0:
                return explain(
                    "The second count would be negative. Could you check the comparison?"
                )
            return scalar(
                a * 2 + diff, state, turn, f"Add {fmt(a)} and {fmt(a+diff)}.", "groups"
            )
        if re.search(r"\b(?:probability|chance|likelihood)\b", q):
            pair = re.search(
                rf"\b({N}) ([a-z]+)(?: ([a-z]+))? and ({N}) ([a-z]+) ([a-z]+)\b", q
            )
            if (
                not pair
                or pair[2] == pair[5]
                or (pair[3] and pair[3] != pair[6])
                or not a + b
            ):
                return
            target = re.search(
                r"\b(?:pick(?:ing)?|draw(?:ing)?|choos(?:e|ing)|select(?:ing)?) (?:a |an |one )?([a-z]+)\b",
                q,
            )
            if (
                not target
                or target[1] not in {pair[2], pair[5]}
                or re.search(r"\b(?:second|first two|both|twice|without|or)\b", q)
            ):
                return
            good = a if target[1] == pair[2] else b
            chance = good / (a + b)
            return Answer(
                f"Assuming a uniform draw, {fmt(good)} out of {fmt(a+b)}, or {fmt(100*chance)}%.",
                "probability",
                0.92,
                (f"Favorable outcomes divided by total outcomes = {chance}.",),
                str(chance),
            )
    if (
        len(vals) == 3
        and len(amounts) == 1
        and not re.search(r"\d", q[: amounts[0].start()])
        and re.search(r"\b(?:how much|cost of|what would)\b", q)
    ):
        rest = q[amounts[0].end() :]
        units = re.findall(rf"\b{N} ([a-z]+)\b", rest)
        if (
            len(units) == 2
            and units[0].removesuffix("s") == units[1].removesuffix("s")
            and vals[1]
            and re.search(r"\b(?:same rate|same price|per|each|proportionally)\b", q)
        ):
            amount = vals[0] * vals[2] / vals[1]
            return scalar(
                amount,
                state,
                turn,
                f"{fmt(vals[0])} ÷ {fmt(vals[1])} × {fmt(vals[2])}.",
                "rates",
                money(amounts[0])[1],
            )
    if len(vals) >= 2 and re.search(REMAINS, q):
        m = re.match(
            rf"^(?:there (?:are|were)|[a-z]+ (?:has|had|have|start(?:ed)? with)) ({N}) ([a-z]+)[,. ]",
            q,
        )
        if m:
            items = m[2]
            spent = list(
                re.finditer(
                    rf"\b(?:takes?|took|uses?|used|loses?|lost|eats?|ate|sold|sells?|gave away|give away|removes?|removed|spent|buys?|bought) ({N})(?: ([a-z]+))?",
                    q,
                )
            )
            if (
                len(spent) == len(vals) - 1
                and all(t[2] in {items, "and", "then", "of", None} for t in spent)
                and not re.search(r"\b(?:each|per|or)\b", q)
            ):
                if re.search(r"\b(?:buys?|bought)\b", q) and not q.startswith("there "):
                    return
                return balance(vals, items, state, turn)
