"""Small event graph for objects in a conversation.

An edge says where an object is, including who is currently carrying it.
It never implies ownership. A move changes one edge, leaving contained
objects attached. Replay deltas backwards for 'before', never old messages.
Queries and ambiguous references cannot mutate the graph by accident.
"""

from __future__ import annotations

import re
from copy import deepcopy
from .deliberation import Answer

ARTICLE = re.compile(r"^(?:an?|the|my|our|your|some) ")
PREP = r"inside of|inside|into|in|onto|on top of|on|at|underneath|under|behind|beside|next to|by|near|outside|to"
THING = r"[\w'-]+(?: [\w'-]+){0,5}?"
PERSON = r"[a-z][\w'-]{0,20}"
INANIMATE = {
    "it",
    "them",
    "they",
    "that",
    "this",
    "that one",
    "those",
    "those ones",
    "its",
}
ANIMATE = {"he", "she", "him", "her", "hers", "his"}
IGNORE = {
    "it",
    "that",
    "this",
    "every",
    "something",
    "we",
    "these",
    "there",
    "you",
    "they",
    "here",
    "a",
    "what",
    "how",
    "where",
    "when",
    "why",
    "who",
    "which",
    "i'm",
    "i've",
    "there's",
    "no",
    "someone",
    "someone's",
    "nobody",
    "everybody",
    "itself",
    "the",
}
NONPLACES = re.compile(
    r"\b(?:trouble|danger|charge|love|pain|debt|troubles|shock|a hurry|a mood|bad mood|fact|public|private|time|school today|surgery|progress|stock|mind|use|pieces|common|doubt|order to|agreement|trouble|touch|a panic|development|production|place of|line with|recovery|a meeting|a relationship|advance|a row|case of|a rush|the way|business|control|a loop|seconds?|minutes?|hours?|[ap]m)\b"
)
REL = {
    "to": "at",
    "into": "in",
    "inside": "in",
    "inside of": "in",
    "onto": "on",
    "on top of": "on",
    "next to": "beside",
    "underneath": "under",
}
NEAR = {"beside", "behind", "under", "near", "outside", "by"}
PRONOUNS = INANIMATE | ANIMATE
PLURAL_EXCEPTIONS = {
    "glass",
    "dress",
    "class",
    "bus",
    "canvas",
    "compass",
    "chess",
    "case",
    "lens",
    "watch",
    "grass",
    "thermos",
    "purse",
    "cactus",
    "atlas",
}
ADVERBS = {
    "upstairs",
    "downstairs",
    "here",
    "there",
    "home",
    "outside",
    "inside",
    "outdoors",
    "indoors",
    "abroad",
}


def norm(s):
    return ARTICLE.sub("", s.strip()).strip()


def join(xs):
    return " and ".join(xs) if len(xs) < 3 else ", ".join(xs[:-1]) + ", and " + xs[-1]


def capital(s):
    return s[:1].upper() + s[1:]


LANDMARKS = re.compile(
    r"\b(?:shelf|table|desk|bed|floor|bench|counter|roof|ledge|chair|rack|sofa|couch|balcony|mat|tray|wall|hook|board)$"
)
INDOORS = re.compile(
    r"\b(?:pocket|jar|house|apartment|office|hallway|room|hall|bathroom|kitchen|library|garden|yard|school|market|park|garage|drawer|car|cabinet|fridge|box|case|bag|van|backpack|cupboard|pantry|basement|drawer|locker|basket)$"
)


def direction(target):
    if LANDMARKS.search(target):
        return "on"
    return "in" if INDOORS.search(target) else "at"


class Clarify(Exception):
    pass


class Unknown(Exception):
    """This utterance belongs to another part of LIA."""


