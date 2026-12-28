"""LIA Voice shares the caller's engine, templates, settings and chat history."""

import re
import threading
from .reasoning import Effort


def transcript(text):
    text = " ".join(text.split())
    if not text or re.fullmatch(r"[\[(].*[\])]|[. …♪!?]+", text):
        return ""
    return re.sub(
        r"^((?:hey|hi|hello|okay|ok|ahoj)[, ]+)leah\b", r"\1Lia", text, flags=re.I
    )


def spoken(text):
    # Keep visual phonetics in chat. Read the actual word once, not its
    # IPA slashes or the sequence of ARPAbet symbols and stress numbers.
    if match := re.match(r"^([^\n/]{1,60}) — /[^/\n]+/ \(US\)\.", text):
        return f"{match[1]}. The pronunciation guide is in the chat."
    task_done = len(re.findall(r"(?m)^\s*-\s*\[[xX]\]\s+", text))
    task_total = len(re.findall(r"(?m)^\s*-\s*\[[ xX~]\]\s+", text))
    has_code = "```" in text
    if task_total:
        lead = re.split(r"\n\s*Tasks:|\n\s*-\s*\[[ xX~]\]", text, maxsplit=1)[0]
        lead = re.sub(r"```.*?(?:```|$)", "", lead, flags=re.S).strip()
        lead = " ".join(re.sub(r"[*#_`>|]", " ", lead).split())
        if lead and not lead.endswith((".", "!", "?")):
            lead += "."
        status = (
            f"I completed all {task_total} tasks"
            if task_done == task_total
            else f"I completed {task_done} of {task_total} tasks"
        )
        tail = " and put the code in the chat." if has_code else " and updated the checklist in the chat."
        combined = f"{lead} {status}{tail}".strip()
        combined = re.sub(r"\bLIA\b", "Lia", combined)
        return combined[:350].rsplit(" ", 1)[0] + ". More in the chat." if len(combined) > 370 else combined
    text = re.sub(r"```.*?(?:```|$)", "The code is in the chat.", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?:https?://|file:|[A-Za-z]:[\\/]|(?<!\S)/)[^\s]+", "", text)
    text = re.sub(r"\b(\d+)/(\d+)\b", r"\1 over \2", text)
    text = re.sub(
        r"\b([A-Za-z]+(?:_[A-Za-z]+)*)/([A-Za-z]+(?:_[A-Za-z]+)*)\b", r"\1, \2", text
    )
    equation = re.fullmatch(r"[0-9+*/ .()-]+ = (-?[0-9.]+)", text)
    if equation:
        return f"The answer is {equation[1]}."
    text = re.sub(r"[*#_`>|]", " ", text)
    text = re.sub(r"\bLIA\b", "Lia", text)
    text = " ".join(text.split())
    if len(text) > 370:
        text = text[:350].rsplit(" ", 1)[0] + ". More in the chat."
    return text or "I put the result in the chat."


def phrases(text):
    words = spoken(text).split()
    chunk = []
    first = True
    for word in words:
        chunk.append(word)
        limit = 65 if first else 100
        if len(" ".join(chunk)) >= limit or word.endswith((".", "?", "!")):
            yield " ".join(chunk)
            chunk = []
            first = False
    if chunk:
        yield " ".join(chunk)


class LiaVoice:
    def __init__(self, engine, conversation_id, effort=Effort.AUTO):
        self.engine = engine
        self.conversation_id = conversation_id
        self.effort = effort
        self.generation = 0
        self._lock = threading.Lock()
        self._cancel = threading.Event()

    def interrupt(self):
        with self._lock:
            self._cancel.set()
            self._cancel = threading.Event()
            self.generation += 1
            return self.generation

    def answer(self, text, token=None, limits=None):
        options = {}
        if token is not None:
            with self._lock:
                if token != self.generation:
                    raise InterruptedError("Interrupted voice turn")
                options["cancel"] = self._cancel
        if limits is not None:
            options["limits"] = limits
        return self.engine.respond(
            text,
            effort=self.effort,
            conversation_id=self.conversation_id,
            store_as=text,
            **options,
        )
