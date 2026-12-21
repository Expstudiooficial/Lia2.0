"""Small discourse planner for first-person updates, listening and requests for help.

Separate the event, its speaker, emotional cues and what kind of response was
requested. A negated cue is never evidence for the opposite emotion.
"""

from __future__ import annotations

import re
from .deliberation import Answer
from .language import normalize

EMOTIONS = {
    "worry": r"butterflies|nerves|anxious|nervous|worried|scared|terrified|stressed|panicking|uneasy|afraid|dreading|stressing|freaking out|anxiety",
    "low": r"sad|upset|down|miserable|disappointed|bummed|heartbroken|discouraged|crying|awful",
    "anger": r"mad|annoyed|angry|irritated|frustrated|furious|fed up|pissed off",
    "energy": r"wiped out|exhausted|burned out|burnt out|tired|drained|overworked|worn out|need a break|use a break|need some rest|low on energy|can't focus",
    "lonely": r"lonely|alone|isolated|left out|homesick|invisible|no one to talk to",
    "win": r"proud|happy|delighted|excited|thrilled|over the moon|relieved|pumped|ecstatic|feeling great",
    "unsure": r"embarrassed|ashamed|awkward|confused|conflicted|unsure|torn|guilty",
}
ACTIONS = r"nailed|aced|passed|won|finished|completed|built|created|fixed|solved|launched|published|released|shipped|graduated|learned|managed to|got accepted|made it|got promoted|did it"
FORMATS = {
    "presentation": r"demo|presentation|speech|talk in front|public speaking|pitch|audience|presenting",
    "exam": r"exam|quiz|test|studying|studies|finals",
    "interview": r"interview|job application",
    "project": r"build|code|project|program|app|repo|deployment|bug|debugging",
    "work": r"deadline|work|tasks|job|school|college|homework",
    "relationship": r"friend|friends|family|sister|brother|classmates|parents|partner|girlfriend|boyfriend",
}
SUGGESTIONS = {
    "presentation": "Try rehearsing the first two sentences out loud once. What should the audience remember when you finish?",
    "exam": "Try one practice question without looking at your notes. Use the first step you miss to choose what to review next.",
    "interview": "Pick one project you can explain in a minute. What went wrong, what did you do, and what changed?",
    "project": "Let's find the smallest step that fails. What did you expect it to do, and what did it actually do?",
    "work": "Pick the one thing with a real deadline today. Which part could wait or be handed off?",
    "relationship": "Think of one specific moment you want to discuss. What did you notice, and what would you like to ask them?",
    "energy": "Give yourself a short break if you can. A drink of water or a walk away from the screen is a reasonable start.",
    "worry": "Let's separate what you can change today from what has to wait. What's the smallest part you control?",
    "lonely": "Is there someone you feel comfortable texting just to say hello? We can also stay here and talk.",
    "anger": "Give yourself a minute before you respond. What outcome do you want from the next conversation?",
}
NEGATE = re.compile(
    r"\b(?:not|never|wasn't|isn't|was not|no longer|don't feel|didn't|haven't|hardly|barely|no|wouldn't)(?: (?:at all|very|that|so|really|too|feel|feeling|even|especially|quite|actually|as|still)){0,3} $"
)
LISTEN = r"\b(?:no (?:more )?(?:advice|solutions|tips)|(?:don't|do not|not looking for|without) (?:want |need |give me |any |your |giving me )*(?:advice|tips|suggestions|solutions)|just (?:listen|vent|rant|hear me)|let me (?:vent|rant)|(?:can|may|could) i (?:just )?(?:vent|rant)|use (?:a listener|someone to listen)|hear me out|please listen)\b"
ADVICE = r"\b(?:give me (?:advice|tips|suggestions|a plan)|what (?:should|can|could|would) i do|what would you do|(?:i )?(?:want|need) (?:some |your )?(?:advice|ideas|tips)|how (?:can|do|should) i (?:cope|deal|handle|fix|prepare|start)|any (?:ideas|advice|tips|suggestions)|help me (?:fix|deal|prepare|plan)|(?:ideas|advice) please|a plan would help)\b"


