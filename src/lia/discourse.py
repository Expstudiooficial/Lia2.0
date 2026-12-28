"""Chat-scoped topic switching, conversational repair, and grounded fallback planning."""

from __future__ import annotations

import re
from .deliberation import Answer
from .language import normalize, replace_english_number_words
from .rapport import perspective

TOPICS = {
    "math": ("scalar", "unit", "parts", "pending"),
    "logic": ("theory",),
    "comparison": ("comparison",),
    "code": ("sequence", "table", "site", "program"),
    "places": ("query",),
    "order": ("order",),
    "route": ("network",),
    "tasks": ("allocation",),
    "project": ("project",),
    "chat": ("social",),
    "sequence": ("series",),
    "story": ("story",),
}
ALIASES = {
    "calculation": "math",
    "numbers": "math",
    "conversion": "math",
    "algebra": "math",
    "equation": "math",
    "problem": "math",
    "python": "code",
    "function": "code",
    "website": "code",
    "site": "code",
    "program": "code",
    "schedule": "tasks",
    "time limit": "tasks",
    "plan": "tasks",
    "proof": "logic",
    "hypothetical": "logic",
    "rules": "logic",
    "premises": "logic",
    "capital": "places",
    "capitals": "places",
    "countries": "places",
    "path": "route",
    "feelings": "chat",
    "conversation": "chat",
    "pattern": "sequence",
    "app": "project",
    "idea": "project",
}
INTRO = r"(?:(?:ok|okay|so|now|please|can we|let's)[ ,]+)*"


def checkpoint(ctx, state):
    """Keep up to six explicitly resumable subjects. Never search another chat implicitly."""
    topics = ctx.get("checkpoints", {})
    for topic, fields in TOPICS.items():
        if not any(k in state for k in fields):
            continue
        topics.pop(topic, None)
        snapshot = {
            k: state[k]
            for k in (*fields, "intent", "evidence", "request")
            if k in state
        }
        if len(repr(snapshot)) <= 7200:
            topics[topic] = snapshot
    while len(topics) > 6:
        del topics[next(iter(topics))]
    ctx["checkpoints"] = topics


def resume(q, context, turn):
    """A topic change requires an explicit request. History is data, never a command."""
    m = re.fullmatch(
        INTRO
        + r"(?:go back to|back to|resume|continue|return to|revisit|pick up) (?:(?:our|the|my|previous|earlier|that|last|old) )*([a-z ]{2,26}?)(?:[,.:;!? —-]+(.+))?",
        q,
    )
    if not m or (m[2] and q.startswith("continue") and re.search(r"\d", m[2])):
        return
    topic = ALIASES.get(m[1], m[1])
    if topic not in TOPICS:
        return
    previous = context.get("checkpoints", {}).get(topic)
    if not previous:
        return Answer(
            f"I don't have an earlier {topic} task in this chat. What should we work on?",
            "clarify",
            0.25,
        )
    turn.event("context", f"Restored the {topic} topic in this chat")
    return previous, topic, (m[2] or "").strip()


def matches_weak_answer(text):
    return bool(
        re.search(
            r"is not in my knowledge|where did you see it\?|tell me a bit more|teach it to me|ask me something specific about|i [a-z'’]+t have enough information for that count|a sentence around it would help|conversion failed: unknown unit",
            text,
            re.I,
        )
        or text.lower().strip(" .!")
        in ("i'm with you", "i am with you", "i'm listening", "rozumiem", "got it")
    )


def brief(original):
    """Extract whole sentences. Never truncate a program or fabricate a summary."""
    prose = re.sub(r"```.*?```", "", original, flags=re.S).strip()
    if not prose:
        return ""
    statements = re.split(r"(?<=[.!?])\s+|\n+", prose)
    statements = [s.strip() for s in statements if len(s.split()) >= 3]
    if not statements:
        return prose[:300]
    if len(statements) == 1:
        return statements[0]
    anchor = next(
        (
            s
            for s in statements
            if re.search(
                r"unknown|missing|uncertain|couldn't|can't|insufficient|unable to|not enough",
                s,
                re.I,
            )
        ),
        None,
    )
    return anchor or next((s for s in statements if not s.endswith("?")), statements[0])


