"""Small conversation-local models of places, time constraints and events."""
from dataclasses import dataclass
import re

from .language import normalize


def place_key(text):
    return re.sub(r"^(?:a |an |the )", "", normalize(text))


def locations(raw, context):
    """Resolve only claims attributable to this conversation."""
    q = raw.strip().rstrip(".!?").replace("’", "'")
    q = re.sub(r"^where's ", "where is ", q, flags=re.I)
    places = context.get("places", {})
    last = context.get("last_place")
    # A bare correction is meaningful only immediately after a location turn.
    correction = re.fullmatch(r"(?:actually|sorry|no)[, ]+((?:(?:in |inside |at |to )(?:the |my |our )?|(?:the |my |our ))[\w' -]{1,48})", q, re.I)
    if (correction and last in places and context.get("last_intent") == "memory_query"
            and context.get("last_reply", "").startswith(("Updated for this chat:", "From what you told me,"))
            and not raw.rstrip().endswith("?")):
        target = re.sub(r"^(?:in |inside |at |to )", "", correction[1], flags=re.I)
        # Reuse the normal cycle detection and bounded update path.
        return locations(f"I moved {places[last][0]} to {target}", context)
    query = re.fullmatch(r"where (?:is|are|did i (?:put|leave|place)) (.+?)(?: now)?", q, re.I)
    if query:
        name = place_key(query[1])
        if name in {"it", "they", "them"}:
            name = last
        if name not in places:
            return None
        context["last_place"] = name
        route = [places[name][0]]
        while name in places:
            target = places[name][1]
            route.append(target)
            name = place_key(target)
        return "From what you told me, " + " → ".join(route) + "."
    if raw.endswith("?"):
        return None
    item = r"[\w' -]{1,56}"
    moved = re.fullmatch(rf"I (?:just )?(?:moved|put|left|placed) ({item}) (?:in|inside|into|to) ({item})", q, re.I)
    claim = moved or re.fullmatch(rf"((?:my|the|our) {item}) (?:is|are) (?:in|inside) ({item})", q, re.I)
    if not claim:
        return None
    subject, target = (s.strip() for s in claim.groups())
    from .scene_memory import NONPLACES
    if NONPLACES.search(target) or re.search(r"\b(?:not|and|or|if|maybe|either|probably|then)\b",q,re.I):
        return None
    name = place_key(subject)
    if moved and name not in {"it", "them"} and name not in places:
        # Resolve shortened references only when exactly one known item matches.
        matches = [key for key in places if key.endswith(" " + name)]
        if len(matches) > 1:
            choices = ", ".join(places[key][0] for key in matches)
            return f"Which one did you move: {choices}?"
        if matches:
            name = matches[0]
            subject = places[name][0]
    if name in {"it", "them"} and last in places:
        name, subject = last, places[last][0]
    if not name or not target or (not moved and not name.startswith(("my ", "our "))
                                 and not any(place_key(loc) == name for _, loc in places.values())):
        return None
    node = place_key(target)
    while node != name and node in places:
        node = place_key(places[node][1])
    if node == name:
        return "That would put a container inside itself. Which location changed?"
    if len(places) >= 64 and name not in places:
        return "This chat has reached its limit of 64 locations."
    places[name] = (subject, target)
    context.update(places=places, last_place=name)
    return f"Updated for this chat: {subject} → {target}."


