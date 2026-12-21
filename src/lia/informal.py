"""Recognize speech acts before looking up individual words.

The surface used by the social grammar is disposable. Never pass it to the
command parser, save it in place of the transcript, or rewrite literal data.
"""

from __future__ import annotations
import re
from .deliberation import Answer
from .language import normalize, slang_meaning

# Meaning in a conversation can differ from a word's dictionary senses.
IDIOMS = {
    "btw": ("by the way", "mimochodom"),
    "no cap": ("I'm being honest, or I'm not exaggerating", "vážne, bez preháňania"),
    "cap": ("a lie or an exaggeration in slang", "v slangu klamstvo alebo preháňanie"),
    "bet": ("okay, agreed, or challenge accepted", "dohodnuté alebo platí"),
    "cooked": (
        "in trouble, out of options, or exhausted",
        "v problémoch alebo úplne vyčerpaný",
    ),
    "let him cook": (
        "give him a chance to finish his idea",
        "daj mu šancu dokončiť svoj nápad",
    ),
    "let her cook": (
        "give her a chance to finish her idea",
        "daj jej šancu dokončiť svoj nápad",
    ),
    "let me cook": (
        "give me a chance to show you my idea",
        "daj mi šancu ukázať svoj nápad",
    ),
    "fire": ("really good or impressive in slang", "v slangu výborné"),
    "sick": ("ill, or in slang, surprisingly good", "chorý, v slangu aj skvelý"),
    "slay": (
        "to do something exceptionally well in slang",
        "v slangu zvládnuť niečo skvele",
    ),
    "ate": ("did an excellent job in slang", "v slangu zvládol to na jednotku"),
    "mid": ("mediocre or nothing special", "priemerné, nič moc"),
    "goat": ("greatest of all time in slang", "v slangu najlepší všetkých čias"),
    "lowkey": (
        "somewhat, or quietly without making a big deal of it",
        "tak trochu alebo nenápadne",
    ),
    "highkey": ("openly or very much", "otvorene alebo veľmi"),
    "vibe check": (
        "a quick read of someone's mood or the atmosphere",
        "rýchle zistenie nálady",
    ),
    "ghosted": (
        "someone abruptly stopped replying without explaining why",
        "niekto sa bez vysvetlenia odmlčal",
    ),
    "left on read": (
        "someone read a message without replying",
        "niekto si správu prečítal a neodpísal",
    ),
    "brb": ("be right back", "hneď sa vrátim"),
    "afk": ("away from keyboard", "som mimo počítača"),
    "hbu": ("how about you?", "a čo ty?"),
    "wbu": ("what about you?", "a čo ty?"),
    "wsg": (
        "what's good? It's a casual greeting",
        "ako sa máš? Je to neformálny pozdrav",
    ),
    "wyd": ("what are you doing?", "čo robíš?"),
    "wya": ("where are you at?", "kde si?"),
    "wdym": ("what do you mean?", "ako to myslíš?"),
    "wym": ("what do you mean?", "ako to myslíš?"),
    "wsp": ("what's up?", "čo je nové?"),
    "ikr": ("I know, right?", "presne tak, však?"),
    "ik": ("I know", "viem"),
    "idc": ("I don't care", "je mi to jedno"),
    "ig": ("I guess, or sometimes Instagram", "asi, prípadne Instagram"),
    "imo": ("in my opinion", "podľa mňa"),
    "imho": ("in my humble opinion", "podľa môjho skromného názoru"),
    "ngl": ("not gonna lie", "nebudem klamať"),
    "tbh": ("to be honest", "úprimne"),
    "rn": ("right now", "práve teraz"),
    "fr": ("for real", "naozaj"),
    "fr fr": ("for real, with extra emphasis", "úplne vážne"),
    "frfr": ("for real, with extra emphasis", "úplne vážne"),
    "nvm": ("never mind", "nechaj tak"),
    "mb": ("my bad in a chat", "v chate moja chyba"),
    "dw": ("don't worry", "neboj sa"),
    "tysm": ("thank you so much", "veľmi pekne ďakujem"),
    "np": ("no problem", "bez problémov"),
    "omw": ("on my way", "som na ceste"),
    "smh": ("shaking my head, usually in disbelief", "neveriacky krútim hlavou"),
    "irl": ("in real life", "v skutočnom živote"),
    "iykyk": ("if you know, you know", "kto vie, ten vie"),
    "lmk": ("let me know", "daj mi vedieť"),
    "fyi": ("for your information", "pre tvoju informáciu"),
    "asap": ("as soon as possible", "čo najskôr"),
    "aight": ("all right", "v poriadku"),
    "sup": ("what's up?", "čo je nové?"),
    "yap": ("talk at length, often more than someone wants", "dlho rozprávať"),
    "rizz": ("charm, especially when flirting", "šarm pri flirtovaní"),
    "sus": ("suspicious", "podozrivé"),
    "npc": ("non-player character in a game", "herná postava, ktorú neovláda hráč"),
    "gg": ("good game", "dobrá hra"),
    "ggs": ("good games", "dobré hry"),
    "op": (
        "overpowered in games, or original poster in a thread",
        "v hre príliš silný, v diskusii autor príspevku",
    ),
    "nerf": (
        "make a game character or item less powerful",
        "oslabiť postavu alebo predmet v hre",
    ),
    "buff": (
        "make a game character or item stronger",
        "posilniť postavu alebo predmet v hre",
    ),
    "clutch": (
        "coming through at a critical moment",
        "zvládnuť niečo v rozhodujúcej chvíli",
    ),
    "ez": ("easy", "ľahké"),
    "ggwp": ("good game, well played", "dobrá hra, dobre zahrané"),
    "gtg": ("got to go", "musím ísť"),
    "ttyl": ("talk to you later", "ozvem sa neskôr"),
    "ofc": ("of course", "samozrejme"),
    "alr": ("all right", "v poriadku"),
    "atm": ("at the moment in a chat", "v chate momentálne"),
    "bff": ("best friends forever", "najlepší priatelia navždy"),
    "bc": ("because in a text message", "v správe pretože"),
    "smth": ("something", "niečo"),
    "abt": ("about", "o niečom"),
    "gotta": ("have got to, or have to", "musieť"),
    "dunno": ("don't know", "neviem"),
    "kinda": ("kind of, or somewhat", "tak trochu"),
    "finna": ("about to, or planning to", "chystám sa"),
    "wyd rn": ("what are you doing right now?", "čo práve teraz robíš?"),
    "jj": ("yes, in Slovak or Czech chat", "áno"),
    "nwm": ("I don't know in Slovak chat", "neviem"),
    "diky": ("thanks in Slovak or Czech", "ďakujem"),
    "jjj": ("yes, with emphasis", "jasné, áno"),
    "kks": ("a Slovak exclamation of surprise", "skratka výrazu ty kokos"),
    "pohoda": ("all good, no worries, or calm", "všetko je v poriadku"),
    "mega": ("very or extremely in slang", "v slangu veľmi"),
}
LITERAL = re.compile(
    r'[`"“”={}<>\[\]\\/]|\b(?:translate|spell|replace|rename|called|means|remember|forget|variable|function named|regex)\b'
)
FILL = r"(?:hey+|hi+|hello+|seriously|tho|yo+|hiya|lia[h]?|leah|bro+|bruh|dude|mate|fam|omg|lol|lmao|ngl|tbh|lowkey|so|well|um+|uh+|hmm*|like|alr|okay|ok|btw|honestly|wait|actually|pls|please|fr|frfr|boss|man|buddy)"
END = r"(?:btw|liah?|leah|bro+|bruh|fam|dude|mate|man|buddy|lol+|lmao|xd+|ngl|tbh|frfr|fr|pls|please|plz|actually|tho|then|boss|haha+|nahh)"
EXPAND = {
    "whaddya": "what do you",
    "whadya": "what do you",
    "whaddyou": "what do you",
    "w": "with",
    "gonna": "going to",
    "gon": "going to",
    "gona": "going to",
    "gunna": "going to",
    "wanna": "want to",
    "wna": "want to",
    "wana": "want to",
    "dunno": "i don't know",
    "idk": "i don't know",
    "ion": "i don't",
    "im": "i'm",
    "whats": "what's",
    "hows": "how's",
    "dont": "don't",
    "didnt": "didn't",
    "ive": "i've",
    "youre": "you're",
    "ur": "your",
    "u": "you",
    "r": "are",
    "yall": "you all",
    "aint": "ain't",
    "lets": "let's",
    "wsg": "what's good",
    "wsp": "what's up",
    "wyd": "what are you doing",
    "whatcha": "what are you",
    "watcha": "what are you",
    "wbu": "what about you",
    "hbu": "how about you",
    "rn": "right now",
    "abt": "about",
    "ab": "about",
    "smth": "something",
    "smthin": "something",
    "sumthin": "something",
    "sumth": "something",
    "somethin": "something",
    "sth": "something",
    "somthing": "something",
    "goin": "going",
    "doin": "doing",
    "makin": "making",
    "workin": "working",
    "thinkin": "thinking",
    "thinkg": "think",
    "thnk": "think",
    "shoud": "should",
    "shuld": "should",
    "shold": "should",
    "wat": "what",
    "wht": "what",
    "waht": "what",
    "wut": "what",
    "wha": "what",
    "tmrw": "tomorrow",
    "tmr": "tomorrow",
    "tmmr": "tomorrow",
    "gimme": "give me",
    "lemme": "let me",
    "kinda": "kind of",
    "sorta": "sort of",
    "finna": "going to",
    "cuz": "because",
    "rlly": "really",
    "sumn": "something",
    "smthn": "something",
    "smt": "something",
    "tday": "today",
    "thats": "that's",
    "prob": "probably",
    "alr": "alright",
    "idc": "i don't care",
}


