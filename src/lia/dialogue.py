"""Small, scoped plans for multi-turn conversations and Python requests."""
from dataclasses import dataclass, replace
import re

from .language import normalize
from .programming import run_python_safely


@dataclass(frozen=True)
class Recipe:
    operation: str
    fold: bool = False
    sort: str = ""
    tests: bool = False

    def render(self, explain=False):
        # Only fixed source fragments cross the subprocess boundary.
        # Neither user text nor conversation history is executable.
        if self.operation == "frequency":
            parts = ["from collections import Counter", "import re", "",
                     "def word_counts(text):"]
            if self.fold:
                parts.append("    text = text.casefold()")
            parts.append(r'    return dict(Counter(re.findall(r"\w+", text)))')
            expected = {"go": 3} if self.fold else {"Go": 1, "go": 2}
            checks = ["assert word_counts('') == {}",
                      f"assert word_counts('Go, go go!') == {expected!r}"]
            note = ("Counter adds one for each occurrence of a word. "
                    "The regular expression treats letters, digits and underscores as word characters.")
        elif self.operation == "count":
            parts = ["def count_words(text):", "    return len(text.split())"]
            checks = ["assert count_words('') == 0",
                      "assert count_words('  one   two!  ') == 2"]
            note = "split() groups consecutive whitespace and len() counts the resulting pieces."
        else:
            parts = ["def unique(items):"]
            if self.operation == "nested":
                parts.extend(["    result = []", "    for item in items:",
                              "        if item not in result:", "            result.append(item)"])
                sample = [{"x": [2]}, {"x": [1]}, {"x": [2]}]
                expected = sample[:2]
                note = ("Equality comparison supports nested lists and dictionaries. "
                        "This keeps first appearances and can take quadratic time.")
            elif self.fold:
                parts.extend(["    first = {}", "    for item in items:",
                              "        first.setdefault(item.casefold(), item)",
                              "    result = list(first.values())"])
                sample = ["b", "A", "B", "a"]
                expected = ["b", "A"]
                note = "Each string gets a case-insensitive key. setdefault keeps the first spelling."
            else:
                parts.append("    result = list(dict.fromkeys(items))")
                sample = [3, 1, 3, 2]
                expected = [3, 1, 2]
                note = "Dictionary keys are unique and keep insertion order. Items must be hashable."
            if self.sort:
                reverse = self.sort == "desc"
                key = ", key=str.casefold" if self.fold else ""
                parts.append(f"    result.sort(reverse={reverse}{key})")
                expected.sort(reverse=reverse, key=str.casefold if self.fold else None)
                note += " The final sort replaces insertion order."
            parts.append("    return result")
            checks = ["assert unique([]) == []", f"assert unique({sample!r}) == {expected!r}"]
        if self.fold and self.operation == "frequency":
            note = "casefold() merges different capitalizations before counting. " + note
        code = "\n".join(parts)
        examples = "\n".join(checks)
        try:
            result = run_python_safely(code + "\n\n" + examples)
        except (OSError, RuntimeError):
            result = None
        status = ("Two example checks passed." if result and result.ok else
                  "Checks failed." if result else "Checks unavailable on this device.")
        if self.tests:
            code += "\n\n" + examples
        return f"{note}\n\n```python\n{code}\n```\n\n{status}" if explain else (
            f"```python\n{code}\n```\n\n{note} {status}")