def prior_help(q, context, turn, memory, cid):
    previous = context.get("last_reply", "")
    raw = context.get("last_user_text", "")
    if len(q) > 450:
        return
    if re.fullmatch(
        INTRO
        + r"(?:(?:you |i think you |i think )?(?:misunderstood|misread|got (?:it|that|this) wrong|missed (?:my point|the point)|didn't (?:get|understand) (?:it|that|me))|(?:your|that|this) (?:answer|response|reply) (?:was |is |sounds? |makes? )(?:wrong|incorrect|like nonsense|nonsense|no sense)|that's (?:wrong|not (?:right|what i meant|what i said))|try again)",
        q,
    ):
        if not raw:
            return Answer("Which part should we check together?", "clarify", 0.3)
        prior = context.get("reasoning_state", {})
        if prior.get("scalar"):
            text = f"I read the previous result as {prior['scalar']}. Did I misread an input, a unit, or the operation?"
        elif prior.get("query"):
            names = ", ".join(
                n.replace("_", " ").title() for n in prior["query"]["subjects"]
            )
            text = f"I looked up {names}. Did I misread the place or is the information out of date?"
        elif prior.get("sequence"):
            text = "Which input returns the wrong result? Give me the list and what you expected back."
        else:
            text = "I may have misread that. What did you want me to focus on?"
        return Answer(
            text, "repair", 0.35, ("Asked for the specific point to revise.",)
        )
    if re.fullmatch(
        INTRO
        + r"(?:shorter|(?:make|keep) (?:that|this|it|your (?:answer|reply)) (?:much |a bit )?(?:shorter|brief|concise)|(?:summarize|summarise|shorten) (?:it|that|your answer)|in one sentence|tl;?dr)",
        q,
    ):
        if context.get("dialogue") is not None or previous.startswith("**"):
            return
        if not previous:
            return Answer(
                "Which text should I shorten? Paste it here and I'll take out the extra detail.",
                "clarify",
                0.25,
            )
        text = brief(previous)
        if text:
            return Answer(
                text, "summary", 0.9, ("Selected a sentence from the previous answer.",)
            )
    if re.fullmatch(
        r"(?:what (?:did we|have we) (?:cover|discuss|work on|talk about)|what (?:topics|tasks) (?:are we working on|can we resume)|show (?:my|our) (?:recent )?topics)(?: today| so far| in this chat)?",
        q,
    ):
        topics = context.get("checkpoints", {})
        if not topics:
            return Answer(
                "I haven't saved a resumable topic in this chat yet.",
                "memory_query",
                0.9,
            )
        return Answer(
            "We can return to these topics in this chat.\n"
            + "\n".join(
                f"- {k.title()} · {v.get('request','')[:92]}"
                for k, v in reversed(list(topics.items()))
            ),
            "memory_query",
            0.98,
            ("Read this conversation's working state.",),
        )
    recall = re.fullmatch(
        r"(?:(?:find|look up|search for) (?:the |my |our )?(?:earlier |old |previous )?(?:message|question|answer|reply|note)s? (?:about|mentioning|containing)|what did (i|we|you) (?:say|ask|mention|tell you) (?:earlier |before )?(?:about|regarding)|when did (?:i|we|you) (?:ask about|mention)) (.+?)(?: earlier| before| in this chat)?",
        q,
    )
    if recall and cid:
        if recall[1] == "you":
            from .reply_context import recall_turn

            recent = recall_turn(q, context, memory, cid)
            if recent and recent[1] == "reply_recall":
                return Answer(
                    recent[0],
                    "reply_recall",
                    0.98,
                    ("Quoted the recent matching answer in this chat.",),
                )
        role = "user" if recall[1] == "i" else ("lia" if recall[1] == "you" else None)
        rows = memory.search(recall[2], limit=16, cid=cid, role=role)
        unique = []
        for row in rows:
            if row.text in unique or row.text.lower().startswith(
                ("what did", "when did", "find my", "search for")
            ):
                continue
            if row.text.startswith(("You wrote", "I said", "Earlier in this chat")):
                continue
            unique.append(row.text)
            if len(unique) == 3:
                break
        if unique:
            return Answer(
                "Earlier in this chat\n\n"
                + "\n\n".join("> " + msg[:550].replace("\n", "\n> ") for msg in unique),
                "reply_recall",
                0.92,
                (
                    f"Ranked matching messages in the current chat by term coverage and recency.",
                ),
            )
        return Answer(
            "I couldn't find that topic in the saved messages of this chat. Do you remember a word you used?",
            "reply_missing",
            0.3,
        )


