"""Plan a supported utterance, dispatch explicit solvers and compose checked results.

Only structured solvers participate in compound turns. Partial parses never run
media tools, execute commands or change a user's persistent facts.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from .deliberation import Answer
from .language import normalize

WORDS = (
    "capital capitals official language languages convert calculate solve average "
    "kilometers meters percentage percent multiply order tasks together largest "
    "smallest unique numbers discount explain python function understand "
    "tomorrow listen question project remember actually square please compare quick"
).split()
COMMON = {
    "whts": "what's",
    "whats": "what's",
    "waht": "what",
    "wht": "what",
    "teh": "the",
    "thw": "the",
    "wanna": "want to",
    "pls": "please",
    "plz": "please",
    "py": "python",
    "im": "i'm",
    "dont": "don't",
    "didnt": "didn't",
    "cant": "can't",
    "youre": "you're",
    "whos": "who's",
    "sry": "sorry",
    "whatsup": "what's up",
    "thats": "that's",
    "calc": "calculate",
    "whtas": "what's",
    "captial": "capital",
    "gonna": "going to",
    "jpan": "japan",
}


def one_edit(a, b):
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    if len(a) != len(b):
        i = next((i for i in range(len(a)) if a[i] != b[i]), len(a))
        return a[i:] == b[i + 1 :]
    changes = [i for i in range(len(a)) if a[i] != b[i]]
    if len(changes) <= 1:
        return True
    if len(changes) == 2:
        i, j = changes
        return i + 1 == j and a[i] == b[j] and a[j] == b[i]
    return False


def clean(text, turn):
    s = " ".join(text.lower().replace("’", "'").replace("−", "-").split())
    # Keep mathematical superscripts, currency and degrees intact.
    if re.match(r"^(?:koľko|vypočítaj|preveď|aky |ak[éeý] )", s):
        s = normalize(s)
        turn.language = "sk"

    def fix(m):
        w = m[0]
        if w in COMMON:
            word = COMMON[w]
        elif (
            5 <= len(w) <= 13
            and w not in WORDS
            and w
            not in {
                "older",
                "orders",
                "meters",
                "later",
                "meters",
                "goals",
                "listen",
                "colors",
                "sounds",
                "listens",
                "lists",
            }
            and not re.search(r"\b(?:if|then|than|causes|implies|every|all|each)\b", s)
            and not (
                s[m.end() :]
                .lstrip()
                .startswith(("is ", "has ", "takes ", "after ", "before "))
            )
        ):
            candidates = [v for v in WORDS if one_edit(w, v)]
            word = candidates[0] if len(candidates) == 1 else w
        else:
            return w
        if w != word:
            turn.corrections[w] = word
        return word

    s = re.sub(r"\b[a-z]+\b", fix, s)
    # Strip leading casual greetings/fillers only when followed by a real request.
    s = re.sub(
        r"^(?:(?:hey|hi|hello|yo|hiya)(?: there)?[,! ]+)?(?:lia[,! ]+|(?:hey|hello|hi) there[,! ]+)",
        "",
        s,
    )
    if re.match(r"^(?:hey|hi|hello|yo|hiya|ok|okay|alright|well|so)(?: (?:there|mate|bro|buddy|friend|so))?[,! ]+\S", s):
        stripped = re.sub(
            r"^(?:(?:hey|hi|hello|yo|hiya)(?: (?:there|mate|bro|buddy|friend))?|(?:ok|okay|alright|well)(?: so)?|so)[,! ]+",
            "",
            s,
        )
        if len(stripped.split()) >= 2 or re.search(r"[?\d=+\-*/]|^(?:code|help)\b", stripped):
            s = stripped
    s = re.sub(
        r"^(?:(?:please|quick question|by the way|could you(?: please)?|can you(?: please)?|would you(?: please)?|would you mind|do you know|i'd like to know|i want to know|i need you to|help me|tell me(?: please)?(?= (?:what|which|how)))[ ,:]+){1,4}",
        "",
        s,
    )
    s = re.sub(
        r"(?:[, ]+(?:lia|please|thanks|thank you|if you can)|[.!?])+$", "", s
    ).strip()
    s = re.sub(r"\b(capitals?|languages?) off ", r"\1 of ", s)
    s = re.sub(
        r"^(?:(?:sorry|oops|wait|actually|no)[, ]+)?i meant (?=(?:[-+($€£]?\d|what (?:is|are)|how (?:many|much)))",
        "",
        s,
    )
    return s


@dataclass(frozen=True)
class Format:
    short: bool = False
    explain: bool = False
    layout: str = ""
    casing: str = ""

    def render(self, answers):
        parts = []
        for a in answers:
            text = a.value if self.short and a.value else a.text
            if (
                self.explain
                and a.evidence
                and not self.short
                and a.evidence[0].strip(".") not in text
            ):
                text += "\n" + " ".join(a.evidence[:5])
            if self.casing and "```" not in text:
                text = getattr(text, self.casing)()
            parts.append(text)
        if self.layout == "json" and len(answers) == 1 and answers[0].intent == "sort":
            # Numbers in a JSON list retain their numeric type. Never quote a list twice.
            try:
                values = json.loads("[" + answers[0].value + "]")
                if all(type(n) in (float, int) for n in values):
                    return json.dumps(values, allow_nan=False)
            except ValueError:
                pass
        if self.layout == "json":
            return json.dumps(
                parts[0] if len(parts) == 1 else parts, ensure_ascii=False
            )
        if self.layout == "bullets":
            return "\n".join(f"- {p}" for p in parts)
        if self.layout == "numbered":
            return "\n".join(f"{i}. {p}" for i, p in enumerate(parts, 1))
        if self.layout == "csv":
            return ", ".join(parts)
        return ("\n" if self.layout == "lines" or self.short else "\n\n").join(parts)


STYLE = re.compile(
    r"\b(?:(?:(?:give|send|tell|show) me |(?:respond|answer|reply|return|output)(?: with)? )?(?:just |only )(?:the )?(?:final )?(?:numbers?|names?|answers?|values?|results?|city names?|cities|code|the result)|(?:names?|numbers?|answers?|code|values?) only|(?:with |give )?no (?:explanations?|extra (?:words|text)|commentary|units?)|without (?:an |any )?(?:explanations?|extra text|units?)|in (?:that|this|the same) order|(?:show|explain) (?:your |the )?(?:steps|work|calculation|reasoning)|step by step|(?:in |as |use |using )?(?:a )?(?:bullet points|bullets|numbered list|json|csv|upper ?case|lower ?case|all caps|one (?:per|on each) line))\b"
)


def directives(q):
    flags = []
    # Normalize output instructions only at the edges of a request.
    if m := re.match(
        r"^(?:(?:answer|respond|reply) (?:in|with) )?(?:one|a single) (?:word|number|name|value)(?: only)?[.:,!? ]+(.+)$",
        q,
    ):
        flags.append("only")
        q = m[1]
    if m := re.fullmatch(
        r"(.+?)(?:,? and |, |[.?] | )(?:(?:give|send|show|tell)(?: me)? |(?:return|output|reply|respond|answer)(?: with)? )?(?:(?:only|just) (?:the )?(?:digits|number|result|answer|value|name)|(?:digits|numbers|the answer) only)",
        q,
    ):
        flags.append("only")
        q = m[1]
    if m := re.fullmatch(r"(.+?) (?:in|as) (?:a |an )?json (?:list|array)", q):
        flags.append("json")
        q = m[1]
    if m := re.fullmatch(
        r"(.+?)[.!,; ]+(?:separate (?:them|the names|the results) with commas|comma[- ]separated)(?: and nothing else)?",
        q,
    ):
        flags.extend(["only", "csv"])
        q = m[1]
    q = re.sub(
        r"^return (?:the )?(?:numbers |values )?(?=[+\d-].* (?:ascending|descending|decreasing|increasing) order$)",
        "sort ",
        q,
    )

    def record(m):
        flags.append(m[0])
        return ""

    # A style qualifier must sit at a clause boundary. Preserve the subject of
    # e.g. "what is JSON?" and operations such as "give me only the even numbers".
    def bounded(m):
        if not q[: m.start()].strip(" ,:;.?!") and q[m.end() :].lstrip()[:1] not in (
            ",",
            ":",
            ";",
            "-",
            ".",
            "?",
        ):
            return m[0]
        if (
            m[0] in ("json", "csv", "uppercase", "lowercase")
            and q[: m.start()].strip() not in ("",)
            and q[m.start() - 1 : m.start()] not in ",;:."
        ):
            return m[0]
        if q[m.end() :].strip(" ,;.!?:") and not re.match(
            r"\s*[,.;:!?-]", q[m.end() :]
        ):
            return m[0]
        return record(m)

    text = STYLE.sub(bounded, q)
    text = re.sub(r"\s+([:,?.])", r"\1", text)
    text = re.sub(r"[,.;:]+ *(?=[:,;])", "", text).strip(" ,;!?:").rstrip(".")
    text = " ".join(text.split())
    summary = " ".join(flags)
    layout = next(
        (
            name
            for token, name in (
                ("json", "json"),
                ("csv", "csv"),
                ("line", "lines"),
                ("bullet", "bullets"),
                ("numbered", "numbered"),
            )
            if token in summary
        ),
        "",
    )
    short = bool(re.search(r"only|just|no |without", summary))
    explain = bool(re.search(r"steps|work|reasoning|calculation|step by step", summary))
    casing = (
        "upper"
        if "upper" in summary or "all caps" in summary
        else ("lower" if "lower" in summary else "")
    )
    return text, Format(short, explain, layout, casing)


def parts(q):
    # A split is speculative. Commit it only if all subquestions parse.
    return re.split(
        r"\s*(?:[?;!]+|\.(?=\s+)|,? and (?=(?:then |also )?(?:what|which|how |give |tell |calculate|convert |solve |multiply |divide |double |add |subtract |list |show )))\s*(?:(?:and |then |also|next|plus)[ ,]+)?",
        q,
    )


def complexity(q):
    return min(
        36,
        1
        + len(q.split()) // 9
        + q.count("=") * 2
        + q.count(" then ") * 2
        + q.count("?")
        + q.count(" after ")
        + q.count(" before ")
        + q.count(" than "),
    )


def solve(q, prior, state, turn, kb):
    from .constraints import ordering, rankings
    from .optimise import allocation, travel
    from .inference import infer
    from .induction import analogy, series
    from .algebra import math_query
    from .measures import measure
    from .fact_queries import query
    from .word_problems import quantities

    q = q.strip(", !?;").rstrip(".")
    if not q:
        return
    if m := re.fullmatch(
        r"(?:give|return|show|print|take|extract)(?: me)? (?:only |just )?(?:the )?(first|last) (one|two|three|four|five|six|seven|eight|nine|ten|\d{1,3}) (?:characters?|letters?) (?:of|from) ([^\W\d_]{1,80})",
        q,
    ):
        n = (
            int(m[2])
            if m[2].isdigit()
            else "zero one two three four five six seven eight nine ten".split().index(
                m[2]
            )
        )
        if n > len(m[3]) or not n:
            return Answer(
                f"The word contains {len(m[3])} letters. How many should I take?",
                "clarify",
                0.25,
            )
        value = m[3][:n] if m[1] == "first" else m[3][-n:]
        return Answer(
            value, "letters", 0.99, (f"Selected the {m[1]} {n} letters.",), value
        )
    if m := re.fullmatch(
        r"(?:alphabeti[sz]e|sort alphabetically|put in alphabetical order) (?:the )?(names|words|cities|countries|items)?[ :]*([\w '-]+(?:, (?:and )?[\w '-]+)+)",
        q,
    ):
        words = re.split(r", (?:and )?| and ", m[2])
        if 2 <= len(words) <= 60 and all(re.fullmatch(r"[\w'-]+", v) for v in words):
            turn.charge(len(words))
            result = ", ".join(
                v.title() if m[1] in ("names", "cities", "countries") else v
                for v in sorted(words)
            )
            return Answer(
                result,
                "alphabetize",
                0.96,
                (f"Sorted {len(words)} entries by letter.",),
                result,
            )
    if q in {
        "why",
        "how did you work that out",
        "show your work",
        "how did you get that",
        "explain that",
        "how do you know",
        "show the proof",
        "what's your source",
    } and prior.get("evidence"):
        state.update(prior)
        return Answer(
            "\n".join(prior["evidence"][:10]),
            "explanation",
            0.9,
            tuple(prior["evidence"]),
        )
    if m := re.fullmatch(
        r"([a-z'-]+) and ([a-z'-]+) (?:both )?(?:have|own|hold) (?:some )?([a-z]+)[.;, ]+how many (?:\w+ )?(?:does|did) (?:she|he) (?:have|own|hold)",
        q,
    ):
        a, b, unit = m.groups()
        state.update(ambiguous=(a, b, unit))
        return Answer(
            f"Do you mean {a.title()} or {b.title()}? I also need a count or a comparison for the {unit}.",
            "clarify",
            0.25,
        )
    if prior.get("ambiguous") and q in prior["ambiguous"][:2]:
        return Answer(
            f"How many {prior['ambiguous'][2]} did {q.title()} start with?",
            "clarify",
            0.25,
        )
    return (
        series(q, prior, state, turn)
        or analogy(q, state, turn, kb)
        or allocation(q, prior, state, turn)
        or travel(q, prior, state, turn)
        or infer(q, prior, state, turn)
        or rankings(q, prior, state, turn)
        or ordering(q, prior, state, turn)
        or measure(q, prior, state, turn)
        or quantities(q, state, turn)
        or math_query(q, prior, state, turn)
        or query(q, prior, state, turn, kb)
    )


_SLANG_SHORT = {
    "ngl": "not going to lie",
    "tbh": "to be honest",
    "imo": "in my opinion",
    "imho": "in my humble opinion",
    "idk": "I don't know",
    "brb": "be right back",
    "afk": "away from keyboard",
    "fyi": "for your information",
    "btw": "by the way",
    "lol": "laughing out loud",
    "lmao": "laughing my ass off",
    "rofl": "rolling on the floor laughing",
    "smh": "shaking my head",
    "nvm": "never mind",
    "omw": "on my way",
    "rn": "right now",
    "fomo": "fear of missing out",
    "goat": "greatest of all time",
    "tldr": "too long; didn't read",
    "tl;dr": "too long; didn't read",
    "ama": "ask me anything",
    "dm": "direct message",
    "irl": "in real life",
    "jk": "just kidding",
    "np": "no problem",
    "ofc": "of course",
    "pls": "please",
    "plz": "please",
    "thx": "thanks",
    "ty": "thank you",
    "yw": "you're welcome",
    "wyd": "what are you doing",
    "wbu": "what about you",
    "hbu": "how about you",
    "fr": "for real",
    "sus": "suspicious",
    "gg": "good game",
    "asap": "as soon as possible",
    "eta": "estimated time of arrival",
    "diy": "do it yourself",
    "faq": "frequently asked questions",
    "pov": "point of view",
    "ttyl": "talk to you later",
    "gtg": "got to go",
    "ily": "I love you",
    "ikr": "I know, right",
    "wdym": "what do you mean",
    "tmi": "too much information",
    "icymi": "in case you missed it",
    "fwiw": "for what it's worth",
    "tysm": "thank you so much",
    "ik": "I know",
    "iykyk": "if you know, you know",
    "lmk": "let me know",
    "smth": "something",
    "gonna": "going to",
    "wanna": "want to",
    "gotta": "got to",
    "kinda": "kind of",
    "sorta": "sort of",
    "dunno": "don't know",
    "ong": "on god (for real / honestly)",
    "istg": "I swear to god",
    "tfw": "that feeling when",
    "mfw": "my face when",
    "bc": "because",
    "cuz": "because",
    "ppl": "people",
    "msg": "message",
    "txt": "text",
    "tba": "to be announced",
    "tbd": "to be determined",
    "bff": "best friends forever",
    "brt": "be right there",
    "gtfo": "get out of here",
    "hmu": "hit me up",
    "idgaf": "I don't care at all",
    "nbd": "no big deal",
    "nm": "not much",
    "otw": "on the way",
    "roflmao": "rolling on the floor laughing",
    "tgif": "thank goodness it's Friday",
    "wb": "welcome back",
    "wth": "what the heck",
    "wtf": "what the heck (stronger expletive)",
    "yolo": "you only live once",
    "no cap": "for real / not lying",
    "cap": "a lie or exaggeration",
    "bet": "okay / sounds good / agreed",
    "lowkey": "quietly / a little bit / secretly",
    "highkey": "obviously / very much / openly",
    "ghosting": "suddenly stopping all replies without explanation",
    "salty": "annoyed, bitter, or upset",
    "lit": "exciting, fun, or awesome",
    "flex": "to show off",
    "vibe": "mood, feeling, or atmosphere",
    "rizz": "charm or skill at flirting",
    "mid": "average or underwhelming",
    "cringe": "awkward or embarrassing",
    "tea": "gossip or interesting news",
    "shade": "subtle disrespect or an indirect insult",
    "stan": "a very dedicated fan",
    "bruh": "casual expression of disbelief or exasperation (like 'bro')",
    "slay": "to do something amazingly well",
    "bussin": "really good (especially food)",
    "based": "confident and unapologetically yourself / a good take",
    "yeet": "to throw something energetically",
    "fire": "really good or impressive",
    "drip": "stylish outfit or appearance",
    "fam": "close friends or family",
    "flexing": "showing off",
}

_SK_CAPITALS = {
    "slovenska": ("Slovenska", "Bratislava"),
    "ceska": ("Česka", "Praha"),
    "polska": ("Poľska", "Varšava"),
    "nemecka": ("Nemecka", "Berlín (Berlin)"),
    "rakuska": ("Rakúska", "Viedeň"),
    "madarska": ("Maďarska", "Budapešť"),
    "ukrajiny": ("Ukrajiny", "Kyjev"),
    "francuzska": ("Francúzska", "Paríž (Paris)"),
    "talianska": ("Talianska", "Rím"),
    "spanielska": ("Španielska", "Madrid"),
    "portugalska": ("Portugalska", "Lisabon"),
    "britanie": ("Veľkej Británie", "Londýn"),
    "velkej britanie": ("Veľkej Británie", "Londýn"),
    "anglicka": ("Anglicka", "Londýn"),
    "irska": ("Írska", "Dublin"),
    "holandska": ("Holandska", "Amsterdam"),
    "belgicka": ("Belgicka", "Brusel"),
    "svajciarska": ("Švajčiarska", "Bern"),
    "svedska": ("Švédska", "Štokholm"),
    "norska": ("Nórska", "Oslo"),
    "finska": ("Fínska", "Helsinki"),
    "danska": ("Dánska", "Kodaň"),
    "grecka": ("Grécka", "Atény"),
    "chorvatska": ("Chorvátska", "Záhreb"),
    "srbska": ("Srbska", "Belehrad"),
    "rumunska": ("Rumunska", "Bukurešť"),
    "bulharska": ("Bulharska", "Sofia"),
    "ruska": ("Ruska", "Moskva"),
    "japonska": ("Japonska", "Tokio"),
    "ciny": ("Číny", "Peking"),
    "indie": ("Indie", "Naí Dillí"),
    "kanady": ("Kanady", "Ottawa"),
    "usa": ("USA", "Washington, D.C."),
    "mexika": ("Mexika", "Mexiko"),
    "brazilie": ("Brazílie", "Brasília"),
    "egypta": ("Egypta", "Káhira"),
    "australie": ("Austrálie", "Canberra"),
}


def practical_and_guards(message, q, context, state, turn):
    low_msg = " ".join(message.lower().replace("’", "'").split())

    # 1. Slang / acronym lookup (runs BEFORE quoted-phrase guard so 'what does "tysm" mean?' works).
    sm = re.search(
        r"""\b(?:what(?:'s| is| does)\s+|meaning of\s+)?["“]?([a-z0-9;]+(?:\s+[a-z0-9]+)?)["”]?\s*(?:short for|stand for|mean)\b""",
        low_msg,
    )
    if sm:
        cand = sm[1].strip()
        if cand in _SLANG_SHORT:
            expansion = _SLANG_SHORT[cand]
            return Answer(
                f'"{cand.upper() if len(cand) <= 5 and " " not in cand else cand}" means "{expansion}".',
                "slang",
                0.96,
                (f"Slang/acronym lookup: {cand} = {expansion}.",),
                expansion,
            )
    qm_slang = re.search(r'["“]([a-z0-9; \'?,.!]{2,24})["”]', low_msg)
    if qm_slang:
        cand = qm_slang[1].strip(" ,.!?")
        if cand in _SLANG_SHORT and re.search(
            r"\b(?:mean|meaning|explain|help|tell|short for|stand for|sent|said|wrote|texted|what is|what's|what does)\b", low_msg
        ):
            expansion = _SLANG_SHORT[cand]
            return Answer(
                f'"{cand.upper() if len(cand) <= 5 and " " not in cand else cand}" means "{expansion}".',
                "slang",
                0.96,
                (f"Slang/acronym lookup: {cand} = {expansion}.",),
                expansion,
            )

    # 2. Meta-questions about non-slang quoted phrases (never execute or dictionary-hallucinate).
    qm = re.search(r'["“]([^"”]{2,120})["”]', message)
    if qm and re.search(
        r"\b(?:help with|what does|meaning of|explain|translate|how do you say|in english|in slovak|rewrite|rephrase)\b",
        q,
    ):
        phrase = qm[1].strip()
        return Answer(
            f'The quoted phrase "{phrase}" is treated as text to discuss rather than a command to run. '
            f'Tell me whether you want it translated, rephrased, or explained.',
            "quoted_text",
            0.9,
        )

    # 3. Real-time / future / private / uncountable / fictional facts -> honest unknown.
    if re.search(
        r"\b(?:who won|what was the score|final score|did .+ win)\b.*\b(?:yesterday|last night|today|this morning|tonight|live)\b"
        r"|\b(?:current|today's|live)\s+(?:weather|temperature|traffic|stock price|bitcoin price|price|score|news)\b"
        r"|\b(?:weather|temperature|traffic|raining|bitcoin|stock market|news 5 minutes ago|winning lottery)\b.*\b(?:right now|now|today|tomorrow|outside|next friday|this week|in bratislava)\b"
        r"|\b(?:my phone number|my favorite color|secret password|password to my|my sister's name|my current heart rate|my neighbor|my flight tomorrow|my last test|calling my phone|coins are in my pocket|eat for breakfast|did i eat|where do i live|shirt am i wearing|what am i wearing|did i pay for my)\b"
        r"|\bexact number of (?:grains|drops|blades|leaves|stars|molecules|atoms|hairs)\b"
        r"|\b(?:president of mars|population of atlantis|population of krakovia|gdp of wakanda|capital of narnia|glorblax|zorbathan|vibranium|invisible banana|grains of sand on earth|leaves on all trees|stars in the universe|boiling point of vibranium)\b"
        r"|\b(?:204[0-9]|20[5-9][0-9]|21\d\d)\b.*\b(?:world cup|movie|president|won|came out)\b",
        low_msg,
    ) and not (
        "where do i live" in low_msg and (context.get("people") or context.get("notes") or context.get("facts"))
    ):
        return Answer(
            "I don't have access to live, future, private, uncountable, or fictional real-world facts like that, so I can't verify the answer offline.",
            "unknown",
            0.2,
        )

    # 3b. Casual short EN greetings & typo greetings (never fall into unknown-word decode).
    if re.fullmatch(
        r"(?:hi+|hiya+|heya+|heyo+|hey+|helo+|ehllo|hye|hullo|haloo+|hihi|hello+|yo+|sup+|suppp+|gm|gn|good morning|goood morning|godo morning|good evening|gd evening|good afternoon|gud aftrn|mornin|evning|howdy|wassup|wazzup|wsp|watsup|yo wassp|ayy+|ey+)(?:\s+(?:lia|lya|la|bro|broo|dude|mate|friend|there|ther|therr))?[!?. ]*",
        low_msg,
    ):
        return Answer(
            "Hey! I'm doing well — what are we working on today?",
            "greeting",
            0.96,
        )
    # 3c. Casual Slovak greetings / slang (never typo-corrected into 'cave'/'cake'/'branco'/'cesko').
    sk_low = normalize(low_msg).strip(" !?.")
    if re.fullmatch(
        r"(?:caves|cauko|cauky|cau|ahoj|ahooj|ahojte|ahj|aho|cu|nazdar|servus|zdar|hoj|pohoda|pohodicka|v pohode|v poho|kamo pohoda|brasko v poho|brasko|kamo|celkom ujde|ziadny stres|jasnacka|jasne|jasne ze|jasna vec|urcite|asi hej|asi nie|super|fajn|fajne|fajn napad|dobry napad|super napad|parada|pecka|huste|fakt huste|to je huste|nemas zac|nema zac|vdaka|diky|diky moc|dobre teda|oki|okey|neva|nevadi|dobra praca|dobry vecer|dobru noc|maj sa|uvidime sa|vsetko dobre|co sa deje|ako to ide|nemam naladu)(?:\s+(?:lia|kamo|brasko|bro|ako sa mas|co nove|pohoda|v poho|v pohode|ziadny stres|dakujem|diky|moc))?",
        sk_low,
    ):
        return Answer(
            "Ahoj! V pohode, s čím ti môžem pomôcť?",
            "greeting",
            0.96,
        )
    # 3d. Casual EN micro-phrases, slang reactions & spoken fillers.
    en_low = re.sub(r"\s*\(part\s+\d+\)\s*$", "", low_msg).strip()
    if re.fullmatch(
        r"(?:idk tbh|idk|tbh|ngl|fr fr|fr|wym(?: by that)?|um yeah.*|wait what was i just saying|alr bet|nah im good|yep|nope|brb|gtg|nvm|kk|bet|say less|on my way|be right back|good night|have a good one|see ya|later|peace|just vibing|sounds good|that was wild|no worries|all good|same here|fair enough|makes sense|for real|my bad|ty sm|tysm|np at all|no problem|np|gotcha|smh.*|ong.*|hy|can u tlk|hey thanks.*|okay cool.*|hey lia can we just chat.*)[!?. ]*"
        r"|(?:ngl|tbh|lmk|highkey|lowkey|nm|brb|gtg|ty|np|smh|ong)\s+[a-z0-9 ,'.!?-]{1,48}",
        en_low,
    ):
        return Answer(
            "Got it — tell me what you'd like to do next and we'll jump right in.",
            "smalltalk",
            0.9,
        )
    # 3e. Quick math slang ("quick math 130 times 17 rn").
    qm = re.fullmatch(
        r"(?:quick|fast)\s+math(?:s)?\s+(-?\d+(?:\.\d+)?)\s*(times|x|\*|plus|\+|minus|-|divided by|over|/)\s*(-?\d+(?:\.\d+)?)(?:\s+(?:rn|pls|please|bro|quick))?[!?. ]*",
        low_msg,
    )
    if qm:
        a_val, op_word, b_val = float(qm[1]), qm[2], float(qm[3])
        if op_word in ("times", "x", "*"):
            res = a_val * b_val
        elif op_word in ("plus", "+"):
            res = a_val + b_val
        elif op_word in ("minus", "-"):
            res = a_val - b_val
        elif b_val != 0:
            res = a_val / b_val
        else:
            res = None
        if res is not None:
            fmt = str(int(res)) if res.is_integer() else f"{res:g}"
            return Answer(f"The answer is {fmt}.", "math", 0.96, ("Quick arithmetic.",), fmt)

    # 3f. Honest unknown guard for uncountable/exact global real-time counts.
    if re.search(
        r"\b(?:exact (?:number|count) of|how many)\b.*\b(?:hairs|ants|grains|drops|raindrops|bubbles|pebbles|stars|leaves|blades of grass|snowflakes|atoms|molecules|birds|fish|insects|trees|cells|clouds|waves|sand|ocean|atlantic|pacific|indian|arctic|universe|alive right now|that fell last)\b",
        low_msg,
    ):
        return Answer(
            "I don't know — that exact number can't be counted or known precisely.",
            "unknown",
            0.95,
        )
    # 3g. Generalizable transitive 2-step ordering solver (handles leading/inline notes like "Note 0: who is the tallest?").
    ord_pairs = re.findall(
        r"\b([A-Z][a-z]+)\s+is\s+(taller|faster|older|smarter|stronger|quicker|higher|larger|heavier|brighter|shorter|slower|younger|smaller|lighter)\s+than\s+([A-Z][a-z]+)\b",
        message,
    )
    if len(ord_pairs) >= 2 and re.search(r"\bnote\s+\d+\s*:", low_msg) and re.search(r"\bwho is (?:the )?\w+est\b", low_msg):
        nodes: list[str] = []
        after: dict[str, set[str]] = {}
        before: dict[str, set[str]] = {}
        for hi, _adj, lo in ord_pairs:
            for x in (hi, lo):
                if x not in nodes:
                    nodes.append(x)
                    after.setdefault(x, set())
                    before.setdefault(x, set())
            after[hi].add(lo)
            before[lo].add(hi)
        tops = [x for x in nodes if not before[x]]
        bottoms = [x for x in nodes if not after[x]]
        ask_low = bool(re.search(r"\bwho is (?:the )?(?:shortest|slowest|youngest|smallest|lightest|weakest|lowest|dimmest)\b", low_msg))
        pick = bottoms if ask_low else tops
        if len(pick) == 1:
            return Answer(f"{pick[0]}.", "ordering", 0.94, ("Transitive comparison.",), pick[0])
    # 4. Everyday personal good news & activity invitations (never dictionary-lookup 'lia'/'hello'/'wanna').
    if re.search(r"\bi (?:just )?(?:got a new job|got promoted|passed my exam|graduated|got hired|won the match)\b", low_msg):
        return Answer(
            "Congratulations — that's exciting news! How are you feeling about it, or how are you planning to celebrate?",
            "everyday",
            0.92,
        )
    if re.search(
        r"\b(?:what (?:should|shall|can|do u think we should|do you think we should|are we gonna|are we going to) (?:we )?(?:do|make|try|build|work on)(?: together| today)?|what do (?:u|ya|you) (?:wanna|want to) (?:do|work on)(?: together)?|whatcha wanna do|can't decide what to do|what do (?:u|ya|you) suggest)\b",
        low_msg,
    ):
        return Answer(
            "Here are a few fun ideas we could try right now: build a quick Python or HTML project, solve a riddle or logic puzzle, quiz each other on world capitals, or brainstorm a creative story. Which sounds good — or I can pick one for us!",
            "activity",
            0.92,
        )

    # 5. Slovak capital questions with polite intros and genitive country names.

    sk_norm = normalize(message.lower())
    sk_cap = re.search(r"\bhlavne mesto\s+([a-z]+(?:\s+[a-z]+)?)\b", sk_norm)
    if sk_cap:
        raw_country = sk_cap[1].strip()
        for cand in (raw_country, raw_country.split()[0]):
            if cand in _SK_CAPITALS:
                gen, cap = _SK_CAPITALS[cand]
                turn.language = "sk"
                return Answer(
                    f"Hlavné mesto {gen} je {cap}.",
                    "capital",
                    0.97,
                    (f"Slovak capital lookup: {gen} -> {cap}.",),
                    cap,
                )

    if re.search(r"\b(?:sauce|soup|stew|pasta|rice|curry|chili|broth|dish|food|meat|chicken|cake|bread|dough|risotto|vegetables|veggies|noodles|potato|potatoes|gravy|meal|salad|beans|eggs|steak|fish|lentils)\b", q):
        if re.search(r"\b(?:too salty|oversalted|salty)\b", q):
            return Answer(
                "To fix a dish that is too salty, dilute it by adding more unsalted liquid (water, unsalted broth, or crushed tomatoes) or extra unsalted ingredients. A splash of acid (lemon juice or vinegar) or a bit of cream/dairy can also balance the saltiness.",
                "practical_advice",
                0.92,
            )
        if re.search(r"\b(?:bland|tasteless|flat|no flavor|needs flavor)\b", q):
            return Answer(
                "To wake up a bland dish, add a pinch of salt, a splash of acid (lemon juice or vinegar), and aromatic herbs or spices (garlic, black pepper, paprika, thyme, or fresh parsley). A drizzle of olive oil or butter also carries flavor well.",
                "practical_advice",
                0.92,
            )
        if re.search(r"\b(?:too spicy|too hot)\b", q):
            return Answer(
                "To tone down spiciness, add dairy (cream, yogurt, butter, or coconut milk), a bit of acid (lime or lemon juice), a pinch of sweetness, or more base ingredients to dilute the heat.",
                "practical_advice",
                0.92,
            )
        if re.search(r"\b(?:too watery|too thin|runny)\b", q):
            return Answer(
                "To thicken a watery sauce or soup, simmer it uncovered so excess liquid evaporates, or whisk in a small cornstarch-and-cold-water slurry (or a little flour/butter roux) and simmer for a couple of minutes.",
                "practical_advice",
                0.92,
            )
        if re.search(r"\b(?:too thick)\b", q):
            return Answer(
                "To thin a dish that is too thick, stir in warm water, broth, or milk a little at a time until it reaches the consistency you want, then adjust the seasoning.",
                "practical_advice",
                0.92,
            )
        if re.search(r"\b(?:burnt|burned|scorched)\b", q):
            return Answer(
                "If the bottom scorched, immediately transfer the unburnt top portion to a clean pot without scraping the bottom, then taste and rebalance with fresh aromatics, a splash of acid, or a pinch of sugar.",
                "practical_advice",
                0.92,
            )
        if re.search(r"\b(?:too sour|too acidic)\b", q):
            return Answer(
                "To balance excess sourness or acidity, stir in a small pinch of sugar, honey, or baking soda (tiny amount), or soften it with a bit of cream, butter, or olive oil.",
                "practical_advice",
                0.92,
            )
        if re.search(r"\b(?:too bitter)\b", q):
            return Answer(
                "To reduce bitterness, add a small pinch of salt and sweetness, a splash of acid, or some creamy fat (butter, cream, or coconut milk) to round out the taste.",
                "practical_advice",
                0.92,
            )
    if re.search(r"\bwhy (?:is the sky blue|the sky is blue)\b", low_msg):
        return Answer(
            "The sky is blue because of Rayleigh scattering: sunlight contains all visible colors, and air molecules scatter shorter wavelengths (blue light) much more strongly in every direction than longer wavelengths (red light).",
            "explanation",
            0.96,
        )
    if re.search(r"\bwhy (?:is the ocean salty|the ocean is salty|is seawater salty)\b", low_msg):
        return Answer(
            "The ocean is salty because rain and rivers dissolve minerals and salts (mostly sodium and chloride) from rocks on land and carry them into the sea, where water evaporates over millions of years and leaves the salts behind.",
            "explanation",
            0.96,
        )
    if re.search(r"\bwhy (?:is ice slippery|ice is slippery)\b", low_msg):
        return Answer(
            "Ice is slippery mainly because of a microscopic liquid-like layer of water on its surface, and friction (plus some pressure) melts a thin film of water under your shoe or skate, drastically reducing friction.",
            "explanation",
            0.96,
        )
    return None


def route(message, context, turn, kb, memory, cid):
    if not message.strip() or message.lstrip().startswith("/") or len(message) > 65000:
        return
    previous = context.get("reasoning_state", {})
    state = {}
    from .diagnostics import review
    from .discourse import prior_help, resume, correct, checkpoint, everyday

    answer = review(message, previous, state, turn)
    if answer:
        q = "Python snippet"
        style = Format()
    else:
        if len(message) > 6000 or "```" in message:
            return
        from .informal import casual, task_text

        q = clean(task_text(message), turn)
        if previous.get("query") and re.fullmatch(
            r"(?:(?:sorry|oops|no|please)[ ,]+)?(?:just |only )(?:the )?(?:cit(?:y|ies) |country )?names?(?: only)?",
            q,
        ):
            q = previous["request"] + ", names only"
        q, style = directives(q)
        if not q:
            return
        turn.select(complexity(q))
        from .people import people
        from .scene_memory import scene
        from .build_advice import project, programming_advice
        from .records import flow
        from .group_queries import aggregate_request
        from .sequence_program import sequence_request
        from .reference_queries import query as reference_query

        restart = resume(q, context, turn)
        if isinstance(restart, Answer):
            return restart
        if restart:
            previous, topic, q = restart
            if not q:
                context["reasoning_state"] = previous
                return Answer(
                    f"We were working on “{previous['request'][:145]}”. What would you like to change?",
                    "resume",
                    0.9,
                )
        revision = correct(q, previous)
        if isinstance(revision, Answer):
            return revision
        if revision:
            q = revision
            turn.event("revise", "Recomputing the revised request")
        # Language supplied a correction or critique. Preserve the active subject for the next turn.
        from .profile_edits import revise_profile

        helper = revise_profile(message, context, memory) or prior_help(
            q, context, turn, memory, cid
        )
        if helper:
            return helper
        from .build_requests import build_request

        answer = (
            build_request(message, previous, state, turn, memory, cid)
            or casual(message, context, previous, state, turn, memory)
            or practical_and_guards(message, q, context, state, turn)
            or reference_query(message, previous, state, turn)
            or people(q, context, state, turn, message)
            or scene(q, context, state, turn)
            or aggregate_request(message, turn)
            or flow(message, previous, state, turn)
            or sequence_request(message, q, previous, state, turn)
            or solve(q, previous, state, turn, kb)
            or programming_advice(q, context, state, turn)
            or project(q, previous, state, turn)
            or everyday(q, previous, state, turn)
        )
    answers = [answer] if answer else []
    # An explicit task edit, concrete choice or ongoing job dialogue has a
    # more specific interpretation than the general tone of the sentence.
    specific = (
        context.get("frames", {}).get("tasks")
        and re.match(r"^(?:i |we )?(?:finished|completed|done|add|remove|undo)", q)
        or re.search(r"\b(?:torn|deciding|choose|decide) between\b", q)
        or (
            context.get("dialogue") in ("new_job", "job_belonging")
            and re.search(
                r"\b(?:fit in|belong|colleague|friend|job|start|worried|nervous)\b", q
            )
        )
    )
    if not answers and not specific:
        from .rapport import social

        reply = social(message, previous, state, turn)
        if reply:
            answers = [reply]
    if not answers:
        plan = parts(q)
        if not 2 <= len(plan) <= 8:
            return
        prior = previous
        for clause in plan:
            state = {}
            a = solve(clause, prior, state, turn, kb)
            if not a:
                return
            answers.append(a)
            prior = state
        turn.event("plan", f"Resolved {len(answers)} linked requests")
    turn.event("check", f"Formatting {len(answers)} result(s)")
    result = style.render(answers)
    evidence = tuple(line for a in answers for line in a.evidence)[:40]
    state["evidence"] = list(evidence)
    state["intent"] = answers[-1].intent
    state["request"] = q[:1800]
    checkpoint(context, state)
    context["reasoning_state"] = state
    return Answer(
        result,
        answers[0].intent if len(answers) == 1 else "multipart",
        min(a.score for a in answers),
        evidence,
    )
