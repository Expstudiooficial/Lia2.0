"""Dimensional calculations from local units. Store original magnitudes for revisions."""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction as F

from .algebra import NUMBER, DIGITS, fmt, scalar
from .deliberation import Answer
from .skills import _UNITS

UNITS = {k: (dim, F(str(factor)), F(0)) for k, (dim, factor) in _UNITS.items()}
for names, dim, scale, offset in [
    ("km/h kph kmh", "speed", F(5, 18), 0),
    ("ft", "length", F("0.3048"), 0),
    ("mi", "length", F("1609.344"), 0),
    ("mg milligram milligrams", "mass", F("0.000001"), 0),
    ("ms millisecond milliseconds", "time", F("0.001"), 0),
    ("ha hectare hectares", "area", 10000, 0),
    ("acre acres", "area", F("4046.8564224"), 0),
    ("c °c celsius", "temperature", 1, F("273.15")),
    ("f °f fahrenheit", "temperature", F(5, 9), F("273.15") - F(160, 9)),
    ("k kelvin", "temperature", 1, 0),
    ("hr hrs", "time", 3600, 0),
    ("sec secs", "time", 1, 0),
    ("kwh", "energy", 3600000, 0),
    ("j joule joules", "energy", 1, 0),
    ("kj", "energy", 1000, 0),
    ("wh", "energy", 3600, 0),
    ("pa pascal pascals", "pressure", 1, 0),
    ("kpa", "pressure", 1000, 0),
    ("bar", "pressure", 100000, 0),
    ("atm", "pressure", 101325, 0),
    ("bit bits", "data", F(1, 8), 0),
    ("tib", "data", 1024**4, 0),
    ("cl centiliter centiliters", "volume", F(1, 100), 0),
    ("dl deciliter deciliters", "volume", F(1, 10), 0),
]:
    for name in names.split():
        UNITS[name] = (dim, F(scale), F(offset))
for name, (dim, scale, offset) in list(UNITS.items()):
    if "meter" in name:
        UNITS[name.replace("meter", "metre")] = (dim, scale, offset)
    if "liter" in name:
        UNITS[name.replace("liter", "litre")] = (dim, scale, offset)
    if dim == "length":
        UNITS[name + "²"] = UNITS[name + "2"] = ("area", scale**2, F(0))
        UNITS[name + "³"] = UNITS[name + "3"] = ("volume", scale**3 * 1000, F(0))

UNIT = r"[°a-z][a-z/²³23]{0,20}"
VALUE = re.compile(rf"({NUMBER})\s*({UNIT})(?!\w)")


def convert(parts, target, turn, state):
    dim, scale, offset = UNITS[target]
    total = F()
    if dim == "temperature" and len(parts) > 1:
        return Answer(
            "Are those separate temperatures or temperature differences? Absolute temperatures cannot be added like distances.",
            "clarify",
            0.25,
        )
    for x, unit in parts:
        source, factor, zero = UNITS[unit]
        turn.charge()
        if source != dim:
            return Answer(
                f"I can't convert {source} ({unit}) to {dim} ({target}) without another relationship. Which {source} unit did you want?",
                "convert",
                0.2,
            )
        total += x * factor + zero
    if dim == "temperature" and total < 0:
        return Answer(
            "That temperature is below absolute zero. Could you check the sign or the unit?",
            "convert",
            0.2,
        )
    result = (total - offset) / scale
    if result * scale + offset != total:
        return Answer(
            "I couldn't verify the conversion in reverse.", "inconclusive", 0.0
        )
    turn.event("verify", f"Matched {dim} dimensions and reversed the conversion")
    state.update(parts=[(str(x), u) for x, u in parts], unit=target, scalar=str(result))
    display = fmt(result)
    if "/" in display:
        with localcontext() as ctx:
            ctx.prec = 6
            display = format(
                Decimal(result.numerator) / Decimal(result.denominator), "f"
            )
    lhs = " + ".join(f"{fmt(x)} {u}" for x, u in parts)
    sign = "=" if F(display) == result else "≈"
    value = f"{display} {target}"
    evidence = f"Converted {lhs} through a shared {dim} unit and checked the reverse conversion."
    return Answer(f"{lhs} {sign} {value}.", "convert", 0.99, (evidence,), display)