def surface(raw):
    q = normalize(raw.lower().replace("’", "'"))
    q = " ".join(re.findall(r"[\w]+(?:'[\w]+)*", q))
    q = re.sub(r"^(?:hey|hi|hello) there ", "", q)
    q = re.sub(r"^(?:wassup|sup|wsg|whats up) (?:bro|dude|mate|fam) (?=how )", "", q)
    q = re.sub(rf"^(?:{FILL} ){{1,8}}", "", q)
    q = re.sub(rf"(?: {END}){{1,8}}$", "", q)
    q = " ".join(EXPAND.get(w, w) for w in q.split())
    q = re.sub(r"\b(i )?i don't know\b", "i don't know", q)
    q = re.sub(r"^(?:what're|whatre|what are are) ", "what are ", q)
    q = re.sub(r"^what are you thinking (?:that )?we ", "what do you think we ", q)
    q = re.sub(r"^what do (?:ya|yuh) ", "what do you ", q)
    return re.sub(r"\b(?:okey|okayy+)\b", "okay", q)


def task_text(raw):
    """Only unwrap conversational framing for structured, read-only questions."""
    if len(raw) > 600 or LITERAL.search(raw.lower()) or "\n" in raw:
        return raw
    q = raw.lower().strip().replace("’", "'")
    if not re.search(
        r"\b(?:u|yo|bro|pls|plz|real quick|rn|lmk|bruh|fam|tbh|lol|ngl)\b", q
    ):
        return raw
    q = re.sub(rf"^(?:{FILL}[, .!?]+){{1,5}}", "", q)
    q = re.sub(r"^(can|could|would) u\b", r"\1 you", q)
    q = re.sub(
        r"^(?:(?:can|could|would) you (?:pls |please )?)?(?:lmk |tell me )?(?=(?:what|how|where|why|which|who|calculate|convert|solve|explain|compare|give me|write|sort|add|find)\b)",
        "",
        q,
    )
    if not re.match(
        r"^(?:what(?:'s|s)?|how|where|why|which|who|calculate|convert|solve|explain|compare|give me|write|sort|add|find)\b",
        q,
    ):
        return raw
    q = re.sub(rf"(?:[, ]+{END}){{1,5}}[!.? ]*$", "", q)
    if re.search(
        r"\b(?:capital|square root|percent|km|cm|miles|meters|times|plus|minus|divided|equals)\b",
        q,
    ):
        q = re.sub(r" (?:rn|real quick)[.!? ]*$", "", q)
    return q