class Ledger:
    def __init__(self, base, turn):
        self.data = deepcopy(base)
        self.edge = self.data.setdefault("edge", {})
        self.history = self.data.setdefault("history", [])
        self.labels = self.data.setdefault("labels", {})
        self.actors = self.data.setdefault("actors", [])
        self.turn = turn
        self.facts = []
        self.question = False
        self.pending = None
        self.last_value = ""

    def label(self, key):
        return self.labels.get(key, key)

    def number(self, key):
        word = key.split()[-1]
        return (
            "are"
            if key not in self.actors
            and word.endswith("s")
            and word not in PLURAL_EXCEPTIONS
            and not word.endswith("ss")
            else "is"
        )

    def identify(self, raw, create=False, actor=False, allow_short=True):
        self.turn.charge()
        ref = norm(raw)
        if ref in {"other", "other one"}:
            group = self.data.get("choice", [])
            left = [x for x in group if x != self.data.get("focus")]
            if len(left) != 1:
                raise Clarify("Which other item do you mean?")
            return left[0]
        if ref in PRONOUNS:
            last = self.data.get("actor" if ref in ANIMATE or actor else "focus")
            if not last:
                raise Clarify(
                    "Which person do you mean?"
                    if actor or ref in ANIMATE
                    else "Which item do you mean?"
                )
            return last
        if (
            not ref
            or len(ref) > 56
            or re.search(
                r"\b(?:which|who|and|or|but|when|where|why|then|from|to|is|was|in|into|on|are|before|after|gave|if|will|can|did|not|never)\b",
                ref,
            )
        ):
            raise Unknown
        if actor and ref in IGNORE or ref in {"i", "me", "you", "us"}:
            raise Unknown
        if ref in self.labels:
            return ref
        matches = [
            name
            for name in self.labels
            if name.endswith(" " + ref) and (not actor or name in self.actors)
        ]
        if allow_short and matches and not raw.startswith(("a ", "an ")):
            if len(matches) == 1:
                return matches[0]
            self.pending = (raw, matches)
            raise Clarify(
                "Which one do you mean, "
                + " or ".join(map(self.label, matches[:5]))
                + "?"
            )
        if not create:
            raise Unknown
        if len(self.labels) >= 96:
            raise Clarify(
                "This chat is tracking too many objects. Start a fresh chat for a new scene."
            )
        if actor:
            label = ref.title()
            self.actors.append(ref)
        elif ref in ADVERBS or ref in {"school", "work", "town", "college"}:
            label = ref
        elif (
            not ARTICLE.match(raw)
            and ref not in PRONOUNS
            and ref.isalpha()
            and not INDOORS.search(ref)
            and not LANDMARKS.search(ref)
        ):
            label = ref.title()
        else:
            label = (
                "your " if raw.startswith(("my ", "our ", "your ")) else "the "
            ) + ref
        self.labels[ref] = label
        return ref

    def trace(self, who, graph):
        result = []
        seen = set()
        while who in graph:
            self.turn.charge()
            if who in seen:
                raise Clarify(
                    "That would put a container inside itself. Which location changed?"
                )
            seen.add(who)
            how, where = graph[who]
            result.append((who, how, where))
            if how in NEAR:
                break
            who = where
        return result

    def describe(self, path, old=False):
        if not path:
            return ""
        obj = path[0][0]
        verb = self.number(obj)
        if old:
            verb = {"is": "was", "are": "were"}[verb]
        phrase = f"{capital(self.label(obj))} {verb}"
        for index, (item, how, place) in enumerate(path[:12]):
            here = self.label(place)
            if index:
                if item in self.actors:
                    phrase += ", who " + ("was" if old else "is")
                else:
                    phrase += ","
            phrase += " " + (here if place in ADVERBS else how + " " + here)
        return phrase + "."

    def assign(self, obj, how, dest):
        how = direction(dest) if how == "to" else REL.get(how, how)
        if obj == dest:
            raise Clarify(
                "That would put an object inside itself. Which location changed?"
            )
        if obj not in self.edge and len(self.edge) >= 64:
            raise Clarify(
                "This chat is tracking 64 locations. Which item should we stop tracking?"
            )
        old = self.edge.get(obj)
        if old != (how, dest):
            updates = [(obj, old)]
            for k, (relation, anchor) in list(self.edge.items()):
                if anchor == obj and relation in NEAR:
                    updates.append((k, self.edge.pop(k)))
            self.edge[obj] = (how, dest)
            self.trace(obj, self.edge)
            self.history.append(updates)
            del self.history[:-64]
        if obj not in self.actors:
            self.data["focus"] = obj
        else:
            self.data["actor"] = obj
        self.data["recent"] = obj
        self.facts.append(self.describe([(obj, how, dest)]))

    def past(self, key):
        graph = self.edge.copy()
        path = self.trace(key, graph)
        for changes in reversed(self.history):
            for obj, old in changes:
                if old is None:
                    graph.pop(obj, None)
                else:
                    graph[obj] = old
            other = self.trace(key, graph)
            if path != other:
                # A missing outer edge is incomplete knowledge, not a move.
                # "Inside a case" is still true after learning where it sits.
                if not other or other != path[: len(other)]:
                    yield other
                path = other

    def locate(self, raw, when="", holder=False):
        key = self.identify(raw)
        path = self.trace(key, self.edge)
        if when:
            earlier = [p for p in self.past(key) if p]
            if holder:
                now = next((k for _, how, k in path if how == "with"), None)
                earlier = [
                    p for p in earlier if any(h == "with" and k != now for _, h, k in p)
                ]
            if not earlier:
                raise Clarify(
                    "I don't have an earlier location for "
                    + self.label(key)
                    + " in this chat."
                )
            path = earlier[-1 if when == "first" else 0]
        self.data["focus" if key not in self.actors else "actor"] = key
        self.data["recent"] = key
        if not path:
            raise Clarify(
                "You mentioned "
                + self.label(key)
                + ", but I don't have a current location for "
                + (
                    "them."
                    if key in self.actors or self.number(key) == "are"
                    else "it."
                )
            )
        self.question = True
        if holder:
            actor = next((k for _, how, k in path if how == "with"), None)
            if not actor:
                raise Clarify(
                    "I know a location for "
                    + self.label(key)
                    + ", but nobody was identified as carrying it."
                )
            self.last_value = self.label(actor)
            return (
                self.label(actor)
                + (" had " if when else " has ")
                + self.label(key)
                + "."
            )
        self.last_value = self.label(path[-1][-1])
        return self.describe(path, bool(when))

    def reverse(self, how, target, direct=False):
        dest = self.identify(target)
        if target in {"it", "that", "them", "there"} and dest in self.edge:
            # "The ring is in my bag. What's in it?" refers to the
            # mentioned container when the current focus is a leaf.
            if not any(where == dest for _, where in self.edge.values()):
                dest = self.edge[dest][1]
        how = REL.get(how, how)
        matches = []
        for item in self.edge:
            path = self.trace(item, self.edge)
            for i, (_, relation, parent) in enumerate(path):
                if direct and i:
                    break
                if parent == dest and (
                    relation == how or how == "in" and relation == "at"
                ):
                    matches.append(item)
                    break
        if not matches:
            raise Clarify(
                f"Nothing else was recorded {how} {self.label(dest)} in this chat."
            )
        self.data["focus"] = matches[0]
        self.question = True
        self.last_value = join([self.label(k) for k in matches])
        return (
            capital(self.last_value)
            + (
                " is"
                if len(matches) == 1 and self.number(matches[0]) == "is"
                else " are"
            )
            + " "
            + how
            + " "
            + self.label(dest)
            + "."
        )

    def ask(self, q):
        q = re.sub(r"^(?:and|so|also|then|now|wait)[, ]+", "", q).strip()
        if (
            q in {"show all locations", "where is everything", "list the locations"}
            and self.edge
        ):
            self.question = True
            return "\n".join(
                "- " + self.describe([(k, h, t)]) for k, (h, t) in self.edge.items()
            )
        if m := re.fullmatch(
            rf"where (?:is|are|was|were|did (?:i|we|[\w-]+) (?:put|leave|move|place|hide)|can i find) ({THING})(?: (now|at first|initially|originally|before(?: that| the move)?|earlier|last|right now|then))?",
            q,
        ):
            when = (
                "first"
                if m[2] in ("originally", "initially", "at first")
                else (
                    "previous"
                    if q.startswith(("where was ", "where were "))
                    or m[2] in ("earlier", "before", "before that", "before the move")
                    else ""
                )
            )
            return self.locate(m[1], when)
        if m := re.fullmatch(
            rf"who (?:has|had|is carrying|was carrying|is holding|was holding|got) ({THING})(?: (now|first|originally|earlier|before(?: [\w-]+)?))?",
            q,
        ):
            return self.locate(
                m[1],
                (
                    "first"
                    if m[2] in ("first", "originally")
                    else (
                        "previous"
                        if q.startswith(("who had", "who was"))
                        or (m[2] or "").startswith("before")
                        else ""
                    )
                ),
                True,
            )
        if m := re.fullmatch(
            rf"(?:what|who) (?:is|are|was|were|did i put) (?:(directly) )?({PREP}) ({THING})(?: now)?",
            q,
        ):
            return self.reverse(m[2], m[3], bool(m[1]))
        if m := re.fullmatch(
            rf"what (?:does|did) ({PERSON}) (?:have|carry|hold)(?: now)?", q
        ):
            return self.reverse("with", m[1], False)
        if m := re.fullmatch(
            rf"(?:is|are) ({THING}) (still )?({PREP}) ({THING})(?: now)?", q
        ):
            key = self.identify(m[1])
            target = self.identify(m[4])
            path = self.trace(key, self.edge)
            if not path:
                raise Unknown
            prep = REL.get(m[3], m[3])
            if any(
                k == target and (how == prep or prep == "in" and how == "at")
                for _, how, k in path
            ):
                prefix = "Yes. "
            elif any(
                any(k == target and how == prep for _, how, k in old)
                for old in self.past(key)
            ):
                prefix = "That was an earlier location. "
            else:
                prefix = "I can't confirm that. "
            self.question = True
            return prefix + self.describe(path)
        if m := re.fullmatch(rf"(?:and|how about|what about) ({THING})(?: now)?", q):
            return self.locate(m[1])
        if q in (
            "where was it before that",
            "before that",
            "and before that",
            "where was it before",
            "where was that",
        ):
            return self.locate("it", "previous")
        raise Unknown

    def move(self, q):
        correction = re.match(r"^(?:actually|sorry|no|i meant|correction|now)[,: ]+", q)
        if correction:
            q = q[correction.end() :]
        if (
            correction
            and self.data.get("focus")
            and (m := re.fullmatch(rf"({PREP}) ({THING})", q))
        ):
            q = "it is " + q
        if self.data.get("focus") and (
            m := re.fullmatch(rf"move ({THING}) ({PREP}) ({THING})", q)
        ):
            q = "i moved " + m[1] + " " + m[2] + " " + m[3]
        if m := re.fullmatch(
            rf"(?:({PERSON}) (?:just |then )?)?(?:put|puts|tucked|moved|moves|placed|places|left|carried|carries|took|hid|dropped|set) ({THING}) ({PREP}) ({THING})",
            q,
        ):
            who, item, how, place = m.groups()
            if (
                not who
                or who != "i"
                and who in IGNORE
                or NONPLACES.search(place)
                or re.match(
                    r"(?:my |the )?(?:job|team|meeting|school|work|company|class)$",
                    item,
                )
            ):
                raise Unknown
            obj = self.identify(item, True)
            dest = self.identify(place, True)
            if who not in ("i", "we"):
                person = self.identify(who, True, True)
                self.data["actor"] = person
            self.assign(obj, how, dest)
            return
        if m := re.fullmatch(
            rf"({THING}) (?:is|are|was|were|sits?|rests?|stays?|lies?|stood|hangs?) (?:now |still )?({PREP}) ({THING})",
            q,
        ):
            subject, how, place = m.groups()
            if (
                NONPLACES.search(place)
                or (" of " in subject and not subject.startswith(("my ", "our ")))
                or norm(subject) in IGNORE - PRONOUNS
                or subject.startswith(
                    (
                        "what ",
                        "where ",
                        "who ",
                        "why ",
                        "is ",
                        "a type ",
                        "there ",
                        "i ",
                        "how ",
                    )
                )
            ):
                raise Unknown
            actor = (
                not ARTICLE.match(subject)
                and subject not in INANIMATE
                and " " not in subject
            )
            if actor and (
                how not in {"at", "in"}
                or not ARTICLE.match(place)
                and place not in {"work", "school", "home", "college"}
                and subject not in self.actors
            ):
                raise Unknown
            obj = self.identify(subject, True, actor)
            dest = self.identify(place, True)
            self.assign(obj, how, dest)
            return
        if m := re.fullmatch(
            rf"({THING}) (?:is|are|went|stayed) (upstairs|downstairs|outdoors|indoors|outside|inside|home)",
            q,
        ):
            obj = self.identify(
                m[1], True, not ARTICLE.match(m[1]) and m[1] not in INANIMATE
            )
            self.assign(obj, "at", self.identify(m[2], True))
            return
        if m := re.fullmatch(
            rf"({PERSON}) (?:went|walked|ran|travelled|traveled|moved|drove|returned|goes|journeyed|headed|flew) (?:back )?(?:to|into) ({THING})",
            q,
        ):
            who = self.identify(m[1], True, True)
            self.assign(who, "at", self.identify(m[2], True))
            return
        if m := re.fullmatch(
            rf"({PERSON}) (?:has|took|grabbed|got|picked up|picks up|is carrying|is holding|held|carries|holds) ({THING})",
            q,
        ):
            if (
                not ARTICLE.match(m[2])
                and m[2] not in INANIMATE
                and norm(m[2]) not in self.labels
            ):
                raise Unknown
            if re.search(
                r"\b(?:more|less|than|fewer|many|some|number|lot|couple|problem|question|cold|fever|headache|feeling|meeting|appointment)\b|\d",
                m[2],
            ):
                raise Unknown
            person = self.identify(m[1], True, True)
            self.data["actor"] = person
            self.assign(self.identify(m[2], True), "with", person)
            return
        if m := re.fullmatch(
            rf"({PERSON}) (?:gave|gives|handed|passed|sent) ({THING}) to ({PERSON})", q
        ):
            person, item, target = m.groups()
        elif m := re.fullmatch(
            rf"({PERSON}) (?:gave|gives|handed|passed|sent) ({PERSON}) ({THING})", q
        ):
            person, target, item = m.groups()
        elif m := re.fullmatch(rf"({PERSON}) (?:dropped|left|put down) ({THING})", q):
            who = self.identify(m[1], actor=True)
            what = self.identify(m[2])
            if self.edge.get(what) != ("with", who) or who not in self.edge:
                raise Clarify(
                    "Where was it left? I need the person's location or the new place."
                )
            self.assign(what, *self.edge[who])
            return
        else:
            raise Unknown
        if re.search(
            r"\d|\b(?:some|a few|one|two|three|four|five|six|seven|eight|nine|ten)\b",
            item,
        ):
            raise Unknown
        holder = self.identify(person, True, True)
        recipient = self.identify(target, True, True)
        key = self.identify(item, True)
        self.data["actor"] = recipient
        if key not in self.edge:
            self.assign(key, "with", holder)
        elif self.edge[key][0] == "with" and self.edge[key][1] != holder:
            raise Clarify(
                "I had "
                + self.label(key)
                + " with "
                + self.label(self.edge[key][1])
                + ". Who handed it over?"
            )
        self.assign(key, "with", recipient)