def convert_query(q, previous, state, turn):
    q = re.sub(
        r"\b(square|cubic) ([a-z]+)",
        lambda m: m[2] + ("²" if m[1] == "square" else "³"),
        q,
    )
    q = re.sub(r"\bdegrees? (?=[cf]\b|celsius|fahrenheit)", "", q)
    q = re.sub(r"\b(kilomet(?:er|re)s|km) per hour\b", "km/h", q)
    q = re.sub(r"\b(met(?:er|re)s|m) per second\b", "m/s", q)
    q = re.sub(r"\bmiles per hour\b", "mph", q)
    q = re.sub(r"\b(?:in total|altogether|combined|together)$", "", q).strip()
    if previous.get("parts") or previous.get("unit") in UNITS:
        m = re.fullmatch(
            rf"(?:(?:and|now|what about|how about|convert|change|show|give me|what is) )?(?:(?:it|that|this|the result) )?(?:(?:to|into|in|as) )?({UNIT})",
            q,
        )
        if m and m[1] in UNITS and (previous.get("pending") == "unit" or " " in q):
            parts = previous.get("parts") or [(previous["scalar"], previous["unit"])]
            return convert([(F(x), u) for x, u in parts], m[1], turn, state)
    if previous.get("pending") == "source_unit":
        if m := re.fullmatch(rf"(?:from |in |i meant )?({UNIT})", q):
            if m[1] in UNITS:
                return convert(
                    [(F(previous["magnitude"]), m[1])],
                    previous["target_unit"],
                    turn,
                    state,
                )
    target = None
    reverse = re.fullmatch(
        rf"how (?:many|much) ({UNIT}) (?:(?:are|is)(?: there)? )?(?:in|for|equal to|make up|do) (.+)",
        q,
    )
    if reverse:
        target, q = reverse.groups()
    else:
        q = re.sub(
            r"^(?:convert|change|turn|express|how (?:much|many) (?:is|are)|what (?:is|are)|what's|how far is|preved|premeníš) ",
            "",
            q,
        )
        m = re.fullmatch(rf"(.+?) (?:into|to|in|as|na) ({UNIT})", q)
        if m:
            q, target = m.groups()
    if target and target not in UNITS:
        return
    if DIGITS.search(q) or not re.match(r"[+.-]?\d", q):
        return
    if target and re.fullmatch(NUMBER, q):
        state.update(pending="source_unit", magnitude=q, target_unit=target)
        return Answer(
            f"What unit is {q} in? I need the starting unit to convert it to {target}.",
            "clarify",
            0.2,
        )
    matches = list(VALUE.finditer(q))
    if not matches or len(matches) > 48 or any(m[2] not in UNITS for m in matches):
        return
    remainder = VALUE.sub("@", q)
    if not re.fullmatch(r"@(?:(?:,? ?(?:and |plus |\+ )?)@)*", remainder):
        return
    parts = [(F(m[1]), m[2]) for m in matches]
    if not target:
        if len(parts) == 1 and parts[0][1] in ("s", "m", "h") and " " not in q:
            return
        state.update(pending="unit", parts=[(str(x), u) for x, u in parts])
        return Answer(
            f"Which unit should I convert {' + '.join(fmt(x)+' '+u for x,u in parts)} to?",
            "clarify",
            0.35,
        )
    return convert(parts, target, turn, state)


