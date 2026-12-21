"""Resolve a revision against a recent profile slot, always scoped to this chat."""

import re
from .dialogue import profile_note
from .deliberation import Answer


def revise_profile(message, context, memory):
    if len(message) > 240 or "\n" in message:
        return
    text = message.strip().replace("’", "'").rstrip("!.?")
    q = text.lower()
    field = context.get("last_note") or ""
    notes = context.get("notes", {})
    slot = r"my (?:name|city|hobby|favou?rite [\w -]{1,25}|preferred [\w -]{1,25})"
    prompt = None
    if m := re.fullmatch(
        rf"(?:what(?:'s| is| was)|remind me (?:of|about)|do you recall) ({slot}) (?:again|from earlier|from before)",
        q,
    ):
        prompt = "What is " + m[1] + "?"
    elif m := re.fullmatch(
        rf"(?:what|which) (?:did i (?:say|tell you|mention|tell you that)|do you remember) ({slot}) (?:was|is)",
        q,
    ):
        prompt = "What is " + m[1] + "?"
    elif q in (
        "where do i live",
        "which city do i live in",
        "what city do i live in",
        "what is my home city",
        "what town do i live in",
        "which city did i tell you about",
        "where did i say i live",
    ):
        prompt = "What is my city?"
    elif m := re.fullmatch(
        r"what (?:was|is) my (?:original|first|previous) (?:choice|preference|answer|pick)",
        q,
    ):
        original = context.get("frames", {}).get("first_notes", {}).get(field)
        if original and field in notes and "previous" not in q:
            return Answer(f"Your first choice was {original}.", "memory_query", 0.96)
    elif not message.strip().endswith("?"):
        if m := re.fullmatch(
            r"(?:(?:actually|correction|now)[, ]+)?i (?:now )?live in ([\w'-]+(?: [\w'-]+){0,3})",
            text,
            re.I,
        ):
            city = m[1]
            if re.search(
                r"\b(?:a|the|my|our|an|near|for|with|on|at|between|and|or|not|now|fear|hope|peace|pain|poverty|denial)\b",
                city,
                re.I,
            ):
                return
            prompt = "My city is " + city
        elif m := re.fullmatch(
            rf"(?:(?:i(?:'ve| have)? changed my mind|change of plan|actually|correction|on second thought|no|i meant)[, .:]+)({slot}) (?:is|should be) (?:now )?([\w '-]{{1,65}}?)(?: now| instead)?",
            text,
            re.I,
        ):
            prompt = m[1] + " is " + m[2]
        elif (
            field in notes
            and context.get("last_intent") in ("teach_fact", "memory_query")
            and (
                m := re.fullmatch(
                    r"(?:(?:sorry|no|oops|actually)[, ]+)?(?:i meant|make (?:it|that)|change it to) ([\w'-]+(?: [\w'-]+){0,3})",
                    text,
                    re.I,
                )
            )
        ):
            if not re.match(
                r"^my (?:city|name|favou?rite |preferred )", field
            ) or re.search(
                r"\b(?:what|why|which|a|the|not|it|that|was|your)\b|\d", m[1], re.I
            ):
                return
            if (
                context.get("last_intent") == "memory_query"
                and notes[field].lower() not in context.get("last_reply", "").lower()
            ):
                return
            prompt = field + " is " + m[1]
    if prompt:
        result = profile_note(prompt, memory, context)
        if result:
            return Answer(
                result[0],
                result[1],
                0.92,
                ("Used the profile field from this conversation.",),
            )
