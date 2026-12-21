"""Use exact subject, relation, sense and language rather than isolated keywords."""

from __future__ import annotations

import math
import re
from .deliberation import Answer
from .language import normalize

# Each pattern must cover a full request. Match the user's subject verbatim,
# before the legacy typo corrector changes an unfamiliar name or word.
LEX = {
    "definition": r"(?:what (?:does|do) (?:the word |the phrase )?(.+?) mean|(?:what(?:'s| is) (?:the )?meaning of|meaning of|define|definition of|explain the (?:word|term)|what is the definition of) (.+))",
    "usage": r"(?:use (.+?) in (?:a |an example )?sentence|(?:give me |show me |what's )?(?:an? )?(?:example (?:of |using |with )|sentence (?:using |with |for ))(.+?)(?: in a sentence)?)",
    "synonym": r"(?:(?:list |give me |show me |suggest |what(?:'s| are| is) )?(?:(?:a|some|another|the) )?(?:synonyms?|another word|other words?|word|similar words?) (?:for|of|to) |what means the same as )(.+)",
    "antonym": r"(?:(?:list |give me |show me |what(?:'s| are| is) )?(?:an? |the |some )?(?:antonyms?|opposite) (?:for|of) )(.+)",
    "category": r"(?:what (?:kind|type|sort) of (?:thing|animal|plant|object|food|word|tool|vehicle|place) is |(?:what's |what is )?(?:a |the )?(?:broader term|hypernym) (?:for|of) )(.+)",
    "subtype": r"(?:what (?:types|kinds) of (.+?) are there|(?:list |name |give me |what are )?(?:some |the )?(?:types|kinds|hyponyms|subtypes) of (.+))",
    "part": r"(?:(?:list |name |what are )?(?:the )?(?:parts|components) of (.+)|what (?:parts|components) (?:does|do) (.+?) have)",
    "part_of": r"what (?:is|are) (.+?) (?:a )?part of",
    "member": r"(?:(?:who|what) (?:is|are) (?:a |the )?)?members? of (.+)",
    "member_of": r"what (?:is|are) (.+?) (?:a )?member of",
    "material": r"what (?:is|are) (.+?) made (?:of|from)",
    "substance_of": r"what (?:is|can be) made (?:of|from) (.+)",
    "related_form": r"(?:what are |list )?(?:the )?(?:related forms|derivations|derived words) (?:for|of|from) (.+)",
    "similar": r"(?:(?:what|which) (?:adjectives|words) are |give me )?similar (?:adjectives )?(?:for|to) (.+)",
    "entailment": r"(?:what does (.+?) entail|(?:verb )?entailments? (?:for|of) (.+))",
    "cause": r"(?:verb )?causatives? (?:for|of) (.+)",
    "syllables": r"(?:(?:count(?: the)?|number of|how many) syllables (?:are there |are )?(?:in|for) (.+)|how many syllables (?:does|do) (.+?) have)",
    "pronunciation": r"(?:(?:how (?:do (?:you|i)|to|can i) |can you )?pronounce |(?:show me |what(?:'s| is) )?(?:the )?(?:ipa|pronunciation|phonemes) (?:for|of) )(.+)",
    "stress": r"(?:(?:where(?:'s| is) |what(?:'s| is) )?(?:the )?(?:word |primary )?stress (?:in|on|for) |which syllable is stressed in )(.+)",
    "rhyme": r"(?:(?:give me |find |list |show me |suggest |what are )?(?:some |a )?(?:words (?:that |which )?)?rhymes? (?:for|with) |what (?:words )?rhymes? with |what can i rhyme with )(.+)",
}
GEO = {
    "timezone": r"(?:what (?:time ?zone|tz) is (.+?) in|(?:what(?:'s| is) )?(?:the )?(?:time ?zone|tz) (?:for|of|in) (.+))",
    "coordinates": r"(?:(?:find |what(?:'s| are| is) |show me |give me )?(?:the )?(?:coordinates|latitude(?: and longitude)?|longitude) (?:of|for|in) )(.+)",
    "location": r"(?:(?:where(?:'s| is)|locate|find the location of) (.+?)(?: located)?|(?:what|which) country is (.+?) in)",
    "population": r"(?:(?:(?:what(?:'s| is) )?(?:the )?population (?:of|in|for)|how many people live in) (.+)|what(?:'s| is) (.+?)'s population)",
}
FOLLOW = {
    "usage": r"(?:(?:give|show) me )?(?:an? )?(?:example(?: sentence)?|sentence|use it in a sentence|use that in a sentence)",
    "synonym": r"(?:its |a |any )?(?:synonyms?|another word for (?:that|it))",
    "antonym": r"(?:its |the |an? |any )?(?:antonyms?|opposite)",
    "pronunciation": r"(?:say it|pronounce (?:that|it)|how (?:do i|do you|to) (?:say|pronounce) (?:that|it)|pronunciation)",
    "stress": r"(?:where(?:'s| is) (?:the )?)?(?:primary )?stress(?: in it)?",
    "syllables": r"(?:how many )?syllables(?: does it have| in (?:that|it))?",
    "rhyme": r"(?:what )?rhymes?(?: with (?:that|it))?",
    "population": r"(?:(?:what(?:'s| is) )?(?:its|the) )?population|how many people live there",
    "timezone": r"(?:(?:what(?:'s| is) )?(?:its |the )?)?time ?zone(?: there)?|what time ?zone is it in",
    "coordinates": r"(?:(?:what are )?(?:its|the) )?coordinates",
}
LOC_ALIASES = {
    "usa": "us",
    "u.s.": "us",
    "america": "us",
    "united states of america": "us",
    "uk": "gb",
    "england": "gb",
    "the uk": "gb",
    "the us": "us",
    "czechia": "cz",
    "slovak republic": "sk",
}
ROLE = {"adj": "adjective", "adv": "adverb", "n": "noun", "v": "verb"}
POS = r"noun|verb|adjective|adverb|adj|adv"
PRONOUNS = frozenset(
    "it its she he her him them you us they me i this those these that we there here yours my our mine".split()
)
IPA = dict(
    zip(
        "AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH".split(),
        "ɑ æ ʌ ɔ aʊ aɪ b tʃ d ð ɛ ɝ eɪ f ɡ h ɪ i dʒ k l m n ŋ oʊ ɔɪ p ɹ s ʃ t θ ʊ u v w j z ʒ".split(),
    )
)


