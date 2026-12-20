"""Small explanatory hypotheses. Fit from a prefix, predict and check the suffix.

Finite examples never establish a unique general rule. Models stay in this chat.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
import re

from .algebra import fmt
from .deliberation import Answer
from .fact_queries import key, display, listing


@dataclass(frozen=True)
class Pattern:
    label: str
    kind: str
    window: int
    data: tuple = ()

    def predict(self, x):
        if self.kind == "affine":
            a, b = self.data
            return a * x[-1] + b
        if self.kind == "sum":
            return x[-1] + x[-2]
        if self.kind == "cycle":
            return x[-self.window]
        if self.kind == "step_cycle":
            return x[-1] + x[-self.window + 1] - x[-self.window]
        if self.kind == "stride":
            return x[-self.window // 2] * 2 - x[-self.window]
        if self.kind == "difference":
            # Extend a constant k-th difference by summing the final diagonal.
            row = x[-self.window :]
            total = F()
            while row:
                total += row[-1]
                row = [b - a for a, b in zip(row, row[1:])]
            return total
        raise ValueError("unrecognised pattern")


def enumerate_patterns(x, turn):
    yield Pattern(f"Add {fmt(x[1]-x[0])} each time.", "affine", 2, (1, x[1] - x[0]))
    if x[0]:
        yield Pattern(
            f"Multiply each term by {fmt(x[1]/x[0])}.", "affine", 2, (x[1] / x[0], 0)
        )
    if len(x) >= 4:
        yield Pattern("Add the previous two terms.", "sum", 2)
        if x[1] != x[0]:
            factor = (x[2] - x[1]) / (x[1] - x[0])
            shift = x[1] - factor * x[0]
            if abs(factor) <= 50 and factor.denominator <= 16:
                yield Pattern(
                    f"Multiply by {fmt(factor)}, then add {fmt(shift)}.",
                    "affine",
                    3,
                    (factor, shift),
                )
    for k in range(2, min(len(x) // 2, 9) + 1):
        yield Pattern(f"Repeat the first {k} terms.", "cycle", k)
        if len(x) > 2 * k:
            yield Pattern(f"Repeat the first {k} changes.", "step_cycle", k + 1)
            yield Pattern(
                f"Split into {k} interleaved arithmetic sequences.", "stride", k * 2
            )
    for k in range(2, min(len(x) - 2, turn.verification + 3, 5) + 1):
        yield Pattern(f"Keep differences of order {k} constant.", "difference", k + 1)


def project(x, model, count):
    out = x[:]
    for _ in range(count):
        result = model.predict(out)
        if abs(result) > 10**42 or result.denominator > 10**24:
            raise ValueError("growth")
        out.append(result)
    return out[len(x) :]


def series(q, prior, state, turn):
    if len(q) > 650:
        return
    q = q.replace("…", "").strip(",. ")
    count = 1
    old = prior.get("series")
    more = re.fullmatch(
        r"(?:(?:and|give me|show me|what are|what about|now) )*(?:the )?next(?: (\d{1,2}))?(?: terms?| numbers?| ones?)?(?: please)?|continue(?: (?:it|the sequence|that))?",
        q,
    )
    if old and more:
        x = list(map(F, old))
        count = int(more[1] or 1)
    else:
        if not re.search(
            r"\b(?:next|pattern|sequence|series|continue|follows|missing number|comes after|pasuje|nasleduje)\b",
            q,
        ):
            return
        if (
            "python" in q
            or "code" in q
            or "?" in q
            and not re.search(r"\?\s*(?:what|which|give|continue)", q)
        ):
            return
        if m := re.search(r"next (\d{1,2}) (?:terms?|numbers?|ones?)", q):
            count = int(m[1])
            q = q[: m.start()] + "next" + q[m.end() :]
        lists = re.findall(
            r"(?<![.\d])-?\d{1,14}(?:\.\d{1,6})?(?:(?:\s*[,]\s*|\s+)-?\d{1,14}(?:\.\d{1,6})?){2,}(?!\d|\.\d)",
            q,
        )
        if len(lists) != 1 or re.search(r"\d", q.replace(lists[0], "")):
            return
        x = list(map(F, re.split(r",\s*|\s+", lists[0])))
    if len(x) > 80 or not 1 <= count <= 32:
        return Answer("Use 3–80 terms and ask for 1–32 more.", "clarify", 0.25)
    turn.select(2 + len(x) // 4)
    turn.event("induce", f"Checking rules on {len(x)} ordered observations")
    candidates = {}
    for pattern in enumerate_patterns(x, turn):
        if pattern.window >= len(x):
            continue
        for i in range(pattern.window, len(x)):
            turn.charge()
            if pattern.predict(x[:i]) != x[i]:
                break
        else:
            try:
                result = tuple(project(x, pattern, count))
            except ValueError:
                continue
            candidates.setdefault(result, pattern)
    if not candidates:
        return Answer(
            "No short rule I tried predicts the remaining terms exactly. Is there another term or a hint about the pattern?",
            "uncertain",
            0.2,
        )
    values, rule = next(iter(candidates.items()))
    validated = len(x) - rule.window
    values_text = ", ".join(map(fmt, values))
    turn.event(
        "verify",
        f"The proposed rule reproduced {validated} term(s) beyond its starting window",
    )
    note = f"One continuation is {values_text}. {rule.label}"
    if len(candidates) > 1:
        other, p = next(iter(list(candidates.items())[1:]))
        note += f" Another possible answer is {', '.join(map(fmt,other))}. {p.label}"
    else:
        note += " A finite list can fit other rules too."
    state["series"] = list(map(str, x + list(values)))
    return Answer(
        note,
        "sequence",
        0.55 if validated < 2 or len(candidates) > 1 else 0.76,
        (
            rule.label,
            f"Starting with {rule.window} terms reproduced {validated} further term(s). Predictions are conditional on that pattern.",
        ),
        values_text,
    )


def analogy(q, state, turn, kb):
    if len(q) > 240:
        return
    m = re.fullmatch(
        r"(?:complete (?:this |the )?analogy[: ]+)?(.{1,42}?) is to (.{1,42}?) as (.{1,42}?) is to(?: (?:what|which|_+|\.\.\.))?",
        q,
    )
    m = m or re.fullmatch(
        r"(?:analogy[: ]+)?([\w-]+) *: *([\w-]+) *:: *([\w-]+) *(?:: *(?:what|_+)?)?", q
    )
    if not m:
        return
    a, b, c = m.groups()
    if any(not v or not re.fullmatch(r"[a-z0-9_ -]+", v) for v in m.groups()):
        return
    if all(re.fullmatch(r"-?\d{1,10}", v) for v in m.groups()):
        i, j, k = map(int, (a, b, c))
        by_add = str(k + j - i)
        guesses = {by_add: f"add {j-i}"}
        if i:
            guesses[fmt(F(k * j, i))] = f"multiply by {fmt(F(j,i))}"
        values = [f"{v} if you {p}" for v, p in guesses.items()]
        return Answer(
            "Possible results include "
            + listing(values)
            + ". Which relationship is intended?",
            "analogy",
            0.4,
        )
    candidates = defaultdict(list)
    for reverse in (False, True):
        source = (
            kb.query(object_=key(a), subject=key(b))
            if reverse
            else kb.query(key(a), object_=key(b))
        )
        for edge in source:
            targets = (
                kb.query(predicate=edge.predicate, object_=key(c))
                if reverse
                else kb.query(key(c), edge.predicate)
            )
            for target in targets:
                turn.charge()
                dest = target.subject if reverse else target.object
                if dest == key(c):
                    continue
                name = display(
                    dest,
                    edge.predicate
                    in {"capital_of", "located_in", "borders", "official_language"},
                )
                candidates[name].append((edge, target))
    if candidates:
        # Prefer narrow relations over incidental co-location, but retain
        # ambiguity among equally selective predicates.
        fanout = {}
        for pairs in candidates.values():
            for a, b in pairs:
                fanout.setdefault(a.predicate, set()).add(b.id)

        def rank(p):
            return (
                (
                    0
                    if p in ("capital_of", "born_in", "created_by")
                    else 2 if p in ("located_in", "related_to", "contains") else 1
                ),
                len(fanout[p]),
            )

        best = min(map(rank, fanout))
        candidates = {
            k: [(a, b) for a, b in pairs if rank(a.predicate) == best]
            for k, pairs in candidates.items()
            if any(rank(a.predicate) == best for a, b in pairs)
        }
        turn.event(
            "analogize",
            f"Matched {len(candidates)} graph projection(s) in both directions",
        )
        relation, example = next(iter(candidates.values()))[0]
        proof = tuple(
            f"{f.id} · {f.describe()} ({f.provenance})" for f in (relation, example)
        )
        text = listing(list(candidates)[:5])
        if len(candidates) == 1:
            return Answer(
                f"{text}. The shared relationship is “{example.predicate.replace('_',' ')}”.",
                "analogy",
                0.85,
                proof,
                text,
            )
        return Answer(
            f"Several graph matches fit, including {text}. Which property do you want to compare?",
            "analogy",
            0.5,
            proof,
        )
    if len(a) > 1 and a != b:
        word = None
        if b == a[::-1]:
            word, why = c[::-1], "reverse the letters"
        elif b.startswith(a):
            word, why = c + b[len(a) :], "add the same suffix"
        elif b.endswith(a):
            word, why = b[: -len(a)] + c, "add the same prefix"
        if word:
            return Answer(
                f"As a spelling pattern, {word} works if we {why}.",
                "analogy",
                0.55,
                (f"Matched a text transformation from {a} to {b}.",),
                word,
            )
    return Answer(
        f"I can't establish the relationship between {a} and {b}. Which property should I transfer to {c}?",
        "uncertain",
        0.2,
    )