def coding(q, previous):
    if re.search(r"\b(rust|java|typescript|ruby|golang|php|csharp)\b|c\+\+|c#", q):
        if re.search(r"\b(write|build|generate|implement|code)\b", q):
            return ("My built-in code generator targets Python. Would a Python prototype "
                    "help, or should we sketch the steps for your target language?", None)
        return None
    tests = bool(re.search(r"\b(tests?|assertions?|doctests?)\b", q))
    fold = bool(re.search(r"case.insensitive|ignore case|ignoring case|regardless of case", q))
    order = ("desc" if re.search(r"descending|reverse order|largest first", q)
             else "asc" if re.search(r"\b(sort|sorted|ascending)\b", q) else "")
    explain = bool(re.search(r"\b(explain|how does|walk me through)\b", q))
    request = re.search(r"\b(python|function|script|code|implement)\b", q)
    recipe = None
    if request and re.search(r"dedup|remove (?:dupes|duplicates)|unique (items|values|elements)|distinct values", q):
        recipe = Recipe("unique")
    elif request and re.search(r"\bwords?\b", q):
        if re.search(r"frequenc|each word|occurrence|histogram", q):
            recipe = Recipe("frequency")
        elif re.search(r"count|number of words", q):
            recipe = Recipe("count")
    if (recipe or previous) and (recipe or previous).operation in {"unique", "nested"}:
        if re.search(r"\b(unhashable|dicts?|dictionaries|nested lists?|list of lists)\b", q):
            if order or fold:
                return "Which field should be the sort or case comparison key?", previous
            recipe = Recipe("nested", tests=tests or bool(previous and previous.tests))
            if previous and (previous.sort or previous.fold):
                return (recipe.render() + "\n\nI kept insertion order because these objects "
                        "need a comparison key. Which field should I use?", recipe)
    if previous and previous.operation in {"unique", "nested"} and re.fullmatch(
            r"(?:keep|preserve|return) (?:only )?(?:the )?first (?:appearance|occurrence|one)(?: of each (?:item|value))?", q):
        if previous.sort:
            previous = replace(previous, sort="")
        return previous.render(), previous
    if not recipe and previous and len(q) < 120 and (tests or fold or order or explain):
        if not re.search(r"\b(it|that|this|them|result|output|tests?)\b", q):
            return None
        recipe = previous
    if not recipe:
        return None
    if recipe.operation == "nested" and (order or fold):
        return "Which field should be the comparison key?", recipe
    if recipe.operation == "count" and fold:
        return ("Changing case leaves the total word count unchanged. Do you want "
                "a frequency table that groups words like Apple and apple?", recipe)
    if order and recipe.operation != "unique":
        return "Should I sort the words alphabetically or by frequency?", recipe
    recipe = replace(recipe, fold=recipe.fold or fold, tests=recipe.tests or tests,
                     sort=order or recipe.sort)
    return recipe.render(explain), recipe


def _social_turn(q, previous):
    from .explanations import TIDES
    # Keep clause boundaries: a compliment after a question is not its topic.
    lead = re.split(r"[?!;]", q, maxsplit=1)[0].strip()
    lead = re.sub(r"[, ]+lia$", "", lead)
    lead = " ".join(lead.replace(",", " ").split())
    if re.match(r"^(?:(?:do you know|can you tell me) )?how (?:much |far )?(?:better|smarter|different) (?:you are|you got|you.ve become|your answers are)\b", lead) or re.match(
            r"^(?:have|did|are) (?:you|your (?:answers|replies)) (?:gotten |become |get |improved |getting )?(?:better|smarter|improve|improved)\b", lead):
        return ("My recent updates improved things like remembering details within a chat and following up on Python requests. "
                "I can't measure how much better I am from one conversation. Want to try something together?", "smalltalk", "en", None)
    if re.match(r"^(?:(?:hey|hi) lia[, ]+)?(?:do you (?:want to|wanna|feel like)|would you like to|wanna|want to|let.s) (?:explor(?:e|ing)|cod(?:e|ing)|build(?:ing)? something)\b", lead):
        if re.search(r"\bcode|\bcoding", lead) and "explor" not in lead:
            return ("Let's code. We could build a tiny word counter. Want to try it in Python?", "smalltalk", "en", "code_invite")
        if "explor" in lead and not re.search(r"\bcod(?:e|ing)\b", lead):
            return ("Let's explore. Here's a question to start: why do many coasts get two high tides in a day?", "smalltalk", "en", TIDES)
        return ("I'm up for either. We can explore why tides happen or build a tiny Python word counter. Which sounds better?", "smalltalk", "en", "activity_choice")
    if re.fullmatch(r"(?:no[, ]+)?(?:i meant )?(?:the )?other (?:one|option)", lead):
        if previous == "code_invite":
            return TIDES.overview, "explain", "en", TIDES
        if previous == TIDES:
            return ("Let's code instead. Want to build a tiny Python word counter?", "smalltalk", "en", "code_invite")
        if previous == "activity_choice":
            return ("Which option did you mean: exploring tides or writing a Python word counter?",
                    "smalltalk", "en", previous)
    if previous == "activity_choice":
        choice = re.fullmatch(r"(?:no[, ]+)?(?:i meant )?(?:the )?(first|second)(?: (?:one|option))?(?: please)?", lead)
        if choice:
            lead = "explore" if choice[1] == "first" else "code"
    if isinstance(previous, str) and previous in {"activity_choice", "code_invite"}:
        if lead in {"code", "coding", "let's code", "lets code", "python"}:
            return ("Let's build a word counter. Give me a sentence to use as an example, or ask me to write the Python function.", "smalltalk", "en", "code_invite")
        if lead in {"explore", "exploring", "let's explore", "lets explore"}:
            return ("Let's start with tides. The Moon's gravity helps make the sea rise and fall. Want to know why many coasts see two high tides?", "smalltalk", "en", TIDES)
        if previous == "code_invite" and lead in {"yes", "yeah", "sure", "let's do it"}:
            return (Recipe("count").render(), "how_to_code", "en", Recipe("count"))
    if re.fullmatch(r"(?:(?:thats|that's|it.s) (?:ok|okay)[, ]+)?you (?:dont understand|don't understand|didn.t understand|missed (?:my|the) point|misunderstood(?: me)?)", lead):
        return ("I may have misread your last message. What part should I take another look at?", "smalltalk", "en", previous)
    if re.search(r"\b(fun|something)\b", lead) and re.search(r"\b(?:indoors?|stuck inside|at home)\b", lead) and re.search(r"\b(?:free|costs? nothing|no money)\b", lead):
        return ("Try an indoor scavenger hunt: pick a color and find five things in that shade. Then see if you can find something that matches two of them. No supplies needed.", "smalltalk", "en", None)
    return None