def ipa(phones):
    """Broad US IPA, omitting syllable boundaries and stress markers."""
    return "".join(
        {"AH0": "ə", "ER0": "ɚ"}.get(p, IPA[p.rstrip("012")]) for p in phones
    )


def key(phrase):
    return normalize(phrase).strip(" .?!'\"‘’“”`")


def match_request(q, patterns):
    for intent, pattern in patterns.items():
        m = re.fullmatch(pattern, q)
        if m:
            return intent, key(next(x for x in m.groups() if x))
    return None, ""


def as_answer(rows, turn, state, term, intent, *, text=None, mode=None):
    rows = rows[:6]
    turn.charge(len(rows))
    turn.references.extend(r.id for r in rows)
    first = rows[0]
    state["reference"] = {"term": term, "intent": intent, "id": first.id}
    turn.event("lookup", f"{intent.replace('_',' ').title()} · {first.source}")
    if not text:
        if intent == "pronunciation":
            text = "\n".join(
                f"{term} — /{ipa(r.tag)}/ (US). {' '.join(r.tag)}" for r in rows
            )
        elif intent in (
            "synonym",
            "antonym",
            "rhyme",
            "related_form",
            "stress",
            "syllables",
            "usage",
        ):
            text = "\n".join(r.text for r in rows)
        else:
            text = "\n\n".join(r.text for r in rows)
    return Answer(
        text,
        mode or intent,
        0.89,
        (
            f"Source · {first.source}",
            f"Exact {intent.replace('_',' ')} lookup for {term}.",
        ),
    )


def word_records(lib, term, intent, role="", hint=""):
    rows = list(lib.lookup(term, intent))
    if not rows and term.endswith("s"):
        for stem in [
            term[:-1],
            term[:-2] if term.endswith("es") else "",
            term[:-3] + "y" if term.endswith("ies") else "",
        ]:
            if stem and (rows := list(lib.lookup(stem, intent))):
                break
    if role:
        rows = [r for r in rows if r.tag[0] == role]
    if hint:
        words = set(re.findall(r"\w+", hint)) - {
            "the",
            "a",
            "for",
            "and",
            "is",
            "as",
            "of",
            "an",
        }
        clues = {}
        for record in lib.lookup(term, book="words"):
            clue = normalize(record.text.partition(" — ")[2] + " " + record.domain)
            clues.setdefault(tuple(record.tag), set()).update(re.findall(r"\w+", clue))

        def score(r):
            terms = clues.get(tuple(r.tag), set())
            return 3 * len(words & terms) + sum(
                any(t.startswith(w) for t in terms) for w in words if len(w) > 3
            )

        rows.sort(key=score, reverse=True)
        if rows and score(rows[0]) == 0:
            return []
    return rows


