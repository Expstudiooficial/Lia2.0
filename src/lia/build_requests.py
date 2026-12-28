"""Recognize concrete development requests before greeting and dictionary lookup.

The disposable matching surface never replaces source, string literals or a
user's actual turn. Generated artifacts are text. This module has no file grant.
"""

from __future__ import annotations

import re
from .language import normalize
from .deliberation import Answer

LEAD = re.compile(
    r"^(?:(?:hey+|hi+|heyo|hello+|yo+|hiya|sup|ok(?:ay)?|so|bro|dude|mate|there|lia|cofriend|ahoj|cau|nazdar|prosim|pls|plz|please|quick(?:ly)?|fast|real quick|gonna need (?:you|u) to|i'm gonna need (?:you|u) to|i am gonna need (?:you|u) to|wanna|help me|can (?:you|u|ya)|could (?:you|u|ya)|would (?:you|u|ya)|would you mind|i need you to|i'd like you to|can we|could we|can ya|will (?:you|u))[,\s.!:?-]+){1,14}"
)
SPELLING = {
    "webiste": "website",
    "wesbite": "website",
    "webstie": "website",
    "wesite": "website",
    "websiet": "website",
    "websire": "website",
    "wepsite": "website",
    "websit": "website",
    "pyhton": "python",
    "pythno": "python",
    "phython": "python",
    "pyton": "python",
    "pyt hon": "python",
    "pythone": "python",
    "pythn": "python",
    "htlm": "html",
    "htmll": "html",
    "hmtl": "html",
    "javscript": "javascript",
    "javascritp": "javascript",
    "javascrpt": "javascript",
    "java script": "javascript",
    "codee": "code",
    "cdoe": "code",
    "coed": "code",
    "codde": "code",
    "c0de": "code",
    "codeing": "coding",
    "buid": "build",
    "buld": "build",
    "buil d": "build",
    "creat": "create",
    "wirte": "write",
    "wite": "write",
    "wrtie": "write",
    "maek": "make",
    "mk": "make",
    "fucntion": "function",
    "funciton": "function",
    "funtion": "function",
    "gimme": "give me",
    "u": "you",
    "ur": "your",
    "pls": "please",
    "plz": "please",
    "smth": "something",
    "smthn": "something",
    "dont": "don't",
    "jscript": "javascript",
}
SPELL_PATTERN = re.compile(r"\b(?:" + "|".join(map(re.escape, SPELLING)) + r")\b")
DENY = r"\b(?:do not|don't|never|not asking you to|no need to|don t) (?:write|make|build|code|generate|give|send|design|develop|create)|\b(?:no (?:more )?code|without (?:writing )?(?:any )?code|no (?:code|coding) (?:yet|please)|explain only)\b"
HINT = re.compile(
    r"\b(?:html5?|js|javascript|css|flask|python|py|code|kod|kodit|programovanie|naprogramuj|coding|program(?:ming)?|web(?:\s*(?:site|page|app))?|site|page|home ?page|landing ?page|portfolio|blog|dashboard|form|navbar|hero|gallery|faq|resume|quiz|flashcards|stopwatch|timer|tracker|converter|picker|login|signup|menu|pricing|webovu?|webstranku|stranku|sql(?:ite)?|function|nodejs|node\.js|php|rust|java|ruby|csharp|typescript|api|loop|a script|script|database|server|debounce|throttle|clone|shuffle|flatten|emitter|slugify|fizzbuzz|cipher|roman|anagram|scraper|organizer|parser|sort|binary search|fortnite|battle ?royale|arena|shooter|snake|raycaster|gta|doom|3d|game|hru|hra|cpp|go|golang|ui|card|sidebar|navigation|kanban|board|player|modal|accordion|carousel|tabs|testimonials|product|todo app|notes app|weather|music player|profile|checkout|countdown|build something|create something|make something|prime|fibonacci|palindrome|struct|cli)\b|\bc\+\+|\bin c\b|\bc(?=\s+(?:code|program|function|script|starter))"
)


def surface(raw, turn):
    q = normalize(raw.replace("’", "'")).strip(" .?!,")
    q = LEAD.sub("", q)

    def replace(m):
        v = SPELLING[m[0]]
        turn.corrections[m[0]] = v
        return v

    q = SPELL_PATTERN.sub(replace, q)
    q = re.sub(
        r"(?:[,.! ]+(?:thanks|thank you|pls|please|rn|bro|dude|ty|thx|lia|for me|if you can|real quick|prosim))+$",
        "",
        q,
    )
    return q.strip(" ,.!?")


