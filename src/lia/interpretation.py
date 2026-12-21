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
    "tomorrow listen question project remember actually square please compare"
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
    "whatsup": "what's up",
    "thats": "that's",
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
    s = re.sub(
        r"^(?:(?:hey|hi|hello|yo)(?: there)?[, ]+)?(?:lia[, ]+|(?:hey|hello|hi) there, )",
        "",
        s,
    )
    s = re.sub(
        r"^(?:(?:please|quick question|by the way|could you(?: please)?|can you(?: please)?|would you(?: please)?|would you mind|do you know|i'd like to know|i want to know|i need you to|help me|tell me(?: please)?(?= (?:what|which|how)))[ ,:]+){1,4}",
        "",
        s,
    )
    s = re.sub(
        r"(?:[, ]+(?:lia|please|thanks|thank you|if you can)|[.!?])+$", "", s
    ).strip()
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

    q = q.strip(", !?;").rstrip(".")
    if not q:
        return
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
        or math_query(q, prior, state, turn)
        or query(q, prior, state, turn, kb)
    )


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
        q = clean(message, turn)
        q, style = directives(q)
        if not q:
            return
        turn.select(complexity(q))
        from .people import people
        from .scene_memory import scene
        from .build_advice import project, programming_advice
        from .records import flow
        from .sequence_program import sequence_request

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
        helper = prior_help(q, context, turn, memory, cid)
        if helper:
            return helper
        answer = (
            people(q, context, state, turn, message)
            or scene(q, context, state, turn)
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