def plan_turn(message, context):
    """Return text, intent, language and bounded next-turn state, or defer."""
    from .grouping import diagnose, grouping
    diagnostic = diagnose(message)
    if diagnostic:
        return diagnostic, "how_to_code", "en", None
    if len(message) > 500 or '\n' in message:
        return None
    q = normalize(message).strip(" .!?")
    if re.fullmatch(r"(?:he+y+|hi+|hello+|yo+|hiya)[ ,]+(?:there|again|buddy|friend|mate|bro|lia again|there lia|there buddy)[ !,.?👋🙂😎]*",q):
        return "Hey! What's on your mind?", "greeting", "en", None
    from .contexts import locations, situation
    from .pipelines import pipeline_turn
    from .explanations import explain_turn
    state = context.get("dialogue")
    from .conversation_skills import conversation
    group = grouping(message, state)
    if group:
        return group[0], "how_to_code", "en", group[1]
    chat = conversation(message, context)
    if chat:
        return chat[0], "smalltalk", "en", chat[1]
    social = _social_turn(q, state)
    if social:
        return social
    place = locations(message.strip(), context)
    if place:
        return place, "memory_query", "en", None
    self_question = re.match(r"^(?:how (?:do|did|can) you|how are you able to) (?:respond|answer|reason|think|work)\b", q)
    if self_question and not re.search(r"\b(to|about|if|when)\b", q[self_question.end():]):
        return ("I use code to recognize what you’re asking, then combine local facts, templates and reasoning rules. "
                "I can carry details such as names and deadlines forward in this chat. "
                "I’m still uneven on open-ended questions. The reasoning details show which steps I recorded.",
                "smalltalk", "en", None)
    lookup = re.fullmatch(r"what (?:does ([\w'-]+) mean|is the meaning of ([\w'-]+))", q)
    if lookup:
        from .language import slang_meaning
        term = lookup[1] or lookup[2]
        meaning = slang_meaning(term)
        if meaning:
            return f'"{term}" means {meaning}.', "what_is", "en", None
    if re.match(r"^(?:(?:what|which meal) (?:can|could|should) (?:i|we) (?:cook|make)|(?:can|could) you help me (?:cook|make))\b", q) and " with " in q:
        ingredients = set(q.rsplit(" with ", 1)[1].split())
        if "lentils" in ingredients and ingredients & {"tomato", "tomatoes"}:
            reply = ("Make a simple lentil and tomato stew. Simmer dried lentils in water until tender, "
                     "then add chopped tomatoes and simmer until they soften. If the lentils are already cooked, "
                     "add them with the tomatoes and heat through. Season with what you have.")
        elif {"beans", "rice"} <= ingredients:
            reply = ("Make a rice and bean bowl. Cook the rice according to its package, then stir in drained "
                     "canned beans and heat through. If both are already cooked, you can reheat them together "
                     "in a microwave-safe bowl. Add seasoning or sauce if you have any.")
        else:
            reply = "I don't have a reliable recipe for that combination yet. What cooking equipment do you have, and which ingredients are already cooked?"
        return reply, "smalltalk", "en", None
    if re.match(r"^how much .+\bshould (?:i|we) (?:add|use|pay|buy)\b", q):
        return ("What are you trying to make or do, and how much are you starting with?",
                "smalltalk", "en", None)
    from .troubleshooting import troubleshoot
    diagnostic = troubleshoot(message, state)
    if diagnostic:
        return diagnostic[0], "smalltalk", "en", diagnostic[1]
    task = situation(message, state)
    if task:
        return task[0], "plan" if "min" in task[0] else "smalltalk", task[1], task[2]
    lesson = explain_turn(q, state)
    if lesson:
        return lesson[0], "explain", "en", lesson[1]
    error = re.search(r"\bKeyError:\s*['\"]([a-zA-Z_]\w{0,47})['\"]", message)
    if error:
        key = error[1]
        return (f"The dictionary has no {key!r} key at that point. Check `record.keys()` just before the lookup. "
                "Is the field required or optional?", "how_to_code", "en", ("missing_key", key))
    if isinstance(state, tuple) and state[0] == "missing_key" and re.search(r"\b(optional|required)\b", q):
        key = state[1]
        if "optional" in q:
            text = f"Use `get` to return None when the field is absent.\n\n```python\nvalue = record.get({key!r})\n```"
        else:
            text = f"Validate at the input boundary.\n\n```python\nif {key!r} not in record:\n    raise ValueError('Missing {key}')\nvalue = record[{key!r}]\n```"
        return text, "how_to_code", "en", None
    program = pipeline_turn(message, state)
    if program:
        return program[0], "how_to_code", "en", program[1]
    if isinstance(state, Recipe) and state.operation == "count" and "case" in context.get("last_text", "") and q in {"yes", "yeah", "please do"}:
        state = Recipe("frequency", fold=True)
        return state.render(), "how_to_code", "en", state
    code = coding(q, state if isinstance(state, Recipe) else None)
    if code:
        return code[0], "how_to_code", "en", code[1]
    project = project_turn(q, state)
    if project:
        return project
    sk = bool(re.search(r"\b(skusku|skuska|pisomku|zajtra|unaven[ay]|v strese|bojim sa)\b", q))
    exam = re.search(r"\b(exams?|midterm|finals|skusku|skuska|pisomku)\b", q)
    tired = re.search(r"\b(exhausted|worn out|drained|burnt out|vycerpan[ay])\b", q)
    stress = re.search(r"\b(nervous|stressed|anxious|worried|v strese|bojim sa)\b", q)
    if re.search(r"\b(not|isn't|never|nie som)\b", q):
        return None
    if state == "rest" and re.search(r"\b(vent|rant|listen|vyrozpravat)\b", q):
        sk = context.get("last_language") == "sk"
        return ("Počúvam. Čo sa stalo?" if sk else "I'm listening. What happened?",
                "smalltalk", "sk" if sk else "en", "listen")
    if state == "listen" and not message.endswith("?") and re.match(
            r"^(?:i |my |they |we |he |she |moj|dnes |mam )", q):
        sk = context.get("last_language") == "sk"
        if sk:
            reply = "To znie náročne. Čo ťa na tom trápi najviac?"
        elif re.search(r"\b(deadline|schedule|plans?)\b", q) and re.search(
                r"\b(changed|moved|shifted|cancelled)\b", q):
            reply = "It's hard to plan when the timing keeps changing. How did that affect you?"
        else:
            reply = "What part of that has been weighing on you most?"
        return reply, "smalltalk", "sk" if sk else "en", None
    if state == "exam" and re.search(r"\b(first|start|begin|prve|zacat|ako dalej)\b", q):
        sk = context.get("last_language") == "sk"
        text = ("Zavri poznámky a skús odpovedať na jednu otázku z pamäti. Potom si skontroluj, čo ti chýbalo. Z akého predmetu je skúška?"
                if sk else "Close your notes and try one practice question from memory. Check what you missed and review just that gap. What subject is the exam in?")
        return text, "smalltalk", "sk" if sk else "en", "subject"
    if state == "subject" and q in {"math", "maths", "algebra", "matematika", "matiky", "z matematiky"}:
        sk = context.get("last_language") == "sk"
        text = ("Skús vyriešiť 3x + 5 = 20. Čo odčítaš z oboch strán ako prvé?"
                if sk else "Try solving 3x + 5 = 20. What would you subtract from both sides first?")
        return text, "smalltalk", "sk" if sk else "en", "algebra"
    if state == "algebra" and q in {"5", "five", "pat", "subtract 5"}:
        sk = context.get("last_language") == "sk"
        return ("Áno. Ostane 3x = 15, takže x = 5." if sk else
                "Exactly. That leaves 3x = 15. Divide both sides by 3 to get x = 5."), "smalltalk", "sk" if sk else "en", None
    if not re.search(r"\b(i|im|my|som|mam|ma|bojim)\b", q):
        return None
    if exam and (stress or tired or "tomorrow" in q or "zajtra" in q):
        start = ("Je pochopiteľné, že máš obavy. " if sk else "Exam nerves are rough. ") if stress else ""
        pause = ("Najprv si daj pauzu. " if sk else "Take a breather first. ") if tired or state == "rest" else ""
        plan = ("Vyber si jednu neistú tému a skús krátke precvičenie. Čo ti robí najväčší problém?"
                if sk else "Pick one topic you feel shaky on for a short practice round. Which part worries you most?")
        return start + pause + plan, "smalltalk", "sk" if sk else "en", "exam"
    if tired:
        source = "School" if "school" in q else "Work" if "work" in q else "Today"
        return (("Znie to ako náročný deň. Chceš sa vyrozprávať alebo vymyslieť, čo môže počkať?"
                 if sk else f"{source} sounds like it took a lot out of you. Want to vent or figure out what can wait?"),
                "smalltalk", "sk" if sk else "en", "rest")
    return None


