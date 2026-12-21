"""Resolve a person's name, relationship and preferences within one conversation.

Names are labels, never evidence of gender. Every property needs an explicit
subject. No statements from here become global definitions or KB triples.
"""

from __future__ import annotations

from copy import deepcopy
import re
from .deliberation import Answer
from .scene_memory import capital, join

PERSON = r"[a-zà-ž][\w'-]{0,30}"
ROLE = r"(?:(?:older|younger|oldest|youngest|little|big|best|good|new|close|only|old|first|second|pet|other) )?(?:friend|buddy|colleague|coworker|roommate|flatmate|boss|coach|teacher|neighbor|neighbour|partner|girlfriend|boyfriend|wife|husband|fiancee?|brother|sister|dad|father|mother|mom|mum|aunt|uncle|cousin|niece|nephew|son|daughter|grandma|grandmother|grandpa|grandfather|dog|cat|kitten|puppy|puppies|pet|bunny|rabbit|bird|parrot|horse|rat|hamster|guinea pig|fish|turtle)"
WHO = rf"(?:(?:my|our) {ROLE}|{PERSON})"
SUBJECTS = {"she", "they", "he", "her", "them", "him", "his", "their", "it", "its"}
BLOCKED = set(
    "itself you my i i'm we've us me our myself when where your every some all each no their whoever whatever there nobody anyone everyone which who this theyre how what why is that neither either one we someone heya never actually nothing any anyones something somebody something else heyy but not every and who else another cat dog penguin human anyone himelf a an the just always often can do does version software code python app image music song book never new good bad tired cold late amazing beautiful funny happy sad hungry anxious upset dead home away bored back angry afraid stressed here there gone sick unwell fine hurt scared missing crying ill sleeping running asleep busy lost tired awesome rude mad hot nice sick well great amazing special kind".split()
)
PRED = {
    "like": "likes",
    "love": "loves",
    "enjoy": "enjoys",
    "prefer": "prefers",
    "dislike": "dislikes",
    "hate": "hates",
    "doesn't like": "doesn't like",
    "doesn't love": "doesn't love",
    "doesn't enjoy": "doesn't enjoy",
    "doesn't hate": "doesn't hate",
    "doesn't dislike": "doesn't dislike",
}
NEG = {"dislike", "hate", "doesn't like", "doesn't enjoy"}
POSITIVES = {"like", "love", "enjoy", "prefer"}
VERBS = r"(?:likes?|loves?|enjoys?|prefers?|dislikes?|hates?|(?:doesn't|does not|doesnt|don't|do not) (?:like|love|enjoy|hate|dislike))"
VALUE = r"[\w'-]+(?: [\w'-]+){0,6}"
FIELDS = r"colour|color|food|fruit|game|song|book|animal|movie|film|band|drink|snack|sport|team|flower|season|place|hobby|music|meal|dessert|ice cream|subject|author|artist|toy|show"


def pretty(name):
    if name.startswith(("my ", "our ")):
        return "your " + name.split(" ", 1)[1]
    return name.title()


def predicate(raw):
    raw = re.sub(r"^(?:doesnt|does not|don't|do not) ", "doesn't ", raw)
    return raw.removesuffix("s")


class Unresolved(Exception):
    pass


class Missing(Exception):
    pass