@dataclass(frozen=True)
class Schedule:
    goal: str
    minutes: int
    lang: str

    def steps(self):
        q = normalize(self.goal)
        if re.search(r"prezentaci|presentation|slides|pitch", q):
            return (("Vyber hlavnú myšlienku", "Priprav príklad a záver", "Prejdi si prejav nahlas", "Vynechaj animácie a ozdobné snímky.")
                    if self.lang == "sk" else
                    ("Choose the one takeaway", "Build one example and a closing slide", "Rehearse aloud", "Cut animations and decorative slides first."))
        if re.search(r"study|studying|exam|revise|ucenie|ucit|skusk|test", q):
            return (("Vyber slabú tému", "Rieš úlohy bez poznámok", "Skontroluj chyby", "Vynechaj prepisovanie poznámok. Nechaj si čas na kontrolu.")
                    if self.lang == "sk" else
                    ("Pick a weak topic", "Practice from memory", "Check mistakes", "Skip copying notes. Keep the final check."))
        return (("Urči minimum", "Urob najdôležitejšiu časť", "Skontroluj výsledok", "Vynechaj doplnky a sústreď sa na hlavný cieľ.")
                if self.lang == "sk" else
                ("Define the smallest useful result", "Do the essential part", "Check the result", "Cut optional extras and keep a final check."))

    def render(self):
        steps = self.steps()
        if self.minutes < 3:
            return f"{self.goal} · {self.minutes} min — {steps[1]}. {steps[3]}"
        first = max(1, self.minutes // 5)
        last = max(1, self.minutes // 6)
        slots = [first, self.minutes - first - last, last]
        return f"**{self.goal} · {self.minutes} min**\n" + "\n".join(
            f"- {title} ({duration} min)" for title, duration in zip(steps, slots))


def situation(raw, previous):
    q = normalize(raw).replace("’", "'").strip(" .!?")
    sk = bool(re.search(r"\b(mam|minut|dostal|dostala|zacinam|bojim)\b", q))
    lang = "sk" if sk else "en"
    if re.search(r"\b(rough|hard|stressful|awful|tough|terrible) (?:day|week|month|time)\b", q) and re.search(r"\b(i|my|having)\b", q):
        return "That sounds exhausting. Do you want to talk it through, or would some ideas help?", "en", "listening"
    if re.search(r"\b(just listen|want you to listen|like you to listen|don't want advice|no advice)\b", q):
        return "I'll listen. What's been happening?", "en", "listening"
    if previous == "listening" and re.match(r"^(?:i|we|my|they|he|she)\b", q):
        missing = re.search(r"\bi miss (.{1,60})$", q)
        if missing:
            subject = re.sub(r"^my ", "your ", missing[1])
            return f"Being away from {subject} sounds lonely. What do you miss most?", "en", "listening"
        return "What part of that has been the hardest for you?", "en", "listening"

    q = re.sub(r"\b(?:half an hour|half-hour|pol hodiny)\b", "30 minutes", q)
    q = re.sub(r"\b(?:a quarter of an hour|a quarter hour)\b", "15 minutes", q)
    q = re.sub(r"\b(\d{1,2}) hours?\b", lambda m: f"{60 * int(m[1])} minutes", q)
    if isinstance(previous, Schedule):
        revision = re.fullmatch(r"(?:actually|sorry|now|only|just)[, ]+(?:(?:i have|i've got|i have only|there are) )?(\d{1,3})(?: (?:minutes?|mins?|min))?(?: (?:left|now))?", q)
        if revision:
            minutes = int(revision[1])
            if not minutes:
                return "Time's up. What can you hand over right now?", previous.lang, None
            plan = Schedule(previous.goal, minutes, previous.lang)
            return plan.render(), plan.lang, plan
        if re.search(r"\b(shorter|less time|skratit|kratsie)\b", q) and not re.search(r"\d", q):
            half = Schedule(previous.goal, max(1, previous.minutes // 2), previous.lang)
            return half.render(), half.lang, half
        q = re.sub(r"^(?:can (?:we|you) (?:do|make|fit) (?:that|it) in |mam (?:uz )?(?:len|iba) )", "", q)
        q = q.removesuffix(" instead")
    reverse = re.fullmatch(r"(.{2,90}?) (?:a )?mam na (.+?) (\d{1,3}) minut", q)
    if reverse:
        goal = " ".join(raw.split()[:len(reverse[1].split())])
        if int(reverse[3]) > 0:
            plan = Schedule(goal, int(reverse[3]), "sk")
            return plan.render(), "sk", plan
    duration = re.fullmatch(
        r"(?:(?:i have|i've got|i've only got|i only have|mam|ostava mi|uz len|only|just) )?"
        r"(\d{1,3}) (?:minutes?|mins?|minut|minuty|minutu)(?: (?:to|for|na) (.+)| (?:now|left))?", q)
    if duration and (duration[2] or isinstance(previous, Schedule)):
        goal = duration[2] or previous.goal
        if duration[2]:
            goal = " ".join(raw.rstrip(".!?").split()[-len(goal.split()):])
        else:
            lang = previous.lang
        if int(duration[1]) == 0:
            return ("Čas vypršal. Čo už máš hotové?" if lang == "sk" else
                    "Time's up. What can you hand over right now?"), lang, None
        plan = Schedule(goal, int(duration[1]), lang)
        return plan.render(), lang, plan
    if isinstance(previous, Schedule) and re.search(r"\b(skip|cut|drop|leave out|omit|vynechat|vypustit)\b", q):
        return previous.steps()[3], previous.lang, previous
    win = re.match(r"^(?:(?:hey|guess what)[, ]+)?(?:i (?:just )?(?:got|landed|passed|won|finished)|dostal[a]? som) (.+)$", q)
    if win and re.search(r"\b(job|exam|internship|promotion|race|competition|degree|project|pracu|skusku)\b", win[1]):
        job = bool(re.search(r"\b(job|internship|promotion|pracu)\b", win[1]))
        text = (("Gratulujem! Kedy začínaš?" if job else "Gratulujem! Čo bolo najťažšie?") if sk else
                ("Congratulations! When do you start?" if job else "Congratulations! What was the hardest part?"))
        return text, lang, "new_job" if job else "celebrate"
    if previous == "new_job":
        if re.search(r"worried|nervous|scared|mess up|bojim|stres", q):
            if re.search(r"fit in|belong|make friends", q):
                return ("Starting somewhere new can feel uncertain. You don't need to impress everyone on day one. "
                        "Try introducing yourself to one colleague and asking what they enjoy about the team. "
                        "Is there a particular situation you're worried about?", lang, "job_belonging")
            return (("Prvý deň sa nemusíš naučiť všetko. Zisti, koho sa môžeš pýtať a čo máš zvládnuť do piatku."
                     if sk else "First-day nerves make sense. Ask who can help and what a good first week looks like. What's the part you're most worried about?"), lang, None)
        if re.search(r"\b(start|monday|tuesday|wednesday|thursday|friday|tomorrow|next week|zacinam|zajtra|pondelok)\b", q):
            return (("Ako sa cítiš pred prvým dňom?" if sk else "How are you feeling about your first day?"), lang, "new_job")
    if previous == "job_belonging" and re.fullmatch(r"(?:what should i do|any ideas|what can i do|how should i start)", q):
        return ("Start with one small conversation: introduce yourself, ask a colleague how the team works, "
                "and give yourself time to settle in. Would you rather prepare an introduction or questions to ask?", "en", "job_belonging")
    if re.search(r"\b(?:overwhelmed|burned out|burnt out)\b", q) and re.search(r"\b(?:i|i'm|im|my)\b", q):
        return ("That sounds like a lot to carry. Would you like me to listen, or help you pick one thing to tackle first?", "en", "overwhelmed")
    return None