def profile_note(message, memory, context):
    """Recognize personal attributes without turning them into world facts."""
    if len(message) > 250 or "\n" in message:
        return None
    raw = message.strip().rstrip(".!?")
    q = normalize(raw).replace("’", "'")
    q = re.sub(r"^(?:hey|hello|hi|ahoj|cau)[,!]? ", "", q)
    prefix = re.match(r"^(remember|zapamataj si|actually|correction|oprava|vlastne)[:,]? (?:that |ze )?", q)
    body = q[prefix.end():] if prefix else q
    sk = bool(re.search(r"\b(volam|meno|moja|moje|moj|rad|rada|zapamataj|zabudni)\b", q))
    lang = "sk" if sk else "en"
    body = body.replace("favourite", "favorite").replace("colour", "color")
    body = re.sub(r"\b(?:moja|moj|moje) obluben[aye] ", "my favorite ", body)
    body = body.replace("favorite farba", "favorite color").replace("moje meno", "my name")
    slot = r"my (?:name|hobby|city|(?:favorite|preferred) [\w -]{1,30})"
    forget = re.fullmatch(rf"(?:forget|zabudni) ({slot})", body)
    ask = re.fullmatch(rf"(?:what is|what's|do you remember|ak[aye] je|co je) ({slot})", body)
    field = ask[1] if ask else None
    if body in {"ako sa volam", "what do you call me", "who am i"}:
        field = "my name"
    elif body in {"what do i like doing", "what do i enjoy", "what do i like", "co mam rad", "co mam rada"}:
        field = "my hobby"
    if forget and not message.endswith("?"):
        field = forget[1]
        existed = memory.forget("definition:" + field)
        local = context.get("notes", {}).pop(field, None)
        context.get("frames", {}).get("first_notes", {}).pop(field, None)
        if context.get("last_note") == field:
            context["last_note"] = None
        if existed or local:
            return ("Údaj odstránený. Správy ostali v histórii." if sk else
                    "Removed the note. Earlier messages remain in chat history."), "memory_query", lang, None
    if field:
        value = context.get("notes", {}).get(field) or memory.recall("definition:" + field)
        if not value:
            return ("Tento údaj tu nemám uložený." if sk else
                    f"I don't have a saved value for {field.replace('my ', 'your ', 1)}."), "memory_query", lang, None
        if field == "my name":
            text = f"Voláš sa {value}." if sk else f"Your name is {value}."
        elif field == "my hobby":
            text = f"Spomínaš {value}." if sk else f"You said you enjoy {value}."
        else:
            text = f"Podľa teba je to {value}." if sk else f"Your {field[3:]} is {value}."
        return text, "memory_query", lang, None
    if message.rstrip().endswith("?"):
        return None
    match = re.fullmatch(rf"({slot}) (?:is|je) (.+)", body)
    intro = re.fullmatch(r"(?:call me|volam sa) ([\w'-]+(?: [\w'-]+){0,2})", body)
    likes = re.fullmatch(r"(?:i like|i love|i enjoy|mam rad|mam rada) (.{2,70})", body)
    if match:
        field, value = match.groups()
    elif intro:
        field, value = "my name", intro[1]
    elif likes and likes[1] not in {"you", "it", "that", "this"}:
        field, value = "my hobby", likes[1]
    else:
        return None
    if field == "my name" and len(value.split()) > 4:
        return None
    if re.search(r"\b(?:not|nie|isn't|was|but|ale)\b", value):
        return None
    value = " ".join(raw.split()[-len(value.split()):])
    explicit = prefix and prefix[1] in {"remember", "zapamataj si"}
    if explicit:
        context.get("frames", {}).get("first_notes", {}).pop(field, None)
        memory.remember("definition:" + field, value)
        context.get("notes", {}).pop(field, None)
        text = f"Uložené: {value}." if sk else f"Saved for future chats: {value}."
    else:
        notes = context.setdefault("notes", {})
        if notes.get(field) and notes[field] != value:
            original = context.setdefault("frames", {}).setdefault("first_notes", {})
            original.setdefault(field, notes[field])
        notes[field] = value
        if len(notes) > 32:
            context.get("frames", {}).get("first_notes", {}).pop(next(iter(notes)), None)
            del notes[next(iter(notes))]
        if field == "my name":
            text = f"Teší ma, {value}!" if sk else f"Nice to meet you, {value}!"
        elif field == "my hobby":
            text = f"Čo ťa na tom najviac baví?" if sk else f"What do you enjoy most about {value}?"
        else:
            text = f"V tomto chate si zapamätám {value}." if sk else f"I'll remember {value} for this chat."
    context["last_note"] = field
    return text, "teach_fact", lang, None