class Notes:
    def __init__(self, data, turn):
        self.data = deepcopy(data)
        self.turn = turn
        self.entries = self.data.setdefault("entries", {})
        self.aliases = self.data.setdefault("aliases", {})
        self.results = []
        self.latest = []

    def focus(self, name):
        self.data["focus"] = name
        self.data.pop("ambiguous", None)

    def label(self, key):
        row = self.entries[key]
        return pretty(row.get("name", row.get("role", key)))

    def resolve(self, token, new=False):
        self.turn.charge()
        token = token.removesuffix("'s").replace("our ", "my ")
        if token in SUBJECTS:
            if self.data.get("ambiguous"):
                group = [self.label(k) for k in self.data["ambiguous"]]
                raise Unresolved("Do you mean " + " or ".join(group) + "?")
            if self.data.get("focus"):
                return self.data["focus"]
            raise Missing
        key = self.aliases.get(token, token)
        if token in self.aliases:
            return key
        if key.startswith("my "):
            candidates = [
                v
                for k, v in self.aliases.items()
                if k.endswith(" " + token[3:]) and k.startswith("my ")
            ]
            if len(set(candidates)) == 1 and not new:
                return candidates[0]
            if len(set(candidates)) > 1 and not new:
                raise Unresolved(
                    "Which "
                    + token[3:]
                    + ", "
                    + " or ".join(self.label(k) for k in candidates)
                    + "?"
                )
        if (
            not new
            or token in BLOCKED
            or len(token) < 2
            or any(x.isdigit() for x in token)
        ):
            raise Missing
        if len(self.entries) >= 32:
            raise Unresolved(
                "I can keep track of 32 people and pets here. Which one should I forget?"
            )
        key = f"@{next(i for i in range(32) if '@'+str(i) not in self.entries)}"
        self.entries[key] = {}
        if token.startswith("my "):
            self.entries[key]["role"] = token
        else:
            self.entries[key]["name"] = token
        self.aliases[token] = key
        return key

    def identify(self, role, name, correct):
        role = role.replace("our ", "my ")
        if name in BLOCKED or name in SUBJECTS:
            raise Missing
        key = (
            self.aliases.get(role) or self.aliases.get(name) or self.resolve(name, True)
        )
        row = self.entries[key]
        current = row.get("name")
        if current and current != name and not correct:
            raise Unresolved(
                f"You already mentioned {pretty(current)} as {pretty(role)}. Is {pretty(name)} another {role[3:]}, or a correction?"
            )
        if name in self.aliases and self.aliases[name] != key:
            raise Unresolved(
                f"Is this the same {pretty(name)} you mentioned earlier? I kept the two records separate."
            )
        if current and current != name:
            self.aliases.pop(current, None)
        self.aliases[role] = self.aliases[name] = key
        row.update(name=name, role=role)
        self.focus(key)
        self.latest.append(key)
        self.results.append(f"{capital(pretty(role))} is {pretty(name)}.")

    def update(self, q, correct=False):
        if m := re.fullmatch(
            rf"((?:my|our) {ROLE})(?:'s name)? is (?:(?:named|called) )?({PERSON})", q
        ):
            # A bare adjective ("my dog is noisy") must never be treated
            # as a name. For bare copulas require a proper noun or known alias.
            if (
                not any(w in q for w in ("named ", "called ", "'s name "))
                and m[2] not in self.proper
                and m[2] not in self.aliases
            ):
                raise Missing
            return self.identify(m[1], m[2], correct)
        if m := re.fullmatch(
            rf"(?:i|we) (?:have|adopted|have got) (?:a|an) ({ROLE}) (?:called|named) ({PERSON})",
            q,
        ):
            return self.identify("my " + m[1], m[2], correct)
        if m := re.fullmatch(rf"({PERSON}) is ((?:my|our) {ROLE})", q):
            return self.identify(m[2], m[1], correct)
        if m := re.fullmatch(rf"((?:my|our) {ROLE}) ({PERSON}) (.+)", q):
            self.identify(m[1], m[2], correct)
            q = m[2] + " " + m[3]
        if m := re.fullmatch(
            rf"({WHO})(?: and ({WHO}))? (?:both |really |also |actually )?({VERBS}) ({VALUE})",
            q,
        ):
            who, other, verb, obj = m.groups()
            if obj in {"them", "it", "that", "those", "this"}:
                obj = self.data.get("object")
                if not obj:
                    raise Unresolved("What does that refer to?")
            if re.search(
                r"\b(?:but|or|not|is|was|if|when|who|so|because|too|maybe|unless|more than|instead of|why|actually|while|otherwise)\b",
                obj,
            ):
                raise Missing
            values = re.split(" and ", obj)
            pred = predicate(verb)
            if pred not in PRED:
                raise Missing
            keys = []
            for name in (who, other):
                if not name:
                    continue
                key = self.resolve(name, True)
                row = self.entries[key]
                refs = row.setdefault("likes", {})
                for value in values:
                    if value not in refs and len(refs) >= 16:
                        raise Unresolved(
                            "I have 16 preferences for this person already. Which one should I replace?"
                        )
                    refs[value] = pred
                    self.data["object"] = value
                keys.append(key)
                self.latest.append(key)
                self.results.append(f"{capital(self.label(key))} {PRED[pred]} {obj}.")
            self.focus(keys[0])
            if len(keys) > 1:
                self.data["ambiguous"] = list(dict.fromkeys(keys))
            return
        if m := re.fullmatch(rf"({WHO})(?:'s)? favou?rite ({FIELDS}) is ({VALUE})", q):
            who, field, value = m.groups()
            key = self.resolve(who, True)
            field = field.replace("colour", "color")
            self.entries[key].setdefault("favorites", {})[field] = value
            self.results.append(
                f"{capital(self.label(key))}'s favorite {field} is {value}."
            )
        elif m := re.fullmatch(
            rf"({WHO}) (?:is (\d{{1,3}}) years? old|lives in ({PERSON}(?: {PERSON})?))",
            q,
        ):
            key = self.resolve(m[1], True)
            if m[2]:
                if int(m[2]) > 130:
                    raise Missing
                self.entries[key]["age"] = m[2]
                self.results.append(f"{capital(self.label(key))} is {m[2]}.")
            else:
                self.entries[key]["city"] = pretty(m[3])
                self.results.append(
                    f"{capital(self.label(key))} lives in {pretty(m[3])}."
                )
        else:
            raise Missing
        self.focus(key)
        self.latest.append(key)

    def query(self, q):
        if m := re.fullmatch(
            rf"(?:which|what) ({FIELDS}) (?:does|did) ({WHO}) (?:like|love|prefer)(?: (?:best|most|the most))?",
            q,
        ):
            q = f"what is {m[2]}'s favorite {m[1]}"
        q = re.sub(
            r"^(?:do you remember|remember|tell me again|remind me(?: of)?) ", "", q
        )
        if m := re.fullmatch(rf"(?:who|which (?:one|of them)) ({VERBS}) ({VALUE})", q):
            verb, obj = predicate(m[1]), m[2]
            keys = [
                key
                for key, v in self.entries.items()
                if same(v.get("likes", {}).get(obj), verb)
            ]
            if not keys:
                if all(obj not in v.get("likes", {}) for v in self.entries.values()):
                    raise Missing
                raise Unresolved("Nobody you mentioned here matches that preference.")
            if len(keys) == 1:
                self.focus(keys[0])
            return join([capital(self.label(k)) for k in keys]) + "."
        if m := re.fullmatch(rf"does ({WHO}) ({VERBS}) ({VALUE})", q):
            key = self.resolve(m[1])
            self.focus(key)
            verb, obj = predicate(m[2]), m[3]
            pred = self.entries[key].get("likes", {}).get(obj)
            if not pred:
                raise Unresolved(
                    "You haven't told me how "
                    + self.label(key)
                    + " feels about "
                    + obj
                    + "."
                )
            self.data["object"] = obj
            if same(pred, verb):
                status = "Yes. "
            elif (
                pred == "doesn't " + verb
                or pred in NEG
                and verb == "like"
                or pred in POSITIVES
                and verb in {"dislike", "hate"}
            ):
                status = "No. "
            else:
                status = "I only know what you told me. "
            return (
                status + capital(self.label(key)) + " " + PRED[pred] + " " + obj + "."
            )
        if m := re.fullmatch(rf"what (?:does|did) ({WHO}) (?:really )?({VERBS})", q):
            key = self.resolve(m[1])
            self.focus(key)
            p = predicate(m[2])
            facts = self.entries[key].get("likes", {})
            words = [obj for obj, pred in facts.items() if same(pred, p)]
            if not words:
                raise Unresolved(
                    f"You haven't told me what {self.label(key)} {PRED[p]}."
                )
            self.data["object"] = words[-1]
            return f"{capital(self.label(key))} {PRED[p]} {join(words)}."
        if m := re.fullmatch(
            rf"(?:(?:what is|what's|what was|which is) )?({WHO})(?:'s)? favou?rite ({FIELDS})",
            q,
        ):
            key = self.resolve(m[1])
            self.focus(key)
            field = m[2].replace("colour", "color")
            value = self.entries[key].get("favorites", {}).get(field)
            if not value:
                raise Unresolved(
                    f"I don't have a favorite {field} for {self.label(key)}."
                )
            return f"{capital(self.label(key))}'s favorite {field} is {value}."
        if m := re.fullmatch(
            rf"(?:how old is|where does|what age is) ({WHO})(?: live)?", q
        ):
            key = self.resolve(m[1])
            self.focus(key)
            field = "city" if q.startswith("where") else "age"
            val = self.entries[key].get(field)
            if not val:
                raise Unresolved(
                    f"You haven't given me the {field} for {self.label(key)}."
                )
            return (
                capital(self.label(key))
                + (" lives in " if field == "city" else " is ")
                + val
                + "."
            )
        if m := re.fullmatch(
            rf"forget (?:what i told you about |everything about )?({WHO})", q
        ):
            key = self.resolve(m[1])
            out = (
                "I've removed the notes about "
                + self.label(key)
                + " from this chat's working memory. Earlier messages remain in the chat."
            )
            self.entries.pop(key)
            self.data["aliases"] = {k: v for k, v in self.aliases.items() if v != key}
            for field in ("ambiguous", "focus", "object"):
                self.data.pop(field, None)
            return out
        if m := re.fullmatch(
            rf"(?:(?:who is|who's|what's|what is|what was|which one is|what (?:do you (?:know|remember)|did i (?:say|tell you)) about|tell me about) )?({WHO})(?:'s)? (?:name|called|named)",
            q,
        ):
            key = self.resolve(m[1])
            self.focus(key)
            if "name" not in self.entries[key]:
                raise Unresolved(f"What do you call {self.label(key)}?")
            return self.label(key) + "."
        if m := re.fullmatch(
            rf"(?:who is|who's|what's|what is|which one is|what (?:do you (?:know|remember)|did i (?:say|tell you)) about|tell me about|and|what about|how about) ({WHO})",
            q,
        ):
            key = self.resolve(m[1])
            self.focus(key)
            name = capital(self.label(key))
            row = self.entries[key]
            claims = []
            if "role" in row and "name" in row:
                claims.append("is " + pretty(row["role"]))
            if "age" in row:
                claims.append("is " + row["age"])
            if "city" in row:
                claims.append("lives in " + row["city"])
            for obj, pred in row.get("likes", {}).items():
                claims.append(PRED[pred] + " " + obj)
            out = name + " " + join(claims) + "." if claims else ""
            for field, value in row.get("favorites", {}).items():
                out += f" {name}'s favorite {field} is {value}."
            if out:
                return out.strip()
        raise Missing


