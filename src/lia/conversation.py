"""Small dialogues with explicitly scoped reply slots.

Surface text is for matching only. A remembered prompt can be answered in this
chat, but it never grants permissions, runs code, or triggers media tools.
"""

import re

# An anchor, a mechanism and one concrete follow-up. Match a whole question.
HOW = {
    "batter(?:y|ies)": (
        "Chemical reactions at two electrodes create a voltage. Connect a circuit and electrons flow through the wire while ions move inside the battery.",
        "In a flashlight, electrons flow through the lamp when the switch closes. Open the switch and the path breaks, so the lamp goes out.",
    ),
    "solar (?:panel|cell)s?": (
        "Light gives electrons in a semiconductor enough energy to move. An electric field separates charges, so connecting a circuit lets current flow.",
        "A rooftop panel makes direct current. An inverter converts it into alternating current for household appliances.",
    ),
    "(?:electric )?motors?": (
        "Electric current creates a magnetic field. Its interaction with another magnetic field produces a turning force on the rotor.",
        "In a desk fan that rotor turns the blades. Changing the current or the timing of the fields can change the speed.",
    ),
    "(?:aeroplanes?|airplanes?|planes?)": (
        "The engines provide thrust. As air flows past the wings, the wings deflect air downward and the air pushes the wings upward. That upward force is lift.",
        "A pilot can extend flaps to change the shape of the wing. That helps the plane generate enough lift at a lower landing speed.",
    ),
    "(?:rainbows?)": (
        "Sunlight bends as it enters a raindrop, reflects inside it and bends again as it leaves. Different colors bend by different amounts, so you see a band of colors.",
        "Look for rain with the sun behind you and low in the sky. Each color that reaches your eyes comes from drops at a slightly different angle.",
    ),
    "(?:the )?moon(?:'s)? phases?|phases of the moon": (
        "The Sun lights half of the Moon. As the Moon goes around Earth, we see different amounts of that lit half. The Moon itself stays round.",
        "At full moon we see almost the whole sunlit half. At first quarter we see half of that lit face. Earth's shadow only explains a lunar eclipse.",
    ),
    "(?:the )?internet": (
        "Your device splits data into packets. Routers pass each packet toward its destination, where software puts the data back together.",
        "When you open a website, DNS helps find the server's address. Your browser connects to the server and requests the page and its images.",
    ),
    "wi ?fi": (
        "Wi-Fi carries digital data on radio waves between a device and an access point. The access point connects nearby devices to a network.",
        "You can still print to a local wireless printer when the internet connection goes down if your Wi-Fi network stays up.",
    ),
    "(?:the )?gps": (
        "A GPS receiver compares time signals from satellites. The travel time of each signal gives a distance estimate. Combining them gives your position.",
        "Four satellites usually let the receiver solve for three position coordinates and the error in its own clock.",
    ),
    "(?:a )?refrigerator|fridges?": (
        "A refrigerator moves heat from inside the cabinet to the room. Refrigerant absorbs heat as it evaporates inside and releases it as it condenses outside.",
        "The coils at the back or underneath feel warm because they release heat from the food along with the energy used by the compressor.",
    ),
    "micro(?:wave ovens?|waves?)": (
        "An alternating electric field makes polar molecules such as water continually change orientation. That transfers energy to the food and heats it.",
        "Some parts of the oven receive more energy than others. Turning the food or stirring it helps even out hot and cold spots.",
    ),
    "speakers?|loudspeakers?|headphones?": (
        "In a typical speaker, a changing current moves a coil in a magnetic field. A diaphragm attached to the coil pushes air back and forth, creating sound waves.",
        "A 440 hertz tone makes the diaphragm vibrate 440 times a second. Larger movements usually make the same tone sound louder.",
    ),
    "microphones?": (
        "Sound waves move a thin diaphragm. The microphone converts that motion into a changing electrical signal.",
        "A dynamic microphone moves a coil through a magnetic field. A condenser microphone senses a change in capacitance instead.",
    ),
    "cameras?": (
        "A lens focuses light onto film or an image sensor. The amount of light reaching each part of the sensor determines how bright that part of the picture looks.",
        "With a slow shutter speed, a moving subject changes position during the exposure. That makes a streak of motion blur.",
    ),
    "search engines?": (
        "A crawler finds pages, an index records what's on them, and a ranking system orders matches for your query.",
        "An index can list the pages containing each word. Looking up several lists is much faster than downloading the whole web for each search.",
    ),
    "compilers?": (
        "A compiler parses source code into a structured representation, checks it, and translates it into another form such as machine code or bytecode.",
        "For a constant expression like 3 times 4, a compiler may store 12 directly in the output. This is called constant folding.",
    ),
}


