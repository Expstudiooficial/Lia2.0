"""Small relational query plans over typed facts with inspectable evidence."""
from dataclasses import dataclass
import re
from .knowledge import normalize_term
from .language import normalize


@dataclass(frozen=True)
class Query:
    operation: str
    source: str
    other: str = ""


PATTERNS = [
    ("neighbor_capitals", r"(?:what are |list |show me )?(?:the )?capitals of (?:the )?countries (?:bordering|that border|next to) (.+)"),
    ("capital_river", r"(?:which|what) rivers? flows? through (?:the )?capital of (.+)"),
    ("capital_continent", r"(?:(?:in|on) )?(?:which|what) continent is (?:the )?capital of (.+?)(?: in| on| located)?"),
    ("shared", r"(?:which|what) countries border both (.+?) and (.+)"),
    ("borders", r"(?:which|what) countries (?:border|surround|share a border with) (.+)"),
    ("languages", r"(?:(?:what|which) languages? (?:are|is) spoken officially in|(?:what|which) (?:are )?(?:the )?official languages? (?:of|in)) (.+)"),
    ("moon_count", r"how many (?:moons|natural satellites) does (.+?) have"),
    ("moons", r"(?:which|what) (?:moons|natural satellites) orbit (.+)"),
    ("river_countries", r"(?:which|what) countries does (?:the )?(.+) flow through"),
    ("river_cities", r"(?:which|what) cities does (?:the )?(.+) flow through"),
    ("rivers", r"(?:which|what) rivers? flows? through (.+)"),
    ("members", r"(?:which|what) countries (?:are members of|belong to) (?:the )?(.+)"),
]
ALIASES = {"eu": "european_union", "usa": "united_state", "us": "united_state",
           "uk": "united_kingdom", "czech_republic": "czechia"}
SPELLING = {"phobo": "Phobos", "deimo": "Deimos", "brussel": "Brussels", "athen": "Athens", "united_state": "United States", "mar": "Mars",
            "pari": "Paris", "nato": "NATO", "united_nation": "United Nations",
            "netherland": "Netherlands", "philippine": "Philippines"}


def title(key):
    return SPELLING.get(key, key.replace("_", " ").title())