def build_request(raw, prior, state, turn, memory, cid):
    if len(raw) > 2600 or "\n" in raw or raw.lstrip().startswith(('"', "'", "“")):
        return
    q = surface(raw, turn)
    if prior.get("lesson") or re.search(
        r"\b(?:what|what's|how|explain|tell me|describe|understand)\b", q
    ):
        from .developer_guide import explain

        if lesson := explain(q, prior, state, turn):
            return lesson
    if (
        re.search(DENY, q)
        and HINT.search(q)
        and re.search(
            r"\b(?:make|create|build|website|function|program|write|code)\b", q
        )
    ):
        return Answer(
            "I'll keep this in plain language. Would you like a plan, an explanation of how it works, or a review of an existing idea?",
            "clarify",
            0.65,
        )
    if not (
        prior.get("site")
        or prior.get("program")
        or HINT.search(q)
        or prior.get("choose_code")
    ):
        return
    if re.search(r"\b(?:napis|urob|sprav|vytvor|nakoduj|naprogramuj|stranku)\b", q):
        turn.language = "sk"
    if re.search(
        r"^(?:translate|repeat|what does .* mean|how do (?:i|you) say|what did i|spell|count the|remember|forget)\b",
        q,
    ):
        return
    if re.search(DENY, q):
        return
    in_code = bool(cid and memory.space(cid) == "code")
    from .site_builder import site_request
    from .small_programs import generate

    # Explicit C / C++ / Rust / Go / TypeScript coding requests go straight to systems_code.
    if not prior.get("site") and re.search(
        r"\b(?:rust|go|golang|typescript|cpp)\b|\bc\+\+|\bin c\b|\bc (?:program|code|function|script|starter)\b",
        q,
    ):
        from .systems_code import generate_systems

        if sys_ans := generate_systems(raw, q, state, turn):
            return sys_ans
    # Explicit Python/JS scripts (without HTML website/Flask/server) go straight to standalone code,
    # even when the task mentions converting something *to html* (e.g. markdown to html converter).
    if not prior.get("site") and re.search(r"\b(?:python|py|javascript|js)\b", q) and not re.search(
        r"\b(?:web\s*(?:site|page|app)|site|landing|portfolio|blog|flask|node|server|homepage)\b", q
    ) and (
        re.search(r"\b(?:script|converter|markdown to html|function|algorithm|utility|tool|cli)\b", q)
        or not re.search(r"\bhtml\b", q)
    ):
        function = generate(raw, q, prior, state, turn)
        if function:
            return function
    site = site_request(raw, q, prior, state, turn, in_code=in_code)
    if site:
        return site
    function = generate(raw, q, prior, state, turn)
    if function:
        return function
    if re.fullmatch(r"(?:code|write|make) (?:me )?(?:something|some code)", q):
        # The user invited a choice. Leave it to the interactive activity path.
        return
    if re.fullmatch(
        r"(?:(?:i |we |let's |lets |gonna |wanna |want to |going to |ready to |time to |need to )?(?:code|kod|coding|coding time|coding session|write code|code please|program|programovanie|start programming|new code|code idea|help me (?:with )?(?:code|coding)|code (?:me )?(?:some|something|smth)|programming|code mode|start coding|do some coding|need code|give me code|create something|build something|make something|build me something|make me something|naprogramuj nieco|urob mi kod|chcem kodit|podme (?:kodit|programovat)))",
        normalize(q),
    ):
        if not in_code and (prior.get("activity") or prior.get("activity_choice")):
            return
        state["choose_code"] = True
        return Answer(
            "I can write a website, a Python script, a JavaScript function or a SQL query. What should it do? You can start without choosing a folder.",
            "clarify",
            0.7,
        )
    if re.fullmatch(
        r"(?:can you|can you actually|do you|are you able to|do you know how to) (?:write )?code(?: in \w+)?",
        normalize(raw).strip(" .!?"),
    ):
        state["choose_code"] = True
        return Answer(
            "Yes. I can make a standalone website, write Python and JavaScript functions, generate SQL and help debug Python. What would you like to build?",
            "capabilities",
            0.92,
        )
    if re.search(
        r"\b(?:how do i|how can i|how to|where (?:do i|is))\b.*\b(?:code|coding)\b.*(?:your app|cofriend|lia|this app)|how (?:do i|to|can i) use cofriend code",
        q,
    ):
        return Answer(
            "Open Cofriend Code in the sidebar and start a Code thread. Ask for a program directly. Choose a folder only when you want to inspect or edit local files. In Ask mode you'll review changes first.",
            "explanation",
            0.95,
        )