def rates(q, state, turn):
    """Solve distance = speed × time, allowing mixed units and explicit targets."""
    if not re.search(
        r"\b(speed|fast|distance|far|long|time|velocity|duration|pace|average)\b", q
    ):
        return
    hits = list(VALUE.finditer(q))
    quantities = {}
    if len(hits) != 2 or len(re.findall(NUMBER, q)) != 2:
        return
    for hit in hits:
        raw, u = hit.groups()
        if u not in UNITS:
            return
        dim, scale, _ = UNITS[u]
        if dim not in ("length", "speed", "time") or dim in quantities:
            return
        quantities[dim] = F(raw) * scale
    if "pace" in q:
        return
    if any(n < 0 for n in quantities.values()):
        return Answer(
            "Could you give positive distance, speed and elapsed time for this trip?",
            "clarify",
            0.2,
        )
    missing = ({"length", "time", "speed"} - set(quantities)).pop()
    if missing == "speed" and not re.search(r"speed|fast|velocity", q):
        return
    if missing == "length" and not re.search(r"distance|far", q):
        return
    if missing == "time" and not re.search(r"long|time|duration", q):
        return
    metric = (
        "km"
        if re.search(r"km|kilomet", q)
        else "mile" if re.search("mile|mph| mi ", q) else "m"
    )
    units = {
        "time": "hours",
        "length": metric,
        "speed": {"km": "km/h", "mile": "mph", "m": "m/s"}[metric],
    }
    target = units[missing]
    m = re.search(rf"\b(?:in|how many|to) ({UNIT})\b", q)
    if m and m[1] in UNITS and UNITS[m[1]][0] == missing:
        target = m[1]
    if quantities.get("time", 1) == 0 or missing == "time" and not quantities["speed"]:
        return Answer(
            "This would require dividing by zero. Could you check the speed or duration?",
            "clarify",
            0.2,
        )
    if missing == "length":
        base = quantities["speed"] * quantities["time"]
    else:
        base = (
            quantities["length"] / quantities["speed" if missing == "time" else "time"]
        )
    value = base / UNITS[target][1]
    quantities[missing] = base
    if quantities["length"] != quantities["speed"] * quantities["time"]:
        return
    if missing == "time" and base == 0:
        return
    turn.charge(5)
    turn.event("verify", "Reconstructed distance in SI units")
    explanation = f"{fmt(quantities['length'])} m = {fmt(quantities['speed'])} m/s × {fmt(quantities['time'])} s."
    return scalar(
        value,
        state,
        turn,
        explanation,
        "rates",
        target,
        leading={
            "speed": "Average speed is ",
            "length": "The distance is ",
            "time": "It takes ",
        }[missing],
    )