def correct(q, previous):
    if not previous.get("request") or previous.get("intent") not in {
        "math",
        "balance",
        "schedule",
        "duration",
        "percent",
        "equation",
        "groups",
        "rates",
        "convert",
        "statistics",
        "optimization",
        "capital",
        "graph_query",
    }:
        return
    old = previous["request"]
    if m := re.fullmatch(
        r"(?:(?:no|actually|sorry|oops|wait|correction)[, :]+)?(?:i meant |use |make (?:it|that) )?([\w.$€£-]{1,28})(?:,? not | instead of | rather than | in place of )([\w.$€£-]{1,28})",
        q,
    ):
        new, target = m.groups()
    elif m := re.fullmatch(
        r"(?:(?:actually|please)[, ]+)?(?:replace|change|swap) ([\w.$€£-]{1,28}) (?:with|to|for) ([\w.$€£-]{1,28})",
        q,
    ):
        target, new = m.groups()
    else:
        return
    if previous.get("query") and not new.isalpha():
        return
    pattern = rf"(?<![\w.]){re.escape(target)}(?![\w]|\.\d)"
    if len(re.findall(pattern, old)) != 1:
        return Answer(
            "Which occurrence should I change? Please give the revised expression or sentence.",
            "clarify",
            0.2,
        )
    return re.sub(pattern, new, old)