def resolve_choice(q, base):
    pending = base.get("pending")
    if not pending or len(q) > 60:
        return
    phrase, names, query = pending
    pick = norm(q).removesuffix(" one")
    if pick in ("first", "1", "1st", "former", "second", "2", "2nd", "latter", "last"):
        index = {
            "first": 0,
            "1": 0,
            "1st": 0,
            "former": 0,
            "second": 1,
            "2": 1,
            "2nd": 1,
        }.get(pick, -1)
        item = names[index]
    else:
        matches = [name for name in names if pick == name or pick in name.split()]
        if len(matches) != 1:
            return
        item = matches[0]
    return (
        re.sub(
            r"(?<!\w)" + re.escape(phrase) + r"(?!\w)",
            lambda m: "the " + item,
            query,
            count=1,
        ),
        names,
    )


def scene(q, context, state, turn):
    """Only store a batch if every clause belongs to this scene and all edges validate."""
    if len(q) > 1600:
        return
    base = context.get("scene_memory", {})
    if base:
        q = re.sub(
            r"^(?:in )?(?:which|what) (?:room|location|place|building|city) (is|was|are|were) (.+?) in(?: (now|originally|at first))?$",
            lambda m: "where " + m[1] + " " + m[2] + (" " + m[3] if m[3] else ""),
            q,
        )
    if re.search(r"\b(?:\d{1,2}(?::\d\d)? ?[ap]m|\d{1,2}:\d\d|noon|midnight)\b", q):
        return
    if (
        context.get("last_intent") in ("memory_query", "scene_update")
        and context.get("reasoning_state", {}).get("scene")
        and base.get("focus")
    ):
        if m := re.fullmatch(
            r"(?:no|sorry|actually|i meant)[, ]+((?:the |my |our )[\w -]{1,48})", q
        ):
            q = "i moved it to " + m[1]
    if not base and not re.search(
        r"\b(?:in|inside|on|under|at|with|beside|has|holds|holding|carries|picked|grabbed|went|to|upstairs|downstairs|handed|gave|hides?|behind|by|outside|near|into|off|onto|home)\b",
        q,
    ):
        return
    hypothetical = re.fullmatch(
        r"(?:what if|imagine|suppose|if) (.+?)[:,.?!]+ (where|who|what) (?:would|will) (.+?) be(?: then)?",
        q,
    )
    if hypothetical:
        event = (
            hypothetical[1]
            .replace("i move ", "i moved ")
            .replace("i place ", "i placed ")
        )
        q = event + ". " + hypothetical[2] + " is " + hypothetical[3]
    if re.search(
        r"\b(?:if|imagine|suppose|pretend|maybe|probably|either|not|never|possibly|unless|should|might|would|could)\b",
        q,
    ):
        return
    q = re.sub(r"\b(where|what|who|it)'s\b", r"\1 is", q)
    resolved = (
        resolve_choice(q, base)
        if context.get("last_intent") == "scene_clarify"
        else None
    )
    if resolved:
        q, group = resolved
    parts = re.split(
        r"\s*(?:[.?!;]+|,? (?:and then|then) |,? and (?=(?:my |the |our |[a-z]+ (?:went|took|puts?|is|are|moved|walked|gave|had|has|picked|got|left|carried|handed))))\s*",
        q,
    )
    parts = [
        re.sub(r"^(?:and then|then|next|after that)[ ,]+", "", part)
        for part in parts
        if part
    ]
    if (
        len(parts) == 1
        and not base
        and re.match(r"^(?:where|what|how|who|is |are )", q)
    ):
        return
    if not parts or len(parts) > 16:
        return
    world = Ledger(base, turn)
    world.data.pop("pending", None)
    if resolved:
        world.data["choice"] = group
    replies = []
    for part in parts:
        try:
            if re.match(
                r"^(?:where|what|who|how about|and|is |are |before |list the|show all)",
                part,
            ):
                replies.append(world.ask(part))
            else:
                world.move(part)
        except Unknown:
            if world.facts and len(parts) > 1:
                return Answer(
                    "I could only place part of that scene. Could you split the movements into separate sentences? I kept the old locations.",
                    "scene_clarify",
                    0.25,
                )
            return
        except Clarify as exc:
            if world.pending and len(parts) == 1 and not hypothetical:
                context["scene_memory"] = {**base, "pending": (*world.pending, q)}
            return Answer(str(exc), "scene_clarify", 0.3)
    if not world.facts and not replies:
        return
    if len(repr(world.data)) > 24000:
        return Answer(
            "That scene exceeds the space available in this chat. Start a new scene in a fresh chat.",
            "scene_clarify",
            0.25,
        )
    if not hypothetical:
        state["scene"] = True
        context["scene_memory"] = world.data
    turn.event(
        "context",
        f"{len(world.edge)} recorded locations, {len(world.facts)} changes in this turn",
    )
    proof = tuple(world.facts[-8:])
    if not proof and replies:
        proof = ("I followed the location links given in this chat.",)
    text = "\n".join(replies) if replies else " ".join(world.facts[-4:])
    if hypothetical:
        text = "In that scenario, " + text[:1].lower() + text[1:]
        text += " The recorded locations are unchanged."
    return Answer(
        text,
        "memory_query" if replies else "scene_update",
        0.93,
        proof,
        world.last_value,
    )