def currency(amount, symbol):
    with localcontext() as ctx:
        ctx.prec = 120
        num = (Decimal(amount.numerator) / Decimal(amount.denominator)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return symbol + format(num, ".2f")


def commerce(q, state, turn):
    # Apply changes in the stated order. Do not mix discounts with unrelated numbers.
    if not re.search(r"%|\bpercent(?:age)?\b", q):
        return
    q = re.sub(r"\bpercent\b", "%", q)
    symbols = {"euro": "€", "dollar": "$", "pound": "£"}
    q = re.sub(
        rf"\b({NUMBER})[ -](euro|pound|dollar)s?\b", lambda m: symbols[m[2]] + m[1], q
    )
    price = list(re.finditer(rf"([$€£])\s*({NUMBER})", q))
    fraction = re.fullmatch(
        rf"(?:what (?:percentage|%) (?:of ({NUMBER}) is ({NUMBER})|is ({NUMBER}) of ({NUMBER}))|({NUMBER}) is what (?:percentage|%) of ({NUMBER}))",
        q,
    )
    if fraction:
        top, bottom = (
            (fraction[2], fraction[1])
            if fraction[1]
            else (fraction[3] or fraction[5], fraction[4] or fraction[6])
        )
        if not F(bottom):
            return Answer(
                "A percentage with a zero base is undefined.", "math_error", 0.0
            )
        return scalar(
            100 * F(top) / F(bottom),
            state,
            turn,
            f"Divide {top} by {bottom} and multiply by 100.",
            "percent",
            "%",
        )
    changes = list(
        re.finditer(
            rf"({NUMBER})\s*%\s*(off|discount|reduction|tax|vat|tip|increase|markup|decrease|interest|fee)\b",
            q,
        )
    )
    if not changes:
        change = re.fullmatch(
            rf"(?:what is )?(increase|decrease|reduce|raise) ([$€£]?)({NUMBER}) by ({NUMBER})\s*%",
            q,
        )
        if change:
            op, symbol, x, p = change.groups()
            ratio = 1 + (1 if op in ("increase", "raise") else -1) * F(p) / 100
            new = F(x) * ratio
            display = currency(new, symbol) if symbol else fmt(new)
            return Answer(
                f"{display}.",
                "percent",
                0.98,
                (f"{x} × {fmt(ratio)} = {fmt(new)}",),
                display.removeprefix(symbol),
            )
        return
    qty_match = re.search(
        rf"\b(\d{{1,12}})\s+[a-z][a-z_-]*\s+(?:at|for)\s+([$€£])\s*({NUMBER})\s*(?:each|apiece|per\b)?",
        q,
    )
    if qty_match and len(price) == 1 and len(changes) + 2 == len(re.findall(NUMBER, q)) and len(changes) <= 6:
        if re.search(r"\b(?:before|original|already|included|without|instead|used to|not|don't|never)\b", q):
            return
        qty = F(qty_match[1])
        symbol, unit_x = qty_match[2], qty_match[3]
        new = base = qty * F(unit_x)
        factors = []
        for m in changes:
            p = F(m[1])
            down = m[2] in ("off", "discount", "reduction", "decrease")
            if p < 0 or (down and p > 100):
                return Answer(
                    "Could you check that percentage? A discount should be between 0 and 100%.",
                    "clarify",
                    0.2,
                )
            factor = 1 + (-p if down else p) / 100
            factors.append(fmt(factor))
            new *= factor
            turn.charge()
        delta = re.search(
            r"(?:how much (?:do i |will i |would i |did i )?save|amount saved|saving[ s]*$)",
            q,
        )
        value = base - new if delta else new
        display = currency(value, symbol)
        proof = f"{qty_match[1]} × {symbol}{unit_x} × " + " × ".join(factors) + " = " + currency(new, symbol)
        return Answer(
            ("You save " if delta else "The total is ") + display + ".",
            "percent",
            0.96,
            (proof,),
            display[1:],
        )
    if (
        len(price) != 1
        or len(changes) + 1 != len(re.findall(NUMBER, q))
        or len(changes) > 6
    ):
        return
    if re.search(
        r"\b(?:before|original|already|included|without|instead|used to|not|don't|never)\b",
        q,
    ):
        return
    symbol, x = price[0].groups()
    new = base = F(x)
    factors = []
    for m in changes:
        p = F(m[1])
        down = m[2] in ("off", "discount", "reduction", "decrease")
        if p < 0 or (down and p > 100):
            return Answer(
                "Could you check that percentage? A discount should be between 0 and 100%.",
                "clarify",
                0.2,
            )
        factor = 1 + (-p if down else p) / 100
        factors.append(fmt(factor))
        new *= factor
        turn.charge()
    delta = re.search(
        r"(?:how much (?:do i |will i |would i |did i )?save|amount saved|saving[ s]*$)",
        q,
    )
    value = base - new if delta else new
    display = currency(value, symbol)
    proof = " × ".join([symbol + x, *factors]) + " = " + currency(new, symbol)
    return Answer(
        ("You save " if delta else "The total is ") + display + ".",
        "percent",
        0.96,
        (proof,),
        display[1:],
    )


def groups(q, state, turn):
    group = re.search(
        r"(\d{1,12}) (\w+),? (?:of|with|containing|each holding|each with) (\d{1,12}) ([a-z]+)(?: each)?",
        q,
    )
    if not group or not re.search(r"how many|in total|altogether|left|remain|\btotal\b", q):
        return
    init = re.search(
        r"\b(?:has|have|had|starts? with|started with)\s+(\d{1,12})\s+([a-z]+)\b",
        q[: group.start()],
    )
    extra = re.search(
        r"\band\s+(\d{1,12})\s+(?:extra|more|spare|additional|loose)\s+([a-z]+)\b",
        q[group.end() :],
    )
    changes = list(
        re.finditer(
            r"\b(gave away|gave|lost|sold|removed|used|ate|spent|bought|added|found|got|received|donated|handed out) (\d{1,12})(?: (\w+))?",
            q[group.end() :],
        )
    )
    expected_nums = 2 + len(changes) + (1 if init else 0) + (1 if extra else 0)
    if len(re.findall(NUMBER, q)) != expected_nums:
        return
    if re.search(r"\b(?:not|never|didn't|except|unless|twice|half|per|empty)\b", q):
        return
    count, container, size, noun = group.groups()
    if not re.search(
        rf"\b(?:how many (?:{noun}|do|are|will|did|does|remain|were|is|would)|in total|altogether|total {noun})\b",
        q,
    ):
        return
    n = int(count) * int(size)
    proof = f"{count} × {size}"
    if init:
        init_n = int(init[1])
        n += init_n
        proof = f"{init_n} + {proof}"
    if extra:
        extra_n = int(extra[1])
        n += extra_n
        proof = f"{proof} + {extra_n}"
    for op, x, unit in (m.groups() for m in changes):
        amount = int(x)
        if unit == container:
            amount *= int(size)
        elif unit and unit not in (noun, "more", "and", "of"):
            return
        positive = op in ("bought", "added", "found", "received", "got")
        n += amount if positive else -amount
        proof += f" {'+' if positive else '−'} {amount}"
        if n < 0:
            return Answer(
                f"That would leave a negative count of {noun}. Is there an earlier supply I should include?",
                "clarify",
                0.2,
            )
    turn.charge(1 + len(changes))
    return scalar(
        n,
        state,
        turn,
        f"{proof} = {n}.",
        "groups",
        noun if n != 1 else noun.removesuffix("s"),
        leading=f"{proof} = ",
    )


def scaling(q, state, turn):
    m = re.search(
        rf"\bfor\s+({NUMBER})\s+([a-z]+)\s+(?:uses?|needs?|requires?|takes?)\s+({NUMBER})\s+([a-z]+)(?:\s+of\s+([a-z][a-z ]{{0,24}}?))?[.,!?\s]+.*?\bfor\s+({NUMBER})\s+([a-z]+)\b",
        q,
    )
    if not m:
        return
    base_n, unit1, qty, unit2, item, target_n, unit1_b = m.groups()
    if unit1.removesuffix("s") != unit1_b.removesuffix("s") or not F(base_n):
        return
    res = F(qty) * F(target_n) / F(base_n)
    turn.charge(2)
    label = f"{unit2} of {item.strip()}" if item else unit2
    proof = f"{qty} ÷ {base_n} × {target_n} = {fmt(res)} {label}."
    return scalar(res, state, turn, proof, "scaling", unit2)


def recipient(q, state, turn):
    m = re.search(
        rf"\b([a-z]+)\s+(?:has|had)\s+(\d{{1,12}})\s+([a-z]+)\s+and\s+([a-z]+)\s+(?:has|had)\s+(\d{{1,12}})\s+([a-z]+)[.,!?\s]+([a-z]+)\s+(?:gives?|gave|hands?|handed|sends?|sent)\s+(\d{{1,12}})\s+([a-z]+)\s+to\s+([a-z]+)[.,!?\s]+.*?how many(?:\s+[a-z]+)?\s+(?:does|did|has)\s+([a-z]+)\s+have",
        q,
    )
    if not m:
        return
    p1, n1, u1, p2, n2, u2, giver, delta, u3, receiver, target = m.groups()
    if len({u1.removesuffix("s"), u2.removesuffix("s"), u3.removesuffix("s")}) != 1:
        return
    counts = {p1: int(n1), p2: int(n2)}
    if giver not in counts or receiver not in counts or target not in counts:
        return
    d = int(delta)
    if counts[giver] < d:
        return Answer(f"{giver.capitalize()} does not have {d} {u1} to give.", "clarify", 0.25)
    counts[giver] -= d
    counts[receiver] += d
    ans_n = counts[target]
    turn.charge(2)
    proof = f"{target.capitalize()}: {n1 if target == p1 else n2} {'+' if target == receiver else '−'} {d} = {ans_n} {u1}."
    return scalar(ans_n, state, turn, proof, "transfer", u1 if ans_n != 1 else u1.removesuffix("s"))


def measure(q, previous, state, turn):
    if len(q) > 1500 or DIGITS.search(q):
        return
    if not any(ch.isdigit() for ch in q) and not (
        previous.get("parts")
        or previous.get("unit")
        or previous.get("pending") == "source_unit"
    ):
        return
    return (
        convert_query(q, previous, state, turn)
        or rates(q, state, turn)
        or commerce(q, state, turn)
        or groups(q, state, turn)
        or scaling(q, state, turn)
        or recipient(q, state, turn)
    )