def perspective(text):
    forms = {
        "i'm": "you're",
        "i've": "you've",
        "i'll": "you'll",
        "i": "you",
        "me": "you",
        "my": "your",
        "mine": "yours",
        "myself": "yourself",
        "our": "your",
        "we": "you",
        "i am": "you are",
        "i was": "you were",
        "we were": "you were",
        "us": "you",
    }
    text = re.sub(
        r"\b(?:i am|i was|we were|i'm|i've|i'll|i|me|my|mine|myself|we|our|us)\b",
        lambda m: forms[m[0]],
        text,
    )
    return re.sub(
        r"\b(python|javascript|lia|cofriend|monday|friday|saturday|sunday)\b",
        lambda m: {"lia": "LIA", "javascript": "JavaScript"}.get(m[0], m[0].title()),
        text,
    )


def signals(q):
    hits = []
    for category, pattern in EMOTIONS.items():
        for m in re.finditer(rf"\b(?:{pattern})\b", q):
            left = q[: m.start()]
            if NEGATE.search(left) or re.search(
                r"\b(?:she|he|you|they|my friend|my sister|my brother) (?:was |is |seems |feels |are |were |looks )(?:so |really )?$",
                left,
            ):
                continue
            if (
                category == "low"
                and m[0] == "down"
                and not re.search(
                    r"(?:feel|feeling|i'm|i am) (?:really |pretty |so |a bit )?$", left
                )
            ):
                continue
            hits.append((m.start(), category, m[0]))
    return sorted(hits)


def topic(q):
    return next(
        (
            name
            for name, pattern in FORMATS.items()
            if re.search(rf"\b(?:{pattern})\b", q)
        ),
        "",
    )


def subject(q):
    m = re.search(
        r"\b(?:about|because of|over|by|with|for|from|ahead of) (.{2,85}?)(?=[.,!?]| but | because | and (?:i|it) |$)",
        q,
    )
    if (
        m
        and len(m[1].split()) <= 10
        and not m[1].startswith(("me", "a bit", "a while", "you", "myself"))
    ):
        return perspective(m[1])
    return ""


def follow_up(frame):
    mood = frame.get("mood", "")
    goal = frame.get("domain", "")
    if mood == "win":
        return {
            "project": "What did you build first, and what changed along the way?",
            "exam": "What was the hardest part to get through?",
        }.get(goal, "What part are you happiest about?")
    if mood == "lonely":
        return "Would you like some company here, or do you want to talk about what happened?"
    if mood == "energy":
        return "Is there room for a break, or is something urgent keeping you there?"
    if mood == "low":
        return "Do you want to talk about what happened?"
    if goal == "presentation":
        return "Is it the material, the audience, or the first few seconds that feel hardest?"
    if goal == "project":
        return "Where does it get stuck?"
    if goal == "relationship":
        return "What happened between you?"
    if mood == "worry":
        return "What part are you most worried about?"
    if mood == "anger":
        return "What set it off?"
    return "What part is still on your mind?"


def respond(frame, state, turn, text, mode, lang="en"):
    frame["mode"] = mode
    frame["turns"] = frame.get("turns", 0) + 1
    frame["language"] = lang
    if text == frame.get("reply"):
        text = (
            "Som tu. Pokojne pokračuj."
            if lang == "sk"
            else "I'm listening. Take your time."
        )
    frame["reply"] = text
    state["social"] = frame
    turn.language = lang
    turn.event("dialogue", f"{mode} · {frame.get('mood') or 'no explicit emotion'}")
    return Answer(
        text, "smalltalk", 0.78, ("Used the current chat's conversational cues.",)
    )


