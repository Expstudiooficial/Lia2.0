"""Small chat-local plans for comparison chains, time corrections and storytelling."""
from dataclasses import dataclass
from collections import deque
import re


PAIRS = (("taller","shorter"), ("older","younger"), ("faster","slower"),
         ("heavier","lighter"), ("larger","smaller"), ("higher","lower"))
ORDER = {word: (pair, i) for pair in PAIRS for i,word in enumerate(pair)}
NAME = r"[A-Za-z][A-Za-z'-]{0,30}"


@dataclass(frozen=True)
class Ranking:
    pair: tuple
    edges: tuple = ()
    evidence: str = ""

    def path(self, a, b):
        queue = deque([[a]])
        seen = {a}
        while queue:
            path = queue.popleft()
            if path[-1] == b:
                return path
            for x,y in self.edges:
                if x == path[-1] and y not in seen:
                    seen.add(y)
                    queue.append(path+[y])


def ranking(q, state):
    if isinstance(state, Ranking) and state.evidence and q.lower() in ("why","how do you know","explain"):
        return state.evidence, state
    match = re.fullmatch(rf"(is )?({NAME}) (is )?({'|'.join(ORDER)}) than ({NAME})", q, re.I)
    if match and bool(match[1]) != bool(match[3]):
        pair, reverse = ORDER[match[4].lower()]
        graph = state if isinstance(state, Ranking) and state.pair == pair else Ranking(pair)
        names = {name.lower():name for edge in graph.edges for name in edge}
        a,b = [names.get(n.lower(),n) for n in (match[2],match[5])]
        if reverse:
            a,b = b,a
        yes, no = graph.path(a,b), graph.path(b,a)
        if match[1]:
            if a == b:
                return "No, that compares the same subject to itself.", graph
            if not (yes or no):
                return "I can't establish that from the comparisons you gave me.", graph
            path = yes or no
            evidence = " ".join(f"{x} is {pair[0]} than {y}." for x,y in zip(path,path[1:]))
            return ("Yes. " if yes else "No. ")+evidence, Ranking(pair,graph.edges,evidence)
        if no:
            return "That conflicts with the earlier order. Which comparison should change?", graph
        if len(graph.edges) >= 48:
            return "This comparison list is full.", graph
        return f"Got it. {a} is {pair[0]} than {b}.", Ranking(pair,graph.edges if yes else graph.edges+((a,b),))
    if isinstance(state, Ranking) and state.edges:
        for i,word in enumerate(state.pair):
            adjective = word[:-1]+"st" if word == "larger" else word[:-2]+"est"
            if re.fullmatch(rf"(?:who|which|what) is (?:the )?{adjective}",q,re.I):
                names = {n for edge in state.edges for n in edge}
                candidates = names - {e[1-i] for e in state.edges}
                if len(candidates) == 1:
                    return f"From your comparisons, {next(iter(candidates))} is {adjective}.", state
                return "I need another comparison between " + " and ".join(sorted(candidates))+".", state


@dataclass(frozen=True)
class Events:
    times: dict
    focus: str


def events(q, state):
    times = state.times if isinstance(state, Events) else {}
    focus = state.focus if times else ""
    event = r"((?:[\w-]+ ){0,2}(?:meeting|appointment|call|interview|class|exam|flight|rehearsal))"
    clock = r"(\d{1,2})(?::(\d\d))?\s*([ap]m)?"
    query = re.fullmatch(rf"(?:when|what time) is (?:my |the )?{event}", q)
    if query:
        name = query[1]
        if name in times:
            return f"You said your {name} is at {times[name]}.", Events(times,name)
        return f"I don't have a time for your {name} in this conversation.", state
    if times and q in ("what's on my schedule", "what do i have planned", "list my events", "show my schedule"):
        return "In this chat, you mentioned " + ", ".join(f"{key} at {time}" for key,time in times.items()) + ".", state
    shift = re.fullmatch(rf"(?:please )?(?:move |shift |push )?(it|(?:my |the )?{event}) (?:by )?(\d{{1,3}}) (minutes?|hours?) (earlier|later)", q)
    if times and shift:
        _,name,amount,unit,direction = shift.groups()
        name = name or focus
        if name not in times:
            return "Which event did you mean?", state
        hour,minute,mark = re.fullmatch(r"(\d+):(\d+)\s*([ap]m)?", times[name]).groups()
        hour = int(hour) if not mark else int(hour)%12 + (12 if mark=="pm" else 0)
        delta = int(amount)*(60 if unit.startswith("hour") else 1)
        result = hour*60 + int(minute) + (delta if direction=="later" else -delta)
        if not 0 <= result < 1440:
            return "That crosses midnight. Which day and time should I use? I kept the original time.", state
        h,m = divmod(result,60)
        value = f"{h:02}:{m:02}" if not mark else f"{h%12 or 12}:{m:02} {'pm' if h>=12 else 'am'}"
        return f"Your {name} is now at {value} in this chat.", Events({**times,name:value},name)
    cancel = re.fullmatch(rf"(?:cancel|forget|remove) (it|(?:my |the )?{event})", q)
    if times and cancel:
        name = cancel[2] or focus
        if name not in times:
            return "Which event did you mean?", state
        left = {key:value for key,value in times.items() if key != name}
        return f"Removed your {name} from this chat's schedule. No calendar was changed.", Events(left,"")
    new = re.fullmatch(rf"(?:i have (?:a |an |my )?|my ){event} (?:is )?at {clock}", q)
    move = re.fullmatch(rf"(?:actually,? )?(?:move|change|reschedule) (it|(?:my |the )?{event}) to {clock}",q)
    if new:
        name,h,m,period = new.groups()
    elif move and times:
        _,name,h,m,period = move.groups()
        name = name or focus
        if name not in times:
            return "Which event did you mean?", state
    else:
        return None
    if int(m or 0)>59 or not (1<=int(h)<=12 if period else 0<=int(h)<=23) or not (period or m):
        return "Please give a time like 3 pm or 15:00.", state
    if len(times)>=24 and name not in times:
        return "This chat's event list is full.", state
    value = f"{h}:{m or '00'} {period or ''}".strip()
    return f"I'll remember your {name} at {value} here. No calendar was changed.", Events({**times,name:value},name)


