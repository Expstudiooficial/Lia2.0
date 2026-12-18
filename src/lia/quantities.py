"""Small constraint graph for exact counts supplied in conversation."""

import re
from collections import defaultdict, deque

NAME = r"[a-z][a-z'-]{0,30}"
FACT = re.compile(
    rf"(?:actually[, ]+|correction[: ]+)?({NAME}) (?:has|have|owns?|holds?) (\d{{1,12}}) (?:((?:more|fewer|less)) )?({NAME})(?: than ({NAME}))?"
)
QUESTION = re.compile(
    rf"how many (?:({NAME}) )?(?:does|do) ({NAME})(?: and ({NAME}))? (?:have|own|hold)(?: now| together| in total)?"
)
CHANGE = re.compile(rf"({NAME}) (?:gave|gives|sent) ({NAME}) (\d{{1,12}}) ({NAME})")


def path(edges, start, end):
    graph = defaultdict(list)
    for (a, b), delta in edges.items():
        graph[a].append((b, delta))
        graph[b].append((a, -delta))
    todo = deque([(start, 0, [start])])
    seen = {start}
    while todo:
        node, value, chain = todo.popleft()
        if node == end:
            return value, chain
        for other, delta in graph[node]:
            if other not in seen:
                seen.add(other)
                todo.append((other, value + delta, chain + [other]))


def reason(q, ctx):
    # Resolve a bare numeric reply only immediately after an unresolved difference.
    pending = ctx.get("count_pending")
    if pending or re.search(r"\b(?:has|have|owns?|holds?|gave|sent|gives)\b", q):
        from .language import replace_english_number_words

        candidate = replace_english_number_words(
            re.sub(r"(?<=[a-z])-(?=[a-z])", " ", q)
        )
        if (
            FACT.fullmatch(candidate)
            or CHANGE.fullmatch(candidate)
            or (pending and candidate.isdigit())
        ):
            q = candidate
    if (
        pending
        and ctx.get("last_intent") == "quantities"
        and re.fullmatch(r"\d{1,12}", q)
    ):
        q = f"{pending[0]} has {q} {pending[1]}"
    comparison = re.fullmatch(
        rf"who has (more|fewer)(?: ({NAME}))?[, ]+({NAME}) (?:or|and) ({NAME})", q
    )
    difference = re.fullmatch(
        rf"how many (more|fewer)(?: ({NAME}))? does ({NAME}) have than ({NAME})", q
    )
    fact = FACT.fullmatch(q)
    ask = QUESTION.fullmatch(q)
    change = CHANGE.fullmatch(q)
    last = ctx.get("count_subject")
    short = (
        re.fullmatch(rf"(?:and|what about|how about) ({NAME})", q)
        if last and ctx.get("last_intent") == "quantities"
        else None
    )
    if comparison or difference:
        unit = (comparison or difference)[2] or last
    elif fact:
        a, n, op, unit, b = fact.groups()
        if bool(op) != bool(b) or unit in (
            "am",
            "pm",
            "more",
            "less",
            "fewer",
            "years",
            "minutes",
            "seconds",
            "hours",
            "days",
        ):
            return
    elif ask:
        unit = ask[1] or last
    elif change:
        unit = change[4]
    elif short:
        unit = last
    elif (
        q in ("why", "how did you get that") and ctx.get("last_intent") == "quantities"
    ):
        return ctx.get("count_proof")
    else:
        return
    if not unit:
        return
    unit = unit.removesuffix("s") + "s"
    groups = ctx.setdefault("counts", {})
    if not fact and unit not in groups:
        return
    edges = groups.get(unit, {}).copy()

    def value(person):
        return path(edges, person, "")

    def label(person):
        return person.upper() if person == "i" else person.title()

    def proof(person):
        amount, chain = value(person)
        terms = [
            edges.get((x, y), -edges.get((y, x), 0)) for x, y in zip(chain, chain[1:])
        ]
        return (
            f"{label(person)} · "
            + " ".join(f"{n:+d}" for n in reversed(terms)).lstrip("+")
            + f" = {amount} {unit}."
        )

    ctx.pop("count_pending", None)
    ctx["count_subject"] = unit
    ctx["count_proof"] = None
    if comparison or difference:
        direction, _, a, b = (comparison or difference).groups()
        relative = path(edges, a, b)
        if not relative:
            return f"I need a link between {label(a)} and {label(b)} for {unit}."
        delta, chain = relative
        ctx["count_proof"] = (
            " → ".join(label(x) if x else "baseline" for x in chain)
            + f" gives a signed difference of {delta} {unit}."
        )
        if not delta:
            return f"{label(a)} and {label(b)} have the same number of {unit}."
        if comparison and (delta > 0) != (direction == "more"):
            a, b, delta = b, a, -delta
        return f"{label(a)} has {abs(delta)} {'more' if delta>0 else 'fewer'} {unit} than {label(b)}."
    if fact:
        b = b or ""
        delta = int(n) * (-1 if op in ("fewer", "less") else 1)
        if a == b:
            return "Those names are identical. Which two people should I compare?"
        if q.startswith(("actually", "correction")):
            edges.pop((a, b), None)
            edges.pop((b, a), None)
        prior = path(edges, a, b)
        if prior and prior[0] != delta:
            return f"That conflicts with the earlier {unit} counts. Which fact should I correct?"
        if not prior:
            edges[a, b] = delta
        if any(value(x) and value(x)[0] < 0 for pair in edges for x in pair):
            return "Those numbers imply a negative count. Check the difference."
        if len(edges) > 100 or unit not in groups and len(groups) >= 30:
            return "This chat has reached the count limit."
        groups[unit] = edges
        if not value(a):
            ctx["count_pending"] = (b, unit)
            return f"I have the difference. How many {unit} does {label(b)} have?"
        ctx["count_proof"] = proof(a)
        return f"{label(a)} {'have' if a=='i' else 'has'} {value(a)[0]} {unit}."
    if change:
        a, b, n, _ = change.groups()
        if a == b or not value(a) or not value(b):
            return "I need two different people with known counts."
        if value(a)[0] < int(n):
            return f"{label(a)} only has {value(a)[0]} {unit}."
        diff = {a: -int(n), b: int(n)}
        edges = {
            pair: v + diff.get(pair[0], 0) - diff.get(pair[1], 0)
            for pair, v in edges.items()
        }
        groups[unit] = edges
        return (
            f"{label(a)} now has {value(a)[0]} {unit} and {label(b)} has {value(b)[0]}."
        )
    a, b = (ask[2], ask[3]) if ask else (short[1], None)
    names = list(dict.fromkeys([a, b] if b else [a]))
    for person in names:
        if not value(person):
            return f"I can't derive {label(person)}'s count from those {unit} yet."
    ctx["count_proof"] = " ".join(proof(x) for x in names)
    total = sum(value(x)[0] for x in names)
    return f"{' and '.join(map(label,names))} {'have' if b or a=='i' else 'has'} {total} {unit}."