def slovak(q, frame, state, turn):
    plain = normalize(q)

    def reply(text, mode="listen"):
        return respond(frame, state, turn, text, mode, "sk")

    if re.search(
        r"\b(?:nechcem (?:ziadne )?rady|len ma vypocuj|iba pocuvaj|chcem sa vyrozpravat|mozem sa ti zdoverit)\b",
        plain,
    ):
        return reply("Počúvam. Povedz mi to tak, ako ti to príde na um.")
    if re.fullmatch(
        r"(?:(?:ahoj|cau|hej|lia)[ ,]+)*(?:mas (?:chvilku|cas|minutku)|mozeme sa (?:chvilu |trochu )?(?:porozpravat|pobavit)|chces pokecat|pokecame)(?: na (?:mna|pokec))?",
        plain,
    ):
        return reply("Jasné, mám čas. Čo máš na mysli?", "talk")
    if re.search(
        r"\bsom (?:prave |konecne |uspesne )?(?:dokoncil[ai]?|zvladol|zvladla|vyhral[ai]?|spravil[ai]?|vydal[ai]?)\b",
        plain,
    ):
        return reply("Gratulujem! Čo ti pri tom dalo najviac zabrať?", "talk")
    if re.search(
        r"\b(?:pokecame|pokecat|porozpravat|porozpravame)\b", plain
    ) and re.search(r"\b(?:naprogram|kod|program)", plain):
        return reply(
            "Poďme niečo naprogramovať. Čo tak malá hra v Pythone? Alebo môžeme najprv len tak pokecať.",
            "talk",
        )
    if re.match(
        r"^(?:(?:dnes|zajtra|teraz|uz) )?(?:(?:som|cit[ií]m sa|mam) (?:velmi |trochu |fakt |nejako |dost )?(?:nervozn|smutn|osamel|unaven|vystresovan|nahnevan|vycerpan|strach|stres)|bojim sa)",
        plain,
    ):
        if "unaven" in plain or "vycerpan" in plain:
            return reply(
                "Mrzí ma to, znie to ako náročný deň. Máš teraz priestor trochu si oddýchnuť?",
                "energy",
            )
        if "osamel" in plain:
            return reply(
                "Mrzí ma, že sa cítiš osamelo. Môžeme sa chvíľu rozprávať. Čo ti dnes najviac chýba?"
            )
        if re.search("prezentaci|skusk|test|pohovor", plain):
            frame["domain"] = "rehearsal"
            return reply(
                "Pred takýmto dňom je nervozita pochopiteľná. Chceš si to so mnou vyskúšať, alebo sa len vyrozprávať?",
                "offer",
            )
        return reply("Mrzí ma, že sa tak cítiš. Čo sa stalo?", "talk")
    if re.search(
        r"\b(?:podarilo sa mi|konecne som (?:dokoncil|spravil|zvladol|spustil|opravil|vyhral)|som na seba hrd)\w*",
        plain,
    ):
        return reply("Gratulujem! Čo z toho ti urobilo najväčšiu radosť?", "celebrate")
    if (
        frame.get("language") == "sk"
        and len(q) < 280
        and not q.startswith(("co ", "ako ", "kto ", "preco ", "napis "))
    ):
        if frame.get("domain") == "rehearsal" and re.search(
            "vyskus|skusme|ano|dobre|jasne", plain
        ):
            return reply(
                "Skús začať jednou vetou. Čo si má človek, ktorý ťa počúva, zapamätať?",
                "practice",
            )
        if frame["mode"] == "listen" and not q.endswith("?"):
            return reply("Rozumiem. Čo bolo pre teba na tom najťažšie?")
    return None