def locations(lib, subject, intent):
    city, _, country = subject.partition(",")
    country = key(country)
    country = LOC_ALIASES.get(country, country)
    city = key(city)
    if city in PRONOUNS or re.match(r"^(?:our|your|my|a|an|the|his|her|their) ", city):
        return []
    return [
        r
        for r in lib.lookup(city, intent)
        if not country or country in (normalize(r.tag[1]), r.tag[2].lower())
    ]


def city_distance(q, state, turn):
    m = re.fullmatch(
        r"(?:how far is (.+?) from (.+?)|(?:what(?:'s| is) (?:the )?)?(?:straight.line |air |great.circle )?distance (?:from (.+?) to (.+?)|between (.+?) and (.+?)))(?: in (miles|km|kilometers))?",
        q,
    )
    if not m:
        return
    places = [
        locations(turn.library, key(name), "coordinates")
        for name in m.groups()[:6]
        if name
    ]
    if not all(places):
        return
    first, second = [p[0] for p in places]
    if first.id == second.id:
        return
    a, b, c, d = map(math.radians, first.tag[3:5] + second.tag[3:5])
    h = (
        math.sin((a - c) / 2) ** 2
        + math.cos(a) * math.cos(c) * math.sin((b - d) / 2) ** 2
    )
    distance = 2 * 6371.0088 * math.asin(math.sqrt(min(1, h)))
    unit = "miles" if m[7] == "miles" else "km"
    if unit == "miles":
        distance /= 1.609344
    places = ["%s, %s" % (r.tag[0], r.tag[1]) for r in [first, second]]
    label = f"The straight-line distance from {places[0]} to {places[1]} is about {distance:,.1f} {unit}."
    label += " This uses the listed coordinates and a spherical Earth."
    return as_answer(
        [first, second],
        turn,
        state,
        key(first.tag[0]),
        "coordinates",
        text=label,
        mode="distance",
    )