def mechanism(q, prior, state):
    if prior.get("mechanism") in HOW and re.fullmatch(
        r"(?:(?:and|but|wait) )?(?:why|how come|how so|what do you mean|tell me more|go on|example|for example|give me an example|show me an example|can you give me an example|what about that|can you explain that)",
        q,
    ):
        state["mechanism"] = prior["mechanism"]
        return HOW[state["mechanism"]][1]
    if re.fullmatch(
        r"(?:why (?:does |do )?|how come )(?:the )?moon (?:looks? like it |seems? to |appear(?:s)? to )?changes? (?:its )?shape(?:s)?(?: every night)?",
        q,
    ):
        q = "how do moon phases work"
    m = re.fullmatch(
        r"(?:(?:can|could|would) you (?:tell me |explain )?|explain )?(?:how (?:does |do )?)(?:an? |the )?(.{2,42}?) (?:actually |really |even )?(?:works?|forms?|flies|fly|happens?)(?: in simple (?:terms|words))?",
        q,
    )
    if not m:
        return
    for topic, (summary, _) in HOW.items():
        if re.fullmatch(topic, m[1]):
            state["mechanism"] = topic
            return summary


def conversation(q, raw, context, prior, state, say):
    def match(pattern):
        return re.fullmatch(pattern, q)

    def prompt(kind, text):
        state["prompt"] = kind
        return say(text)

    if (
        match(r"(?:me too|same here|same|me as well|you and me both)")
        and prior.get("prompt") == "check_in"
    ):
        return say("We're both here chatting, then. What would you like to talk about?")
    if match(
        r"(?:is (?:this|that) (?:real life|real)|am i dreaming)(?: or am i dreaming)?"
    ):
        return say(
            "I can see the words you're sending. I can't see your surroundings. What made the moment feel unreal?"
        )
    if match(
        r"(?:(?:i'd like to|i want to|i'm trying to|i would like to|i need to|i'm looking to) (?:start )?learn(?:ing)? python (?:but )?(?:where|how) (?:do|should|can) i (?:start|begin)|(?:where|how) (?:do|should|can) i (?:start|begin) (?:learning|with) python)(?: as a beginner| from scratch)?"
    ):
        state["lesson"] = "python"
        return say(
            'Start with a program that asks a question. Save this as hello.py and run it with python hello.py.\n\n```python\nname = input("Your name? ").strip()\nprint("Hello,", name or "friend")\n```\n\nChange the greeting and run it again. Want to add a choice?',
            "how_to_code",
        )
    if prior.get("lesson") == "python" and match(
        r"(?:(?:yes|sure|yeah|ok|okay|please|go ahead|do it|bet|what next|next) ?){1,3}"
    ):
        return say(
            'Replace the last line with this. Try it once with your name and once with a blank answer.\n\n```python\nif name:\n    print("Nice to meet you,", name)\nelse:\n    print("Hello, stranger!")\n```',
            "how_to_code",
        )
    if m := re.fullmatch(
        r"(?:(?:it says|python says|i get|i got|i'm getting|there's|the error is)[, :]+)?(?:a )?(?:nameerror[: ,]+)?name ['“\"]?([a-zA-Z_]\w{0,55})['”\"]? is not defined[!.? ]*",
        raw,
        re.I,
    ):
        name = m[1]
        return say(
            f"Python couldn't find a value named {name} where you used it. Check its spelling and capitalization, then check whether the line that defines or imports it ran first. Can you paste the line that uses it and the line where you set it?",
            "debug",
        )
    if prior.get("activity") and match(
        r"(?:(?:maybe|make|build|let's|do|how about|what about|a|an|small|simple|basic|python) )*calculator(?: in python)?"
    ):
        state["activity"] = {"options": ["calc"], "current": "calc", "stage": "start"}
        from .activities import MENU

        return say(MENU["calc"].start, "how_to_code")
    if match(
        r"(?:what time|when|what day) (?:will|is|does|do|are|can) (?:my|our|your) [a-z ]{1,40} (?:call|phone|come|visit|text|arrive|return|leave|reply|show up|wake up|be here|going to call)(?: [a-z ]{1,30})?"
    ):
        return say(
            "I don't have their schedule. Did they mention a date, time or time zone?",
            "clarify",
        )
    if match(
        r"(?:(?:do )?you want to|want to|would you like to) hear (?:something|a story)(?: funny| cool| interesting| strange| weird| silly)?"
    ):
        return prompt("story", "Sure, what happened?")
    if match(r"(?:what causes|why do we see) (?:a )?rainbows?"):
        q = "how do rainbows form"
    if match(
        r"(?:i don't know |maybe |you can |can you |could you )*suggest (?:something|a project|an app) (?:that )?(?:i|we) (?:can|could|should) (?:make|build|try|code)(?: this weekend| today| right now)?"
    ):
        state["activity"] = {
            "options": ["web", "code"],
            "current": "web",
            "stage": "offer",
        }
        return say(
            "Try a web counter you can build in one file, or a guessing game in Python. Want to start with the counter?"
        )
    if match(
        r"(?:what would you do if you were me|what do you think i should do in my situation|what would you do in my shoes)"
    ):
        return say(
            "What's the choice you're facing, and what matters most to you about it?",
            "clarify",
        )
    if match(
        r"(?:what's|what is) the best (?:part|thing) about (?:coding|programming)(?: to you| for you)?"
    ):
        return say(
            "I like the moment a small program does something useful for the first time. What would you like to make?"
        )
    if match(
        r"(?:co keby sme|mohli by sme|podme) (?:dnes )?(?:spravili|urobili|vytvorili|spravit|naprogramovali) (?:nejaku |malu |jednoduchu )*hru"
    ):
        state["activity"] = {
            "options": ["skcode"],
            "current": "skcode",
            "stage": "offer",
        }
        return say(
            "Skúsme hru v Pythone. Počítač si vyberie číslo od 1 do 5 a ty ho budeš hádať. Ideme na to?",
            sk=True,
        )
    if text := mechanism(q, prior, state):
        return say(text, "explain")
    if match(
        r"(?:can you |could you |would you )?(?:tell me |give me )?(?:another|one more|a different)(?: joke| one)?"
    ) and (
        context.get("last_intent") == "joke"
        or re.search(r"\bjokes?\b", context.get("last_text", ""))
    ):
        jokes = (
            "Why did the bicycle fall over? It was two-tired.",
            "What did one wall say to the other? I'll meet you at the corner.",
            "Why was the math book upset? It had too many problems.",
        )
        state["punchline"] = (prior.get("punchline", -1) + 1) % len(jokes)
        return say(jokes[state["punchline"]], "joke")
    if match(
        r"(?:i |i've )?(?:gotta|got a|have a|have one|got one|have another|wanna ask a|want to ask a) (?:quick |small |random |weird )?question|(?:can|may|could) i ask (?:you )?(?:a question|something)(?: real quick)?"
    ):
        return say("Go ahead. What's your question?")
    if match(
        r"(?:i don't know what to say )?(?:how about |why don't |could |can |would )?(?:you )?ask me (?:a |another |one |some )?(?:random |interesting |fun )?(?:questions?|something)"
    ):
        return prompt(
            "wish", "If you could learn one skill overnight, what would it be?"
        )
    if prior.get("prompt") == "wish" and not raw.rstrip().endswith("?"):
        if m := match(
            r"(?:(?:i'd |i would |probably |like to |love to |learn |to |maybe |how to |play |the )*)([a-z ]{2,32})"
        ):
            if not re.search(
                r"\b(?:what|why|how|you|don't|no|stop|never|not|instead|know|say|explain|write|give|tell|thanks)\b",
                q,
            ):
                return say(
                    f"What would you want to do first once you'd learned {m[1]}?"
                )
    if match(
        r"(?:what (?:can|could) you (?:actually |even )?do(?: for me| here| to help)?|what (?:are|r) you (?:good at|able to do|capable of)|what can we do (?:here|together))"
    ):
        return prompt(
            "skills",
            "We can work through a problem, write a little program, look up a word, or make music and pictures. Want an example?",
        )
    if prior.get("prompt") == "skills" and match(
        r"(?:(?:yes|sure|yeah|ok|okay|show me|go on|please|can you|give me|an|example) ?){1,6}"
    ):
        return say(
            "Try asking “What rhymes with night?” Then use a rhyme to start a song. For example, “The last train slipped into the night, a silver thread of fading light.”"
        )
    if match(
        r"(?:(?:how (?:do|can|did|come)|why (?:are|did|do)) you (?:get |got |work |so |even |actually |really |suddenly |much |this )*(?:good|smart|better|improve|understand (?:me|that|my words|what i say)|answer (?:so )?well)|how much (?:better|smarter) (?:did|have|are) you(?: get| gotten)?)(?: now| lately| recently| today| so fast| all of a sudden)?"
    ):
        return say(
            "I use patterns in your wording, the last few turns and local lookup tables. For example, “the second one” can pick the second idea I just offered. I can still miss a new phrasing, and I don't have a measured score for how much better I am.",
            "explain",
        )
    if match(
        r"(?:why (?:do|did|are) you (?:keep |always )?(?:say|saying|do|doing|repeat|repeating) (?:this|that|yourself|the same thing)|how come you keep (?:saying|doing) (?:that|this))"
    ):
        return say(
            "I may have matched the same pattern twice. Which part should I change or explain differently?",
            "repair",
        )
    if match(
        r"(?:what's up with |why (?:do|are) )(?:you )?(?:and |keep saying |saying |always saying )?(?:the |that )?(?:roast|roasting)(?: mode| thing| stuff| me)?(?: on| all the time)?"
    ):
        return say(
            "Older versions could add a roast intro automatically. Here I'll only give you a roast if you ask for one."
        )
    if match(
        r"(?:what do you (?:think|reckon)|what's your (?:take|opinion)|what are your thoughts|what do you think about (?:that|it|this))"
    ):
        if prior.get("activity"):
            return
        return prompt(
            "opinion",
            "What are you weighing up? I can give you a take on an idea or help compare two options.",
        )
    if prior.get("prompt") == "opinion" and (
        m := match(
            r"(?:about |of )?(?:us |me )?(?:making|building|writing|trying) (?:a |an )?([a-z ]{2,30})"
        )
    ):
        from .activities import domain

        key = domain(m[1])
        if key:
            from .activities import MENU

            if key == "riddle" and "game" in q:
                key = "code"
            state["activity"] = {"options": [key], "current": key, "stage": "offer"}
            return say(MENU[key].pitch)
    if match(
        r"(?:(?:what do you think )?(?:what )?(?:should|could|can|would) (?:i|we)|what do you think (?:i|we) (?:should|could|can)) (?:make|build|do) (?:with|out of|using) (?:an? |the |my )?(?:old |empty |spare |small |cardboard )*(?:box|shoebox|carton)"
    ):
        return say(
            "Turn it into a little desk organizer. Fold strips of cardboard into dividers, then slot them into the box. How big is it?",
            "plan",
        )
    if match(
        r"(?:i |we )?(?:don't|do not) know how to (?:do|make|start|solve|fix) (?:it|that|this)(?: at all)?"
    ):
        if prior.get("activity"):
            return
        return prompt(
            "stuck",
            "What are you trying to do, and where did you get stuck? We can take one step at a time.",
        )
    if prior.get("prompt") == "stuck" and match(
        r"(?:(?:i meant|it's|with|on|my|the|this) )*(?:[a-z]+ )?(?:homework|assignment|worksheet|problem|exercise|class|exam)"
    ):
        return say(
            "What does the first question ask? Paste the wording and tell me what you've tried so far."
        )
    if match(
        r"(?:i'm |i am |i feel )?(?:glad|happy|grateful) (?:that )?(?:you're|you are) (?:here|around|listening)|(?:yes |yeah )?(?:i was )?just checking"
    ):
        return say("I'm here. What's on your mind?")
    if match(
        r"(?:i (?:don't|do not) (?:even |really )?know anymore|i have no clue anymore|i'm (?:just )?lost right now)"
    ):
        return say("Take your time. Is there one thing that's been weighing on you?")
    if match(
        r"(?:can i|is it (?:ok|cool|okay) if i|can we|could we|i (?:want to|need to|would like to)) (?:just )?(?:talk|vent|chat|speak)(?: to you| with you)? about (?:my |the )?(?:school|friends?|family|parents|day|work|life|job|something|something personal|relationship|a problem|a friend|myself)"
    ):
        state["social"] = {"mode": "listen", "quiet": True}
        return say("Of course. I'm listening. Where would you like to start?")
    if match(
        r"(?:no |nah )?(?:i )?(?:really |just )?(?:(?:need|want|could use) (?:someone|somebody|you) to listen|please just listen|don't want advice|want to vent)"
    ):
        state["social"] = {"mode": "listen", "quiet": True}
        return say(
            "I'll listen. Take your time. You don't have to turn this into a problem to solve."
        )
    person = r"(?:my |a )?(?:best |close |good |old )?(?:friend|mate|partner|girlfriend|boyfriend|classmate|brother|sister|dad|mom|mum|colleague)"
    if match(
        r"(?:(?:i |we |just |had |got into |a |an |big |bad |huge |really )+)(?:fight|argument|falling out) with "
        + person
        + r"(?: yesterday| today| last night)?|"
        + person
        + r" (?:just )?(?:bailed on me|stood me up|cancelled on me|canceled on me|let me down|lied to me|stopped talking to me)"
    ):
        quiet = prior.get("social", {}).get("quiet")
        state["social"] = {
            "domain": "relationship",
            "mode": "listen",
            "quiet": bool(quiet),
        }
        if quiet:
            return say("That sounds hurtful. I'm listening.")
        if "fight" in q or "argument" in q:
            return say(
                "That can be hard when you're close to someone. What happened between you two?"
            )
        return say(
            "That sounds disappointing. Were you counting on them for something important?"
        )
    if (
        re.search(
            r"\b(?:ignore me|ignoring me|i'm ignored|you're ignored|left (?:me )?on read|leave me on read|ghosted me|won't (?:reply|text me back)|stopped replying)\b",
            q,
        )
        and re.match(r"^(?:(?:what|why|how) |(?:i|they|he|she|my) )", q)
        and len(q.split()) < 19
    ):
        state["social"] = {"domain": "relationship", "mode": "listen"}
        return say(
            "Silence by itself doesn't tell us why. They might be busy or unsure how to reply. Is it unusual for them, or has it been happening a lot?"
        )
    if match(
        r"(?:caute|ahojte|cau|nazdar|servus|ahoj|hej|kamo)? ?(?:ako (?:ti je|sa mas|ide|to ide|sa ti dari|sa ti dnes dari|sa dnes mas|ide den)|co je nove|co nove)(?: dnes| kamo| teraz| bracho)?"
    ):
        return say(
            "Mám sa dobre, práve sa rozprávam s tebou. Ako sa dnes máš ty?", sk=True
        )
    if match(
        r"(?:v pohode|pohoda|dobre|fajn|super|celkom dobre)(?: a ty| a co ty| ty)?"
    ):
        return say("To rád počujem. Mám sa dobre. Čo máš dnes v pláne?", sk=True)
    if match(
        r"(?:mam |mal som |mala som |dnes mam |dnes bol |bol to )(?:fakt |uplne )?(?:blby|tazky|zly|hrozny|nahovno|narocny) (?:den|tyzden)"
    ):
        state["sk_listen"] = True
        return say(
            "To ma mrzí. Chceš mi povedať, čo sa stalo, alebo si chceš od toho na chvíľu oddýchnuť?",
            sk=True,
        )
    if prior.get("sk_listen") and match(
        r"(?:ano|hej|jasne|poviem ti o tom|chcem|poviem ti to)"
    ):
        return say("Počúvam ťa. Začni tým, čo ťa najviac trápi.", sk=True)