def social(raw, prior, state, turn):
    if len(raw) > 1100:
        return
    q = " ".join(raw.lower().replace("’", "'").strip(" .!?\n").split())
    q = re.sub(
        r"\b(im|dont|cant|didnt|ive|idk|isnt|wasnt|thats|youre)\b",
        lambda m: {
            "im": "i'm",
            "dont": "don't",
            "cant": "can't",
            "didnt": "didn't",
            "ive": "i've",
            "idk": "i don't know",
            "isnt": "isn't",
            "wasnt": "wasn't",
            "thats": "that's",
            "youre": "you're",
        }[m[0]],
        q,
    )
    q = re.sub(
        r"^(?:(?:hey|hi|hello|yo|lia|well|tbh|honestly|so|um|btw|bro)(?: there)?[,! .]+){1,4}",
        "",
        q,
    )
    q = re.sub(r"[, ]+lia$", "", q)
    old = prior.get("social", {})
    frame = old.copy()

    def say(text, mode="talk"):
        return respond(frame, state, turn, text, mode)

    if not q or q.startswith(
        (
            "remember ",
            "forget ",
            "what does ",
            "how do you say ",
            "what is ",
            "explain ",
            "translate ",
            "if ",
            "define ",
            "write ",
            "give me the ",
            "i wonder if ",
        )
    ):
        return
    if re.search(
        r"\b(?:suicide|suicidal|kill myself|hurt myself|end my life|end it all|want to die|harm myself|self[- ]harm)\b",
        q,
    ) and re.search(r"\b(?:i|i'm|myself|my)\b", q):
        return say(
            "I'm sorry you're in so much pain. Are you in immediate danger or have you already hurt yourself? If so, contact local emergency services now and get someone you trust to stay with you. If you can, move away from anything you might use to hurt yourself. Who could you reach right now?",
            "safety",
        )
    if reply := slovak(q, frame, state, turn):
        return reply
    if not re.search(LISTEN, q) and len(q) < 280:
        if re.search(r"\b(?:ask me|give me) (?:one|a single|just one) question\b", q):
            if re.search(r"\b(?:hobby|hobbies|pastime|activity)\b", q):
                return say(
                    "Would you rather make something, move around, or meet people?"
                )
            if re.search(r"\b(?:pick|choose|decide|decision)\b", q):
                return say(
                    "Which one thing would make the biggest difference to your decision?"
                )
        if re.fullmatch(
            r"(?:(?:hi|hiya|heya|hey|hello)[ ,!.]+)?(?:anything|what(?:'s| is)) on your mind(?: today| lately)?",
            q,
        ):
            return say(
                "Hi! I'm here for whatever you'd like to talk about. How's today going?"
            )
        if re.match(
            r"^(?:(?:can|could|shall|should) we |want to |wanna |let's |how about )?(?:just )?(?:hang out|keep (?:me|each other) company|chill|have a chat|talk for a while)\b",
            q,
        ):
            return say("Sure, let's hang out. What's been happening today?")
        if re.search(
            r"\b(?:call it a day|signing off|heading to bed|going to bed|talk (?:again )?tomorrow|catch you later)\b",
            q,
        ):
            return say(
                "Let's leave it here for today. Get some rest, and we can pick it up later."
            )
        if re.search(
            r"\b(?:change (?:the )?subject|switch topics?|talk about something else|move on to something else)\b",
            q,
        ):
            frame.clear()
            return say("Sure. What would you like to talk about instead?")
        if re.fullmatch(
            r"(?:(?:that|it) was (?:only |just )?(?:a )?joke|i was (?:only |just )?(?:kidding|joking)|just kidding)(?: by the way| btw)?",
            q,
        ):
            return say("Got it, you were joking. I took that too literally.")
        if re.search(
            r"\b(?:do you|does lia|can you) (?:ever )?(?:get|feel|become) (?:bored|tired|lonely)\b",
            q,
        ):
            return say(
                "I don't get bored or tired. You can ask me as many questions as you like."
            )
        if (
            re.search(r"\b(?:you|you've|your|lia)\b", q)
            and re.search(
                r"\b(?:update|upgrade|changed|improved|better|smarter|sharper|progress)\b",
                q,
            )
            and re.search(
                r"\b(?:sharper|better|smarter|understand|respond|improved|replies|reasoning)\b",
                q,
            )
            and re.search(r"\b(?:how|what|since|lately)\b", q)
            and not re.search(
                r"\b(?:my code|my project|my essay|my resume|than me)\b", q
            )
        ):
            return say(
                "I can follow some corrections and check calculations against earlier messages. I can't measure how much I've improved from one chat. Want to try an example I used to get wrong?"
            )
        if re.search(
            r"\b(?:fancy|let's|time for|shall we|up for|want to|wanna)\b", q
        ) and re.search(
            r"\b(?:build(?:ing)? something|some coding|coding together|little project)\b",
            q,
        ):
            return say(
                "Let's build a tiny game. We could start with a number guessing game in Python. Would you prefer a different language?"
            )
        if re.search(
            r"\b(?:hardware|hard drive|ssd|disk|computer|phone|laptop|battery|pc|console) (?:just )?(?:died|failed|broke|crashed)\b",
            q,
        ):
            return say(
                "That's frustrating. If you're worried about lost work, avoid writing to the affected drive. Is there a backup or a copy on another device?"
            )
        if re.search(
            r"\b(?:too many|so many|all these|a lot of) (?:ideas|tasks|projects|things)\b",
            q,
        ) and re.search(r"\b(?:overwhelm|start|choose|decide|pick|prioriti)", q):
            return say(
                "Which one has the closest deadline? If none does, I'd pick a small task you can finish today and leave the rest on a list."
            )
        if re.search(
            r"\b(?:my|our) (?:little |big |younger |older )?(?:brother|sister|friend|son|daughter|partner|dad|mom|mum) (?:just |finally )?(?:got|found|landed|started) (?:a |their |his |her |the )?(?:very )?(?:first |new )?(?:job|internship|apprenticeship)\b",
            q,
        ):
            return say("That's exciting news! What kind of work will they be doing?")
    if (
        not re.search(LISTEN, q)
        and re.fullmatch(
            r"(?:you |have you |do you have |you have |you've |got |have )?(?:got )?(?:a |one |just a )?(?:moment|minute|sec(?:ond)?|bit|time)(?: (?:to |for a |for some )?(?:chat|talk|listen|vent|help|me)(?: with me)?)?|(?:can|could|may) (?:i|we) (?:just )?(?:talk|vent|chat|tell you something|share something|ask you something)(?: (?:to you|for a (?:bit|minute|while)))?|are you (?:there|free|around|listening|busy)",
            q,
        )
        and re.search(
            r"\b(?:you|chat|talk|got|help|listen|vent|free|around|share|tell|ask)\b", q
        )
    ):
        return say("Sure, I'm listening. What's on your mind?", "talk")
    quiet = bool(re.search(LISTEN, q))
    advice = bool(re.search(ADVICE, q)) and not quiet
    if quiet:
        frame["quiet"] = True
        if not re.search(
            r"\b(?:day|week|month|work|school|happened|failed|broke|got|lost|because)\b",
            q,
        ):
            return say("I'll listen. Start wherever you want.", "listen")
    if old.get("incident") and re.search(
        r"\b(?:what (?:should i|to) say|what (?:should i|to) write|how (?:do i|to) (?:answer|respond|reply)|help me (?:reply|respond|write))\b",
        q,
    ):
        frame["quiet"] = False
        return say(
            "You could start with “I'd like to understand what happened. Could we talk about what changed and what options we have now?” I can make this more formal or more direct.",
            "draft",
        )
    if advice or (
        old
        and not old.get("quiet")
        and q
        in {
            "yes please",
            "ideas",
            "both",
            "please do",
            "ok what can i do",
            "what do you suggest",
            "what now",
            "some ideas",
            "help me",
            "any advice",
        }
    ):
        frame["quiet"] = False
        goal = topic(q) or old.get("domain")
        if goal or old.get("mood"):
            return say(
                SUGGESTIONS.get(
                    goal,
                    SUGGESTIONS.get(
                        old.get("mood"),
                        "What would a good outcome look like for you? We can work back from there.",
                    ),
                ),
                "coach",
            )
    if old and re.fullmatch(
        r"(?:no thanks|let's drop it|i don't want to talk about (?:that|it)|can we change the subject|change the subject|let's talk about something else|something else)",
        q,
    ):
        frame.clear()
        return say(
            "We can leave it there. Want a little puzzle, a creative idea, or a fresh topic?",
            "switch",
        )
    if old.get("mode") == "switch" and re.search(r"puzzle|first|riddle", q):
        frame["puzzle"] = "order"
        return say(
            "An owl landed before a crow, and a robin landed after the crow. Which bird was second?",
            "puzzle",
        )
    if old.get("puzzle") and len(q) < 40:
        frame.pop("puzzle", None)
        return say(
            ("Right. " if "crow" in q else "The crow was second. ")
            + "The order was owl, crow, robin.",
            "talk",
        )
    if re.search(
        r"\b(?:sad|depressed|tired|lucky|afraid|angry|nervous|lonely) (?:means|is defined as)\b",
        q,
    ):
        return
    if m := re.search(
        r"\bi (?:just |really )?(?:miss|missed) (my [\w' -]{2,44})(?:[.!?,]|$)", q
    ):
        person = perspective(m[1])
        frame.update(mood="lonely", domain="relationship", topic=person)
        return say(
            f"Missing {person} can hurt. What do you wish you could share with them today?",
            "listen",
        )
    if m := re.search(
        r"\b(?:my|our) ([\w' -]{2,30}) (?:died|passed away|was killed)\b", q
    ):
        frame.update(mood="low", domain="loss")
        return say(
            f"I'm sorry you lost your {m[1]}. If you'd like, tell me something you remember about them.",
            "listen",
        )
    cues = signals(q)
    first_person = re.search(
        r"\b(?:i|i'm|i've|we|i'll|we're|my|me|myself|i'd|our)\b", q
    )
    if (
        not first_person
        and not old
        and not re.match(
            r"^(?:feeling |kinda |pretty |really |so |very )?(?:sad|lonely|drained|exhausted|stressed|worried|tired|nervous|proud)\b",
            q,
        )
    ):
        return
    if (
        re.match(
            r"^(?:is|are|does|do|where|why does|can you|why is|which|when|who|how many|tell me|would|did you)\b",
            q,
        )
        and not quiet
    ):
        return
    if (
        re.search(
            r"\b(?:what's|what is|how much|how many|which|who was|compute|what does|convert|when is)\b",
            q,
        )
        and not quiet
        and not old
    ):
        return
    win = re.search(
        rf"\b(?:i|we|i've|we've) (?:have |actually |just |finally |also |really |recently |successfully ){{0,3}}({ACTIONS})\b(?: ([^.,!?]{{1,78}}?))?(?= (?:but|and|yesterday|today|last night)\b|[.!?,]|$)",
        q,
    )
    stress = re.search(
        r"\b(?:rough|bad|long|terrible|awful|hard|stressful|tough|horrible|weird) (?:day|week|night|morning|month|time)\b",
        q,
    )
    if win and re.search(
        r"\b(?:away|out|nothing|no one|nobody|nobody's|last place|fired|hurt|injured|arrested|lost|killed|dead|divorce)\b",
        win[0],
    ):
        win = None
    mood = cues[-1][1] if cues else ("win" if win else "low" if stress else "")
    if (
        re.search(
            r"\b(?:not |never |wasn't |isn't |don't feel |no longer )(?:really |that |very )?(?:happy|sad|afraid|worried|angry|scared|excited|proud|tired|alone|lonely|anxious|nervous|upset)\b",
            q,
        )
        and not cues
    ):
        return say(
            "I won't assume how you feel about it. How would you describe it?", "talk"
        )
    domain = topic(q)
    frame.update(
        domain=domain or old.get("domain", ""), mood=mood or old.get("mood", "")
    )
    if subject(q):
        frame["topic"] = subject(q)
    if quiet and stress:
        return say(
            f"That sounds like a {stress[0]}. I'm listening. What happened?", "listen"
        )
    if quiet or old.get("quiet") and not advice:
        if q.startswith(("my ", "they ", "i ", "he ", "she ", "we ")):
            frame["incident"] = q[:230]
        if q.startswith(
            (
                "what ",
                "how ",
                "is ",
                "please ",
                "who ",
                "do ",
                "give ",
                "find ",
                "and what ",
                "show ",
                "sort ",
            )
        ):
            return
        if re.search(r"\b(?:no one|nobody|ignored|unheard|listen)\b", q):
            return say("It hurts to feel unheard. I'm listening.", "listen")
        if mood in ("anger", "worry", "low"):
            return say("That sounds hard to sit with. Take your time.", "listen")
        if q.startswith(
            (
                "and ",
                "then ",
                "but ",
                "because ",
                "they ",
                "he ",
                "she ",
                "my ",
                "i ",
                "i'm ",
                "we ",
                "it ",
            )
        ):
            return say(
                (
                    "I'm here. What happened next?"
                    if old.get("turns", 0) % 2
                    else "I'm listening. What stayed with you about that?"
                ),
                "listen",
            )
    if not mood:
        if old.get("domain") == "presentation" and re.search(
            r"\b(?:audience|opening|first|material|start|beginning|seconds|rehearse|practice|second|third)\b",
            q,
        ):
            return say(SUGGESTIONS["presentation"], "coach")
        if old.get("domain") == "project" and re.search(
            r"\b(?:fails?|error|crash|breaks?|bug|won't|doesn't)\b", q
        ):
            return say(
                "What did you see right before it failed? Paste the exact error and a few lines around where it happened.",
                "coach",
            )
        if (
            old.get("mood") == "win"
            and re.match(
                r"^(?:the |it |getting |i |when |seeing |learning |figuring )", q
            )
            and not raw.rstrip().endswith("?")
        ):
            return say(
                "What helped you get there? It might be worth remembering for the next time.",
                "reflect",
            )
        if (
            old.get("mood")
            and re.match(
                r"^(?:it was|because |mostly |the |they |my |we |i |actually |just |i'm |then |but )",
                q,
            )
            and not raw.rstrip().endswith("?")
        ):
            return say("What was going through your mind at that point?", "reflect")
        return
    if (
        mood == "win"
        and any(v[1] not in ("win", "unsure") for v in cues)
        or mood != "win"
        and (win or any(v[1] == "win" for v in cues))
    ):
        return say(
            "It sounds like more than one feeling is in play. Which part would you like to talk through first?",
            "talk",
        )
    sub = frame.get("topic", "")
    if mood == "win":
        if win and win[2] and len(win[2].split()) <= 9:
            event = perspective(win[1] + " " + win[2])
            frame["event"] = event
            intro = "Congratulations, you " + event + "!"
        elif win:
            intro = "Congratulations! That sounds worth celebrating."
        elif cues[-1][2] == "proud":
            intro = "It's good to hear you're proud of yourself."
        else:
            intro = "I'm glad to hear that."
    elif mood == "low":
        intro = (
            "I'm sorry to hear that."
            if not stress
            else f"That sounds like a {stress[0]}."
        )
    elif mood == "lonely":
        intro = "I'm sorry you're feeling lonely."
    elif mood == "anger":
        intro = "That sounds frustrating" + (
            ", especially when it keeps happening." if "keeps " in q else "."
        )
    elif mood == "energy":
        intro = "It sounds like you could use a rest."
    elif mood == "worry":
        intro = (
            f"It makes sense to feel nervous about {sub}."
            if sub
            else "That sounds unsettling."
        )
        if domain == "presentation" and not sub:
            intro = "It's common to get nervous before a presentation."
    else:
        intro = "That sounds like a lot to sort through."
    return say(intro + " " + follow_up(frame), "celebrate" if mood == "win" else "talk")