def personal_note(message, memory, context):
    """Exact personal definitions. Explicit instructions persist, casual ones stay local."""
    if len(message) > 400 or "\n" in message:
        return None
    raw = message.strip().rstrip(".!?")
    q = normalize(raw)
    sk = bool(re.search(r"\b(zapamataj|znamena|co je|vlastne|oprava|zabudni|nauc)\b", q))
    notes = dict(context.get("notes", {}))
    last = context.get("last_note")
    lookup = re.fullmatch(r"(?:what does (.+?) mean|(?:what is|what's|who is|co je|co znamena|what do you remember about) (.+))", q)
    named = re.fullmatch(r"my ([\w -]{1,32}) is (?:called|named) (.{1,60})", raw, re.I)
    if not named:
        named = re.fullmatch(r"(?:by the way[, ]+)?i call my ([\w-]+) (.{1,60})", raw, re.I)
    if named and not message.rstrip().endswith("?") and 0 < len(named[1].split()) <= 5:
        item = "my " + normalize(named[1]).strip()
        name = named[2].strip(" \"'")
        if not name or len(name.split()) > 5:
            return None
        previous = normalize(notes.get(item, ""))
        if notes.get(previous) == item:
            notes.pop(previous, None)
        notes.update({item: name, normalize(name): item})
        while len(notes) > 32:
            del notes[next(iter(notes))]
        context.update(notes=notes, last_note=item)
        return f"Got it. Your {named[1].strip()} is called {name}.", "teach_fact", "en", None
    recall_name = re.fullmatch(r"what(?: is|'s) my (.+?) (?:called|named)", q)
    if recall_name:
        return personal_note(f"what is my {recall_name[1]}?", memory, context) or (
            f"I don't have a name saved for your {recall_name[1]}. What do you call it?",
            "memory_query", "en", None)
    if lookup:
        term = lookup[1] or lookup[2]
        term = last if term in {"it", "that", "to"} else term
        if not term:
            return None
        value = notes.get(term) or memory.recall("definition:" + term)
        if value:
            return (("Podľa teba" if sk else "From your notes") + f", {term} → {value}.",
                    "memory_query", "sk" if sk else "en", None)
        return None
    if message.rstrip().endswith("?"):
        return None
    forget = re.fullmatch(r"(?:forget the definition of|zabudni definiciu) (.+)", q)
    if forget:
        key = forget[1]
        removed = memory.forget("definition:" + key)
        if notes.pop(key, None) or removed:
            context["notes"] = notes
            context["last_note"] = None
            return ("Definícia odstránená." if sk else "Definition removed.",
                    "memory_query", "sk" if sk else "en", None)
        return None
    prefix = re.match(r"^(remember|learn|zapamataj si|nauc sa|correction|actually|oprava|vlastne)[:,]? (?:that |ze )?", q)
    body = q[prefix.end():] if prefix else q
    definition = re.fullmatch(r"([\w '-]{1,60}?) (means|stands for|znamena|is|je) (.+)", body)
    if not definition or not definition[1].strip() or definition[1].split()[0] in {"what", "who", "where", "why", "how", "co", "kto", "this"}:
        return None
    correction = prefix and prefix[1] in {"correction", "actually", "oprava", "vlastne"}
    if definition[2] in {"is", "je"} and not prefix:
        return None
    term = definition[1]
    if term in {"it", "that", "to"}:
        if not last:
            return None
        term = last
    # Keep original capitalization and accents in the value.
    value = " ".join(raw.split()[-len(definition[3].split()):])
    key = "definition:" + term
    old = memory.recall(key)
    persist = bool(prefix and (not correction or old))
    if old and old != value and not correction:
        return ((f"Mám uložené „{old}“. Pre zmenu napíš „oprava: {term} znamená {value}“." if sk else
                 f"Your saved definition is “{old}”. To replace it, say “correction: {term} means {value}”."),
                "memory_query", "sk" if sk else "en", None)
    if persist:
        memory.remember(key, value)
        notes.pop(term, None)
    else:
        notes[term] = value
        if len(notes) > 32:
            del notes[next(iter(notes))]
    context.update(notes=notes, last_note=term)
    label = ("Uložené" if sk else "Stored") if persist else ("V tomto chate" if sk else "In this chat")
    return f"{label}: {term} → {value}.", "teach_fact", "sk" if sk else "en", None