def everyday(q, prior, state, turn):
    if len(q) > 540:
        return
    if re.fullmatch(
        r"(?:try to )?be (?:more |really |extra )?(?:smart|clever|careful|accurate)(?: right now| this time| for once)?",
        q,
    ):
        return Answer(
            "Give me a problem and I'll check the result where I can. A smart first step is to agree on what would count as a correct answer.",
            "smalltalk",
            0.8,
        )
    if re.fullmatch(
        r"(?:how(?:'s| is|s| was) (?:ur|your|the) (?:day|morning|evening)(?: going| been| so far)?|how are things(?: going)?|how(?:'s| is) life|how (?:have you|you) been|how (?:are|r) (?:you|u) (?:feeling|doing)(?: today)?)",
        q,
    ):
        return Answer(
            "I'm here and ready to chat. How's your day going?", "smalltalk", 0.85
        )
    if re.fullmatch(
        r"(?:(?:explain|tell me|describe) )?(?:(?:how|why) )?(?:your (?:brain|engine|code|reasoning)|lia|you) (?:works?|thinks?|understands?(?: me)?|responds?|answer(?: questions)?)(?: exactly| so well)?|how (?:do you|does lia) (?:work|reason|think|choose (?:an |your )?answer|answer questions|understand (?:me|what i say))",
        q,
    ):
        return Answer(
            "I match the request to local tools, facts and rules. For example, I can turn a list of conditions into a graph, look for a contradiction and check a conclusion against the original conditions. If I misunderstand the wording, those checks can still solve the wrong problem.",
            "capabilities",
            0.93,
        )
    if re.search(
        r"\b(?:i|i'm|i am|i keep|i've been) (?:keep |always )?(?:putting (?:things|everything|it|work) off|procrastinat(?:e|ing))\b",
        q,
    ):
        return Answer(
            "A task can be hard to start because it's unclear, uncomfortable, or too big. Which describes yours? A useful first experiment is to choose a two-minute action with a visible result.",
            "coach",
            0.65,
        )
    if re.fullmatch(
        r"(?:what(?:'s| is) the best way to|how (?:can|do|should) i) (?:study|learn|practi[cs]e) (.{1,76})",
        q,
    ):
        goal = (
            q.split(" learn ")[-1]
            if " learn " in q
            else q.split(" study ")[-1].split(" practice ")[-1]
        )
        if re.search(r"python|javascript|language|guitar|piano", q):
            return
        state["story"] = {"aim": goal}
        return Answer(
            f"For {goal}, start with one thing you want to be able to do. Try it once without notes, check the gap against a worked example, and try again tomorrow. How much time can you spend on it?",
            "coach",
            0.74,
        )
    if m := re.fullmatch(
        r"(?:(?:today|yesterday) )?i (?:just |think i |accidentally )?(lost|misplaced|left|forgot|found) ((?:my|a|an|the) [\w' -]{1,46}?)(?: (on|in|by|near|at|under|inside) ((?:my |the |a |an )?[\w' -]{1,34}))?(?: today| yesterday| last night)?",
        q,
    ):
        action, item, prep, place = m.groups()
        if re.search(
            r"\b(?:friend|mother|father|cat|dog|pet|life|wife|husband|baby|job|family|dad|mom|brother|sister|hope|mind|interest|grandma|grandpa|son|daughter)\b",
            item,
        ):
            return
        item = perspective(item)
        location = (" " + prep + " " + perspective(place)) if place else ""
        state["story"] = {"item": item, "place": location}
        if action == "found":
            tip = (
                "If it belongs to someone else, hand it to staff or a local lost-and-found. Keep identifying details private."
                if not item.startswith("your ")
                else "I'm glad it turned up."
            )
            return Answer(f"You found {item}{location}. " + tip, "everyday", 0.78)
        tip = (
            "Contact the operator's lost-and-found with the route and travel time."
            if place and re.search("train|tram|bus|flight|plane|taxi", place)
            else "When was the last time you remember having it with you?"
        )
        return Answer(f"Sorry about {item}. " + tip, "everyday", 0.73)
    if prior.get("story", {}).get("item") and re.fullmatch(
        r"where (?:did i|was it|were they)(?: (?:lose|leave|find) (?:it|them))?", q
    ):
        state["story"] = prior["story"]
        loc = state["story"]["place"]
        return Answer(
            "You mentioned" + loc + "." if loc else "You haven't told me where yet.",
            "memory_query",
            0.9,
        )
    if not prior.get("social", {}).get("quiet") and re.search(
        r"\b(?:left me on read|didn't text back|won't talk to me|stopped replying|hasn't called|ignored me)\b",
        q,
    ):
        state["social"] = {"mood": "low", "domain": "relationship", "mode": "talk"}
        return Answer(
            "Waiting for a reply can sting. There are several possible reasons for the silence. Has this happened before, or is it unusual for them?",
            "smalltalk",
            0.72,
        )
    if re.fullmatch(
        r"(?:let's |can we |i want to )?(?:play (?:a |some )?(?:quick )?game|do something fun|play something|play a puzzle)|what(?:'s| is) something fun (?:we|i) can do(?: .*)?",
        q,
    ):
        state["social"] = {"mode": "puzzle", "puzzle": "order"}
        return Answer(
            "Let's play a quick logic game. An owl landed before a crow, and a robin landed after the crow. Which bird was second?",
            "smalltalk",
            0.9,
        )
    if re.fullmatch(
        r"(?:what(?:'s| is) |how (?:is|are) )?(?:the )?(?:difference between )?-?\d+(?: and | different from )-?\d+",
        q,
    ):
        a, b = map(int, re.findall(r"-?\d+", q))
        value = str(abs(a - b))
        return Answer(
            f"The absolute difference is {value}. {max(a,b)} − {min(a,b)} = {value}.",
            "math",
            1.0,
            (f"Compared {a} and {b}.",),
            value,
        )
    if re.search(
        r"how (?:much|many) (?:cooler|warmer|faster|slower|harder|better|stronger|cheaper|larger|smaller|longer) (?:would|will|could|might)",
        q,
    ):
        return Answer(
            "A numerical estimate needs a starting measurement and evidence for the effect of the change. What baseline or comparison data do you have?",
            "clarify",
            0.25,
        )
    if m := re.fullmatch(
        r"(?:i have|i've got|i can spare) (.{1,24}) (minutes?|hours?) (?:to |for )([a-z][a-z -]{1,56}?)[.,;] (?:can you |please )?(?:break|plan|schedule|divide|split|make|organize|organise|help)\b.*",
        q,
    ):
        amount = replace_english_number_words(m[1])
        if amount.isdigit() and 0 < int(amount) <= 480:
            from .contexts import Schedule

            time = int(amount) * (60 if m[2].startswith("hour") else 1)
            state["timed"] = (m[3], time)
            return Answer(
                Schedule(m[3], time, "en").render(),
                "schedule",
                0.94,
                (f"Allocated {time} minutes.",),
            )
    if prior.get("timed") and (
        m := re.fullmatch(
            r"(?:now |only |actually |make it |i only have )*(\d{1,3}) min(?:s|utes?)?(?: instead)?",
            q,
        )
    ):
        from .contexts import Schedule

        if int(m[1]) > 0:
            state["timed"] = (prior["timed"][0], int(m[1]))
            return Answer(Schedule(*state["timed"], "en").render(), "schedule", 0.94)


