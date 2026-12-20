"""Plan a minimal working feature around the stated product, audience and constraints."""

from __future__ import annotations
import re
from .deliberation import Answer
from .rapport import perspective

# entity, distinguishing fields, first observable behaviour, edge case
DOMAINS = [
    (
        r"calendar|event|reminder|appointment|scheduling|meeting",
        "event",
        ("title", "start", "end"),
        "show upcoming events in start-time order",
        "an end before the start",
    ),
    (
        r"dog walk|pet sitt|dog sit",
        "booking",
        ("pet", "walker", "start_time"),
        "show open bookings for one day",
        "two overlapping slots for the same person",
    ),
    (
        r"habit|exercise|workout|fitness|training log",
        "activity",
        ("activity", "date", "minutes"),
        "show this week's total for one activity",
        "a negative duration",
    ),
    (
        r"expense|money|spending|budget|finance|banking",
        "expense",
        ("amount_in_cents", "category", "date"),
        "sum one category for a given month",
        "an entry with a missing currency",
    ),
    (
        r"library|books?|reading",
        "book",
        ("title", "author", "status"),
        "filter the shelf by reading status",
        "two books with the same title",
    ),
    (
        r"playlist|song|music|audio",
        "track",
        ("title", "artist", "location"),
        "play one local selection",
        "a file that moved",
    ),
    (
        r"photo|picture|image|gallery",
        "image",
        ("title", "path", "caption"),
        "open one thumbnail at full size",
        "an unavailable image",
    ),
    (
        r"inventory|stock|store|catalog|shop",
        "item",
        ("sku", "title", "quantity"),
        "find a product by its identifier",
        "a duplicate identifier",
    ),
    (
        r"chat|message|messenger|forum",
        "message",
        ("author", "body", "sent_at"),
        "show one thread in chronological order",
        "sending an empty message",
    ),
    (
        r"notes?|diary|journal|blog|wiki",
        "note",
        ("title", "body", "updated_at"),
        "search saved text and reopen a result",
        "an empty search or unsaved edit",
    ),
    (
        r"recipe|cook|meal",
        "recipe",
        ("title", "ingredients", "steps"),
        "filter by an available ingredient",
        "a missing ingredient",
    ),
    (
        r"flashcard|quiz|learning|language|study",
        "card",
        ("prompt", "answer", "due"),
        "reveal the answer and schedule another review",
        "an unseen card with no score",
    ),
    (
        r"tasks?|todo|to-do|checklist",
        "task",
        ("title", "due", "done"),
        "mark an item complete and filter unfinished items",
        "a task with no deadline",
    ),
    (
        r"weather",
        "forecast",
        ("place", "date", "temperature"),
        "look up one place and display the source time",
        "a missing or stale report",
    ),
]
DEFAULT = (
    "entry",
    ("title", "details", "created_at"),
    "find a saved entry by title",
    "a blank title",
)
PROJECT = re.compile(
    r"\b(?:i(?:'m| am) (?:thinking (?:of|about) |planning (?:on |to )?|working on |interested in )?|i (?:want|need|plan|would like) to |i'd like to |we(?:'re| are) |let's |help me |i have (?:an idea for |a project )?)(?:(?:build|creat|mak|design|develop|writ|program|cod)(?:e|ing)? )?((?:an? |the |my |our )?[\w +'-]{0,62}?(?:app(?:lication)?|tool|website|tracker|calendar|dashboard|platform|service|bot|journal|blog|game|project|program)(?: (?:for|to|that|where|with) [\w '+-]{1,70})?)(?=$|[,;.!?])"
)
START = r"\b(?:start|first|plan|roadmap|outline|break (?:it|that|this) down|next step|what should|what would|help me|begin|features|mvp|approach|priorit|implement|how do i)\w*\b"


def steps(plan):
    item, fields, goal, edge = next(
        (row[1:] for row in DOMAINS if re.search(row[0], plan["idea"])), DEFAULT
    )
    platform = plan.get("platform", "")
    store = (
        "a temporary list to test the interaction"
        if plan.get("temporary")
        else (
            "a local SQLite table"
            if plan.get("local") or platform == "python"
            else "one small persistent store"
        )
    )
    rows = [
        f"Define one {item} with "
        + ", ".join(f"`{f}`" for f in fields)
        + ". Write a realistic example before building the screen.",
        f"Build a single form that saves to {store}. Read it back immediately and show what was saved.",
        f"Use the saved data to {goal}. "
        + (
            "Try it with the network disconnected."
            if plan.get("local")
            else "Let someone try it without instructions."
        ),
        f"Add a test for {edge}. Give the user a way to correct a mistake without losing the rest of the form.",
        (
            "Close and reopen the prototype. Check that the expected data survives, then decide which extra feature is worth building."
            if not plan.get("temporary")
            else "Reset the demo, then let a second person try it and record the first point of confusion."
        ),
    ]
    if plan.get("minutes"):
        t = plan["minutes"]
        n = min(len(rows), plan["n"], t)
        return [f"{s} ({t//n+int(i<t%n)} min)" for i, s in enumerate(rows[:n])]
    return rows[: plan["n"]]