def resolve(raw, kb, previous):
    if len(raw) > 180:
        return None
    q = normalize(raw).strip(" .?!")
    q = re.sub(r"^(?:(?:could|can) you |please |show me |tell me )+", "", q)
    q = q.replace("share a border with", "border").replace("runs through", "flows through")
    q = q.replace("run through", "flow through")
    evidence = q in {"how do you know", "show evidence", "source", "sources", "why", "show your sources"}
    query = None
    if isinstance(previous, Query):
        if evidence:
            query = previous
        if previous.operation in {"borders", "neighbor_capitals", "neighbor_language"}:
            if re.fullmatch(r"(?:what are |list |show )?(?:their|those countries') capitals", q):
                query = Query("neighbor_capitals", previous.source)
            language = re.fullmatch(r"which (?:of those|of them|ones) (?:use|have|speak) (\w+)(?: as an official language)?", q)
            if language:
                query = Query("neighbor_language", previous.source, language[1])
        if previous.operation in {"rivers", "capital_river", "river_check"}:
            city = re.fullmatch(r"does it (?:pass|flow|run) through (.+?)(?: too| as well)?", q)
            if city:
                if previous.operation == "capital_river":
                    capitals = kb.query(predicate="capital_of", object_=previous.source)
                    if len(capitals) != 1:
                        return None
                    start = capitals[0].subject
                else:
                    start = previous.source
                query = Query("river_check", start, city[1])
            elif previous.operation == "river_check" and q.startswith(("how about ", "what about ")):
                query = Query("river_check", previous.source, q.split("about ", 1)[1])
        match = re.fullmatch(r"(?:and )?(?:what about |how about )?([\w '-]+)", q)
        if not query and match and q.startswith(("and ", "how about ", "what about ")) and not previous.other:
            query = Query(previous.operation, match[1])
    if not query:
        for name, pattern in PATTERNS:
            m = re.fullmatch(pattern, q)
            if m:
                query = Query(name, *m.groups())
                break
    if not query:
        return None

    facts = kb.facts
    labels = {normalize(k.replace("_", " ")): k for f in facts for k in (f.subject, f.object)}

    def entity(text):
        key = labels.get(text, normalize_term(text))
        return ALIASES.get(key, key)

    source, op = entity(query.source), query.operation
    used = []
    def walk(start, relation, reverse=False, kind=None):
        results = set()
        for f in facts:
            if f.predicate != relation:
                continue
            left, right = (f.object, f.subject) if reverse else (f.subject, f.object)
            if left != start:
                continue
            if kind:
                proofs = [t for t in facts if t.subject == right and
                          t.predicate == "is_a" and t.object == kind]
                if not proofs:
                    continue
                used.extend(proofs)
            results.add(right)
            used.append(f)
        return results

    def neighbors(country):
        return walk(country, "borders") | walk(country, "borders", True)

    def names(values):
        return ", ".join(sorted(title(v) for v in values))

    label = title(source)
    values = set()
    if op == "neighbor_capitals":
        for country in sorted(neighbors(source)):
            capitals = walk(country, "capital_of", True)
            if capitals:
                values.add(f"{title(country)} → {names(capitals)}")
        label = "Neighboring countries and capitals around " + label
    elif op in {"capital_river", "capital_continent"}:
        capitals = walk(source, "capital_of", True)
        if capitals:
            label = names(capitals) + ", capital of " + label
            for city in capitals:
                if op == "capital_river":
                    values |= walk(city, "flows_through", True)
                else:
                    values |= walk(city, "located_in", kind="continent")
            if op == "capital_continent" and not values:
                values = walk(source, "located_in", kind="continent")
                label = title(source) + " (country-level location only)"
            label += " · " + ("rivers" if op == "capital_river" else "continent")
    elif op == "neighbor_language":
        language = entity(query.other)
        for country in neighbors(source):
            if language in walk(country, "official_language"):
                values.add(country)
        label = f"Neighbors of {label} with official language {title(language)}"
    elif op == "river_check":
        rivers = walk(source, "flows_through", True)
        target = entity(query.other)
        if len(rivers) != 1:
            return ("Which river do you mean? " + names(rivers), "relation_missing", "en", query)
        river = next(iter(rivers))
        if target not in walk(river, "flows_through"):
            return (f"I have no verified link between {title(river)} and {title(target)}. "
                    "That alone doesn't rule it out.", "relation_missing", "en", query)
        if not evidence:
            return (f"Yes. The {title(river)} flows through {title(target)}.", "relation", "en", query)
        values.add(river)
    elif op == "shared":
        other = entity(query.other)
        values = neighbors(source) & neighbors(other)
        label = f"Neighbors shared by {label} and {title(other)}"
    elif op == "borders":
        values = neighbors(source)
        label += " · neighbors"
    elif op == "languages":
        values = walk(source, "official_language")
        label += " · official languages"
    elif op in {"moons", "moon_count"}:
        values = walk(source, "orbits", True, "natural_satellite")
        label += " · moons"
    elif op == "members":
        values = walk(source, "member_of", True, "country")
        label += " · members"
    elif op == "rivers":
        values = walk(source, "flows_through", True)
        label += " · rivers"
    else:
        values = walk(source, "flows_through", kind="city" if op == "river_cities" else "country")
        label += " · " + ("cities" if op == "river_cities" else "countries")

    if not values:
        return (f"I couldn't verify that link for {label}. Which place or alternate spelling should I check?",
                "relation_missing", "en", query)
    if evidence:
        lines = list(dict.fromkeys(f"- {title(f.subject)} → {f.predicate} → {title(f.object)} ({f.provenance})"
                                   for f in used))
        text = "Local graph evidence (first 30 facts)\n" + "\n".join(lines[:30])
    else:
        listing = "; ".join(sorted(values)) if op == "neighbor_capitals" else names(values)
        text = f"{label} in my local records: {listing}."
    if op == "moon_count" and not evidence:
        text = f"I have {len(values)} moon records for {title(source)}: {names(values)}."
    return text, "relation", "en", query