def recovery(raw, text, lang, ctx):
    """Repair a failed mapping without pretending to know the answer."""
    if lang != "en" or not matches_weak_answer(text) or len(raw) > 600:
        return
    q = " ".join(raw.lower().replace("’", "'").strip(" ?.!,").split())
    if not q or len(q.split()) < 2:
        return
    if re.match(
        r"^(?:(?:hey|hi|lia)[ ,]+)?(?:what (?:is|does|are)|what's|who (?:is|was)|define|tell me (?:more )?about|what can you tell me about)\b",
        q,
    ):
        sub = re.sub(
            r"^(?:(?:hey|hi|lia)[ ,]+)?(?:what (?:is|does|are)|what's|who (?:is|was)|define|tell me (?:more )?about|what can you tell me about) (?:an? |the )?",
            "",
            q,
        )
        if len(sub) <= 75 and len(sub.split()) <= 6:
            return f"I do not know enough about “{sub}” to give a reliable answer. Where did you encounter it?"
    if re.match(
        r"^(?:i |i'm |i've |we |my |our |they |she |he |they're |it )", q
    ) and not raw.rstrip().endswith("?"):
        if re.search(
            r"\b(?:didn't work|still|again|fails|failed|keeps|stopped|crashing|broken|error|won't|doesn't)\b",
            q,
        ):
            return "What happened just before that? If there's an error, the exact wording would help narrow it down."
        if m := re.match(
            r"^(?:my|our) ([\w -]{1,36}?) (?:is|has|was|are|seems|looks|just|keeps) ", q
        ):
            return f"What's going on with your {m[1]}? Are you sharing an update or looking for help with it?"
        if re.match(r"^(?:i need|i want|i'd like|we need|i'm trying|i plan)\b", q):
            return "What would a good result look like? Give me one requirement and I'll start there."
        return (
            "What happened next?"
            if re.match(
                r"(?:then|i|they|we) .*\b(?:went|made|took|saw|said|did|put|got|came|saw|bought)\b",
                q,
            )
            else "Which part would you like to talk through?"
        )
    if re.match(r"^(?:why|how come|what (?:happens|would happen) if|what if)\b", q):
        return "I can't establish a cause from that alone. What's the starting situation, and which change do you want to understand?"
    if re.match(r"^(?:is|are|did|would|can|will|does|do|has|have|could|should)\b", q):
        return "I can't verify that from what I have. Is there a specific example or source I should check?"
    if q.startswith(("how many ", "how much ")):
        if re.search(r"\b(flight|journey|trip|drive|train|bus)\b", q):
            return "I need more context about the trip. Where does it start and end, and when are you travelling?"
        if re.search(r"\b(legs|eyes|teeth|wings)\b", q):
            return "That can vary by species. Could you give me more context about the animal?"
        return "I need more context to give a reliable number. Which case or measurements should I use?"
    if q.startswith(
        (
            "can you",
            "what about ",
            "and ",
            "then ",
            "only ",
            "just ",
            "that ",
            "the ",
            "no ",
            "yes ",
            "how about ",
        )
    ):
        return "Which earlier detail should I connect that to?"
    if q.startswith(
        (
            "please ",
            "tell ",
            "explain ",
            "describe ",
            "help ",
            "make ",
            "find ",
            "show ",
            "give ",
            "write ",
        )
    ):
        return "I couldn't pin down the task. What should the result contain, and who is it for?"
    if re.match(r"^(who|what|when|where|why|which|how) ", q):
        return "I don't have enough reliable information to answer that yet. Can you narrow it to a particular person, place, event or example?"