def project(q, prior, state, turn):
    if len(q) > 650 or re.search(
        r"\b(?:actually|now)?\s*(?:debug|crash|broken|doesn't|won't|error|failed|keeps|nervous|stressed|exhausted|tired|anxious|worried|sad|frustrated|help me fix|script|write python)\b",
        q,
    ):
        return
    old = prior.get("project")
    match = PROJECT.search(q)
    if match:
        if not re.search(
            r"\b(?:build\w*|creat\w*|mak\w*|writ\w*|planning|develop\w*|design\w*|idea for|working on|cod\w*|project|program\w*)\b",
            q,
        ):
            return
        if re.search(
            r"\b(?:game|games|script|program|song|music video)\b", q
        ) and not re.search(START, q):
            return
        if "game" in q and "help" in q:
            return
        idea = perspective(match[1])
        if "i have a project" in q and not re.search(START, q):
            return
        plan = {
            "idea": idea,
            "n": 3,
            "local": bool(
                re.search(r"\b(?:local|offline|no cloud|on.device|private)\b", q)
            ),
        }
    elif old and re.search(
        START
        + r"|\b(?:sqlite|offline|local|python|database|storage|minutes?|steps?|tasks?|details?|simpler|expand|the (?:first|second|third) one)\b",
        q,
    ):
        plan = dict(old)
    else:
        return
    if "python" in q:
        plan["platform"] = "python"
    if re.search("sqlite|offline|local|without internet|on.device", q):
        plan["local"] = True
    if re.search("no database|without a database|in.memory|no storage", q):
        plan["temporary"] = True
    if m := re.search(
        r"\b(?:first |give me |in |just |only )?(one|two|three|four|five|[1-5]) (?:main )?(?:things|features|steps|tasks|priorities)\b",
        q,
    ):
        plan["n"] = (
            int(m[1])
            if m[1].isdigit()
            else "zero one two three four five".split().index(m[1])
        )
    if m := re.search(r"\b(\d{1,3}) (hours?|minutes?|mins?)\b", q):
        plan["minutes"] = max(1, int(m[1]) * (60 if m[2].startswith("hour") else 1))
    state["project"] = plan
    rows = steps(plan)
    turn.charge(len(rows))
    if m := re.fullmatch(
        r"(?:expand|explain|tell me more about|show|how do i do) (?:the |step |task )?(first|second|third|fourth|fifth|[1-5])(?: one| step| task| in detail)?",
        q,
    ):
        i = (
            int(m[1]) - 1
            if m[1].isdigit()
            else "first second third fourth fifth".split().index(m[1])
        )
        if i >= len(rows):
            return Answer(
                f"This draft has {len(rows)} steps. Should I expand the whole plan?",
                "clarify",
                0.25,
            )
        details = (
            "Give it an ID that stays the same when the title changes. Decide which fields may be empty and which have to be unique.",
            "Start with a valid example, then try submitting a blank field. Keep the form open on an error and put the reason next to the field.",
            "Start with three examples in a known order. Check that the displayed result changes after editing one of them.",
            "Write down the expected error first. Test the bad input, then correct it and check that the next save succeeds.",
            "Try the same task after closing the application and compare the saved record with its original values.",
        )
        return Answer(rows[i] + " " + details[i], "project_plan", 0.84)
    if match and not re.search(START, q):
        return Answer(
            f"For {plan['idea']}, I'd start with one small workflow. {rows[0]} Who will try the first version, and what should they be able to do?",
            "project_plan",
            0.74,
        )
    text = f"First version of {plan['idea']}\n" + "\n".join(
        f"{i}. {row}" for i, row in enumerate(rows, 1)
    )
    return Answer(
        text,
        "project_plan",
        0.8,
        (f"Planned {len(rows)} steps around {plan['idea']}.",),
    )


def programming_advice(q, prior, state, turn):
    if len(q) > 540:
        return
    if (
        re.search(r"\b(?:list|array|sequence|items)\b", q)
        and re.search(r"\b(?:loop\w*|iterat\w*)\b", q)
        and re.search(r"chang\w*|modif\w*|remov\w*|delet\w*|skip\w*|mutat\w*", q)
    ):
        return Answer(
            "Removing items shifts later indices while the loop is advancing. Build a filtered list first. If other code holds a reference to the original list, replace its contents with a slice assignment.\n\n```python\nitems = [3, -2, -1, 7]\nitems[:] = [x for x in items if x >= 0]\nassert items == [3, 7]\n```\n\nChange the condition to match what you want to keep.",
            "code_explain",
            0.9,
        )
    if re.search(
        r"\b(?:only|particularly|especially|mainly) (?:when|if|on)\b", q
    ) and re.search(
        "error|crash|doesn't|fail|reopen|isolate|stopped",
        prior.get("last_reply", "").lower(),
    ):
        if re.search("internet|offline|wi-?fi|network|connected", q):
            return Answer(
                "That narrows it to connectivity. Try the same step online and offline with identical data. Check whether a request times out or returns no data before the crash. What exception is shown?",
                "debug",
                0.72,
            )
        return Answer(
            "That gives us a way to reproduce it. Keep everything else fixed and repeat the step with and without that condition. What changes in the error message?",
            "debug",
            0.68,
        )