def gloss(raw, memory, turn):
    q = normalize(raw.lower().replace("’", "'")).strip(" .?!")
    q = re.sub(r"^(?:(?:hey|yo|lia|so|btw|can you tell me|wait|pls)[, ]+){1,4}", "", q)
    q = re.sub(r" (?:again|pls|please|btw|though|tho)$", "", q)
    sk = q.startswith(
        ("co znamena ", "co je ", "co znamena skratka ", "co to znamena ")
    )
    m = re.fullmatch(
        r"(?:what (?:does|do|is)|what's|whats|what is the meaning of|meaning of|define|explain|co (?:to )?znamena|co je) (?:the (?:slang |word |phrase )|slang |skratka |a )?(.{1,60}?)(?: (?:mean|means|stand for|in english|in (?:slang|a text|chat|texting)|v slangu|po anglicky)){0,2}",
        q,
    )
    if not m:
        m = re.fullmatch(
            r"(?:.{0,60}?(?:sent|said|wrote|texted|says) (?:me )?)?(.{1,36}?)[,.?! ]+(?:what does (?:that|it) mean|meaning|means what)",
            q,
        )
    if not m:
        return
    term = m[1].strip(" \"“”‘’'`")
    if len(term.split()) > 5 or not term:
        return
    literal = term in {
        "bet",
        "cap",
        "fire",
        "sick",
        "ate",
        "goat",
        "mid",
        "op",
        "buff",
        "clutch",
        "cooked",
        "mega",
    }
    if (
        literal
        and not re.search(
            r"\b(?:slang|mean|text|chat|sent|texted|znamena|stand for)\b", q
        )
        and not re.search('["“”]', raw)
    ):
        return
    learned = memory.recall("slang:" + term) if memory else None
    meaning = learned or (
        IDIOMS[term][int(sk)]
        if term in IDIOMS
        else slang_meaning(term, "sk" if sk else "en")
    )
    if not meaning or (not sk and term in {"i", "a", "you", "we", "it", "to", "the"}):
        return
    turn.language = "sk" if sk else "en"
    line = f"„{term}“ znamená {meaning}" if sk else f"“{term}” means {meaning}"
    return Answer(
        line + ("" if line.endswith((".", "?", "!")) else "."),
        "what_is",
        0.92,
        (
            (
                "Used the saved meaning."
                if learned
                else "Matched the whole expression in the chat glossary."
            ),
        ),
    )