def project_turn(q, state):
    """Turn a vague project request into one small, testable next step."""
    crash = re.search(r"\b(crash(?:es|ed|ing)?|freezes?|fails?|broken|doesn't work)\b", q)
    if crash and re.search(r"\b(debug|error|app|button|menu|code|script|python|startup|android|windows)\b", q):
        action = re.search(r"\b(?:when|after|while|on) (.{2,70})$", q)
        trigger = f" ({action[1]})" if action else ""
        return (f"Let's isolate the failure{trigger}. Reopen the app and repeat just that action. "
                "Does it fail every time? Send the last error line with personal details removed.",
                "help_request", "en", "debug")
    if state == "debug" and q in {"yes", "every time", "always", "yep"}:
        return ("Good, it's reproducible. Put a log at the start of the handler and another "
                "after its first operation. Which one appears before the crash?",
                "help_request", "en", None)
    if state == "debug" and q in {"no", "sometimes", "only sometimes"}:
        return ("Compare one good run with one failure. Record the input, network state and "
                "whether the app was just opened. Which condition changed?", "help_request", "en", None)
    goal = re.search(r"\b(?:i want to|i wanna|let's|lets|help me|can we|i'd like to) "
                     r"(?:build|make|create|design) (?:a |an )?(.{3,90})$", q)
    if goal:
        project = goal[1]
        if re.search(r"\b(budget|expense|spending)\b", project):
            step = "Enter two purchases, group them by category and check the total against the receipts."
        elif re.search(r"\b(game|platformer|racer)\b", project):
            step = "Make one playable round with one control, a win condition and a restart button."
        elif re.search(r"\b(tracker|journal|planner|todo)\b", project):
            step = "Add one entry, close the app and check that the entry survives reopening."
        elif re.search(r"\b(site|website|portfolio|page)\b", project):
            step = "Start with a mobile page that shows one example and one clear next action."
        else:
            return None
        return (f"For {project}, start with one working example. {step} "
                "Would you like to plan the interface or the data first?", "plan", "en", ("project", project))
    if isinstance(state, tuple) and state[0] == "project":
        if q in {"data", "the data", "data first", "the data first"}:
            fields = ("date, amount in cents, category and description" if
                      re.search(r"\b(budget|expense|spending)\b", state[1]) else "a unique ID, a name and a status")
            return f"For {state[1]}, start with {fields}. What would one real example look like?", "plan", "en", None
        if q in {"interface", "the interface", "ui", "ui first"}:
            return (f"Sketch {state[1]} on one screen. Put the primary action within thumb reach "
                    "and show the result immediately above it. What should that action do?",
                    "plan", "en", None)
    return None
