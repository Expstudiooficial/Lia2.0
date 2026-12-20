"""Small graph query planner. A path is a series of typed joins with provenance."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .deliberation import Answer
from .knowledge import normalize_term
from .relations import ALIASES, title


@dataclass(frozen=True)
class Relation:
    predicate: str
    label: str
    incoming: bool = False
    place: bool = False


# The aliases specify interpretations, never question/answer pairs.
NOUNS = {
    r"(?:national )?capitals?(?: cit(?:y|ies))?": Relation(
        "capital_of", "capital", True, True
    ),
    r"official languages?": Relation(
        "official_language", "official language", False, True
    ),
    r"(?:borders?|neighbou?rs?|neighbou?ring countries)": Relation(
        "borders", "neighbour", False, True
    ),
    r"(?:materials?|components?)": Relation("made_of", "material"),
    r"(?:uses?|purposes?)": Relation("used_for", "use"),
    r"(?:parts?)": Relation("part_of", "part", True),
    r"(?:diet|food)": Relation("has_diet", "diet"),
    r"(?:habitats?)": Relation("lives_in", "habitat"),
    r"(?:colou?rs?)": Relation("has_color", "colour"),
    r"(?:moons?|satellites?)": Relation("orbits", "satellite", True, True),
    r"(?:causes?)": Relation("causes", "cause", True),
    r"(?:effects?|consequences?)": Relation("causes", "effect"),
    r"(?:locations?)": Relation("located_in", "location", False, True),
    r"(?:writing systems?|scripts?)": Relation("uses_script", "script", False, True),
}
LABELS = {r.label: r for r in NOUNS.values()}
ALIAS = {**ALIASES, "u_s_a": "united_state", "great_britain": "united_kingdom"}
SPELL = {
    "washington": "Washington, D.C.",
    "buenos_aire": "Buenos Aires",
    "caraca": "Caracas",
    "hondura": "Honduras",
    "bahama": "Bahamas",
    "maldive": "Maldives",
    "mauritiu": "Mauritius",
    "seychelle": "Seychelles",
    "barbado": "Barbados",
    "cypru": "Cyprus",
    "lao": "Laos",
    "luxembourg": "Luxembourg",
    "dalla": "Dallas",
    "las_vega": "Las Vegas",
    "sao_paulo": "São Paulo",
    "sao_tome": "São Tomé",
    "mars": "Mars",
}


def display(k, proper=True):
    return SPELL.get(k, title(k)) if proper else k.replace("_", " ")


def listing(items):
    values = list(items)
    if len(values) < 3:
        return " and ".join(values)
    return ", ".join(values[:-1]) + ", and " + values[-1]


def key(raw):
    value = normalize_term(raw)
    return ALIAS.get(value, value)


def relation(s):
    return next((r.label for k, r in NOUNS.items() if re.fullmatch(k, s)), None)


def decode(s):
    """Parse e.g. 'official languages of the neighbours of X' inside out."""
    query = re.sub(
        r"^(?:(?:what|which)(?: city| cities)? (?:is|are)|what's|give(?: me)?|tell me(?: about)?|name|list|show me|find)[ ,]+",
        "",
        s,
    )
    query = re.sub(r"^(?:both |the )", "", query)
    if m := re.fullmatch(r"(.{1,60})'s (.+?)(?: is what| please)?", query):
        if relation(m[2]):
            return [[relation(m[2])]], m[1]
    result = []
    while len(result) < 4:
        m = re.fullmatch(r"(?:the )?(.{1,70}?) (?:of|for|in) (.+)", query)
        if not m:
            break
        names = re.split(r", (?:and )?| and ", m[1])
        fields = [relation(re.sub(r"^the ", "", v)) for v in names]
        if not all(fields):
            break
        result.append(fields)
        query = m[2]
    if result:
        return result[::-1], query


def lookup(start, rel, kb, turn):
    turn.charge()
    found = (
        kb.query(None, rel.predicate, start)
        if rel.incoming
        else kb.query(start, rel.predicate)
    )
    candidates = [((f.subject if rel.incoming else f.object), f) for f in found]
    if rel.predicate == "borders":
        candidates.extend((f.subject, f) for f in kb.query(None, rel.predicate, start))
    out = {}
    for target, f in candidates:
        if f.kind == "hypothesis" or target in out:
            continue
        if rel.predicate == "orbits" and not (
            kb.has(target, "is_a", "moon")
            or kb.has(target, "is_a", "natural_satellite")
        ):
            continue
        out[target] = f
    return out


def query(q, previous, state, turn, kb):
    if len(q) > 520:
        return
    plan = decode(q)
    roots = None
    last = previous.get("query")
    if last:
        if m := re.fullmatch(
            r"(?:and |now |what about |how about |what (?:is|are) |what's |list |show (?:me )?)?(?:its|their|his|her|the) (.+)",
            q,
        ):
            field = relation(m[1])
            if field:
                roots = last["subjects"]
                plan = ([[field]], "")
        if not plan:
            more = re.fullmatch(
                r"(?:(?:and|also|now|then|instead|how about|what about|i meant|no i meant|actually)[, ]+)(?:for |in )?([\w '-]{2,45}?)(?: instead| too| as well)?",
                q,
            )
            if more and (kb.query(more[1]) or kb.query(object_=more[1])):
                plan = last["path"], more[1]
            elif q in (
                "the first",
                "the second",
                "the third",
                "the last",
                "the first one",
                "the second one",
                "the last one",
            ):
                idx = {"first": 0, "second": 1, "third": 2, "last": -1}[q.split()[1]]
                if len(last["subjects"]) > max(1, idx):
                    roots = [last["subjects"][idx]]
                    plan = last["path"], ""
    if not plan:
        return
    path, raw = plan
    if not roots:
        raw = re.sub(r"^(?:both |each of )", "", raw)
        if re.search(
            r"\b(?:their|which|countries|country|where|why|please|its|without|not|except|don't|is|that|with|or|from|than|who|what)\b",
            raw,
        ):
            return
        if not re.fullmatch(r"[a-z\d][a-z\d ',&.-]{0,180}", raw):
            return
        names = (
            re.split(r", *(?:and )?| (?:and|&) ", raw)
            if not kb.query(object_=raw)
            else [raw]
        )
        if any(len(s.split()) > 5 for s in names) or len(names) > 16:
            return
        roots = [key(s) for s in names]
    if not all(roots) or any(
        v in {"it", "them", "that", "this", "those", "that_one"} for v in roots
    ):
        return
    if path[0] == ["satellite"] and len(path) == 1:
        return  # existing moon-count dialogue
    turn.event("retrieve", f"{len(roots)} graph subject(s) · {len(path)} join stage(s)")
    assumptions = []
    # Restrict typo recovery to an unambiguous single edit in the role
    # required by this relation. Never replace a known entity.
    if path[0] == ["capital"]:
        from .interpretation import one_edit

        for i, k in enumerate(roots):
            if len(k) < 5 or kb.query(k) or kb.query(object_=k):
                continue
            matches = {
                f.object
                for f in kb.query(predicate="capital_of")
                if f.object[0] == k[0] and one_edit(k, f.object)
            }
            if len(matches) == 1:
                corrected = matches.pop()
                turn.corrections[k] = corrected
                roots = list(roots)
                roots[i] = corrected
                assumptions.append(f"I read “{k}” as {display(corrected)}.")
            elif matches:
                return Answer(
                    f"Did you mean {listing(map(display,sorted(matches)))}?",
                    "clarify",
                    0.2,
                )
    values = roots
    used = []
    errors = []
    for depth, fields in enumerate(path, 1):
        turn.charge(depth=depth)
        if len(values) * len(fields) > 80:
            return Answer(
                "That path has over 80 branches. Which subject or relation should I narrow it to?",
                "clarify",
                0.2,
            )
        projected = []
        rows = []
        for source in values:
            for field in fields:
                rel = LABELS[field]
                matches = lookup(source, rel, kb, turn)
                subject = display(source, rel.place)
                if not matches:
                    errors.append(f"I'm missing a verified {field} for {subject}.")
                    continue
                names = list(dict.fromkeys(display(k, rel.place) for k in matches))
                projected.extend(matches)
                used.extend(matches.values())
                if len(names) > 1:
                    label = {
                        "use": "uses",
                        "cause": "causes",
                        "official language": "official languages",
                    }.get(field, field + "s")
                    sentence = f"Listed {label} for {subject} include {listing(names)}."
                else:
                    sentence = f"The {field} of {subject} is {names[0]}."
                rows.append((sentence, listing(names)))
        values = list(dict.fromkeys(projected))
        if not values:
            break
    if not rows and not errors:
        return
    state.update(query={"subjects": roots, "path": path, "values": values})
    evidence = tuple(
        dict.fromkeys(f"{f.id} · {f.describe()} ({f.provenance})" for f in used)
    )[:32]
    turn.event(
        "verify",
        f"Found {len(used)} supporting edge(s) and {len(errors)} missing relation(s)",
    )
    if not rows:
        prompt = (
            "Can you check the place name or give me a source?"
            if path[-1][0] == "capital"
            else "Which meaning did you have in mind?"
        )
        return Answer(" ".join(errors + [prompt]), "relation_missing", 0.15, evidence)
    score = 0.35 if errors else min(f.confidence for f in used)
    value = ", ".join(r[1] for r in rows) if not errors else ""
    return Answer(
        " ".join(assumptions + [r[0] for r in rows] + errors),
        "capital" if path == [["capital"]] else "graph_query",
        min(score, 0.76) if assumptions else score,
        tuple(assumptions) + evidence,
        value,
    )