def query(raw, prior, state, turn, *, fallback=False):
    """Defer to the conversational and task grammars unless this is a lookup."""
    lib = turn.library
    if not lib or not lib.total or len(raw) > 320 or "\n" in raw:
        return
    q = key(raw)
    q = re.sub(
        r"^(?:(?:hey|lia|yo|please|btw|can you|could you|would you|can u|tell me|do you know|ok|and|so)[, ]+){1,6}",
        "",
        q,
    )
    q = re.sub(r"[, ]+(?:please|pls|lia|thanks)$", "", q)
    q = re.sub(
        r"^(?:any |some )?words (?:that |which )?rhyme with ", "what rhymes with ", q
    )
    q = re.sub(r"^what do (?:people|you) mean by ", "define ", q)
    prev = prior.get("reference", {})
    old = lib.get(prev["id"]) if prev and not fallback else None
    if old:
        q = re.sub(r"^(?:what about|how about|now) ", "", q)
        if re.fullmatch(
            r"(?:give me )?(?:the |an? )?(?:other|second|another|different|next) (?:sense|meaning|definition|one)|what else does (?:that|it) mean",
            q,
        ) and old.id.startswith("ref:words:"):
            rows = list(lib.lookup(old.key, "definition"))
            if rows:
                n = next((i + 1 for i, r in enumerate(rows) if r.tag == old.tag), 1)
                if n < len(rows):
                    return as_answer([rows[n]], turn, state, old.key, "definition")
                state["reference"] = prev
                return Answer(
                    f"I don't have another sense of “{old.key}” in this dictionary.",
                    "clarify",
                    0.4,
                )
        if m := re.fullmatch(
            r"(?:i meant |i mean |as in |the )(?:the )?([\w -]+?)(?: one| meaning| sense)?",
            q,
        ):
            if old.id.startswith("ref:words:"):
                rows = word_records(lib, old.key, "definition", hint=m[1])
                if rows:
                    return as_answer(rows[:1], turn, state, old.key, "definition")
        for intent, pattern in FOLLOW.items():
            if not re.fullmatch(pattern, q):
                continue
            if (intent in GEO) != old.id.startswith("ref:places:"):
                continue
            rows = list(lib.lookup(old.key, intent))
            if intent in GEO:
                rows = [r for r in rows if r.tag[-1] == old.tag[-1]]
            if old.id.startswith("ref:words:") and intent in (
                "synonym",
                "antonym",
                "usage",
            ):
                rows = [r for r in rows if r.tag == old.tag]
                if not rows and intent == "synonym":
                    alternatives = [
                        r for r in lib.lookup(old.key, "subtype") if r.tag == old.tag
                    ]
                    if alternatives:
                        return as_answer(
                            alternatives,
                            turn,
                            state,
                            old.key,
                            "subtype",
                            text="I have more specific terms for this sense. "
                            + alternatives[0].text,
                        )
            if rows:
                return as_answer(rows[:2], turn, state, old.key, intent)
            state["reference"] = prev
            return Answer(
                f"I don't have a matching {intent} for that sense of “{old.key}”.",
                "clarify",
                0.35,
            )
        if old.intent == "translation" and re.fullmatch(r"in [a-z -]{2,36}", q):
            q = f"translate {old.key} " + q
        if old.id.startswith("ref:places:") and re.fullmatch(
            r"(?:in |the one in )[a-z .'-]{2,45}", q
        ):
            rows = locations(lib, old.key + ", " + q.split("in ", 1)[1], old.intent)
            if rows:
                return as_answer(rows[:1], turn, state, old.key, old.intent)
    if not fallback:
        if m := re.fullmatch(
            r"(?:how (?:to|do you|do i|can i|would you) say |translate |what(?:'s| is) )(.+?) (?:in|into|to) ([a-z -]{2,38})",
            q,
        ):
            name = key(m[1])
            rows = [
                r
                for r in lib.lookup(name, "translation")
                if m[2] in (normalize(r.tag[0]), r.tag[1])
            ]
            if rows:
                return as_answer(rows[:1], turn, state, name, "translation")
        if answer := city_distance(q, state, turn):
            return answer
        intent, term = match_request(q, GEO)
        if intent:
            rows = locations(lib, term, intent)
            if not rows and intent == "location" and re.fullmatch(r"[a-z]{6,24}", term):
                # Correct a single voiced/unvoiced consonant only if a unique
                # candidate exists. Keep the guess visible and carry its ID.
                candidates = {}
                pairs = dict(zip("tdpbkgvfzs", "dtbpgkfvsz"))
                for i, char in enumerate(term):
                    if char in pairs:
                        guess = term[:i] + pairs[char] + term[i + 1 :]
                        hits = locations(lib, guess, intent)
                        if len(hits) == 1:
                            candidates[guess] = hits[0]
                if len(candidates) == 1:
                    item = next(iter(candidates.values()))
                    return as_answer(
                        [item],
                        turn,
                        state,
                        item.key,
                        intent,
                        text=f"Did you mean {item.tag[0]}? " + item.text,
                    )
            if rows:
                if len(rows) > 1 and intent == "location":
                    rest = ", ".join(dict.fromkeys(r.tag[1] for r in rows[1:5]))
                    text = (
                        rows[0].text
                        + f" I also found places with this name in {rest}. Which country did you mean?"
                    )
                    return as_answer(
                        rows[:5], turn, state, rows[0].key, intent, text=text
                    )
                return as_answer(rows[:1], turn, state, rows[0].key, intent)
    if fallback:
        m = re.fullmatch(
            r"(?:what(?:'s| is| are)|explain|tell me about|what can you tell me about) (?:an? |the )?([\w' -]{2,80})",
            q,
        )
        if not m:
            return
        intent, term = "definition", key(m[1])
    else:
        q = re.sub(
            r"^what does (.+?) mean (as (?:an? )?(?:noun|adjective|adverb|verb)|as in .+|in the context of .+)$",
            r"define \1 \2",
            q,
        )
        intent, term = match_request(q, LEX)
        if not intent:
            return
    role = hint = ""
    if m := re.fullmatch(r"(.+?) (?:as|used as) (?:an? )?(" + POS + r")", term):
        term, role = key(m[1]), ROLE.get(m[2], m[2])
    elif m := re.fullmatch(
        r"(.+?) (?:as in|in the context of|in terms of|in the sense of) (.+)", term
    ):
        term, hint = key(m[1]), m[2]
    if term in PRONOUNS or len(term) > 98:
        return
    term = re.sub(r"^(?:an?|the) ", "", term)
    if not term or re.search(r"^(?:you|your|my|our|they|he|she|i|we|us) ", term):
        return
    rows = word_records(lib, term, intent, role, hint)
    if not rows and intent == "material":
        parts = word_records(lib, term, "part")
        if parts:
            text = (
                "I found the parts but can't verify all the materials. " + parts[0].text
            )
            return as_answer(parts[:1], turn, state, term, "part", text=text)
    if not rows:
        return
    if intent == "definition" and fallback and rows[0].domain == "noun.person":
        return
    limit = (
        2
        if not hint
        and (
            intent in ("syllables", "pronunciation", "stress")
            or intent == "definition"
            and not fallback
        )
        else 1
    )
    return as_answer(rows[:limit], turn, state, term, intent)