def casual(raw, context, prior, state, turn, memory):
    from .activities import activity

    if len(raw) > 600 or "\n" in raw:
        return
    if result := gloss(raw, memory, turn):
        return result
    if re.fullmatch(
        r"(?:do (?:u|you) remember |can (?:u|you) (?:repeat|remember) )what (?:u|you) (?:just |last )?(?:said|told me|suggested)",
        normalize(raw.lower()).strip(" .?!"),
    ):
        previous = context.get("last_reply", "")
        if previous and len(previous) <= 1000 and not previous.startswith("/"):
            state.update(prior)
            return Answer("I said, “" + previous + "”", "reply_recall", 0.98)
        return Answer(
            "I don't have a short previous reply to repeat here. What were we discussing?",
            "clarify",
            0.42,
        )
    if re.fullmatch(
        r"(?:no |wait )?(?:i'm|i am|im) not asking (?:you )?what (?:it|that|this) means(?: (?:i'm|im) just talking(?: to you)?)?",
        normalize(raw.lower()).strip(" .?!"),
    ):
        return Answer(
            "Got it. Let's just talk. What were you going to say?", "repair", 0.87
        )
    if re.fullmatch(
        r"(?:did you forget|do you remember|can you remind me) what we (?:were|are) (?:doing|working on|talking about)(?: earlier)?",
        normalize(raw.lower()).strip(" .?!"),
    ):
        raw = "where were we"
    if re.match(r"^what do (?:you|u) think (?:that )?it means if ", raw.lower()):
        raw = re.sub(r"\bit means if\b", "if", raw, flags=re.I)
    if LITERAL.search(raw.lower()) or re.search(
        r"\b(?:suicid\w*|self.harm|kill|hurt|danger|threat|overdose|die|dying|abuse|police|emergency)\b",
        raw,
        re.I,
    ):
        return
    q = surface(raw)
    if not q:
        return
    if context.get("last_language") not in ("en", None, "") and q in {
        "cool",
        "good",
        "great",
        "okay",
        "awesome",
        "fine",
        "yes",
        "yep",
        "no",
        "nice",
    }:
        return
    if context.get("dialogue") is not None and re.fullmatch(
        r"what (?:should|could|can|would) (?:you|i|we) do(?: now| next)?", q
    ):
        return

    def say(text, kind="smalltalk", *, sk=False, keep=False):
        if keep:
            state.update(prior)
        if sk:
            turn.language = "sk"
        turn.event("dialogue", "Responding to the whole turn")
        return Answer(text, kind, 0.83)

    def match(pattern):
        return re.fullmatch(pattern, q)

    from .conversation import conversation

    answer = conversation(q, raw, context, prior, state, say)
    if answer:
        return answer

    if match(
        r"(?:no |yeah |sorry |i think )?(?:i (?:don't|do not|would rather not|really don't) (?:want to |wanna )?(?:talk|think|hear|speak) about (?:this|it|that|them)|i'd rather not(?: talk about it)?|drop it|forget it|never mind|nevermind|nvm|can we drop (?:it|that)|leave it|let's move on)(?: right now| anymore| now| today| after all)?"
    ):
        return say("Okay, we can leave it there.")
    if match(
        r"(?:i (?:don't know|have no idea) what to (?:even )?say(?: anymore)?|i don't even know what to say(?: anymore)?|can we (?:js|just) (?:talk|chat)(?: for a (?:bit|minute|sec|second))?(?: i'm (?:not feeling it|tired|down|sad))?|(?:are )?you (?:able to|willing to|down to|free to|there to|want to) (?:just )?(?:talk|chat|listen)(?: or nah)?|do you have time to talk)"
    ):
        state["social"] = {"mode": "listen", "quiet": True}
        return say(
            "Of course. Take your time. You can start with whatever's on your mind."
        )
    if match(
        r"(?:(?:i'm|i am|i feel|we're|we are) )?(?:(?:kind of|actually|lowkey|so|really|absolutely|totally|pretty|completely) )*(?:cooked|fried|wiped|done for|toast|burnt out|burned out|beat|wiped out)(?: right now| today| at the moment)?"
    ):
        state["social"] = {"mode": "listen", "mood": "energy", "idiom": "cooked"}
        return say(
            "Rough day? Are you worn out, or is there something coming up that you're worried about?"
        )
    if prior.get("social", {}).get("idiom") == "cooked":
        if m := match(
            r"(?:(?:i have|i've got|got|a|an|my) )*([a-z ]{1,32} )?(test|exam|quiz|interview|presentation|deadline)(?: (tomorrow|today|tonight|on \w+))?"
        ):
            event = (m[1] or "") + m[2] + (" " + m[3] if m[3] else "")
            state["social"] = {
                "mode": "talk",
                "domain": "exam",
                "mood": "worry",
                "topic": event,
            }
            return say(
                f"With your {event}, let's keep it small. Pick the part that feels hardest and we'll do one practice round. Which part is it?"
            )
    if match(
        r"(?:(?:i'm|i am|i feel) )?(?:alright|good|fine|great|chillin|chilling|not bad|pretty good|doing good|doing great|doing fine|okay|doing okay|all good|tired|just tired)(?: thanks| ty)? (?:and you|what about you|how about you|you)"
    ):
        return say("I'm here and glad to chat. What's been happening today?")
    if match(
        r"(?:(?:hey|sup|yo|hey there|hi) )?(?:how(?:'s| is) (?:it going|everything|your day|things|life|it hanging)|how (?:are )?you(?: doing| feeling| been| going)|how have you been|how are things|how are you|how about you|what about you|you good|are you good)(?: going| so far| been| been lately| lately| today| right now)?"
    ):
        return say("I'm doing well, thanks. How's your day going?")
    if match(
        r"(?:what(?:'s| is) (?:up|good|happening|new|popping|going on)|sup|wassup|whassup|whatsup|what up|yo+|yo+ yo+|wazzup|what is going on|what (?:are|have) you (?:been )?(?:up to|doing|working on)|what you (?:doing|up to)|what do you do for fun)(?: with you| gpt| my guy| my dude| dawg| there| today| right now| lately| these days)?"
    ):
        if prior.get("activity") and "doing" in q:
            return activity("what are we doing", prior, state, turn)
        state["prompt"] = "check_in"
        if "doing" in q or "up to" in q:
            return say("I'm chatting with you. What are you up to?")
        return say("Hey! I'm doing well. What's up on your end?")
    if match(
        r"(?:(?:i am|i\x27m|we are|we\x27re) )?(?:not much|nothing much|nm|just (?:chilling|chillin|vibing|hanging out|bored)|same old|nothing really)(?: you| what about you| how about you)?"
    ):
        state["activity"] = {
            "options": ["riddle", "talk"],
            "current": "riddle",
            "stage": "offer",
        }
        return say(
            "Sounds like a quiet moment. Want a quick riddle or would you rather just talk?"
        )
    if match(
        r"(?:nah|no|nope|na)(?: i'm good| im good| it's fine| i'm fine| i'm okay| i'm alright)(?: thanks| ty| thx)?|(?:no|nah) (?:thanks|thank you|thx|ty)"
    ):
        return say("All good. We can leave it there.")
    if (
        match(
            r"(?:i'm |i am |it's |its |that's |thats )?(?:pretty |really |all |doing )?(?:good|great|fine|awesome|wonderful|not bad|going well|doing well|going good|cool)(?: thanks| ty| thx| today)?"
        )
        and context.get("last_reply", "").endswith("?")
        and not prior.get("activity")
    ):
        return say("Glad to hear it. What have you been up to?")
    if match(
        r"(?:(?:can|could|would) you |please )?(?:roast me|give me a (?:light |gentle )?roast|make fun of me)(?: a little| gently| again| please)?"
    ):
        jokes = (
            "Your browser has so many tabs open that even the tabs have lost track of the project.",
            "You call it multitasking. Your to-do list calls it a cliffhanger.",
            "You'd start a five-minute timer and spend six minutes picking the alarm sound.",
        )
        index = (prior.get("joke", -1) + 1) % len(jokes)
        state["joke"] = index
        return say(jokes[index], "joke")
    if (
        match(
            r"(?:(?:this|that|it|you|your answer|you guys) (?:was |is |are |were )?|(?:that's|it's|you're) )?(?:(?:actually|so|really|pretty|super|lowkey|kind of|straight|straight up|absolute|literally) )*(?:sick|fire|lit|dope|insane|goated|goat|crazy good|awesome|a legend|a w|the goat|a lifesaver|clutch|amazing|the best|cracked|a banger|peak)(?: no cap| for real)?|(?:you|that|this) (?:cooked|slayed|ate|rock|nailed it)|(?:i meant (?:it|that) as a compliment|that was a compliment|big w|huge w)"
        )
        and not match(r"(?:i'm |i am |i feel ).*")
        and not q in ("sick", "fire", "goat", "lit", "insane", "peak", "clutch")
    ):
        return say("Thanks! What did you like most about it?", keep=True)
    if match(
        r"(?:(?:nah|no|like|that|that's|this|is|was|you|totally|just|really|straight|straight up|literally|absolute) )*(?:cap|made (?:that|it) up|lying|hallucinating|ain't it|makes no sense|a lie|not true|bs)|stop (?:capping|lying|making things up)"
    ):
        return say(
            "Let's check it. Which part did I get wrong? I can go back over the claim and show what I based it on.",
            "repair",
            keep=True,
        )
    if match(
        r"(?:(?:ty|thx|thanks|tysm|thank you|cheers|appreciate it|you saved me)(?: so much| a lot| very much| for that| for the help| a ton)?)(?: (?:you )?saved me (?:a lot of time|there))?"
    ):
        return say("You're welcome! Glad it helped.", "thanks", keep=True)
    if match(
        r"(?:brb|afk|be right back|i'll be (?:right )?back|one sec|one moment|hold on|give me a sec|gtg|gotta go|i gotta go|ttyl|cya|see ya|see you in a bit)"
    ):
        return say("See you in a bit. We can pick up here.", keep=True)
    if match(r"(?:(?:i'm|i am) )?back(?: again)?|i'm here again"):
        if prior.get("activity"):
            return activity("where were we", prior, state, turn)
        return say("Welcome back. What would you like to pick up?", keep=True)
    if match(
        r"(?:(?:ahoj|cau|nazdar|zdar|cus|lia|kamo|servus|hej) )*(?:co (?:robis|porabas|nove|mas nove|sa deje|je nove)|ako (?:sa mas|ide zivot|sa dari|sa ti dari|ide den))(?: dnes| teraz| ty)?"
    ):
        return say(
            "Mám sa dobre, práve sa rozprávam s tebou. Ako sa ti dnes darí?", sk=True
        )
    if match(
        r"(?:(?:ty|to|si|je|toto|bolo|kamo|fakt|uplne|mega) )+(?:borec|frajer|dobre|super|pecka|parada|pan|top|bomba|brutal|skvely|skvela|genius)"
    ):
        return say("Díky! Čo sa ti páčilo najviac?", sk=True, keep=True)
    if match(
        r"(?:co mam robit|neviem co mam robit|co teraz)(?: ked (?:sa nudim|prsi))?"
    ):
        return activity("co budeme robit", prior, state, turn)
    if match(
        r"(?:tell me |give me )?(?:a |one |something )?(?:fun fact|cool fact|interesting fact|interesting) about (?:an |the )?(?:octopuses|octopi|octopus)"
    ):
        state["ocean"] = "hearts"
        return say(
            "An octopus has three hearts. Two send blood through the gills and the third pumps it around the rest of the body.",
            "explain",
        )
    if prior.get("ocean") and match(
        r"(?:wow |but |really )?(?:why|why is that|how come|how does that work|tell me more|what for)"
    ):
        return say(
            "Blood loses pressure as it flows through the gills. The two gill hearts push it through, and the main heart gives the oxygen-rich blood a fresh push to reach the body.",
            "explain",
        )
    if match(
        r"(?:what (?:are|should|can|will|could) (?:we|i)(?: going to)? do|what do you (?:suggest|recommend)) (?:about|for|with) (?:the |my |our )?(?:rent|bills?|money|budget)(?: .*?)?"
    ):
        return say(
            "Let's work out the gap first. How much is due, when is it due, and how much can you set aside before then?",
            "plan",
        )
    if m := match(
        r"(?:what (?:are|should|can|will|could) (?:we|i)(?: going to)? do|what do you think we should do) (about|if|when|with) (.{1,76})"
    ):
        if re.search(r"\b(?:exam|test|quiz|interview|presentation|deadline)\b", m[2]):
            return
        if re.search(r"\b(?:rain|rains|raining|storm)\b", m[2]):
            return say(
                "Let's pick an indoor backup and a time to decide whether to switch. What did you have planned outside?",
                "plan",
            )
        from .rapport import perspective

        topic = perspective(m[2])
        if topic in ("it", "that", "this", "the problem"):
            return say(
                "What happened? Give me one detail about the problem and we'll work out the next step.",
                "clarify",
            )
        return say(
            (
                f"If {topic}, what part of the plan would need to change?"
                if m[1] == "if"
                else f"For {topic}, what's the main thing you want to change? We can start there."
            ),
            "clarify",
        )
    if m := match(
        r"(?:we're|i'm|we are|i am) (?:going to|planning to) (play|visit|try|watch|make|start|learn|go to) (.{1,52})"
    ):
        if m[1] == "learn":
            return
        state["plan"] = m[1] + " " + m[2]
        return say(
            {
                "play": "Nice! Is it a friendly game or a competition?",
                "visit": "Have you been there before?",
                "watch": "What made you pick that one?",
                "start": "What's the first step going to be?",
            }.get(m[1], "What are you most looking forward to?")
        )
    if prior.get("plan") and match(
        r"what (?:are we doing|was (?:the|my) plan|did i say i was (?:doing|going to do))(?: again| tomorrow)?"
    ):
        return say("You said you were going to " + prior["plan"] + ".", keep=True)
    if match(
        r"(?:yeah |yes |well )?(?:it s |it's |its |it has |it's been |ive had |i've had |i had |i have had )?(?:been )?(?:a )?(?:really |pretty |super )?(?:long|rough|hard|stressful|tough|awful|bad) (?:day|week|night)(?: today| at (?:school|work))?"
    ) and not prior.get("social", {}).get("quiet"):
        state["social"] = {"mode": "talk", "mood": "low"}
        return say(
            "That sounds draining. Want to tell me what happened, or would you rather talk about something else?"
        )
    if match(
        r"(?:could you |can you |please )?(?:explain|say|put) (?:this|that|it|your answer)(?: in simple (?:terms|words)| like i'm (?:5|five)| more simply| in plain english)"
    ):
        if prior.get("activity"):
            return activity("explain it", prior, state, turn)
        if not context.get("last_reply"):
            return say(
                "What should I explain? Give me a topic or paste the part that was confusing.",
                "clarify",
            )
        if prior.get("evidence"):
            return say(prior["evidence"][0], "explanation", keep=True)
        from .discourse import brief

        return say(
            brief(context["last_reply"]) or "Which part should I simplify?",
            "summary",
            keep=True,
        )
    if match(
        r"(?:what's up with |why (?:does|is) )?(?:(?:my|this|the) )?python (?:script|code|program|app) (?:it )?(?:keeps? |always |is )?(?:crash(?:ing|es)?|fail(?:ing|s)?|broken|not working|doesn't work)"
    ):
        return say(
            "Paste the last line of the Python traceback and the few lines of code around the error. Remove any keys or personal data first.",
            "debug",
        )
    if reply := activity(q, prior, state, turn):
        return reply
    if not context.get("dialogue") and match(
        r"(?:i was talking about |i meant )?(?:the )?other (?:one|option)"
    ):
        return say(
            "Which two options were you comparing? I don't have that choice in this conversation.",
            "clarify",
        )

    if match(
        r"(?:wait )?(?:what (?:were we doing|are we talking about|were we talking about|did we decide|were we working on)|where were we)(?: again)?"
    ):
        previous = context.get("last_user_text", "")
        if (
            previous
            and not previous.startswith("/")
            and context.get("last_intent")
            not in {"greeting", "smalltalk", "clarify", "reply_recall", "memory_query"}
        ):
            return say(
                f"Your last message here was “{previous[:150]}”. Want to continue from there?",
                "memory_query",
                keep=True,
            )
        state["activity"] = {
            "options": ["riddle", "code"],
            "current": "riddle",
            "stage": "offer",
        }
        return say(
            "We haven't picked a topic yet. Want to try a riddle or build something?",
            "memory_query",
        )