@dataclass(frozen=True)
class Story:
    topic: str


def story(q, state):
    surprise = re.fullmatch(
        r"(?:i (?:had|got|saw|found|heard) (?:a |an )?(?:big |weird |strange |unexpected )?surprise"
        r"|something (?:weird|strange|unexpected|funny|wild|crazy) happened)"
        r"(?: ((?:at|during|on|in|after|before) [\w -]{1,48}?))?(?: today| yesterday| last night)?", q)
    if surprise:
        setting = f" {surprise[1]}" if surprise[1] else ""
        return f"What happened{setting}?", Story("surprise")
    lost = re.fullmatch(r"(?:a|an|the|my) ([\w -]{1,32}) (stole|took|ate|grabbed|ran off with|broke|hid) my ([\w -]{1,38})",q)
    if lost:
        action = {"ate": "Did you get something else to eat?", "broke": "Is it fixable?",
                  "hid": "Did you find it?"}.get(lost[2], "Did you get it back?")
        return f"The {lost[1]} {lost[2]} your {lost[3]}? {action}", Story(lost[3])
    if isinstance(state, Story) and state.topic == "surprise" and "?" not in q and re.match(r"^(?:a |an |the |my |we |i |they )",q):
        return "How did you react when that happened?", Story("")
    done = re.fullmatch(r"i (?:finally |just )?(?:finished|completed|shipped|released|launched) (?:my |the |our )?([\w -]{1,60})",q)
    if done:
        topic = "your "+done[1] if " my " in q else done[1]
        return f"Congrats on finishing {topic}! How did it turn out?", Story(topic)
    if q in ("guess what", "guess what happened", "guess what happened next", "you won't believe what happened"):
        return "What happened? I'm listening.", state
    if q in ("i just wanted to vent","i just want to vent","can i vent","let me vent"):
        return "Go ahead. I'll listen and hold off on advice.", Story("")
    if isinstance(state, Story):
        if q in ("it crashed","it broke","it failed","it stopped working") and state.topic:
            return f"That's frustrating after finishing {state.topic}. Want to vent or troubleshoot it together?", state
        if q in ("it worked","it works","everyone loved it","they loved it"):
            return "That's great! What part are you most proud of?", state
        if q in ("vent","just listen"):
            return "I'm listening. What happened next?", Story("")
        if not state.topic and re.match(r"^(i |my |they |he |she |it )", q):
            return "What part of that has been weighing on you most?", None


def conversation(message, context):
    state = context.get("dialogue")
    raw = message.strip().rstrip(".!?").strip()
    q = raw.lower().replace("’","'")
    match = re.search(r"\b("+"|".join(ORDER)+r") than\b", q)
    orders = context.get("orders", {})
    active = orders.get(ORDER[match[1]][0]) if match else state
    rank = ranking(raw, active)
    if rank:
        context["orders"] = {**orders, rank[1].pair: rank[1]}
        return rank
    if isinstance(state, Events) or not re.search(r"\bit\b",q):
        event = events(q, context.get("events"))
        if event:
            context["events"] = event[1]
            return event
    return story(q,state)