def same(given, asked):
    return (
        given == asked
        or (asked == "like" and given in POSITIVES)
        or asked == "dislike"
        and given in {"hate", "dislike"}
    )


def people(q, context, state, turn, raw):
    if ambiguous := re.fullmatch(
        r"([\w'-]+) (?:met|called|texted|visited|emailed|phoned|joined|saw|contacted|helped|spoke to) ([\w'-]+) (?:after|before|during|about|for|on|at|in) (?:their|her|his) ([\w -]+)[.?;]+ (?:whose|who owns) .+",
        q,
    ):
        first, second, thing = ambiguous.groups()
        if first != second:
            return Answer(
                f"It's ambiguous. The wording doesn't tell me if the {thing} belongs to {pretty(first)} or {pretty(second)}.",
                "clarify",
                0.28,
            )
    base = context.get("people", {})
    if len(q) > 850 or (
        not base
        and not re.search(
            r"\b(?:named|called|my|our|likes?|enjoys?|loves?|prefers?|hates?|dislikes?|favou?rite|lives|years? old)\b",
            q,
        )
    ):
        return
    if re.search(
        r"\b(?:if|imagine|assuming|suppose|knows?|apparently|probably|maybe|seems|would|could|might|i think|either|or|according to)\b",
        q,
    ) and not q.startswith("what do you know about "):
        return
    world = Notes(base, turn)
    world.proper = {w.lower() for w in re.findall(r"[\w'-]+", raw) if w[0].isupper()}
    pending = world.data.pop("pending", None)
    if (
        pending
        and context.get("last_intent") == "clarify"
        and q in world.aliases
        and world.aliases[q] in world.data.get("ambiguous", [])
    ):
        world.focus(world.aliases[q])
        q = pending
    try:
        # Keep a question independent of a following update. An unresolved
        # clause discards the whole provisional batch.
        answer = ""
        chunks = re.split(
            r"\s*(?:[.;?!]+|,? (?:and|but) (?=(?:my |our |[\w'-]+ (?:is|lives|loves|prefers|hates|likes|enjoys|dislikes|doesn't))))\s*",
            q,
        )
        if len(chunks) > 10:
            return
        for part in chunks:
            if not part:
                continue
            if re.match(
                r"^(?:what |what's|who |who's|how |does |which |where |do you remember |tell me about |forget |remind me |and )",
                part,
            ):
                answer += ("\n" if answer else "") + world.query(part)
            else:
                body = re.sub(
                    r"^(?:actually|sorry|no|i meant|remember|correction)[,: ]+(?:that )?",
                    "",
                    part,
                )
                if part.startswith("remember ") and re.search(r"\bname$", part):
                    answer += ("\n" if answer else "") + world.query(part)
                else:
                    world.update(
                        body, body != part and not part.startswith("remember ")
                    )
        if not world.results and not answer:
            return
        if not answer and len(set(world.latest)) > 1:
            world.data["ambiguous"] = list(dict.fromkeys(world.latest))
        if len(repr(world.data)) > 16000:
            raise Unresolved(
                "I can't fit more details in these chat notes. Which note should I forget?"
            )
    except Missing:
        return
    except Unresolved as exc:
        if (
            base.get("ambiguous")
            and len(chunks) == 1
            and str(exc).startswith("Do you mean")
        ):
            context["people"] = {**base, "pending": q}
        return Answer(str(exc), "clarify", 0.35)
    context["people"] = world.data
    turn.event(
        "context", f"{len(world.results)} personal statements resolved in this chat"
    )
    state["people"] = True
    if answer:
        return Answer(
            answer, "memory_query", 0.95, ("Used the person's record in this chat.",)
        )
    return Answer(
        " ".join(world.results)
        + (
            " I'll keep that in this chat."
            if not base or q.startswith("remember ")
            else ""
        ),
        "personal_note",
        0.94,
        tuple(world.results),
    )
